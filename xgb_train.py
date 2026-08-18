# xgb_train.py
import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import f1_score,precision_score,recall_score,accuracy_score
import xgboost as xgb
import joblib

INPUT_CSV = "out.csv"
MODEL_OUT = "./xgb_fraud.pkl"
VEC_OUT = "./tfidf_vec.pkl"

df = pd.read_csv(INPUT_CSV)
print(f"总样本数：{len(df)}")
print(df["bin_label"].value_counts())

X_text = df["content"].tolist()
y = df["bin_label"].values

# 1‑gram + 2‑gram，捕捉“点链接”“填写银行卡”这类短语
vec = TfidfVectorizer(max_features=8000, ngram_range=(1,2))
X = vec.fit_transform(X_text)

X_train,X_val,y_train,y_val = train_test_split(
    X,y,test_size=0.2,random_state=42,stratify=y
)

# scale_pos_weight = 正常样本数 / 诈骗样本数 =7773/4000≈1.94
model = xgb.XGBClassifier(
    n_estimators=200,
    max_depth=8,
    learning_rate=0.08,
    subsample=0.85,
    colsample_bytree=0.85,
    scale_pos_weight=1.94,
    objective="binary:logistic",
    random_state=42,
    eval_metric="logloss"
)

print("开始训练XGBoost……")
model.fit(X_train,y_train)

y_pred = model.predict(X_val)
print("\n====验证集指标====")
print(f"acc: {accuracy_score(y_val,y_pred):.4f}")
print(f"precision: {precision_score(y_val,y_pred):.4f}")
print(f"recall: {recall_score(y_val,y_pred):.4f}")
print(f"f1: {f1_score(y_val,y_pred):.4f}")

joblib.dump(model,MODEL_OUT)
joblib.dump(vec,VEC_OUT)
print(f"\n模型保存完成：{MODEL_OUT} , {VEC_OUT}")