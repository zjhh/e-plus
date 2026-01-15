# 使用Python 3.9作为基础镜像
FROM python:3.9-slim

# 设置工作目录
WORKDIR /app

# 清除代理设置（避免网络连接问题）
ENV HTTP_PROXY=""
ENV HTTPS_PROXY=""
ENV http_proxy=""
ENV https_proxy=""

# 设置APT不使用代理
RUN echo 'Acquire::http::Proxy "false";' > /etc/apt/apt.conf.d/99proxy && \
    echo 'Acquire::https::Proxy "false";' >> /etc/apt/apt.conf.d/99proxy

# 使用官方Debian源（最稳定）
RUN echo 'deb http://deb.debian.org/debian trixie main' > /etc/apt/sources.list && \
    echo 'deb http://deb.debian.org/debian trixie-updates main' >> /etc/apt/sources.list && \
    echo 'deb http://security.debian.org/debian-security trixie-security main' >> /etc/apt/sources.list

# 安装系统依赖（最小化安装，分步进行以减少内存使用）
RUN apt-get update
RUN apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    wget
RUN apt-get clean && rm -rf /var/lib/apt/lists/*

# 复制requirements.txt
COPY requirements.txt .

# 安装Python依赖
RUN pip install --no-cache-dir -r requirements.txt --trusted-host pypi.org --trusted-host pypi.python.org --trusted-host files.pythonhosted.org

# 复制应用代码
COPY . .

# 创建数据目录
RUN mkdir -p /app/data

# 设置环境变量
ENV FLASK_APP=app.py
ENV FLASK_ENV=production

# 暴露端口
EXPOSE 5500

# 安装 Gunicorn（生产级WSGI服务器）
RUN pip install --no-cache-dir gunicorn

# 复制 Gunicorn 配置文件
COPY gunicorn_docker.py /app/gunicorn_docker.py

# 创建启动脚本（使用Gunicorn）
RUN echo '#!/bin/bash\n\
    echo "🔧 开始数据库优化..."\n\
    python optimize_database_performance.py || true\n\
    echo "🔄 执行数据库迁移..."\n\
    python docker_migrate.py || true\n\
    echo "🚀 启动应用（使用Gunicorn）..."\n\
    exec gunicorn -c gunicorn_docker.py app:app\n\
    ' > /app/start.sh && chmod +x /app/start.sh

# 设置启动命令
CMD ["/app/start.sh"]