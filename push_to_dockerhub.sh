#!/bin/bash

# Docker Hub 推送脚本
echo "🚀 开始构建和推送 Docker 镜像..."

# 设置镜像信息
IMAGE_NAME="henryz123/e-plus2.1"
TAG="6.8.25_member_import_5500"

echo "📦 镜像名称: $IMAGE_NAME"
echo "🏷️ 标签: $TAG"

# 构建镜像
echo "🔨 构建 Docker 镜像..."
docker build -t $IMAGE_NAME:$TAG .

if [ $? -eq 0 ]; then
    echo "✅ 镜像构建成功"
    
    # 推送镜像
    echo "📤 推送到 Docker Hub..."
    docker push $IMAGE_NAME:$TAG
    
    if [ $? -eq 0 ]; then
        echo "✅ 镜像推送成功"
        echo ""
        echo "🎉 部署信息:"
        echo "   - 镜像: $IMAGE_NAME:$TAG"
        echo "   - 端口: 5500"
        echo "   - 新功能: 会员匯入功能、预约类别、姓名语言识别"
        echo ""
        echo "📋 部署命令:"
        echo "docker run -d \\"
        echo "  --name e-plus \\"
        echo "  --restart unless-stopped \\"
        echo "  -p 5500:5500 \\"
        echo "  -v eplus-sys-storage:/app/data \\"
        echo "  -e FLASK_ENV=production \\"
        echo "  -e DATABASE_PATH=/app/data/eplus_system.db \\"
        echo "  -e PYTHONPATH=/app \\"
        echo "  -e TZ=Asia/Hong_Kong \\"
        echo "  $IMAGE_NAME:$TAG"
    else
        echo "❌ 镜像推送失败"
        exit 1
    fi
else
    echo "❌ 镜像构建失败"
    exit 1
fi