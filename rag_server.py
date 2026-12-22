# rag_server.py - RAG 相似案例检索独立微服务
# 与主 Web 进程分离，避免 Sentence-Transformers 与 TextCNN 同进程的 PyTorch 运行时冲突。
# 主应用 app.py 通过 HTTP（默认 127.0.0.1:5001）调用本服务；本服务不可用时主应用自动降级。
import os

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

from flask import Flask, request, jsonify

from rag_retriever import RAGRetriever

RAG_HOST = os.getenv("RAG_HOST", "127.0.0.1")
RAG_PORT = int(os.getenv("RAG_PORT", "5001"))
RAG_PRELOAD = os.getenv("RAG_PRELOAD", "true").lower() == "true"

app = Flask(__name__)

_retriever = None


def get_retriever():
    global _retriever
    if _retriever is None:
        _retriever = RAGRetriever()
    return _retriever


@app.get("/health")
def health():
    r = get_retriever()
    return jsonify({
        "status": "ok" if r and r.available else "not_ready",
        "available": bool(r and r.available),
        "index_count": int(r.index.ntotal) if (r and r.available and r.index is not None) else 0,
    })


@app.post("/search")
def search():
    data = request.get_json(silent=True) or {}
    query = (data.get("query") or data.get("text") or "").strip()
    top_k = int(data.get("top_k", 3))
    if not query:
        return jsonify({"available": False, "results": [], "error": "query 不能为空"}), 400

    r = get_retriever()
    if not r or not r.available:
        return jsonify({"available": False, "results": []}), 503

    results = r.search(query, top_k=top_k)
    return jsonify({"available": True, "results": results})


if __name__ == "__main__":
    if RAG_PRELOAD:
        print("[rag_server] 预加载检索器 ...", flush=True)
        get_retriever()
    # 仅监听本机回环地址，不直接对外暴露；由主应用/反向代理统一入口
    app.run(host=RAG_HOST, port=RAG_PORT, threaded=True, debug=False, use_reloader=False)
