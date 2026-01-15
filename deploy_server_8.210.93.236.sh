#!/bin/bash

# 部署到服务器 8.210.93.236 的脚本

echo "🚀 开始部署到服务器 8.210.93.236..."

# 设置镜像信息
IMAGE_NAME="chris0987/eplus-system"
TAG="latest"

echo "📦 镜像名称: $IMAGE_NAME"
echo "🏷️ 标签: $TAG"

# 推送到Docker Hub
echo "📤 推送到 Docker Hub..."
docker push $IMAGE_NAME:$TAG

if [ $? -eq 0 ]; then
    echo "✅ 镜像推送成功"
    
    # SSH到服务器进行部署
    echo "🚀 开始远程部署..."
    echo "请输入服务器密码进行部署:"
    
    ssh root@8.210.93.236 << EOF
        echo "拉取最新镜像..."
        docker pull $IMAGE_NAME:$TAG
        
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
            $IMAGE_NAME:$TAG
        
        echo "查看容器状态..."
        docker ps | grep eplus-app
        
        echo "查看容器日志..."
        docker logs --tail 20 eplus-app
EOF
    
    if [ $? -eq 0 ]; then
        echo "✅ 远程部署成功！"
        echo ""
        echo "🎉 部署完成！"
        echo "应用应该可以通过 http://8.210.93.236:5500 访问"
    else
        echo "❌ 远程部署失败"
        exit 1
    fi
else
    echo "❌ 镜像推送失败"
    exit 1
fi