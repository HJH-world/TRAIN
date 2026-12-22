# test_redis.py - 验证Redis集成
import sys
sys.path.insert(0, "D:/train-test")
import importlib
if 'app' in sys.modules:
    del sys.modules['app']
import app as flask_app
import json

client = flask_app.app.test_client()

print("=" * 60)
print("  Redis 集成验证")
print("=" * 60)

# 1. 检查Redis状态
print(f"\n[1] Redis可用: {flask_app.REDIS_AVAIL}")

# 2. 第一次预测（不命中缓存）
text = "我是公安局的，你涉嫌洗钱需要配合调查，把钱转到安全账户"
print(f"\n[2] 第一次预测（不命中缓存）:")
resp1 = client.post("/predict", json={"text": text})
data1 = resp1.get_json()
print(f"  预测: {data1['pred_bin']}, 诈骗概率: {data1['p_fraud']}")
print(f"  相似案例: {len(data1['similar_cases'])}条")

# 3. 第二次预测（应该命中缓存）
print(f"\n[3] 第二次预测（应命中Redis缓存）:")
resp2 = client.post("/predict", json={"text": text})
data2 = resp2.get_json()
print(f"  预测: {data2['pred_bin']}, 诈骗概率: {data2['p_fraud']}")
print(f"  结果一致: {data1['p_fraud'] == data2['p_fraud']}")

# 4. 检查Redis中的缓存key
if flask_app.REDIS_AVAIL:
    rd = flask_app.rd
    cache_key = flask_app.cache_key("sms:pred", text)
    print(f"\n[4] Redis缓存检查:")
    print(f"  缓存key: {cache_key}")
    print(f"  key存在: {rd.exists(cache_key)}")
    print(f"  TTL: {rd.ttl(cache_key)}秒")
    print(f"  模型版本: {flask_app.get_model_version()}")

# 5. 测试stat接口缓存
print(f"\n[5] /stat接口缓存测试:")
resp_stat = client.get("/stat")
data_stat = resp_stat.get_json()
print(f"  Redis可用: {data_stat.get('redis_avail')}")
print(f"  TextCNN可用: {data_stat.get('textcnn_avail')}")
print(f"  RAG可用: {data_stat.get('rag_avail')}")

# 6. 测试短信去重
print(f"\n[6] 短信去重集合测试:")
test_sms = "这是一条测试去重的短信内容12345"
md5 = flask_app.get_sms_md5(test_sms)
print(f"  短信MD5: {md5}")
print(f"  集合中存在: {flask_app.rd.sismember(flask_app.SMS_EXIST_SET, md5)}")
flask_app.mark_sms_exists(test_sms)
print(f"  标记后存在: {flask_app.rd.sismember(flask_app.SMS_EXIST_SET, md5)}")
# 清理测试数据
flask_app.rd.srem(flask_app.SMS_EXIST_SET, md5)

print("\n" + "=" * 60)
print("  ✅ Redis集成验证完成")
print("=" * 60)
