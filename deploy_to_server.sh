#!/bin/bash

# 部署脚本 - 推送到Docker Hub并部署到服务器

echo "开始部署流程..."

# 构建Docker镜像
echo "构建Docker镜像..."
docker build -t chris0987/eplus-system:latest .

# 推送到Docker Hub
echo "推送到Docker Hub..."
docker push chris0987/eplus-system:latest

# 部署到服务器
echo "部署到服务器 8.210.93.236..."
ssh root@8.210.93.236 << 'EOF'
    echo "拉取最新镜像..."
    docker pull chris0987/eplus-system:latest
    
    echo "停止现有容器..."
    docker stop eplus-app 2>/dev/null || true
    
    echo "删除现有容器..."
    docker rm eplus-app 2>/dev/null || true
    
    echo "启动新容器..."
    docker run -d --name eplus-app \
        -p 5500:5500 \
        -v /root/eplus/data:/app/data \
        -v /root/eplus/uploads:/app/uploads \
        --restart unless-stopped \
        chris0987/eplus-system:latest
    
    echo "查看容器状态..."
    docker ps | grep eplus-app
EOF

echo "部署完成！"
echo "应用应该可以通过 http://8.210.93.236:5500 访问"