#!/bin/bash

# 部署到服务器 8.210.93.236 的命令脚本

echo "🚀 开始部署到服务器 8.210.93.236..."

# 设置镜像信息
IMAGE_NAME="chris0987/eplus-system"
TAG="latest"

echo "📦 镜像名称: $IMAGE_NAME"
echo "🏷️ 标签: $TAG"

# 拉取最新镜像
echo "拉取最新镜像..."
docker pull $IMAGE_NAME:$TAG

# 停止并删除现有容器
echo "停止现有容器..."
docker stop eplus-app 2>/dev/null || true

echo "删除现有容器..."
docker rm eplus-app 2>/dev/null || true

# 启动新容器
echo "启动新容器..."
docker run -d --name eplus-app \
  -p 5500:5500 \
  -v /root/eplus/data:/app/data \
  -v /root/eplus/uploads:/app/uploads \
  --restart unless-stopped \
  $IMAGE_NAME:$TAG

# 查看容器状态
echo "查看容器状态..."
docker ps | grep eplus-app

# 查看容器日志
echo "查看容器日志..."
docker logs --tail 20 eplus-app

echo "✅ 部署完成！"
echo "应用应该可以通过 http://8.210.93.236:5500 访问"