#!/bin/bash

# Linux服务器部署脚本 - 从Docker Hub拉取镜像并部署

set -e  # 遇到错误时退出

echo "🚀 开始在Linux服务器上部署E-Plus系统..."

# 检查参数
if [ $# -ne 1 ]; then
    echo "使用方法: $0 <docker-hub-username>"
    echo "例如: $0 myusername"
    exit 1
fi

DOCKER_USERNAME=$1
IMAGE_NAME="$DOCKER_USERNAME/eplus-system:latest"

echo "📦 镜像名称: $IMAGE_NAME"

# 检查Docker是否安装
if ! command -v docker &> /dev/null; then
    echo "❌ Docker未安装，请先安装Docker"
    exit 1
fi

# 检查Docker Compose是否安装
if ! command -v docker-compose &> /dev/null; then
    echo "❌ Docker Compose未安装，请先安装Docker Compose"
    exit 1
fi

# 创建项目目录
PROJECT_DIR="/opt/eplus-system"
echo "📁 创建项目目录: $PROJECT_DIR"
sudo mkdir -p $PROJECT_DIR
sudo chown $USER:$USER $PROJECT_DIR
cd $PROJECT_DIR

# 创建必要的目录
mkdir -p data uploads

# 备份现有数据库（如果存在）
if [ -f "data/eplus_system.db" ]; then
    echo "📦 备份现有数据库..."
    cp data/eplus_system.db "data/eplus_system_backup_$(date +%Y%m%d_%H%M%S).db"
    echo "✅ 数据库备份完成"
fi

# 停止现有容器
echo "🛑 停止现有容器..."
docker-compose -f docker-compose.production.yml down || true

# 拉取最新镜像
echo "⬇️ 拉取最新镜像: $IMAGE_NAME"
docker pull $IMAGE_NAME

# 更新docker-compose.yml文件中的镜像名称
echo "📝 更新docker-compose配置..."
sed "s|your-username/eplus-system:latest|$IMAGE_NAME|g" docker-compose.production.yml > docker-compose.yml

# 启动容器
echo "🚀 启动容器..."
docker-compose up -d

# 等待容器启动
echo "⏳ 等待容器启动..."
sleep 15

# 检查容器状态
if ! docker-compose ps | grep -q "Up"; then
    echo "❌ 容器启动失败"
    echo "查看日志:"
    docker-compose logs
    exit 1
fi

echo "✅ 容器启动成功"

# 执行数据库迁移
echo "🗄️ 执行数据库迁移..."
docker-compose exec -T eplus-app python3 docker_migrate.py

# 验证迁移结果
echo "🔍 验证迁移结果..."
docker-compose exec -T eplus-app python3 test_appointment_category.py

# 获取服务器IP
SERVER_IP=$(curl -s ifconfig.me || echo "your-server-ip")

echo ""
echo "🎉 部署完成!"
echo ""
echo "📋 部署信息:"
echo "   - 应用URL: http://$SERVER_IP:5000"
echo "   - 容器名称: eplus-system"
echo "   - 项目目录: $PROJECT_DIR"
echo "   - 数据库已迁移，包含预约类别功能"
echo ""
echo "🔧 新功能:"
echo "   - 新增预约时可选择预约类别 (報告/第一次/診所套票)"
echo "   - 预约记录表格显示不同颜色的类别标识"
echo "   - 编辑预约时可修改预约类别"
echo ""
echo "📝 管理命令:"
echo "   - 查看日志: docker-compose logs -f"
echo "   - 重启服务: docker-compose restart"
echo "   - 停止服务: docker-compose down"
echo "   - 进入容器: docker-compose exec eplus-app bash"
echo ""
echo "📦 数据备份保存在: data/eplus_system_backup_*.db"