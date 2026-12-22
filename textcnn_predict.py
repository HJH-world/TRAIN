# textcnn_predict.py - TextCNN 模型推理封装
import torch
import torch.nn as nn
import numpy as np
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "textcnn_fraud.pth")
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")


class TextCNN(nn.Module):
    def __init__(self, vocab_size, embed_dim, num_filters, filter_sizes, num_classes=1, dropout=0.5):
        super().__init__()
        self.embedding = nn.Embedding(vocab_size, embed_dim, padding_idx=0)
        self.convs = nn.ModuleList([nn.Conv1d(embed_dim, num_filters, fs) for fs in filter_sizes])
        self.dropout = nn.Dropout(dropout)
        self.fc = nn.Linear(num_filters * len(filter_sizes), num_classes)

    def forward(self, x):
        embedded = self.embedding(x).permute(0, 2, 1)
        conv_outs = [torch.max_pool1d(torch.relu(conv(embedded)), conv(embedded).size(2)).squeeze(2) for conv in self.convs]
        out = torch.cat(conv_outs, dim=1)
        out = self.dropout(out)
        return self.fc(out).squeeze(1)


class TextCNNPredictor:
    def __init__(self):
        self.model = None
        self.vocab = None
        self.max_len = 200
        self.threshold = 0.5
        self.available = False
        self._load()

    def _load(self):
        if not os.path.exists(MODEL_PATH):
            print("⚠️ TextCNN模型文件不存在，跳过加载")
            return
        try:
            checkpoint = torch.load(MODEL_PATH, map_location=DEVICE, weights_only=False)
            self.vocab = checkpoint['vocab']
            self.max_len = checkpoint.get('max_len', 200)
            self.threshold = checkpoint.get('best_threshold', 0.5)
            embed_dim = checkpoint.get('embed_dim', 128)
            num_filters = checkpoint.get('num_filters', 128)
            filter_sizes = checkpoint.get('filter_sizes', [2, 3, 4, 5])
            self.model = TextCNN(len(self.vocab), embed_dim, num_filters, filter_sizes)
            self.model.load_state_dict(checkpoint['model_state'])
            self.model.to(DEVICE)
            self.model.eval()
            self.available = True
            print(f"✅ TextCNN模型加载成功 (阈值={self.threshold:.2f}, 设备={DEVICE})")
        except Exception as e:
            print(f"⚠️ TextCNN模型加载失败: {e}")

    def _text_to_ids(self, text):
        text = str(text)
        ids = [self.vocab.get(ch, 1) for ch in text[:self.max_len]]
        if len(ids) < self.max_len:
            ids += [0] * (self.max_len - len(ids))
        return ids

    def predict_proba(self, text):
        """返回诈骗概率"""
        if not self.available:
            return None
        ids = self._text_to_ids(text)
        x = torch.tensor([ids], dtype=torch.long).to(DEVICE)
        with torch.no_grad():
            logit = self.model(x)
            prob = torch.sigmoid(logit).item()
        return prob

    def predict(self, text):
        """返回 (是否诈骗, 诈骗概率)"""
        prob = self.predict_proba(text)
        if prob is None:
            return None, None
        return int(prob >= self.threshold), prob


# 全局单例
_textcnn = None

def get_textcnn():
    global _textcnn
    if _textcnn is None:
        _textcnn = TextCNNPredictor()
    return _textcnn
