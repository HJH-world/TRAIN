# rag_retriever.py - RAG 相似案例检索模块
import os
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

import faiss
import pickle
import numpy as np
from sentence_transformers import SentenceTransformer

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
KB_DIR = os.path.join(BASE_DIR, "faiss_index")
INDEX_FILE = os.path.join(KB_DIR, "faiss_index.bin")
META_FILE = os.path.join(KB_DIR, "metadata.pkl")
MODEL_NAME = "BAAI/bge-small-zh-v1.5"


def _read_faiss_index(path):
    """用 Python 文件流读取索引字节再反序列化，规避 faiss 在 Windows 中文路径下 fopen 失败。"""
    with open(path, "rb") as f:
        data = np.frombuffer(f.read(), dtype=np.uint8)
    return faiss.deserialize_index(data)


class RAGRetriever:
    def __init__(self):
        self.index = None
        self.metadata = None
        self.model = None
        self.available = False
        self._load()

    def _load(self):
        if not os.path.exists(INDEX_FILE) or not os.path.exists(META_FILE):
            print("⚠️ RAG索引文件不存在，跳过加载")
            return
        try:
            self.index = _read_faiss_index(INDEX_FILE)
            with open(META_FILE, 'rb') as f:
                self.metadata = pickle.load(f)
            self.model = SentenceTransformer(MODEL_NAME, device='cpu')
            self.available = True
            print(f"✅ RAG检索器加载成功 (索引向量数: {self.index.ntotal})")
        except Exception as e:
            print(f"⚠️ RAG检索器加载失败: {e}")

    def search(self, query, top_k=3, min_score=0.3):
        """
        检索相似案例
        返回: list of dict, 每个包含 content, category, title, type, score
        """
        if not self.available:
            return []
        try:
            q_emb = self.model.encode([query], normalize_embeddings=True).astype('float32')
            scores, idxs = self.index.search(q_emb, top_k)
            results = []
            for score, idx in zip(scores[0], idxs[0]):
                if idx < 0 or score < min_score:
                    continue
                meta = self.metadata[idx]
                results.append({
                    "content": meta["content"],
                    "category": meta["category"],
                    "title": meta["title"],
                    "type": meta["type"],
                    "score": float(score)
                })
            return results
        except Exception as e:
            print(f"RAG检索异常: {e}")
            return []


# 全局单例
_retriever = None

def get_retriever():
    global _retriever
    if _retriever is None:
        _retriever = RAGRetriever()
    return _retriever
