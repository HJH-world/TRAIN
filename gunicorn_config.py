# Gunicorn 生产配置
import multiprocessing
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# 绑定地址
bind = "127.0.0.1:5000"

# 工作进程数（默认1，避免多worker重复训练；内存4G以上可设2-4）
workers = int(os.getenv("GUNICORN_WORKERS", 1))

# 工作模式
worker_class = "sync"

# 每个worker的线程数
threads = 2

# 超时时间（模型加载较慢，设长一些）
timeout = 120
graceful_timeout = 30

# 日志
accesslog = os.path.join(BASE_DIR, "logs", "access.log")
errorlog = os.path.join(BASE_DIR, "logs", "error.log")
loglevel = "info"

# 进程名称
proc_name = "fraud_detect"

# 预热加载（单worker时关闭，避免模型重复加载占用内存）
preload_app = False

# 最大请求数后重启（防止内存泄漏）
max_requests = 1000
max_requests_jitter = 50
