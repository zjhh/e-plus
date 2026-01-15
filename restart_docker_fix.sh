#!/bin/bash

echo "🔧 开始修复E-Plus系统..."

# 检查Docker是否运行
if ! docker info > /dev/null 2>&1; then
    echo "❌ Docker未运行，请先启动Docker"
    exit 1
fi

# 停止现有容器
echo "🛑 停止现有容器..."
docker-compose down

# 等待容器完全停止
sleep 5

# 清理可能的锁定文件
echo "🧹 清理数据库锁定文件..."
if [ -f "data/eplus_system.db-wal" ]; then
    echo "📄 删除WAL文件..."
    rm -f data/eplus_system.db-wal
fi

if [ -f "data/eplus_system.db-shm" ]; then
    echo "📄 删除SHM文件..."
    rm -f data/eplus_system.db-shm
fi

# 备份数据库
echo "💾 备份数据库..."
if [ -f "data/eplus_system.db" ]; then
    cp data/eplus_system.db data/eplus_system_backup_$(date +%Y%m%d_%H%M%S).db
    echo "✅ 数据库已备份"
fi

# 运行数据库修复脚本
echo "🔧 运行数据库修复脚本..."
docker run --rm -v $(pwd):/app -w /app python:3.9 python fix_database_locking.py

# 重新构建并启动容器
echo "🚀 重新构建并启动容器..."
docker-compose up --build -d

# 等待容器启动
echo "⏳ 等待容器启动..."
sleep 30

# 检查容器状态
echo "🔍 检查容器状态..."
docker-compose ps

# 检查日志
echo "📋 检查应用日志..."
docker-compose logs --tail=20

# 测试连接
echo "🌐 测试应用连接..."
if curl -f http://localhost:5500/ > /dev/null 2>&1; then
    echo "✅ 应用运行正常！"
    echo "🌍 访问地址: http://localhost:5500"
else
    echo "❌ 应用连接失败，请检查日志"
    docker-compose logs
fi

echo "✅ 修复完成！" 