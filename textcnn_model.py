# textcnn_model.py - TextCNN 短信诈骗分类模型（PyTorch，本地GPU/CPU）
import pandas as pd
import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader
from sklearn.model_selection import train_test_split
from sklearn.metrics import f1_score, precision_score, recall_score, accuracy_score, classification_report
import re
import os
import warnings
warnings.filterwarnings('ignore')

# ============ 配置 ============
DATA_CSV = "D:/train-test/out.csv"
MODEL_SAVE = "D:/train-test/textcnn_fraud.pth"
VOCAB_SAVE = "D:/train-test/textcnn_vocab.pkl"
MAX_LEN = 200          # 短信最大字符数
BATCH_SIZE = 64
EPOCHS = 15
LR = 1e-3
EMBED_DIM = 128
NUM_FILTERS = 128
FILTER_SIZES = [2, 3, 4, 5]
DROPOUT = 0.5
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

print(f"使用设备: {DEVICE}")

# ============ 字符级词典构建 ============
def build_vocab(texts, min_freq=2):
    """字符级词典，中文按字分"""
    char_count = {}
    for text in texts:
        for ch in str(text):
            char_count[ch] = char_count.get(ch, 0) + 1
    vocab = {'<PAD>': 0, '<UNK>': 1}
    idx = 2
    for ch, cnt in sorted(char_count.items(), key=lambda x: -x[1]):
        if cnt >= min_freq:
            vocab[ch] = idx
            idx += 1
    print(f"词典大小: {len(vocab)}")
    return vocab

def text_to_ids(text, vocab, max_len=MAX_LEN):
    text = str(text)
    ids = [vocab.get(ch, 1) for ch in text[:max_len]]
    if len(ids) < max_len:
        ids += [0] * (max_len - len(ids))
    return ids

# ============ Dataset ============
class SmsDataset(Dataset):
    def __init__(self, texts, labels, vocab):
        self.texts = texts
        self.labels = labels
        self.vocab = vocab
    def __len__(self):
        return len(self.texts)
    def __getitem__(self, idx):
        ids = text_to_ids(self.texts[idx], self.vocab)
        return torch.tensor(ids, dtype=torch.long), torch.tensor(self.labels[idx], dtype=torch.float)

# ============ TextCNN 模型 ============
class TextCNN(nn.Module):
    def __init__(self, vocab_size, embed_dim=EMBED_DIM, num_filters=NUM_FILTERS,
                 filter_sizes=FILTER_SIZES, num_classes=1, dropout=DROPOUT):
        super().__init__()
        self.embedding = nn.Embedding(vocab_size, embed_dim, padding_idx=0)
        self.convs = nn.ModuleList([
            nn.Conv1d(embed_dim, num_filters, fs) for fs in filter_sizes
        ])
        self.dropout = nn.Dropout(dropout)
        self.fc = nn.Linear(num_filters * len(filter_sizes), num_classes)

    def forward(self, x):
        # x: (batch, seq_len)
        embedded = self.embedding(x)  # (batch, seq_len, embed_dim)
        embedded = embedded.permute(0, 2, 1)  # (batch, embed_dim, seq_len)
        conv_outs = []
        for conv in self.convs:
            c = torch.relu(conv(embedded))  # (batch, num_filters, seq_len-fs+1)
            c = torch.max_pool1d(c, c.size(2)).squeeze(2)  # (batch, num_filters)
            conv_outs.append(c)
        out = torch.cat(conv_outs, dim=1)  # (batch, num_filters*len(filter_sizes))
        out = self.dropout(out)
        logit = self.fc(out)  # (batch, 1)
        return logit.squeeze(1)

# ============ 训练 ============
def train_model():
    df = pd.read_csv(DATA_CSV, encoding='utf-8-sig')
    df = df.dropna(subset=["content", "bin_label"])
    texts = df["content"].tolist()
    labels = df["bin_label"].values

    X_train, X_val, y_train, y_val = train_test_split(
        texts, labels, test_size=0.2, random_state=42, stratify=labels
    )

    vocab = build_vocab(X_train)
    train_ds = SmsDataset(X_train, y_train, vocab)
    val_ds = SmsDataset(X_val, y_val, vocab)
    train_loader = DataLoader(train_ds, batch_size=BATCH_SIZE, shuffle=True)
    val_loader = DataLoader(val_ds, batch_size=BATCH_SIZE)

    # 类别不均衡权重
    pos_weight = torch.tensor([(y_train == 0).sum() / (y_train == 1).sum()]).to(DEVICE)
    print(f"正类权重(诈骗): {pos_weight.item():.2f}")

    model = TextCNN(len(vocab)).to(DEVICE)
    criterion = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
    optimizer = optim.Adam(model.parameters(), lr=LR, weight_decay=1e-4)
    scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode='max', factor=0.5, patience=2)

    best_f1 = 0
    for epoch in range(EPOCHS):
        model.train()
        total_loss = 0
        for batch_x, batch_y in train_loader:
            batch_x, batch_y = batch_x.to(DEVICE), batch_y.to(DEVICE)
            optimizer.zero_grad()
            logits = model(batch_x)
            loss = criterion(logits, batch_y)
            loss.backward()
            optimizer.step()
            total_loss += loss.item()

        # 验证
        model.eval()
        all_preds, all_labels, all_probs = [], [], []
        with torch.no_grad():
            for batch_x, batch_y in val_loader:
                batch_x = batch_x.to(DEVICE)
                logits = model(batch_x)
                probs = torch.sigmoid(logits).cpu().numpy()
                preds = (probs >= 0.5).astype(int)
                all_preds.extend(preds)
                all_labels.extend(batch_y.numpy())
                all_probs.extend(probs)

        f1 = f1_score(all_labels, all_preds)
        acc = accuracy_score(all_labels, all_preds)
        rec = recall_score(all_labels, all_preds)
        prec = precision_score(all_labels, all_preds)
        scheduler.step(f1)

        print(f"Epoch {epoch+1}/{EPOCHS} | Loss: {total_loss/len(train_loader):.4f} | "
              f"Acc: {acc:.4f} | Prec: {prec:.4f} | Recall: {rec:.4f} | F1: {f1:.4f}")

        if f1 > best_f1:
            best_f1 = f1
            torch.save({
                'model_state': model.state_dict(),
                'vocab': vocab,
                'max_len': MAX_LEN,
                'embed_dim': EMBED_DIM,
                'num_filters': NUM_FILTERS,
                'filter_sizes': FILTER_SIZES,
            }, MODEL_SAVE)
            print(f"  -> 最佳模型已保存 (F1={f1:.4f})")

    # 最终评估（找最优阈值）
    print("\n===== 最优阈值搜索 =====")
    best_thresh, best_f1_thresh = 0.5, 0
    for thresh in np.arange(0.1, 0.6, 0.02):
        preds = (np.array(all_probs) >= thresh).astype(int)
        f1 = f1_score(all_labels, preds)
        if f1 > best_f1_thresh:
            best_f1_thresh = f1
            best_thresh = thresh
    print(f"最优阈值: {best_thresh:.2f}, 对应F1: {best_f1_thresh:.4f}")

    final_preds = (np.array(all_probs) >= best_thresh).astype(int)
    print("\n===== TextCNN 最终评估(最优阈值) =====")
    print(f"Accuracy:  {accuracy_score(all_labels, final_preds):.4f}")
    print(f"Precision: {precision_score(all_labels, final_preds):.4f}")
    print(f"Recall:    {recall_score(all_labels, final_preds):.4f}")
    print(f"F1:        {f1_score(all_labels, final_preds):.4f}")
    print(classification_report(all_labels, final_preds, target_names=['正常', '诈骗']))

    # 保存最优阈值到模型文件
    checkpoint = torch.load(MODEL_SAVE, map_location='cpu', weights_only=False)
    checkpoint['best_threshold'] = best_thresh
    torch.save(checkpoint, MODEL_SAVE)
    print(f"\n模型保存至: {MODEL_SAVE}")
    return best_f1_thresh

if __name__ == "__main__":
    train_model()
