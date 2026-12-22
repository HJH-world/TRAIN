# test_all.py - 端到端综合测试
import sys
sys.path.insert(0, "D:/train-test")
import json
import time

print("=" * 60)
print("  端到端综合测试")
print("=" * 60)

# 1. 测试 Redis
print("\n[1/5] 测试 Redis 连接...")
try:
    import redis
    r = redis.Redis(host="127.0.0.1", port=6379, db=0, decode_responses=True)
    print(f"  Redis ping: {r.ping()}")
    REDIS_OK = True
except Exception as e:
    print(f"  Redis 不可用: {e}")
    REDIS_OK = False

# 2. 测试 TextCNN
print("\n[2/5] 测试 TextCNN 模型...")
try:
    from textcnn_predict import get_textcnn
    cnn = get_textcnn()
    print(f"  TextCNN 可用: {cnn.available}")
    if cnn.available:
        test_text = "我是公安局的，你涉嫌洗钱需要配合调查"
        prob = cnn.predict_proba(test_text)
        print(f"  测试文本诈骗概率: {prob:.4f}")
except Exception as e:
    print(f"  TextCNN 测试失败: {e}")

# 3. 测试 RAG 检索
print("\n[3/5] 测试 RAG 相似案例检索...")
try:
    from rag_retriever import get_retriever
    ret = get_retriever()
    print(f"  RAG 可用: {ret.available}")
    if ret.available:
        queries = [
            "我是公安局的，你涉嫌洗钱需要配合调查",
            "您的快递丢失了，点击链接办理理赔",
            "无抵押低息贷款，秒下款，加QQ办理",
        ]
        for q in queries:
            results = ret.search(q, top_k=2)
            print(f"  查询: {q[:30]}...")
            for i, res in enumerate(results):
                print(f"    Top{i+1} [{res['type']}] [{res['category']}] 相似度={res['score']:.4f}")
                print(f"      {res['content'][:60]}...")
except Exception as e:
    print(f"  RAG 测试失败: {e}")
    import traceback
    traceback.print_exc()

# 4. 测试 Flask 应用预测逻辑
print("\n[4/5] 测试 Flask 应用预测接口...")
try:
    # 直接导入 app，触发初始化
    import importlib
    if 'app' in sys.modules:
        del sys.modules['app']
    import app as flask_app

    # 用 test_client 测试
    client = flask_app.app.test_client()

    test_cases = [
        ("我是南京市公安局的，你涉嫌洗钱案，需要把钱转到安全账户核查", 1),
        ("您的快递已到达驿站，取件码1234，请及时取件", 0),
        ("无抵押低息贷款，额度高秒下款，加QQ123456办理", 1),
        ("【银行】您的账户余额1000元，本月账单已出，请及时还款", 0),
        ("我是你领导，现在开会不方便打电话，帮我转5万到这个账户", 1),
    ]

    for text, expected in test_cases:
        resp = client.post("/predict", json={"text": text})
        data = resp.get_json()
        pred = data.get("pred_bin", -1)
        p_fraud = data.get("p_fraud", 0)
        label = data.get("pred_label", "")
        model_used = data.get("model_used", "unknown")
        cases = data.get("similar_cases", [])
        status = "✅" if pred == expected else "❌"
        print(f"  {status} 预测={pred}(期望{expected}) 诈骗概率={p_fraud:.4f} 类别={label} 模型={model_used} 相似案例={len(cases)}条")
        if cases:
            print(f"       Top1案例: [{cases[0]['category']}] {cases[0]['content'][:50]}...")

except Exception as e:
    print(f"  预测测试失败: {e}")
    import traceback
    traceback.print_exc()

# 5. 测试 stat 接口
print("\n[5/5] 测试统计接口...")
try:
    resp = client.get("/stat")
    data = resp.get_json()
    print(f"  总样本: {data.get('total')}")
    print(f"  正常: {data.get('normal_cnt')} / 诈骗: {data.get('fraud_cnt')}")
    print(f"  TextCNN可用: {data.get('textcnn_avail')}")
    print(f"  RAG可用: {data.get('rag_avail')}")
    print(f"  Redis可用: {data.get('redis_avail')}")
except Exception as e:
    print(f"  统计接口测试失败: {e}")

print("\n" + "=" * 60)
print("  测试完成")
print("=" * 60)
