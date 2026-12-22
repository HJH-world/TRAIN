# eval_model.py - 评估当前模型性能，对比两种训练方式
import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import f1_score, precision_score, recall_score, accuracy_score, classification_report
from sklearn.naive_bayes import MultinomialNB
from scipy.sparse import csr_matrix, hstack
from xgboost import XGBClassifier
import re
import warnings
warnings.filterwarnings('ignore')

DATA_CSV = "D:/train-test/out.csv"

# 手工特征（和 app.py 一致）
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

def get_handcraft_feat(text):
    text_low = text.lower()
    cnt_high = sum(1 for w in high_risk_words if w in text_low)
    cnt_mid = sum(1 for w in mid_risk_words if w in text_low)
    hit_white = 1 if any(w in text_low for w in white_words) else 0
    text_len = len(text)
    has_qq = 1 if re.search(r"qq[\d\s]{3,}|[1-9]\d{4,10}", text_low) else 0
    has_link = 1 if re.search(r"http|www\.|点击.*链接", text_low) else 0
    has_threat = 1 if re.search(r"否则|不然|限时|尽快.*否则", text_low) else 0
    return [cnt_high, cnt_mid, hit_white, text_len, has_qq, has_link, has_threat]

def eval_model(name, X_train, X_val, y_train, y_val):
    print(f"\n{'='*50}")
    print(f"模型: {name}")
    print(f"{'='*50}")
    model.fit(X_train, y_train)
    y_pred = model.predict(X_val)
    y_prob = model.predict_proba(X_val)[:, 1]
    print(f"Accuracy:  {accuracy_score(y_val, y_pred):.4f}")
    print(f"Precision: {precision_score(y_val, y_pred):.4f}")
    print(f"Recall:    {recall_score(y_val, y_pred):.4f}")
    print(f"F1:        {f1_score(y_val, y_pred):.4f}")
    print("\n分类报告:")
    print(classification_report(y_val, y_pred, target_names=['正常', '诈骗']))
    return f1_score(y_val, y_pred)

# 加载数据
df = pd.read_csv(DATA_CSV, encoding='utf-8-sig')
df = df.dropna(subset=["content", "bin_label"])
X_text = df["content"].tolist()
y = df["bin_label"].values

X_train_text, X_val_text, y_train, y_val = train_test_split(
    X_text, y, test_size=0.2, random_state=42, stratify=y
)

# ===== 方式1: app.py 当前方式（默认XGB + max_features=5000 + 手工特征）=====
vec1 = TfidfVectorizer(max_features=5000)
X_train1 = vec1.fit_transform(X_train_text)
X_val1 = vec1.transform(X_val_text)
hand_train = csr_matrix([get_handcraft_feat(t) for t in X_train_text])
hand_val = csr_matrix([get_handcraft_feat(t) for t in X_val_text])
X_train1 = hstack([X_train1, hand_train])
X_val1 = hstack([X_val1, hand_val])
model = XGBClassifier()
f1_1 = eval_model("app.py当前版(默认参数+手工特征)", X_train1, X_val1, y_train, y_val)

# ===== 方式2: xgb_train.py 调参版（ngram + 调参，无手工特征）=====
vec2 = TfidfVectorizer(max_features=8000, ngram_range=(1,2))
X_train2 = vec2.fit_transform(X_train_text)
X_val2 = vec2.transform(X_val_text)
model = XGBClassifier(
    n_estimators=200, max_depth=8, learning_rate=0.08,
    subsample=0.85, colsample_bytree=0.85,
    scale_pos_weight=1.94, objective="binary:logistic",
    random_state=42, eval_metric="logloss"
)
f1_2 = eval_model("xgb_train.py调参版(ngram+调参)", X_train2, X_val2, y_train, y_val)

# ===== 方式3: 调参版 + 手工特征（最佳组合）=====
vec3 = TfidfVectorizer(max_features=8000, ngram_range=(1,2))
X_train3 = vec3.fit_transform(X_train_text)
X_val3 = vec3.transform(X_val_text)
X_train3 = hstack([X_train3, hand_train])
X_val3 = hstack([X_val3, hand_val])
model = XGBClassifier(
    n_estimators=300, max_depth=8, learning_rate=0.06,
    subsample=0.85, colsample_bytree=0.85,
    scale_pos_weight=1.94, objective="binary:logistic",
    random_state=42, eval_metric="logloss",
    min_child_weight=3, reg_alpha=0.1, reg_lambda=1.0
)
f1_3 = eval_model("调参版+手工特征(推荐)", X_train3, X_val3, y_train, y_val)

print(f"\n{'='*50}")
print("F1 对比汇总:")
print(f"  app.py当前版:      {f1_1:.4f}")
print(f"  xgb_train调参版:   {f1_2:.4f}")
print(f"  调参+手工特征版:   {f1_3:.4f}")
print(f"{'='*50}")
