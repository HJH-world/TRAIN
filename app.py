from flask import Flask, render_template, request, jsonify
import pandas as pd
import joblib
import threading
import time
import os
import re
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

try:
    rd = redis.Redis(host="127.0.0.1", port=6379, db=0, decode_responses=True)
    rd.ping()
    REDIS_AVAIL = True
    print("✅Redis连接成功")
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

app = Flask(__name__)
MODEL_PATH = "./xgb_fraud.pkl"
VEC_PATH = "./tfidf_vec.pkl"
DATA_CSV = "out.csv"
CONF_THRESHOLD = 0.6
TRAIN_INTERVAL = 300  # 5分钟自动训练一次
GROUP_A = {"订单异常", "账户异常", "资金异常", "交易异常"}
GROUP_B = {"点链接", "点击链接", "扫码", "填写信息", "填写资料"}

# =====================新增诈骗词库+手工特征工具=====================
# 高危诈骗核心词
high_risk_words = [
    "征信", "冻结", "洗钱", "涉案", "公安局", "派出所", "警官", "办案", "传唤", "拘捕",
    "退款双倍", "理赔", "保证金", "解冻金", "手续费", "税费", "领奖", "中奖", "奖品",
    "刷单", "返利", "垫付", "做任务", "日入", "躺赚", "足不出户赚钱", "高额回报",
    "注销账户", "学生贷", "网贷账户", "关闭授信", "账户锁定",
    "领导", "老板", "不方便打电话", "帮忙转账", "私下转", "不要告诉别人",
    "逾期后果", "影响家人", "不然起诉", "马上处理否则", "限时操作", "超时失效"
]
# 中等风险词
mid_risk_words = [
    "额度", "低息贷款", "无抵押", "秒下款", "清除污点", "消除记录",
    "客服联系你", "需要核验身份", "账户核实", "安全升级",
    "福利", "补贴", "红包", "福利金", "免费领取",
    "对公转账", "私人账户", "指定账户", "快递理赔", "订单异常"
]
# 白名单正常词汇
white_words = [
    "快递", "驿站", "取件码", "外卖", "已送达", "银行消费", "余额", "还款提醒",
    "账单", "验证码", "登录", "修改密码", "会议通知", "上课", "考试", "放假",
    "已发货", "发货提醒", "官方售后"
]

# 提取7维手工风险特征
def get_handcraft_feat(text: str):
    text_low = text.lower()
    # 1.高危词命中数量
    cnt_high = sum(1 for w in high_risk_words if w in text_low)
    # 2.中风险词命中数量
    cnt_mid = sum(1 for w in mid_risk_words if w in text_low)
    # 3.是否命中白名单
    hit_white = 1 if any(w in text_low for w in white_words) else 0
    # 4.文本长度
    text_len = len(text)
    # 5.含QQ/长数字
    has_qq = 1 if re.search(r"qq[\d\s]{3,}|[1-9]\d{4,10}", text_low) else 0
    # 6.含链接关键词
    has_link = 1 if re.search(r"http|www\.|点击.*链接", text_low) else 0
    # 7.威胁话术
    has_threat = 1 if re.search(r"否则|不然|限时|尽快.*否则", text_low) else 0
    return [cnt_high, cnt_mid, hit_white, text_len, has_qq, has_link, has_threat]
# =================================================================

model = None
vec = None
nb = None
vec_nb = None
model_lock = threading.Lock()
last_train_time = "尚未训练"

# 如果csv不存在，自动生成表头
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

        # 拼接手工特征（核心改动）
        hand_feat_all = [get_handcraft_feat(t) for t in X_text]
        X_hand = csr_matrix(hand_feat_all)
        X_train_final = hstack([X_train, X_hand])

        new_model = XGBClassifier()
        new_model.fit(X_train_final, y)

        # 朴素贝叶斯细分类别逻辑不变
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
        print("====模型训练完成====")
    except Exception as e:
        print("训练模型失败：", str(e))

def background_train_loop():
    while True:
        try:
            train_model()
        except Exception as e:
            print("后台训练异常：", e)
        time.sleep(TRAIN_INTERVAL)

# 升级规则判断：同时命中AB组 或 高危词≥3个直接触发诈骗规则
def check_group_rule(text: str):
    hit_a = any(kw in text for kw in GROUP_A)
    hit_b = any(kw in text for kw in GROUP_B)
    hit_high_num = sum(1 for w in high_risk_words if w in text)
    return (hit_a and hit_b) or hit_high_num >= 3

def text_exists_in_csv(text: str) -> bool:
    try:
        df = pd.read_csv(DATA_CSV,encoding="utf-8-sig")
        return text in df["content"].tolist()
    except:
        return False

def append_to_dataset(text: str, bin_label: int, label: str):
    safe_text = text.replace(",", "，")
    line = f"{safe_text},{label},{bin_label}\n"
    with open(DATA_CSV, mode="a", encoding="utf-8-sig") as f:
        f.write(line)

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/stat", methods=["GET"])
def stat():
    try:
        df = pd.read_csv(DATA_CSV, encoding="utf-8-sig")
        df = df.dropna(subset=["content", "label", "bin_label"])
        total = len(df)
        normal_cnt = int((df["bin_label"] == 0).sum())
        fraud_cnt = int((df["bin_label"] == 1).sum())
        sample_list = df.to_dict("records")
        return jsonify({
            "total": total,
            "normal_cnt": normal_cnt,
            "fraud_cnt": fraud_cnt,
            "last_train_time": last_train_time,
            "sample_list": sample_list
        })
    except Exception as e:
        print("/stat接口异常", e)
        return jsonify({"error": str(e)}), 200

@app.route("/predict", methods=["POST"])
def predict():
    global model, vec, nb, vec_nb
    data = request.get_json()
    text = data.get("text", "").strip()
    if not text:
        return jsonify({"error": "请输入短信内容"})
    # 模型未初始化保护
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
        if check_group_rule(text):
            rule_hit = True
            rule_msg = "同时检测到异常线索+诱导操作特征 / 多条高危诈骗词汇"
            cat_feat = vec_nb.transform([text])
            cat_prob = nb.predict_proba(cat_feat)[0]
            idx = cat_prob.argmax()
            pred_label = nb.classes_[idx]
            pred_bin = 1
            conf_score = float(cat_prob[idx])
        else:
            feat = vec.transform([text])
            # 推理拼接手工特征，和训练维度统一
            single_hand = get_handcraft_feat(text)
            X_hand_single = csr_matrix([single_hand])
            feat_final = hstack([feat, X_hand_single])
            prob_arr = model.predict_proba(feat_final)[0]
            p_normal = float(prob_arr[0])
            p_fraud = float(prob_arr[1])
            if p_fraud < 0.2:
                pred_bin = 0
                pred_label = "正常短信"
            else:
                pred_bin = 1
                cat_feat = vec_nb.transform([text])
                cat_prob = nb.predict_proba(cat_feat)[0]
                idx = cat_prob.argmax()
                pred_label = nb.classes_[idx]
                conf_score = float(cat_prob[idx])
    return jsonify({
        "text": text,
        "rule_hit": rule_hit,
        "rule_msg": rule_msg,
        "p_normal": p_normal,
        "p_fraud": p_fraud,
        "pred_bin": pred_bin,
        "pred_label": pred_label,
        "conf_score": conf_score
    })

@app.route("/feedback", methods=["POST"])
def feedback():
    data = request.get_json()
    text = data.get("text", "").strip()
    fb_type = data.get("fb_type")
    pred_bin = int(data.get("pred_bin"))
    pred_label = data.get("pred_label")
    true_bin = data.get("true_bin")
    true_label = data.get("true_label", "")
    if fb_type == "correct":
        if not text_exists_in_csv(text):
            append_to_dataset(text, pred_bin, pred_label)
            return jsonify({"msg": "✅样本成功写入数据集，等待定时训练更新模型"})
        else:
            return jsonify({"msg": "ℹ该文本已存在，无需重复添加"})
    elif fb_type == "wrong":
        tb = int(true_bin)
        if not text_exists_in_csv(text):
            append_to_dataset(text, tb, true_label)
            return jsonify({"msg": "✅错误反馈样本成功写入数据集，等待定时训练更新模型"})
        else:
            return jsonify({"msg": "ℹ该文本已存在，无需重复添加"})
    return jsonify({"msg": "无效反馈"})

@app.route("/retrain", methods=["POST"])
def retrain():
    try:
        train_model()
        return jsonify({"msg":"✅手动重训练完成！模型已更新"})
    except Exception as e:
        return jsonify({"msg":f"训练失败:{str(e)}"})

if __name__ == "__main__":
    init_csv()
    train_model()
    t = threading.Thread(target=background_train_loop, daemon=True)
    t.start()
    app.run(debug=False, host="127.0.0.1", port=5000)