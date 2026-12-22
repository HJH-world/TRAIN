from flask import Flask, render_template, request, jsonify, make_response
import pandas as pd
import joblib
import threading
import time
import os
import re
import secrets
import datetime
from collections import defaultdict, deque
from scipy.sparse import csr_matrix, hstack
from xgboost import XGBClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
import redis
import hashlib
import json
from dotenv import load_dotenv

# 加载.env环境变量
load_dotenv()

# ---------------- Redis基础配置 降级兼容 ----------------
REDIS_AVAIL = False
rd = None
MODEL_VER_KEY = "model:version"
SMS_EXIST_SET = "dataset:sms_md5_set"
STAT_CACHE_KEY = "stat:cache"
STAT_CACHE_TTL = 30

REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))

try:
    rd = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, db=0, decode_responses=True, protocol=2)
    rd.ping()
    REDIS_AVAIL = True
    print(f"✅Redis连接成功 ({REDIS_HOST}:{REDIS_PORT})")
except Exception as e:
    print(f"⚠️Redis不可用，系统降级运行: {e}")
    REDIS_AVAIL = False


def get_sms_md5(text: str) -> str:
    return hashlib.md5(text.strip().encode("utf-8")).hexdigest()


def get_model_version():
    if not REDIS_AVAIL:
        return 1
    v = rd.get(MODEL_VER_KEY)
    return int(v) if v else 1


def incr_model_version():
    if REDIS_AVAIL:
        rd.incr(MODEL_VER_KEY)


def cache_key(prefix: str, text: str):
    md5 = get_sms_md5(text)
    ver = get_model_version()
    return f"{prefix}:v{ver}:{md5}"


# ===================== 新增：TextCNN模型加载 =====================
try:
    from textcnn_predict import get_textcnn
    textcnn = get_textcnn()
    TEXTCNN_AVAIL = textcnn.available
except Exception as e:
    print(f"⚠️TextCNN加载异常: {e}")
    textcnn = None
    TEXTCNN_AVAIL = False

# 模型融合权重（TextCNN为主，XGBoost为辅增加稳健性）
FUSION_CNN_WEIGHT = 0.8
FUSION_XGB_WEIGHT = 0.2
# 融合后决策阈值（验证集最优约0.40，偏低提高召回）
FUSION_THRESHOLD = 0.40
# XGBoost单独使用时的最优阈值
XGB_THRESHOLD = 0.40
# =================================================================

# ===================== RAG 检索（独立微服务，HTTP 调用）=====================
# Sentence-Transformers 与 TextCNN 在同一进程加载会产生 PyTorch 运行时冲突，
# 因此 RAG 拆分为独立进程 rag_server.py（默认 127.0.0.1:5001）。
# 主服务通过短超时 HTTP 调用；RAG 未启动或异常时自动降级为空结果，不影响检测主流程。
import urllib.request

RAG_SERVICE_URL = os.getenv("RAG_SERVICE_URL", "http://127.0.0.1:5001").rstrip("/")
RAG_TIMEOUT = float(os.getenv("RAG_TIMEOUT", "2"))
_rag_client = None


class RAGHttpClient:
    def __init__(self, base_url, timeout=RAG_TIMEOUT):
        self.base_url = base_url
        self.timeout = timeout
        self._available = False
        self._last_check = 0.0
        self._cache_ttl = 10.0  # 健康状态缓存 10 秒，避免每次请求都探测

    def _health(self):
        now = time.time()
        if now - self._last_check < self._cache_ttl:
            return self._available
        self._last_check = now
        try:
            with urllib.request.urlopen(f"{self.base_url}/health", timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self._available = resp.status == 200 and bool(data.get("available"))
        except Exception:
            self._available = False
        return self._available

    @property
    def available(self):
        return self._health()

    def search(self, query, top_k=3):
        if not self._health():
            return []
        try:
            payload = json.dumps({"query": query, "top_k": top_k}).encode("utf-8")
            req = urllib.request.Request(
                f"{self.base_url}/search",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=self.timeout + 1) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            self._available = True
            return data.get("results", [])
        except Exception:
            # 调用异常时熔断并刷新健康时间，短期内直接返回空，避免拖慢预测
            self._available = False
            self._last_check = time.time()
            return []


def get_rag():
    global _rag_client
    if _rag_client is None:
        _rag_client = RAGHttpClient(RAG_SERVICE_URL)
    return _rag_client
# =================================================================

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET", secrets.token_hex(16))

# ===================== 访问保护配置 =====================
# 公网访问密码（防止陌生人随意使用）
ACCESS_PASSWORD = os.getenv("ACCESS_PASSWORD", "njust2024")
# 管理密钥：持久化到 admin_key.txt 文件，支持网页端修改
ADMIN_KEY_FILE = "admin_key.txt"

def load_admin_key():
    if os.path.exists(ADMIN_KEY_FILE):
        with open(ADMIN_KEY_FILE, "r", encoding="utf-8") as f:
            k = f.read().strip()
            if k:
                return k
    default_key = os.getenv("ADMIN_KEY", "admin2024")
    save_admin_key(default_key)
    return default_key

def save_admin_key(key: str):
    with open(ADMIN_KEY_FILE, "w", encoding="utf-8") as f:
        f.write(key)

ADMIN_KEY = load_admin_key()
# 访问密码 Cookie 有效期（7天）
ACCESS_COOKIE_MAX_AGE = 7 * 24 * 3600
ACCESS_COOKIE_NAME = "access_token"

# IP 频率限制（滑动窗口）
RATE_LIMIT_WINDOW = 60  # 时间窗口（秒）
RATE_LIMIT_MAX = 120    # 每个IP窗口内最大请求数
PREDICT_RATE_MAX = 30   # 预测接口单独限流（窗口内最多30次）
_ip_requests = defaultdict(deque)  # IP -> 请求时间戳队列
_ip_predict = defaultdict(deque)   # IP -> 预测请求时间戳队列
_rate_lock = threading.Lock()

def get_client_ip():
    """获取客户端真实IP"""
    if request.headers.get("X-Forwarded-For"):
        return request.headers.get("X-Forwarded-For").split(",")[0].strip()
    return request.remote_addr or "unknown"

def check_rate_limit(ip, predict=False):
    """IP频率限制，返回 (是否允许, 剩余次数)"""
    now = time.time()
    queue = _ip_predict if predict else _ip_requests
    max_req = PREDICT_RATE_MAX if predict else RATE_LIMIT_MAX
    with _rate_lock:
        q = queue[ip]
        # 移除窗口外的请求
        while q and now - q[0] > RATE_LIMIT_WINDOW:
            q.popleft()
        if len(q) >= max_req:
            return False, 0
        q.append(now)
        return True, max_req - len(q)

def has_access():
    """检查是否已通过访问密码验证"""
    token = request.cookies.get(ACCESS_COOKIE_NAME, "")
    return token == hashlib.md5(ACCESS_PASSWORD.encode()).hexdigest()

def make_access_cookie():
    """生成访问密码验证通过的Cookie"""
    return hashlib.md5(ACCESS_PASSWORD.encode()).hexdigest()

def check_admin_key():
    """检查管理密钥（通过请求头 X-Admin-Key）"""
    key = request.headers.get("X-Admin-Key", "")
    return key == ADMIN_KEY

# 反馈待审核队列
FEEDBACK_QUEUE_KEY = "feedback:pending_queue"
FEEDBACK_QUEUE_FILE = "pending_feedback.json"
# 登录日志（保留字段，兼容旧数据）
LOGIN_LOG_KEY = "login:logs"
LOGIN_LOG_FILE = "login_logs.json"
LOGIN_LOG_MAX = 500

def add_pending_feedback(text, fb_type, pred_bin, pred_label, true_bin=None, true_label=None):
    """添加反馈到待审核队列"""
    entry = {
        "id": hashlib.md5(f"{text}{time.time()}".encode()).hexdigest()[:12],
        "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "text": text,
        "fb_type": fb_type,
        "pred_bin": pred_bin,
        "pred_label": pred_label,
        "true_bin": true_bin,
        "true_label": true_label,
        "ip": get_client_ip(),
        "status": "pending"
    }
    if REDIS_AVAIL:
        rd.lpush(FEEDBACK_QUEUE_KEY, json.dumps(entry, ensure_ascii=False))
    else:
        try:
            queue = []
            if os.path.exists(FEEDBACK_QUEUE_FILE):
                with open(FEEDBACK_QUEUE_FILE, "r", encoding="utf-8") as f:
                    queue = json.load(f)
            queue.insert(0, entry)
            with open(FEEDBACK_QUEUE_FILE, "w", encoding="utf-8") as f:
                json.dump(queue, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"待审核反馈写入失败: {e}")
    return entry

def get_pending_feedback():
    """获取待审核反馈列表"""
    if REDIS_AVAIL:
        raw = rd.lrange(FEEDBACK_QUEUE_KEY, 0, -1)
        return [json.loads(x) for x in raw]
    else:
        try:
            if os.path.exists(FEEDBACK_QUEUE_FILE):
                with open(FEEDBACK_QUEUE_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception as e:
            print(f"待审核反馈读取失败: {e}")
        return []

def remove_pending_feedback(fb_id):
    """从待审核队列移除"""
    if REDIS_AVAIL:
        raw = rd.lrange(FEEDBACK_QUEUE_KEY, 0, -1)
        for item in raw:
            if json.loads(item).get("id") == fb_id:
                rd.lrem(FEEDBACK_QUEUE_KEY, 1, item)
                return True
    else:
        try:
            if os.path.exists(FEEDBACK_QUEUE_FILE):
                with open(FEEDBACK_QUEUE_FILE, "r", encoding="utf-8") as f:
                    queue = json.load(f)
                queue = [x for x in queue if x.get("id") != fb_id]
                with open(FEEDBACK_QUEUE_FILE, "w", encoding="utf-8") as f:
                    json.dump(queue, f, ensure_ascii=False, indent=2)
                return True
        except Exception as e:
            print(f"待审核反馈删除失败: {e}")
    return False
# ================================================================

MODEL_PATH = "./xgb_fraud.pkl"
VEC_PATH = "./tfidf_vec.pkl"
DATA_CSV = "out.csv"
CONF_THRESHOLD = 0.6
TRAIN_INTERVAL = 300  # 5分钟自动训练一次
GROUP_A = {"订单异常", "账户异常", "资金异常", "交易异常"}
GROUP_B = {"点链接", "点击链接", "扫码", "填写信息", "填写资料"}
# 新增：贷款诈骗关键词组 + 联系方式组
GROUP_LOAN = {"无抵押", "低息贷款", "秒下款", "额度高", "代办信用卡", "黑户可办", "无担保", "快速贷款", "贷款公司"}
GROUP_CONTACT = {"qq", "微信", "加群", "vx", "联系电话", "咨询电话"}

# =====================诈骗词库+手工特征工具=====================
high_risk_words = [
    "征信", "冻结", "洗钱", "涉案", "公安局", "派出所", "警官", "办案", "传唤", "拘捕",
    "退款双倍", "理赔", "保证金", "解冻金", "手续费", "税费", "领奖", "中奖", "奖品",
    "刷单", "返利", "垫付", "做任务", "日入", "躺赚", "足不出户赚钱", "高额回报",
    "注销账户", "学生贷", "网贷账户", "关闭授信", "账户锁定",
    "领导", "老板", "不方便打电话", "帮忙转账", "私下转", "不要告诉别人",
    "逾期后果", "影响家人", "不然起诉", "马上处理否则", "限时操作", "超时失效"
]
mid_risk_words = [
    "额度", "低息贷款", "无抵押", "秒下款", "清除污点", "消除记录",
    "客服联系你", "需要核验身份", "账户核实", "安全升级",
    "福利", "补贴", "红包", "福利金", "免费领取",
    "对公转账", "私人账户", "指定账户", "快递理赔", "订单异常"
]
white_words = [
    "快递", "驿站", "取件码", "外卖", "已送达", "银行消费", "余额", "还款提醒",
    "账单", "验证码", "登录", "修改密码", "会议通知", "上课", "考试", "放假",
    "已发货", "发货提醒", "官方售后"
]

def get_handcraft_feat(text: str):
    text_low = text.lower()
    cnt_high = sum(1 for w in high_risk_words if w in text_low)
    cnt_mid = sum(1 for w in mid_risk_words if w in text_low)
    hit_white = 1 if any(w in text_low for w in white_words) else 0
    text_len = len(text)
    has_qq = 1 if re.search(r"qq[\d\s]{3,}|[1-9]\d{4,10}", text_low) else 0
    has_link = 1 if re.search(r"http|www\.|点击.*链接", text_low) else 0
    has_threat = 1 if re.search(r"否则|不然|限时|尽快.*否则", text_low) else 0
    return [cnt_high, cnt_mid, hit_white, text_len, has_qq, has_link, has_threat]
# =================================================================

model = None
vec = None
nb = None
vec_nb = None
model_lock = threading.Lock()
last_train_time = "尚未训练"

def init_csv():
    if not os.path.exists(DATA_CSV):
        with open(DATA_CSV,"w",encoding="utf-8-sig") as f:
            f.write("content,label,bin_label\n")

def train_model():
    global model, vec, nb, vec_nb, last_train_time
    last_train_time = time.strftime('%Y-%m-%d %H:%M:%S')
    print(f"====开始训练模型 {last_train_time}====")
    try:
        df = pd.read_csv(DATA_CSV,encoding="utf-8-sig")
        df = df.dropna(subset=["content", "bin_label"])
        if len(df) == 0:
            print("数据集为空，跳过训练")
            return
        X_text = df["content"].tolist()
        y = df["bin_label"]
        new_vec = TfidfVectorizer(max_features=5000)
        X_train = new_vec.fit_transform(X_text)

        hand_feat_all = [get_handcraft_feat(t) for t in X_text]
        X_hand = csr_matrix(hand_feat_all)
        X_train_final = hstack([X_train, X_hand])

        new_model = XGBClassifier()
        new_model.fit(X_train_final, y)

        fraud_df = df[df["bin_label"] == 1].copy()
        new_vec_nb = TfidfVectorizer(max_features=5000)
        X_nb_train = new_vec_nb.fit_transform(fraud_df["content"])
        from sklearn.naive_bayes import MultinomialNB
        new_nb = MultinomialNB()
        new_nb.fit(X_nb_train, fraud_df["label"])

        joblib.dump(new_model, MODEL_PATH)
        joblib.dump(new_vec, VEC_PATH)
        with model_lock:
            model = new_model
            vec = new_vec
            nb = new_nb
            vec_nb = new_vec_nb
        incr_model_version()
        # 训练后清除stat缓存
        if REDIS_AVAIL:
            rd.delete(STAT_CACHE_KEY)
        print("====模型训练完成====")
    except Exception as e:
        print("训练模型失败：", str(e))

def background_train_loop():
    TRAIN_LOCK_KEY = "lock:auto_train"
    TRAIN_LOCK_EXPIRE = 300  # 锁5分钟过期，防止死锁
    while True:
        try:
            # Redis分布式锁，防止多worker同时训练
            lock_ok = True
            if REDIS_AVAIL:
                lock_ok = rd.set(TRAIN_LOCK_KEY, "running", nx=True, ex=TRAIN_LOCK_EXPIRE)
            if lock_ok:
                try:
                    train_model()
                finally:
                    if REDIS_AVAIL:
                        rd.delete(TRAIN_LOCK_KEY)
            else:
                print("后台训练：其他进程正在训练，跳过本轮")
        except Exception as e:
            print("后台训练异常：", e)
        time.sleep(TRAIN_INTERVAL)

def check_group_rule(text: str):
    text_low = text.lower()
    hit_a = any(kw in text for kw in GROUP_A)
    hit_b = any(kw in text for kw in GROUP_B)
    hit_high_num = sum(1 for w in high_risk_words if w in text)
    # 新增规则：贷款类关键词命中≥2 且 含联系方式 → 诈骗
    hit_loan = sum(1 for kw in GROUP_LOAN if kw in text_low)
    hit_contact = any(kw in text_low for kw in GROUP_CONTACT)
    loan_rule = hit_loan >= 2 and hit_contact
    return (hit_a and hit_b) or hit_high_num >= 3 or loan_rule

# ===================== Redis优化：短信去重走Redis =====================
def sms_exists(text: str) -> bool:
    """检查短信是否已在数据集中（优先Redis，降级CSV）"""
    md5 = get_sms_md5(text)
    if REDIS_AVAIL:
        if rd.sismember(SMS_EXIST_SET, md5):
            return True
    # Redis未命中或不可用，降级查CSV
    try:
        df = pd.read_csv(DATA_CSV, encoding="utf-8-sig")
        exists = text in df["content"].tolist()
        # 如果存在且Redis可用，补录到Redis
        if exists and REDIS_AVAIL:
            rd.sadd(SMS_EXIST_SET, md5)
        return exists
    except:
        return False

def mark_sms_exists(text: str):
    """标记短信已入数据集"""
    if REDIS_AVAIL:
        rd.sadd(SMS_EXIST_SET, get_sms_md5(text))
# =====================================================================

def append_to_dataset(text: str, bin_label: int, label: str):
    safe_text = text.replace(",", "，")
    line = f"{safe_text},{label},{bin_label}\n"
    with open(DATA_CSV, mode="a", encoding="utf-8-sig") as f:
        f.write(line)
    mark_sms_exists(text)

@app.before_request
def before_request_handler():
    """请求前钩子：IP频率限制"""
    # 静态文件不限制
    if request.path.startswith("/static/"):
        return None
    ip = get_client_ip()
    # 预测接口单独限流
    if request.path == "/predict":
        allowed, remaining = check_rate_limit(ip, predict=True)
        if not allowed:
            return jsonify({"error": "请求过于频繁，请稍后再试", "code": 429}), 429
    else:
        allowed, remaining = check_rate_limit(ip, predict=False)
        if not allowed:
            return jsonify({"error": "请求过于频繁，请稍后再试", "code": 429}), 429
    return None

@app.route("/")
def index():
    # 访问密码已关闭，公网直接访问
    return render_template("index.html")

# ===================== 管理员：反馈审核 =====================
@app.route("/admin/feedback", methods=["GET"])
def admin_feedback_list():
    if not check_admin_key():
        return jsonify({"error": "管理密钥错误"}), 403
    pending = get_pending_feedback()
    return jsonify({"total": len(pending), "items": pending})

@app.route("/admin/feedback/approve", methods=["POST"])
def admin_feedback_approve():
    if not check_admin_key():
        return jsonify({"error": "管理密钥错误"}), 403
    data = request.get_json()
    fb_id = data.get("id", "")
    pending = get_pending_feedback()
    target = None
    for item in pending:
        if item.get("id") == fb_id:
            target = item
            break
    if not target:
        return jsonify({"msg": "未找到该反馈记录"})
    if target["fb_type"] == "correct":
        append_to_dataset(target["text"], target["pred_bin"], target["pred_label"])
    else:
        tb = int(target.get("true_bin", target["pred_bin"]))
        append_to_dataset(target["text"], tb, target.get("true_label", target["pred_label"]))
    remove_pending_feedback(fb_id)
    return jsonify({"msg": "✅ 审核通过，样本已加入训练集"})

@app.route("/admin/feedback/reject", methods=["POST"])
def admin_feedback_reject():
    if not check_admin_key():
        return jsonify({"error": "管理密钥错误"}), 403
    data = request.get_json()
    fb_id = data.get("id", "")
    if remove_pending_feedback(fb_id):
        return jsonify({"msg": "已拒绝该反馈"})
    return jsonify({"msg": "未找到该反馈记录"})

# ===================== 管理员：访问日志 =====================
@app.route("/admin/access_logs", methods=["GET"])
def admin_access_logs():
    if not check_admin_key():
        return jsonify({"error": "管理密钥错误"}), 403
    # 返回IP限流统计信息
    ip_stats = {}
    with _rate_lock:
        for ip, q in _ip_requests.items():
            now = time.time()
            recent = [t for t in q if now - t <= RATE_LIMIT_WINDOW]
            ip_stats[ip] = len(recent)
    # 按请求数排序
    sorted_ips = sorted(ip_stats.items(), key=lambda x: x[1], reverse=True)[:50]
    return jsonify({
        "total_ips": len(ip_stats),
        "top_ips": [{"ip": ip, "requests": cnt} for ip, cnt in sorted_ips],
        "rate_limit": f"{RATE_LIMIT_MAX}次/{RATE_LIMIT_WINDOW}秒",
        "predict_limit": f"{PREDICT_RATE_MAX}次/{RATE_LIMIT_WINDOW}秒"
    })

# ===================== 管理员：修改密码 =====================
@app.route("/admin/change_password", methods=["POST"])
def admin_change_password():
    global ADMIN_KEY
    if not check_admin_key():
        return jsonify({"error": "管理密钥错误"}), 403
    data = request.get_json() or {}
    old_key = (data.get("old_key") or "").strip()
    new_key = (data.get("new_key") or "").strip()
    if old_key != ADMIN_KEY:
        return jsonify({"error": "旧密码不正确"})
    if len(new_key) < 4:
        return jsonify({"error": "新密码至少需要4位"})
    ADMIN_KEY = new_key
    save_admin_key(new_key)
    return jsonify({"msg": "✅ 管理员密码已更新，下次登录请使用新密码"})
# ================================================================

@app.route("/stat", methods=["GET"])
def stat():
    # Redis缓存stat结果30秒
    if REDIS_AVAIL:
        cached = rd.get(STAT_CACHE_KEY)
        if cached:
            return jsonify(json.loads(cached))
    try:
        df = pd.read_csv(DATA_CSV, encoding="utf-8-sig")
        df = df.dropna(subset=["content", "label", "bin_label"])
        total = len(df)
        normal_cnt = int((df["bin_label"] == 0).sum())
        fraud_cnt = int((df["bin_label"] == 1).sum())
        sample_list = df.head(20).to_dict("records")
        resp = {
            "total": total,
            "normal_cnt": normal_cnt,
            "fraud_cnt": fraud_cnt,
            "last_train_time": last_train_time,
            "sample_list": sample_list,
            "textcnn_avail": TEXTCNN_AVAIL,
            "rag_avail": get_rag().available,
            "redis_avail": REDIS_AVAIL,
        }
        if REDIS_AVAIL:
            rd.setex(STAT_CACHE_KEY, STAT_CACHE_TTL, json.dumps(resp, ensure_ascii=False))
        return jsonify(resp)
    except Exception as e:
        print("/stat接口异常", e)
        return jsonify({"error": str(e)}), 200

# ===================== 新增：RAG独立检索接口 =====================
@app.route("/rag_search", methods=["POST"])
def rag_search():
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    top_k = int(data.get("top_k", 3))
    if not text:
        return jsonify({"error": "请输入文本", "results": []})
    rag = get_rag()
    results = rag.search(text, top_k=top_k) if rag else []
    # 服务未启动或无命中时统一返回空列表，前端按“无相似案例”处理
    return jsonify({"results": results, "available": bool(results) or rag.available})
# ================================================================

@app.route("/predict", methods=["POST"])
def predict():
    global model, vec, nb, vec_nb
    data = request.get_json()
    text = data.get("text", "").strip()
    if not text:
        return jsonify({"error": "请输入短信内容"})

    # Redis缓存
    cache_data = None
    if REDIS_AVAIL:
        c_k = cache_key("sms:pred", text)
        cache_data = rd.get(c_k)
        if cache_data:
            return jsonify(json.loads(cache_data))

    with model_lock:
        if model is None or vec is None or nb is None or vec_nb is None:
            return jsonify({"error":"模型尚未初始化，请等待训练完成"})

        pred_label = ""
        pred_bin = -1
        rule_hit = False
        rule_msg = ""
        conf_score = 0.0
        p_normal = 0.0
        p_fraud = 0.0
        model_used = "xgb"
        xgb_fraud = 0.0
        cnn_fraud = None

        # 规则引擎：AB组同时命中 或 高危词≥3
        if check_group_rule(text):
            rule_hit = True
            rule_msg = "同时检测到异常线索+诱导操作特征 / 多条高危诈骗词汇"
            cat_feat = vec_nb.transform([text])
            cat_prob = nb.predict_proba(cat_feat)[0]
            idx = cat_prob.argmax()
            pred_label = nb.classes_[idx]
            pred_bin = 1
            conf_score = float(cat_prob[idx])
            p_fraud = 1.0
            p_normal = 0.0
        else:
            # XGBoost推理
            feat = vec.transform([text])
            single_hand = get_handcraft_feat(text)
            X_hand_single = csr_matrix([single_hand])
            feat_final = hstack([feat, X_hand_single])
            prob_arr = model.predict_proba(feat_final)[0]
            xgb_normal = float(prob_arr[0])
            xgb_fraud = float(prob_arr[1])

            # TextCNN推理 + 模型融合
            cnn_fraud = None
            if TEXTCNN_AVAIL:
                cnn_fraud = textcnn.predict_proba(text)

            if cnn_fraud is not None:
                # 融合：TextCNN为主，XGBoost为辅
                p_fraud = FUSION_CNN_WEIGHT * cnn_fraud + FUSION_XGB_WEIGHT * xgb_fraud
                p_normal = 1.0 - p_fraud
                model_used = "fusion(cnn+xgb)"
                threshold = FUSION_THRESHOLD
            else:
                p_fraud = xgb_fraud
                p_normal = xgb_normal
                model_used = "xgb"
                threshold = XGB_THRESHOLD

            if p_fraud < threshold:
                pred_bin = 0
                pred_label = "正常短信"
            else:
                pred_bin = 1
                cat_feat = vec_nb.transform([text])
                cat_prob = nb.predict_proba(cat_feat)[0]
                idx = cat_prob.argmax()
                pred_label = nb.classes_[idx]
                conf_score = float(cat_prob[idx])

    # RAG相似案例检索（诈骗时返回，增加展示效果）
    similar_cases = []
    rag = get_rag()
    if rag and rag.available and pred_bin == 1:
        similar_cases = rag.search(text, top_k=3)

    resp = {
        "text": text,
        "rule_hit": rule_hit,
        "rule_msg": rule_msg,
        "p_normal": round(p_normal, 4),
        "p_fraud": round(p_fraud, 4),
        "pred_bin": pred_bin,
        "pred_label": pred_label,
        "conf_score": round(conf_score, 4),
        "model_used": model_used,
        "similar_cases": similar_cases,
    }

    # 写回Redis缓存
    if REDIS_AVAIL:
        c_k = cache_key("sms:pred", text)
        rd.setex(c_k, 3600, json.dumps(resp, ensure_ascii=False))

    return jsonify(resp)

@app.route("/feedback", methods=["POST"])
def feedback():
    data = request.get_json()
    text = data.get("text", "").strip()
    fb_type = data.get("fb_type")
    pred_bin = int(data.get("pred_bin"))
    pred_label = data.get("pred_label")
    true_bin = data.get("true_bin")
    true_label = data.get("true_label", "")

    if not text:
        return jsonify({"msg": "⚠️ 文本为空，无法提交反馈"})

    # 检查是否已在数据集中
    if sms_exists(text):
        return jsonify({"msg": "ℹ️ 该文本已在数据集中，无需重复提交"})

    # 检查是否已在待审核队列中（避免重复提交）
    pending = get_pending_feedback()
    for item in pending:
        if item.get("text") == text:
            return jsonify({"msg": "⏳ 该反馈已提交，正在等待人工审核"})

    # 加入待审核队列，不直接写入数据集
    entry = add_pending_feedback(text, fb_type, pred_bin, pred_label, true_bin, true_label)
    return jsonify({"msg": "✅ 反馈已提交，等待管理员人工审核后加入训练集", "id": entry["id"]})

@app.route("/retrain", methods=["POST"])
def retrain():
    # 仅持有管理密钥可触发模型重训练
    if not check_admin_key():
        return jsonify({"msg": "⛔ 权限不足，需要管理密钥"}), 403
    LOCK_KEY = "lock:retrain"
    LOCK_EXPIRE = 120
    if REDIS_AVAIL:
        lock_ok = rd.set(LOCK_KEY, "running", nx=True, ex=LOCK_EXPIRE)
        if not lock_ok:
            return jsonify({"msg":"⚠️正在执行训练，请稍后重试！"})
    try:
        train_model()
        return jsonify({"msg":"✅手动重训练完成！模型已更新"})
    except Exception as e:
        return jsonify({"msg":f"训练失败:{str(e)}"})
    finally:
        if REDIS_AVAIL:
            rd.delete(LOCK_KEY)

# 启动时初始化模型
def startup_init():
    global model, vec, nb, vec_nb
    init_csv()
    # 尝试加载已有模型
    try:
        if os.path.exists(MODEL_PATH) and os.path.exists(VEC_PATH):
            model = joblib.load(MODEL_PATH)
            vec = joblib.load(VEC_PATH)
            # 重新训练朴素贝叶斯细分类
            df = pd.read_csv(DATA_CSV, encoding="utf-8-sig")
            fraud_df = df[df["bin_label"] == 1].copy()
            if len(fraud_df) > 0:
                vec_nb = TfidfVectorizer(max_features=5000)
                X_nb = vec_nb.fit_transform(fraud_df["content"])
                from sklearn.naive_bayes import MultinomialNB
                nb = MultinomialNB()
                nb.fit(X_nb, fraud_df["label"])
            print("✅已有模型加载成功")
        else:
            print("⚠️未找到已有模型，启动训练...")
            train_model()
    except Exception as e:
        print(f"模型加载失败，启动训练: {e}")
        train_model()

    # 启动后台自动训练线程（可通过环境变量 AUTO_TRAIN=false 关闭，部署时建议用cron定时触发）
    AUTO_TRAIN = os.getenv("AUTO_TRAIN", "true").lower() == "true"
    if AUTO_TRAIN:
        t = threading.Thread(target=background_train_loop, daemon=True)
        t.start()
        print("✅后台自动训练线程已启动")
    else:
        print("ℹ️自动训练已关闭（AUTO_TRAIN=false），请通过cron或手动调用/retrain触发")

    # RAG 相似案例检索已拆分为独立微服务 rag_server.py（默认 127.0.0.1:5001），
    # 主进程通过 HTTP 懒连接，无需在此加载模型；服务未启动时检索自动降级为空结果。

startup_init()

if __name__ == "__main__":
    # 使用 waitress 生产级 WSGI 服务器，支持多线程高并发
    # 开发调试时可改回 app.run(host="0.0.0.0", port=5000, debug=False)
    try:
        from waitress import serve
        print("🚀 使用 waitress 生产级服务器启动 (多线程，支持高并发)")
        serve(app, host="0.0.0.0", port=5000, threads=16, connection_limit=200)
    except ImportError:
        print("⚠️ waitress 未安装，降级使用 Flask 开发服务器 (单线程，不适合高并发)")
        print("   安装命令: pip install waitress")
        app.run(host="0.0.0.0", port=5000, debug=False)
