# build_rag_kb.py - 构建反诈RAG知识库（诈骗案例 + 官方反诈知识）
import os
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"

import pandas as pd
import numpy as np
import faiss
import json
import pickle
from sentence_transformers import SentenceTransformer

# ============ 配置 ============
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_CSV = os.path.join(BASE_DIR, "out.csv")
KB_DIR = os.path.join(BASE_DIR, "faiss_index")
INDEX_FILE = os.path.join(KB_DIR, "faiss_index.bin")
META_FILE = os.path.join(KB_DIR, "metadata.pkl")
MODEL_NAME = "BAAI/bge-small-zh-v1.5"
BATCH_SIZE = 64

os.makedirs(KB_DIR, exist_ok=True)

# ============ 1. 从CSV提取诈骗案例 ============
print("=" * 60)
print("步骤1: 从数据集提取诈骗案例")
print("=" * 60)
df = pd.read_csv(DATA_CSV, encoding='utf-8-sig')
fraud_df = df[df["bin_label"] == 1].copy()
print(f"诈骗样本数: {len(fraud_df)}")
print(f"类别分布:\n{fraud_df['label'].value_counts()}")

cases = []
for _, row in fraud_df.iterrows():
    text = str(row["content"]).strip()
    label = str(row["label"]).strip()
    if len(text) < 5:
        continue
    cases.append({
        "type": "case",
        "content": text,
        "category": label,
        "title": f"诈骗案例-{label}"
    })
print(f"有效案例数: {len(cases)}")

# ============ 2. 补充官方反诈知识库 ============
print("\n" + "=" * 60)
print("步骤2: 补充官方反诈知识文本")
print("=" * 60)

knowledge_docs = [
    # ===== 冒充公检法及政府机关类 =====
    {
        "category": "冒充公检法及政府机关类",
        "title": "冒充公检法诈骗手法",
        "content": "冒充公检法诈骗是指犯罪分子冒充公安局、检察院、法院等国家机关工作人员，以被害人涉嫌洗钱、贩毒、非法集资等犯罪为由，要求被害人配合调查，将资金转入所谓的安全账户进行核查，从而实施诈骗。犯罪分子通常使用改号软件显示公检法机关电话号码，伪造警官证、通缉令等文件，利用被害人的恐惧心理实施诈骗。"
    },
    {
        "category": "冒充公检法及政府机关类",
        "title": "冒充公检法诈骗防范要点",
        "content": "防范冒充公检法诈骗要点：1.公检法机关不会通过电话办案，不会要求转账到所谓安全账户；2.公检法机关不存在安全账户、核查账户；3.接到此类电话立即挂断，拨打96110反诈专线咨询核实；4.不要透露身份证号、银行卡号、验证码等个人信息；5.不要点击陌生链接，不要下载陌生APP进行屏幕共享。"
    },
    {
        "category": "冒充公检法及政府机关类",
        "title": "冒充公检法诈骗识别特征",
        "content": "冒充公检法诈骗典型特征：来电显示为公检法机关号码；对方自称警官、检察官、法官并能报出你的姓名身份证号；以涉嫌洗钱、贩毒、涉案为由要求配合调查；要求保密不能告诉家人朋友；要求将资金转入安全账户进行核查；发送通缉令、冻结令等伪造文件；要求下载视频会议软件进行屏幕共享。出现以上任一特征高度疑似诈骗。"
    },
    # ===== 贷款、代办信用卡类 =====
    {
        "category": "贷款、代办信用卡类",
        "title": "贷款诈骗手法",
        "content": "贷款诈骗是指犯罪分子以无抵押、低利息、秒下款、额度高为诱饵，通过短信、电话、网络广告等方式推广虚假贷款平台，诱导受害人下载APP或填写个人信息，随后以流水不足、征信有问题、需要验证还款能力、缴纳保证金、解冻费、手续费等为由，要求受害人先转账汇款，从而实施诈骗。受害人往往不仅贷不到款，还会被骗走钱财。"
    },
    {
        "category": "贷款、代办信用卡类",
        "title": "贷款诈骗防范要点",
        "content": "防范贷款诈骗要点：1.正规贷款平台在放款前不会收取任何费用，凡是要求先交保证金、解冻金、手续费的都是诈骗；2.不要轻信无抵押、低利息、秒下款的贷款广告；3.不要下载非官方应用商店的贷款APP；4.不要在陌生网站填写身份证号、银行卡号、验证码；5.需要贷款请通过银行等正规金融机构办理；6.征信有问题应通过正规渠道修复，不存在花钱消除不良记录的说法。"
    },
    {
        "category": "贷款、代办信用卡类",
        "title": "代办信用卡诈骗识别",
        "content": "代办信用卡诈骗典型特征：声称可以代办大额信用卡、提升信用卡额度；要求先交代办费、包装费、保证金；发送虚假的银行审批通过短信；要求提供身份证正反面照片、银行卡信息；以激活信用卡、验证还款能力为由要求转账；承诺黑户也能办卡。正规信用卡办理无需提前缴费，应通过银行官方渠道申请。"
    },
    # ===== 冒充客服服务类 =====
    {
        "category": "冒充客服服务",
        "title": "冒充客服诈骗手法",
        "content": "冒充客服诈骗是指犯罪分子冒充电商平台客服、快递公司客服、银行客服等，以受害人购买的商品有质量问题、快递丢失、订单异常、账户被盗用等为由，主动联系受害人提出退款理赔，随后诱导受害人点击钓鱼链接、扫描二维码、下载远程控制软件，或者以操作失误导致多打退款需要返还为由，要求受害人转账汇款，从而实施诈骗。"
    },
    {
        "category": "冒充客服服务",
        "title": "冒充客服诈骗防范要点",
        "content": "防范冒充客服诈骗要点：1.接到自称客服的退款理赔电话，应先通过官方平台客服核实，不要轻信来电；2.正规退款会原路返回支付账户，不需要点击链接或扫码；3.不要下载陌生APP进行屏幕共享或远程控制；4.不要透露银行卡号、密码、验证码；5.所谓操作失误多打退款需要返还的都是诈骗；6.快递丢失理赔应通过官方快递渠道核实。"
    },
    {
        "category": "冒充客服服务",
        "title": "刷单诈骗识别与防范",
        "content": "刷单诈骗是指犯罪分子以兼职刷单、足不出户赚钱、日入百元、高额返利为诱饵，诱导受害人先做小额任务并及时返利获取信任，随后以任务未完成、系统故障、需要连续刷单才能提现为由，要求受害人继续投入大额资金，最终卷款消失。防范要点：所有刷单都是诈骗，不要相信任何刷单兼职；不要下载陌生聊天软件做任务；不要向陌生账户转账；遇到刷单诱惑立即拨打96110咨询。"
    },
    # ===== 冒充领导、熟人类 =====
    {
        "category": "冒充领导、熟人类",
        "title": "冒充领导诈骗手法",
        "content": "冒充领导诈骗是指犯罪分子通过非法渠道获取单位领导信息，使用领导头像和昵称注册微信、QQ等账号，添加受害人为好友，以领导身份嘘寒问暖获取信任，随后以正在开会不方便打电话、需要帮忙转账给客户、资金周转、送礼办事等为由，要求受害人向指定账户转账汇款，从而实施诈骗。受害人往往碍于领导情面不加核实就转账。"
    },
    {
        "category": "冒充领导、熟人类",
        "title": "冒充领导熟人诈骗防范要点",
        "content": "防范冒充领导熟人诈骗要点：1.凡是领导、熟人通过微信QQ要求转账的，务必通过电话或当面核实；2.领导不会通过微信要求下属帮忙转账；3.不要轻信新添加的领导账号，注意核实身份；4.转账前务必电话确认，不要因为对方说在开会不方便打电话就放弃核实；5.涉及资金往来一定要当面或电话确认；6.发现被骗立即报警并拨打96110。"
    },
    {
        "category": "冒充领导、熟人类",
        "title": "冒充熟人诈骗识别特征",
        "content": "冒充熟人诈骗典型特征：对方使用熟人头像和昵称但账号是新的；主动打招呼但语气与平时不同；以各种理由不方便打电话或视频；提出借钱、帮忙转账、资金周转等资金需求；要求转账到陌生账户；催促尽快转账不要耽误；声称事情保密不要告诉别人。出现以上特征务必通过原有联系方式核实，不要通过新账号沟通资金问题。"
    },
    # ===== 通用反诈知识 =====
    {
        "category": "通用反诈知识",
        "title": "96110反诈专线介绍",
        "content": "96110是全国统一的反诈预警劝阻咨询专线，主要功能包括：1.预警劝阻：接到96110来电说明你可能正在遭受电信网络诈骗，请务必接听；2.防骗咨询：遇到可疑情况可拨打96110咨询核实；3.涉诈举报：发现诈骗线索可通过96110举报。96110只做预警劝阻和咨询，不会要求转账，不会要求提供银行卡密码和验证码。"
    },
    {
        "category": "通用反诈知识",
        "title": "国家反诈中心APP",
        "content": "国家反诈中心APP是公安部推出的官方反诈应用，主要功能：1.诈骗预警：自动识别涉嫌诈骗的来电、短信、APP并及时预警；2.身份核实：核实对方身份是否涉嫌诈骗；3.风险查询：查询可疑手机号、银行卡号、APP是否涉诈；4.举报线索：举报诈骗线索；5.反诈宣传：学习反诈知识。请通过官方应用商店下载国家反诈中心APP并开启来电预警功能。"
    },
    {
        "category": "通用反诈知识",
        "title": "被骗后应急处理步骤",
        "content": "发现被骗后应急处理步骤：1.立即停止转账，保留所有聊天记录、转账凭证、对方账号信息；2.第一时间拨打110报警，同时拨打96110反诈专线；3.联系银行客服冻结自己的银行卡，防止资金进一步损失；4.如果是通过第三方支付平台转账，立即联系平台客服申请冻结对方账户；5.不要相信所谓的黑客追款、网警报案，避免二次被骗；6.配合公安机关调查，提供完整证据。"
    },
    {
        "category": "通用反诈知识",
        "title": "三不一多反诈原则",
        "content": "防范电信网络诈骗牢记三不一多原则：不轻信——不要轻信陌生来电、短信和网络信息，尤其是涉及资金转账的；不透露——不要向陌生人透露身份证号、银行卡号、密码、验证码等个人敏感信息；不转账——凡是要求先转账汇款的，务必核实清楚，不要盲目转账；多核实——遇到可疑情况，通过官方渠道核实，或拨打96110反诈专线咨询。"
    },
]

for doc in knowledge_docs:
    cases.append({
        "type": "knowledge",
        "content": doc["content"],
        "category": doc["category"],
        "title": doc["title"]
    })

print(f"知识库总条目数: {len(cases)} (案例{sum(1 for c in cases if c['type']=='case')} + 知识{sum(1 for c in cases if c['type']=='knowledge')})")

# ============ 3. 生成Embedding ============
print("\n" + "=" * 60)
print(f"步骤3: 加载Embedding模型 {MODEL_NAME}")
print("=" * 60)
model = SentenceTransformer(MODEL_NAME)
print("模型加载完成")

texts = [c["content"] for c in cases]
print(f"开始生成 {len(texts)} 条文本的embedding...")
embeddings = model.encode(texts, batch_size=BATCH_SIZE, show_progress_bar=True,
                          normalize_embeddings=True)
print(f"Embedding维度: {embeddings.shape}")

# ============ 4. 建立FAISS索引 ============
print("\n" + "=" * 60)
print("步骤4: 建立FAISS索引")
print("=" * 60)
dim = embeddings.shape[1]
# 使用内积索引（因为已normalize，内积=余弦相似度）
index = faiss.IndexFlatIP(dim)
index.add(embeddings.astype('float32'))
print(f"索引建立完成，总向量数: {index.ntotal}")

# ============ 5. 保存 ============
# faiss 原生 write_index 在 Windows 中文路径下会 fopen 失败，
# 先序列化为字节，再用 Python 文件流写入（Python 原生支持中文路径）
_index_blob = faiss.serialize_index(index)
if hasattr(_index_blob, "tobytes"):
    _index_bytes = _index_blob.tobytes()
else:  # 旧版 faiss 返回 swig Vector
    _index_bytes = faiss.vector_to_array(_index_blob).tobytes()
with open(INDEX_FILE, "wb") as _f:
    _f.write(_index_bytes)
with open(META_FILE, 'wb') as f:
    pickle.dump(cases, f)
print(f"\n索引保存至: {INDEX_FILE}")
print(f"元数据保存至: {META_FILE}")

# ============ 6. 测试检索 ============
print("\n" + "=" * 60)
print("步骤5: 测试检索效果")
print("=" * 60)
test_queries = [
    "我是公安局的，你涉嫌洗钱需要配合调查",
    "您的快递丢失了，点击链接办理理赔",
    "无抵押低息贷款，秒下款，加QQ办理",
    "我是你领导，现在开会不方便打电话，帮我转笔钱",
]
for q in test_queries:
    q_emb = model.encode([q], normalize_embeddings=True).astype('float32')
    scores, idxs = index.search(q_emb, 3)
    print(f"\n查询: {q}")
    for i, (score, idx) in enumerate(zip(scores[0], idxs[0])):
        c = cases[idx]
        print(f"  Top{i+1} [{c['type']}] [{c['category']}] 相似度={score:.4f}")
        print(f"    {c['content'][:80]}...")

print("\n✅ RAG知识库构建完成！")
