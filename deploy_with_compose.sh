#!/bin/bash

# E-Plus 系统 Docker Compose 部署脚本
# 使用 Docker Hub 镜像部署

set -e

echo "================================"
echo "E-Plus 系统服务器部署"
echo "使用 Docker Hub 镜像"
echo "================================"

# 1. 创建必要的目录
echo "1. 创建数据目录..."
mkdir -p data
mkdir -p uploads

# 2. 停止并删除旧容器
echo "2. 停止旧容器..."
docker-compose -f docker-compose.production.yml down || true

# 3. 拉取最新镜像
echo "3. 拉取最新镜像..."
docker pull chris0987/eplus-system:latest

# 4. 启动服务
echo "4. 启动服务..."
docker-compose -f docker-compose.production.yml up -d

# 5. 等待服务启动
echo "5. 等待服务启动..."
sleep 10

# 6. 查看日志
echo "6. 查看启动日志..."
docker-compose -f docker-compose.production.yml logs --tail=50

# 7. 检查容器状态
echo ""
echo "================================"
echo "部署完成！"
echo "================================"
docker-compose -f docker-compose.production.yml ps

echo ""
echo "访问地址: http://服务器IP:5500"
echo ""
echo "查看实时日志: docker-compose -f docker-compose.production.yml logs -f"
echo "停止服务: docker-compose -f docker-compose.production.yml down"
echo "重启服务: docker-compose -f docker-compose.production.yml restart"







