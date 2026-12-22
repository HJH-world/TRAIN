# 反诈短信检测系统 - 部署上线指南

## 项目简介

基于 TextCNN + XGBoost 融合模型的电信诈骗短信识别系统，支持 Redis 缓存加速、用户反馈人工审核与模型增量训练；RAG 相似案例检索为可选模块（当前版本默认关闭）。

---

## 服务器配置要求

| 配置 | 最低要求 | 推荐配置 |
|------|---------|---------|
| CPU | 2核 | 4核 |
| 内存 | 2GB | 4GB（模型加载约需1.5GB） |
| 硬盘 | 20GB | 40GB |
| 系统 | Ubuntu 20.04+ / Debian 11+ | Ubuntu 22.04 LTS |
| 网络 | 1Mbps | 5Mbps |

> 注意：sentence-transformers + torch 模型加载约需 1.5GB 内存，2GB 内存服务器可能需要增加 swap 分区。

---

## 方案一：云服务器部署（推荐，长期稳定）

### 第一步：上传项目文件到服务器

在本地电脑执行（将 `user@server-ip` 与项目路径替换为实际信息）：

```bash
# 在项目根目录的上一级打包（排除虚拟环境、Redis 与缓存）
tar -czf fraud-detect.tar.gz \
  --exclude='.venv' --exclude='redis' --exclude='__pycache__' \
  train-test

# 上传到服务器
scp fraud-detect.tar.gz user@server-ip:/home/user/

# 登录服务器并解压
ssh user@server-ip
mkdir -p /home/user/fraud-detect
tar -xzf fraud-detect.tar.gz -C /home/user/fraud-detect --strip-components=1
cd /home/user/fraud-detect
```

### 第二步：执行一键部署脚本

```bash
cd /home/user/fraud-detect/deploy
# 编辑 deploy.sh 顶部的配置（PROJECT_DIR、DOMAIN等）
vim deploy.sh
# 执行部署
bash deploy.sh
```

部署脚本会自动完成：
- 安装 Python、Nginx、Redis
- 创建虚拟环境并安装依赖
- 预下载 Embedding 模型（可选模块）
- 配置 Gunicorn 系统服务（开机自启）
- 配置 Nginx 反向代理

### 第三步：验证部署

```bash
# 检查服务状态
sudo systemctl status fraud-detect
sudo systemctl status nginx
redis-cli ping

# 查看日志
sudo journalctl -u fraud-detect -f

# 测试接口
curl http://127.0.0.1:5000/stat
curl -X POST http://127.0.0.1:5000/predict \
  -H "Content-Type: application/json" \
  -d '{"text":"我是公安局的，你涉嫌洗钱"}'
```

浏览器访问 `http://服务器IP` 或 `http://你的域名` 即可使用。

### 第四步（可选）：配置域名和 HTTPS

如果有域名，修改 Nginx 配置中的 `server_name`，然后用 Certbot 配置 HTTPS：

```bash
sudo apt install certbot python3-certbot-nginx
sudo certbot --nginx -d your-domain.com
```

---

## 方案二：免费 PaaS 平台（不推荐，内存可能不够）

Render、Railway 等免费平台通常只有 512MB 内存，本项目模型加载需 1.5GB，可能无法运行。如需尝试：

1. 将项目推送到 GitHub
2. 在 Render 上新建 Web Service，连接 GitHub 仓库
3. Build Command: `pip install -r requirements.txt`
4. Start Command: `gunicorn app:app -c gunicorn_config.py`
5. 添加环境变量：`REDIS_HOST`（需额外配置 Redis 插件）

---

## 常用运维命令

```bash
# 重启服务
sudo systemctl restart fraud-detect

# 停止服务
sudo systemctl stop fraud-detect

# 查看实时日志
sudo journalctl -u fraud-detect -f

# 查看最近100行日志
sudo journalctl -u fraud-detect -n 100

# 手动触发模型重训练（需携带管理密钥）
curl -X POST http://127.0.0.1:5000/retrain \
  -H "X-Admin-Key: 你的管理密钥"

# 重新加载Nginx
sudo nginx -t && sudo systemctl reload nginx
```

---

## 定时训练配置（推荐）

部署多 worker 时，建议关闭自动后台训练，用 cron 定时触发：

1. 设置环境变量 `AUTO_TRAIN=false`
2. 添加 cron 任务（每小时训练一次，密钥通过请求头传入）：
   ```bash
   crontab -e
   # 添加：
   0 * * * * curl -X POST http://127.0.0.1:5000/retrain -H "X-Admin-Key: 你的管理密钥" > /dev/null 2>&1
   ```

---

## 常见问题排查

### 1. 服务启动失败，报内存不足

```bash
# 增加swap分区（2GB）
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

### 2. Redis 连接失败

```bash
sudo systemctl status redis-server
sudo systemctl start redis-server
redis-cli ping  # 应返回 PONG
```

### 3. 模型加载慢/超时

首次启动会加载本地模型权重；如启用 RAG 模块，还需下载 sentence-transformers 模型（约100MB），耐心等待。Gunicorn 超时已设为 120 秒。

### 4. 静态文件 404

检查 Nginx 配置中 `location /static/` 的 `alias` 路径是否与实际项目路径一致。

### 5. 端口被占用

```bash
# 查看5000端口占用
sudo lsof -i :5000
# 杀掉占用进程
sudo kill -9 <PID>
```

---

## 项目文件清单

| 文件/目录 | 说明 | 必须上传 |
|-----------|------|---------|
| app.py | Flask 主应用 | ✅ |
| textcnn_predict.py | TextCNN 推理封装 | ✅ |
| rag_retriever.py | RAG 检索模块（可选，默认关闭） | ⭕ |
| textcnn_model.py | TextCNN 训练脚本 | ❌（仅训练用） |
| build_rag_kb.py | 知识库构建脚本 | ❌（仅构建用） |
| requirements.txt | Python 依赖（CPU版） | ✅ |
| gunicorn_config.py | Gunicorn 配置 | ✅ |
| .env.example | 环境变量示例 | ✅ |
| textcnn_fraud.pth | TextCNN 模型（2.3MB） | ✅ |
| xgb_fraud.pkl | XGBoost 模型 | ✅ |
| tfidf_vec.pkl | TF-IDF 向量化器 | ✅ |
| out.csv | 训练数据集（约3.8MB） | ✅ |
| static/ | 前端静态资源 | ✅ |
| templates/ | HTML 模板 | ✅ |
| deploy/ | 部署脚本和配置 | ✅ |
