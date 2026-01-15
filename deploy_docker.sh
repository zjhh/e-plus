#!/bin/bash

# E-Plus系统Docker部署脚本
echo "🚀 开始部署E-Plus系统..."

# 检查Docker是否安装
if ! command -v docker &> /dev/null; then
    echo "❌ Docker未安装，请先安装Docker"
    exit 1
fi

# 检查Docker Compose是否安装
if ! command -v docker-compose &> /dev/null; then
    echo "❌ Docker Compose未安装，请先安装Docker Compose"
    exit 1
   
# 创建必要的目录
echo "📁 创建数据目录..."
mkdir -p data uploads

# 检查数据库文件是否存在
if [ ! -f "data/eplus_system.db" ]; then、
    echo "⚠️ 数据库文件不存在，将使用空数据库启动"
    # 创建空的数据库文件
    touch data/eplus_system.db
fi

# 设置文件权限
echo "🔒 设置文件权限..."
chmod 755 data uploads
chmod 644 data/eplus_system.db 2>/dev/null || true

# 构建Docker镜像
echo "🔨 构建Docker镜像..."
docker-compose build

if [ $? -eq 0 ]; then
    echo "✅ Docker镜像构建成功"
else
    echo "❌ Docker镜像构建失败"
    exit 1
fi

# 启动服务
echo "🚀 启动E-Plus系统..."
docker-compose up -d

if [ $? -eq 0 ]; then
    echo "✅ E-Plus系统启动成功"
    echo ""
    echo "📊 部署信息:"
    echo "   - 应用地址: http://localhost:5500"
    echo "   - 容器名称: eplus-app"
    echo "   - 数据目录: ./data"
    echo "   - 上传目录: ./uploads"
    echo ""
    echo "🔧 常用命令:"
    echo "   - 查看日志: docker-compose logs -f"
    echo "   - 停止服务: docker-compose down"
    echo "   - 重启服务: docker-compose restart"
    echo "   - 进入容器: docker-compose exec eplus-app bash"
    echo ""
    echo "⏳ 等待服务启动..."
    sleep 10
    
    # 检查服务状态
    if curl -f http://localhost:5500/ > /dev/null 2>&1; then
        echo "✅ 服务已就绪，可以访问 http://localhost:5500"
    else
        echo "⚠️ 服务启动中，请稍后访问 http://localhost:5500"
        echo "   查看启动状态: docker-compose logs -f"
    fi
else
    echo "❌ E-Plus系统启动失败"
    exit 1
fi
