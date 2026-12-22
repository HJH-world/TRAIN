# quick_test.py - 快速测试预测效果
import sys
sys.path.insert(0, "D:/train-test")
import importlib
if 'app' in sys.modules:
    del sys.modules['app']
import app as flask_app

client = flask_app.app.test_client()

test_cases = [
    ("我是南京市公安局的，你涉嫌洗钱案，需要把钱转到安全账户核查", 1),
    ("您的快递已到达驿站，取件码1234，请及时取件", 0),
    ("无抵押低息贷款，秒下款，加QQ123456办理", 1),
    ("【银行】您的账户余额1000元，本月账单已出，请及时还款", 0),
    ("我是你领导，现在开会不方便打电话，帮我转5万到这个账户", 1),
    ("刷单返利，日入300，足不出户赚钱，加微信abc123", 1),
    ("您的订单异常，点击链接填写信息办理退款", 1),
    ("明天下午三点在会议室开会，请准时参加", 0),
]

print("=" * 70)
print(f"{'文本':<50} {'期望':<4} {'预测':<4} {'概率':<8} {'模型':<20} {'规则':<4}")
print("=" * 70)

correct = 0
for text, expected in test_cases:
    resp = client.post("/predict", json={"text": text})
    data = resp.get_json()
    pred = data.get("pred_bin", -1)
    p_fraud = data.get("p_fraud", 0)
    model_used = data.get("model_used", "unknown")
    rule_hit = data.get("rule_hit", False)
    label = data.get("pred_label", "")
    cases = data.get("similar_cases", [])
    status = "✅" if pred == expected else "❌"
    if pred == expected:
        correct += 1
    short_text = text[:28] + "..." if len(text) > 28 else text
    print(f"{status} {short_text:<30} 期望{expected} 预测{pred} 诈骗{p_fraud:.3f} {model_used:<18} 规则:{rule_hit}")
    if pred != expected:
        print(f"   类别={label}, 相似案例={len(cases)}条")

print("=" * 70)
print(f"准确率: {correct}/{len(test_cases)} = {correct/len(test_cases)*100:.1f}%")
