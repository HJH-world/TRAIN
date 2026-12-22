# compare_models.py - 对比 XGBoost / TextCNN / 融合模型
import pandas as pd
import numpy as np
import torch
import torch.nn as nn
from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import f1_score, precision_score, recall_score, accuracy_score, classification_report
from scipy.sparse import csr_matrix, hstack
from xgboost import XGBClassifier
import re
import warnings
warnings.filterwarnings('ignore')

DATA_CSV = "D:/train-test/out.csv"
CNN_MODEL = "D:/train-test/textcnn_fraud.pth"
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

# 手工特征
high_risk_words = ["征信","冻结","洗钱","涉案","公安局","派出所","警官","办案","传唤","拘捕","退款双倍","理赔","保证金","解冻金","手续费","税费","领奖","中奖","奖品","刷单","返利","垫付","做任务","日入","躺赚","足不出户赚钱","高额回报","注销账户","学生贷","网贷账户","关闭授信","账户锁定","领导","老板","不方便打电话","帮忙转账","私下转","不要告诉别人","逾期后果","影响家人","不然起诉","马上处理否则","限时操作","超时失效"]
mid_risk_words = ["额度","低息贷款","无抵押","秒下款","清除污点","消除记录","客服联系你","需要核验身份","账户核实","安全升级","福利","补贴","红包","福利金","免费领取","对公转账","私人账户","指定账户","快递理赔","订单异常"]
white_words = ["快递","驿站","取件码","外卖","已送达","银行消费","余额","还款提醒","账单","验证码","登录","修改密码","会议通知","上课","考试","放假","已发货","发货提醒","官方售后"]

def get_handcraft_feat(text):
    text_low = text.lower()
    return [
        sum(1 for w in high_risk_words if w in text_low),
        sum(1 for w in mid_risk_words if w in text_low),
        1 if any(w in text_low for w in white_words) else 0,
        len(text),
        1 if re.search(r"qq[\d\s]{3,}|[1-9]\d{4,10}", text_low) else 0,
        1 if re.search(r"http|www\.|点击.*链接", text_low) else 0,
        1 if re.search(r"否则|不然|限时|尽快.*否则", text_low) else 0,
    ]

# TextCNN 模型
class TextCNN(nn.Module):
    def __init__(self, vocab_size, embed_dim, num_filters, filter_sizes):
        super().__init__()
        self.embedding = nn.Embedding(vocab_size, embed_dim, padding_idx=0)
        self.convs = nn.ModuleList([nn.Conv1d(embed_dim, num_filters, fs) for fs in filter_sizes])
        self.dropout = nn.Dropout(0.5)
        self.fc = nn.Linear(num_filters * len(filter_sizes), 1)
    def forward(self, x):
        embedded = self.embedding(x).permute(0, 2, 1)
        conv_outs = [torch.max_pool1d(torch.relu(conv(embedded)), conv(embedded).size(2)).squeeze(2) for conv in self.convs]
        return self.fc(self.dropout(torch.cat(conv_outs, dim=1))).squeeze(1)

def find_best_threshold(y_true, y_prob):
    best_t, best_f1 = 0.5, 0
    for t in np.arange(0.05, 0.7, 0.01):
        f1 = f1_score(y_true, (y_prob >= t).astype(int))
        if f1 > best_f1:
            best_f1, best_t = f1, t
    return best_t, best_f1

def print_metrics(name, y_true, y_prob, threshold):
    y_pred = (y_prob >= threshold).astype(int)
    print(f"\n{'='*55}")
    print(f"  {name} (阈值={threshold:.2f})")
    print(f"{'='*55}")
    print(f"  Accuracy:  {accuracy_score(y_true, y_pred):.4f}")
    print(f"  Precision: {precision_score(y_true, y_pred):.4f}")
    print(f"  Recall:    {recall_score(y_true, y_pred):.4f}")
    print(f"  F1:        {f1_score(y_true, y_pred):.4f}")

# 加载数据
df = pd.read_csv(DATA_CSV, encoding='utf-8-sig').dropna(subset=["content", "bin_label"])
texts = df["content"].tolist()
y = df["bin_label"].values
X_train_text, X_val_text, y_train, y_val = train_test_split(texts, y, test_size=0.2, random_state=42, stratify=y)

# ===== XGBoost =====
print("训练 XGBoost...")
vec = TfidfVectorizer(max_features=5000)
X_train = vec.fit_transform(X_train_text)
X_val = vec.transform(X_val_text)
hand_train = csr_matrix([get_handcraft_feat(t) for t in X_train_text])
hand_val = csr_matrix([get_handcraft_feat(t) for t in X_val_text])
X_train = hstack([X_train, hand_train])
X_val = hstack([X_val, hand_val])
xgb = XGBClassifier()
xgb.fit(X_train, y_train)
xgb_prob = xgb.predict_proba(X_val)[:, 1]
xgb_t, xgb_f1 = find_best_threshold(y_val, xgb_prob)
print_metrics("XGBoost (最优阈值)", y_val, xgb_prob, xgb_t)

# ===== TextCNN =====
print("\n加载 TextCNN...")
cp = torch.load(CNN_MODEL, map_location=DEVICE, weights_only=False)
vocab = cp['vocab']
max_len = cp['max_len']
cnn = TextCNN(len(vocab), cp['embed_dim'], cp['num_filters'], cp['filter_sizes'])
cnn.load_state_dict(cp['model_state'])
cnn.to(DEVICE).eval()

def text_to_ids(text):
    ids = [vocab.get(ch, 1) for ch in str(text)[:max_len]]
    return ids + [0]*(max_len-len(ids))

cnn_probs = []
batch_size = 128
for i in range(0, len(X_val_text), batch_size):
    batch = [text_to_ids(t) for t in X_val_text[i:i+batch_size]]
    x = torch.tensor(batch, dtype=torch.long).to(DEVICE)
    with torch.no_grad():
        probs = torch.sigmoid(cnn(x)).cpu().numpy()
    cnn_probs.extend(probs)
cnn_prob = np.array(cnn_probs)
cnn_t, cnn_f1 = find_best_threshold(y_val, cnn_prob)
print_metrics("TextCNN (最优阈值)", y_val, cnn_prob, cnn_t)

# ===== 融合 =====
print("\n测试融合策略...")
best_fuse_f1 = 0
best_w = 0.5
best_fuse_t = 0.5
for w in np.arange(0.1, 0.9, 0.05):
    fuse_prob = w * xgb_prob + (1-w) * cnn_prob
    t, f1 = find_best_threshold(y_val, fuse_prob)
    if f1 > best_fuse_f1:
        best_fuse_f1, best_w, best_fuse_t = f1, w, t

fuse_prob = best_w * xgb_prob + (1-best_w) * cnn_prob
print_metrics(f"融合 (XGB权重={best_w:.2f}, CNN权重={1-best_w:.2f})", y_val, fuse_prob, best_fuse_t)

# 汇总
print(f"\n{'='*55}")
print("  最终对比汇总")
print(f"{'='*55}")
print(f"  XGBoost:  F1={xgb_f1:.4f} 阈值={xgb_t:.2f}")
print(f"  TextCNN:  F1={cnn_f1:.4f} 阈值={cnn_t:.2f}")
print(f"  融合模型: F1={best_fuse_f1:.4f} 阈值={best_fuse_t:.2f} (XGB权重={best_w:.2f})")
print(f"{'='*55}")
