#!/bin/bash

# E-Plus Docker 运行命令
# 优化版本 - 包含更好的配置和错误处理

echo "🚀 启动 E-Plus 系统..."

# 检查Docker镜像是否存在
if ! docker images | grep -q "henryz123/e-plus2.1:4.8.25"; then
    echo "❌ 镜像不存在，请先构建镜像："
    echo "docker build -t henryz123/e-plus2.1:4.8.25 ."
    exit 1
fi

# 检查容器是否已存在
if docker ps -a | grep -q "e-plus"; then
    echo "⚠️  容器已存在，正在停止并删除..."
    docker stop e-plus
    docker rm e-plus
fi

# 创建数据卷（如果不存在）
if ! docker volume ls | grep -q "eplus-sys-storage"; then
    echo "📦 创建数据卷..."
    docker volume create eplus-sys-storage
fi

# 运行容器
echo "🔧 启动容器..."
docker run -d \
  --name e-plus \
  --restart unless-stopped \
  -p 5500:5000 \
  -v eplus-sys-storage:/app/data \
  -e FLASK_ENV=production \
  -e DATABASE_PATH=/app/data/eplus_system.db \
  -e PYTHONPATH=/app \
  -e TZ=Asia/Hong_Kong \
  -e FLASK_APP=app.py \
  --memory=2g \
  --cpus=1.0 \
  --health-cmd="curl -f http://localhost:5000/ || exit 1" \
  --health-interval=30s \
  --health-timeout=10s \
  --health-retries=3 \
  henryz123/e-plus2.1:4.8.25

# 检查容器是否成功启动
if [ $? -eq 0 ]; then
    echo "✅ 容器启动成功！"
    echo "📊 容器状态："
    docker ps --filter name=e-plus --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
    
    echo ""
    echo "🌐 访问地址："
    echo "   http://localhost:5500"
    echo "   http://your-server-ip:5500"
    
    echo ""
    echo "📋 有用的命令："
    echo "   查看日志: docker logs -f e-plus"
    echo "   进入容器: docker exec -it e-plus bash"
    echo "   停止容器: docker stop e-plus"
    echo "   重启容器: docker restart e-plus"
    
else
    echo "❌ 容器启动失败！"
    echo "📋 查看错误日志："
    docker logs e-plus
fi 