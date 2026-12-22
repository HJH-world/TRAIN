# 反诈短信智能检测系统

基于 **TextCNN + XGBoost 融合模型**的电信诈骗短信识别 Web 应用，覆盖短信检测、诈骗类型分类、数据可视化、用户反馈人工审核、Redis 缓存加速、IP 限流与模型重训练等完整链路，前端采用移动端优先的响应式设计。

## 功能特性

- **多模型融合推理**：TextCNN 提取文本语义特征，XGBoost 基于 TF-IDF 与手工特征分类，按 `0.8 / 0.2` 加权融合，决策阈值 `0.40`（偏低阈值优先保证召回）。
- **规则引擎兜底**：对“异常线索 + 诱导操作”组合特征及高危词密度进行规则匹配，命中后直接判定诈骗，提升黑样本召回率。
- **诈骗细分类**：朴素贝叶斯输出诈骗类型，如冒充公检法、贷款代办、冒充客服退款、刷单返利、中奖领奖、注销校园贷等。
- **数据统计看板**：样本总量、诈骗/正常分布、最近训练信息与样本预览，Chart.js 图表可视化。
- **反馈人工审核闭环**：用户提交的“识别错误/正确”反馈先进入待审核队列，管理员通过后才追加到训练集，避免脏数据直接污染模型。
- **高并发与缓存**：Waitress 多线程 WSGI 服务；Redis 缓存预测结果、审核队列与访问记录，Redis 不可用时自动降级为本地 JSON 文件。
- **安全防护**：滑动窗口 IP 限流（全局 120 次/分钟，预测接口 30 次/分钟）；模型训练、审核等管理接口需通过 `X-Admin-Key` 管理密钥鉴权；管理入口默认隐藏。
- **相似案例检索（RAG）**：BGE 中文向量模型 + FAISS 召回相似诈骗案例与反诈知识；检索能力拆分为独立微服务，故障或未启动时自动降级为空结果，不影响检测主链路。
- **响应式前端**：原生 HTML/CSS/JavaScript + Chart.js，移动端汉堡菜单与触控优化，无需 Node 构建。

## 技术栈

| 分层 | 技术 |
|------|------|
| Web 后端 | Python 3.10+、Flask 3、Waitress（Windows）/ Gunicorn（Linux） |
| 深度学习 | PyTorch、TextCNN |
| 机器学习 | XGBoost、scikit-learn（TF-IDF、朴素贝叶斯） |
| 数据处理 | pandas、NumPy、SciPy |
| 缓存 | Redis（含本地文件降级） |
| 语义检索 | FAISS、Sentence-Transformers（独立 RAG 微服务） |
| 前端 | HTML5、CSS3、原生 JavaScript、Chart.js |
| 部署运维 | Nginx、systemd、Windows 批处理脚本 |

## 数据集

标注数据 `out.csv` 共 **11775** 条短信（诈骗 4001 条、正常 7774 条），字段：

| 字段 | 含义 |
|------|------|
| `content` | 短信原文 |
| `label` | 细分类别（`0` 为正常，其余为诈骗类型） |
| `bin_label` | 二分类标签（`0` 正常 / `1` 诈骗） |

> 数据集 `out.csv` 与训练好的模型权重（`xgb_fraud.pkl`、`tfidf_vec.pkl`、`textcnn_fraud.pth`）已随仓库提供，克隆并安装依赖后即可直接启动；如需重新训练，可运行 `xgb_train.py` 与 `textcnn_model.py`。

## 项目结构

```
train-test/
├── app.py                  # Flask 主程序：路由、融合推理、限流、审核队列、缓存
├── textcnn_model.py        # TextCNN 模型定义与训练
├── textcnn_predict.py      # TextCNN 推理封装
├── xgb_train.py            # XGBoost + TF-IDF + 手工特征训练
├── xgb_multi_predict.py    # 多类别预测脚本
├── eval_model.py           # 模型评估
├── compare_models.py       # 多模型对比实验
├── build_rag_kb.py         # RAG 向量知识库构建脚本
├── rag_server.py           # RAG 检索独立微服务（默认端口 5001）
├── rag_retriever.py        # RAG 向量检索封装（FAISS + BGE）
├── generate_report.py      # 实验报告生成
├── textcnn_fraud.pth       # TextCNN 模型权重
├── xgb_fraud.pkl           # XGBoost 模型
├── tfidf_vec.pkl           # TF-IDF 向量化器
├── out.csv                 # 标注数据集
├── templates/index.html    # 单页面前端
├── static/                 # 前端脚本、样式与图片资源
├── deploy/                 # Linux 部署脚本与 Nginx 配置
├── setup.bat               # Windows 首次环境安装脚本
├── start.bat / stop.bat    # Windows 一键启动 / 停止脚本
├── gunicorn_config.py      # Gunicorn 配置
├── requirements.txt        # CPU 版依赖
└── requirements-gpu.txt    # GPU 版依赖
```

## 快速开始

### 1. 环境准备

- **Python 3.10–3.12**（开发环境为 3.12，安装时勾选 Add Python to PATH）
- Redis 为可选项：未安装时自动降级为本地文件缓存，核心检测功能不受影响

### 2. 安装依赖（仅首次）

Windows 直接双击 `setup.bat`（自动创建虚拟环境并用清华镜像安装依赖），或手动执行：

```bat
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

有 NVIDIA GPU 的环境可改用 `requirements-gpu.txt`。

### 3. 数据与模型

数据集 `out.csv` 与模型权重已包含在仓库中，无需额外准备。如需使用自己的数据重新训练：

1. 按 `content,label,bin_label` 格式替换 `out.csv`；
2. 训练 XGBoost 与 TF-IDF：`python xgb_train.py`，生成 `xgb_fraud.pkl`、`tfidf_vec.pkl`；
3. 训练 TextCNN：`python textcnn_model.py`，生成 `textcnn_fraud.pth`。

### 4. 启动应用

Windows 双击 `start.bat` 即可：脚本会在存在 `redis/` 目录时自动启动 Redis，否则以无缓存模式运行。也可手动执行：

```bat
set AUTO_TRAIN=false
.venv\Scripts\python.exe app.py
```

Linux / macOS：

```bash
export AUTO_TRAIN=false
python app.py
# 生产环境：gunicorn -c gunicorn_config.py app:app
```

启动后访问 <http://localhost:5000>。首次加载模型需要数秒；有 CUDA 时 TextCNN 自动使用 GPU，否则回退 CPU。

### 5. 可选：RAG 相似案例服务

仓库已附带构建好的 `faiss_index/` 索引，`start.bat` 检测到索引后会自动在独立窗口启动 RAG 服务（端口 5001）。手动启动方式：

```bat
.venv\Scripts\python.exe rag_server.py
```

如需用最新数据重建索引：

```bat
.venv\Scripts\python.exe build_rag_kb.py
```

RAG 服务仅监听本机回环地址；未启动时主应用的相似案例功能自动降级为空结果，不影响诈骗检测。

## 接口说明

| 方法 | 路径 | 说明 | 鉴权 |
|------|------|------|------|
| GET | `/` | 单页应用首页 | 无 |
| GET | `/stat` | 样本统计与预览列表 | 无 |
| POST | `/predict` | 短信诈骗检测 | 无（受限流） |
| POST | `/feedback` | 提交用户反馈，进入审核队列 | 无 |
| POST | `/rag_search` | 相似案例检索（RAG 服务未启动时返回空结果） | 无 |
| GET | `/admin/feedback` | 待审核反馈列表 | 管理密钥 |
| POST | `/admin/feedback/approve` | 审核通过并写入训练集 | 管理密钥 |
| POST | `/admin/feedback/reject` | 驳回反馈 | 管理密钥 |
| GET | `/admin/access_logs` | 访问统计与限流配置 | 管理密钥 |
| POST | `/admin/change_password` | 修改管理密钥 | 管理密钥 |
| POST | `/retrain` | 触发模型重新训练 | 管理密钥 |

`POST /predict` 请求示例：

```bash
curl -X POST http://localhost:5000/predict \
  -H "Content-Type: application/json" \
  -d '{"text":"我是公安局的，你涉嫌洗钱，请把钱转到安全账户"}'
```

返回字段包括 `pred_bin`（0/1）、`p_fraud`、`p_normal`、`pred_label`、`conf_score`、`model_used`、`rule_hit` 等。

管理类接口通过请求头携带密钥：

```bash
curl -X POST http://localhost:5000/retrain \
  -H "X-Admin-Key: 你的管理密钥"
```

## 管理员功能

- **隐藏入口**：连续点击左上角 Logo 5 次，或访问 `/?admin=1`，输入管理密钥后进入管理中心。
- **默认密钥**：首次启动写入项目根目录 `admin_key.txt`（默认 `admin2024`），可在管理后台修改，也可通过环境变量 `ADMIN_KEY` 指定。**公网部署前务必修改默认密钥。**
- **反馈审核**：在“反馈审核”页通过或驳回用户提交的样本；只有审核通过的内容才会追加进 `out.csv`。

## 环境变量

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `REDIS_HOST` | `127.0.0.1` | Redis 地址 |
| `REDIS_PORT` | `6379` | Redis 端口 |
| `AUTO_TRAIN` | `true` | 是否开启后台自动训练，建议生产环境设为 `false` |
| `ADMIN_KEY` | `admin2024` | 管理密钥（`admin_key.txt` 存在时以文件为准） |
| `FLASK_SECRET` | 随机生成 | Flask Session 密钥 |
| `RAG_SERVICE_URL` | `http://127.0.0.1:5001` | RAG 检索微服务地址 |
| `RAG_PORT` | `5001` | RAG 服务监听端口（仅 `rag_server.py`） |

## 部署

- **Windows 演示**：`start.bat` 会按需自动启动 Redis 与 RAG 检索服务，并通过 Waitress 多线程运行主应用，`stop.bat` 一键停止全部 Python/Redis 进程。
- **Linux 生产部署**：参考 [DEPLOY.md](DEPLOY.md)，使用 Gunicorn + Nginx + systemd，并可配合定时任务调用 `/retrain`。

## 已知限制

- RAG 相似案例检索以独立微服务 `rag_server.py` 运行（默认 5001 端口），与 TextCNN 进程隔离以规避 PyTorch 运行时冲突；未启动该服务时主应用自动降级，检测功能不受影响。
- 模型输出为算法辅助判断结果，不构成执法或定性依据，请勿用于真实案件处置。

## 免责声明

本项目仅用于网络安全教学、科研实验与反诈科普，所用数据均来自公开标注数据集；禁止用于任何非法用途。
