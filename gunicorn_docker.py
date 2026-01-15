# Gunicorn 配置文件 - Docker 专用
# 优化用于处理大型CSV文件上传

import multiprocessing
import os

# 服务器套接字
bind = "0.0.0.0:5500"
backlog = 2048

# Worker 进程配置
# Docker 环境建议使用较少的 worker，避免资源竞争
workers = int(os.getenv('GUNICORN_WORKERS', '2'))
worker_class = "sync"
worker_connections = 1000
max_requests = 2000
max_requests_jitter = 200

# ⚠️ 关键配置：超时设置
timeout = 3600              # 60分钟请求超时，支持大型CSV导入（从30分钟增加到60分钟）
graceful_timeout = 3600     # 60分钟优雅关闭超时
keepalive = 5               # Keep-Alive 连接超时

# 日志配置
accesslog = "-"             # 输出到 stdout
errorlog = "-"              # 输出到 stderr
loglevel = os.getenv('GUNICORN_LOG_LEVEL', 'info')
capture_output = True       # 捕获应用输出
enable_stdio_inheritance = True

# 访问日志格式（包含响应时间）
access_log_format = '%(h)s %(l)s %(u)s %(t)s "%(r)s" %(s)s %(b)s "%(f)s" "%(a)s" [%(D)s us]'

# 进程命名
proc_name = "eplus-docker"

# 服务器机制
daemon = False
pidfile = None
umask = 0
tmp_upload_dir = None

# 性能优化
preload_app = False         # 不预加载应用，避免内存共享问题
reload = False              # 生产环境不自动重载

# 启动时钩子（可选）
def on_starting(server):
    print("=" * 60)
    print("🚀 E-Plus 系统启动中...")
    print("=" * 60)
    print(f"📊 Workers: {workers}")
    print(f"⏱️ Request Timeout: {timeout}秒 (60分钟)")
    print(f"🔗 Bind: {bind}")
    print(f"📝 Log Level: {loglevel}")
    print("=" * 60)

def on_reload(server):
    print("🔄 Gunicorn 重新加载配置...")

def when_ready(server):
    print("✅ Gunicorn 已就绪，开始接受请求")

def worker_int(worker):
    print(f"⚠️ Worker {worker.pid} 被中断")

def worker_abort(worker):
    print(f"❌ Worker {worker.pid} 异常终止")

