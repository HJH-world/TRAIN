# xgb_multi_predict_with_feedback.py
import pandas as pd
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.naive_bayes import MultinomialNB

MODEL_PATH = "./xgb_fraud.pkl"
VEC_PATH = "./tfidf_vec.pkl"
DATA_CSV = "out.csv"
CONF_THRESHOLD = 0.6

GROUP_A = {"订单异常", "账户异常", "资金异常", "交易异常"}
GROUP_B = {"点链接", "点击链接", "扫码", "填写信息", "填写资料"}


def check_group_rule(text: str):
    hit_a = any(kw in text for kw in GROUP_A)
    hit_b = any(kw in text for kw in GROUP_B)
    return hit_a and hit_b


def text_exists_in_csv(text: str) -> bool:
    df = pd.read_csv(DATA_CSV)
    return text in df["content"].tolist()


def append_to_dataset(text: str, bin_label: int, label: str):
    # 将英文逗号替换成全角逗号，消除csv引号需求
    safe_text = text.replace(",", "，")
    line = f"{safe_text},{label},{bin_label}\n"
    with open(DATA_CSV, mode="a", encoding="utf-8-sig") as f:
        f.write(line)
    print(f"✅样本已写入数据集，label={label}，bin_label={bin_label}")


model = joblib.load(MODEL_PATH)
vec = joblib.load(VEC_PATH)

df = pd.read_csv(DATA_CSV)
fraud_df = df[df["bin_label"] == 1].copy()
vec_nb = TfidfVectorizer(max_features=5000)
X_nb = vec_nb.fit_transform(fraud_df["content"])
nb = MultinomialNB()
nb.fit(X_nb, fraud_df["label"])


print("=====短信反诈检测系统(XGBoost+组合规则+用户反馈)=====")
print("输入exit退出程序\n")

while True:
    text = input("请输入短信内容：").strip()
    if text.lower() == "exit":
        break
    if not text:
        print("输入不能为空！\n")
        continue

    pred_label = ""
    pred_bin = -1

    if check_group_rule(text):
        print(f"【组合规则命中】同时检测到异常线索+诱导操作特征")
        cat_feat = vec_nb.transform([text])
        cat_prob = nb.predict_proba(cat_feat)[0]
        idx = cat_prob.argmax()
        pred_label = nb.classes_[idx]
        pred_bin = 1
        conf = cat_prob[idx]
        print(f"细分类别置信度：{conf:.4f}")
        print(f"👉结果：诈骗短信，类别：【{pred_label}】\n")

    else:
        feat = vec.transform([text])
        prob_arr = model.predict_proba(feat)[0]
        p_normal = prob_arr[0]
        p_fraud = prob_arr[1]
        print(f"【概率输出】正常概率：{p_normal:.4f}｜诈骗概率：{p_fraud:.4f}")

        if p_fraud < 0.2:
            pred_bin = 0
            pred_label = "正常短信"
            print("👉结果：判定为【正常短信】\n")
        else:
            pred_bin = 1
            cat_feat = vec_nb.transform([text])
            cat_prob = nb.predict_proba(cat_feat)[0]
            idx = cat_prob.argmax()
            pred_label = nb.classes_[idx]
            conf = cat_prob[idx]
            print(f"细分类别置信度：{conf:.4f}")
            print(f"👉结果：诈骗短信，类别：【{pred_label}】\n")

    feedback = input("请反馈识别结果是否正确 (y正确 / n错误 / exit退出): ").strip().lower()
    if feedback == "exit":
        break
    if feedback == "y":
        if not text_exists_in_csv(text):
            append_to_dataset(text, pred_bin, pred_label)
        else:
            print("ℹ该文本已存在数据集，无需重复添加\n")

    elif feedback == "n":
        print("\n请输入真实标签：0=正常短信，1=诈骗短信")
        while True:
            true_bin_input = input("真实bin_label:").strip()
            if true_bin_input in ("0", "1"):
                true_bin = int(true_bin_input)
                break
            print("输入无效，只能输入0或者1")
        true_label = input("输入真实细分类别(如：正常短信、冒充客服、刷单诈骗等):").strip()
        if not text_exists_in_csv(text):
            append_to_dataset(text, true_bin, true_label)
        else:
            print("ℹ该文本已存在数据集，跳过写入\n")
    else:
        print("无效反馈，跳过样本入库\n")
    print("-" * 60)