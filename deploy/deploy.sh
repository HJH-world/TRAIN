#!/bin/bash
# ============================================
# 反诈短信检测系统 - 一键部署脚本（Ubuntu/Debian）
# 在服务器上执行: bash deploy.sh
# ============================================

set -e

# ===== 配置区 =====
PROJECT_DIR="/home/ubuntu/fraud-detect"
PYTHON_VERSION="python3.11"
VENV_DIR="$PROJECT_DIR/venv"
DOMAIN="your-domain.com"

echo "============================================"
echo "  反诈短信检测系统 - 开始部署"
echo "============================================"

# ===== 1. 系统依赖 =====
echo "[1/7] 安装系统依赖..."
sudo apt update
sudo apt install -y $PYTHON_VERSION $PYTHON_VERSION-venv $PYTHON_VERSION-dev nginx redis-server build-essential

sudo systemctl enable redis-server
sudo systemctl start redis-server
echo "  Redis状态: $(redis-cli ping)"

# ===== 2. 创建项目目录 =====
echo "[2/7] 准备项目目录..."
sudo mkdir -p $PROJECT_DIR
sudo chown $USER:$USER $PROJECT_DIR

# ===== 3. 上传项目文件 =====
echo "[3/7] 请确保项目文件已上传到 $PROJECT_DIR"
echo "  本地上传命令: scp -r ./train-test/* user@server:$PROJECT_DIR/"
read -p "文件上传完成后按回车继续..."

# ===== 4. 创建虚拟环境 =====
echo "[4/7] 创建Python虚拟环境..."
cd $PROJECT_DIR
$PYTHON_VERSION -m venv venv
source venv/bin/activate

# ===== 5. 安装Python依赖 =====
echo "[5/7] 安装Python依赖（CPU版torch）..."
pip install --upgrade pip
pip install -r requirements.txt

# ===== 6. 下载Embedding模型 =====
echo "[6/7] 预下载RAG Embedding模型..."
python -c "
from sentence_transformers import SentenceTransformer
model = SentenceTransformer('BAAI/bge-small-zh-v1.5')
print('Embedding模型下载完成')
"
mkdir -p logs

# ===== 7. 配置Gunicorn系统服务 =====
echo "[7/7] 配置Gunicorn系统服务..."
sudo tee /etc/systemd/system/fraud-detect.service > /dev/null <<EOF
[Unit]
Description=Fraud SMS Detection System
After=network.target redis-server.service

[Service]
Type=simple
User=$USER
WorkingDirectory=$PROJECT_DIR
Environment="PATH=$VENV_DIR/bin"
Environment="REDIS_HOST=127.0.0.1"
Environment="REDIS_PORT=6379"
ExecStart=$VENV_DIR/bin/gunicorn app:app -c gunicorn_config.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable fraud-detect
sudo systemctl start fraud-detect

# ===== 配置Nginx =====
echo "配置Nginx反向代理..."
sudo tee /etc/nginx/conf.d/fraud-detect.conf > /dev/null <<EOF
server {
    listen 80;
    server_name $DOMAIN;
    client_max_body_size 10M;
    location /static/ {
        alias $PROJECT_DIR/static/;
        expires 7d;
    }
    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_read_timeout 120s;
    }
}
EOF

sudo nginx -t
sudo systemctl reload nginx

echo ""
echo "============================================"
echo "  部署完成！"
echo "  访问: http://$DOMAIN"
echo "  日志: sudo journalctl -u fraud-detect -f"
echo "  重启: sudo systemctl restart fraud-detect"
echo "============================================"
