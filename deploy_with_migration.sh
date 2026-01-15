#!/bin/bash

# E-Plus 系统部署脚本 - 包含预约类别功能
# 适用于Linux服务器

set -e  # 遇到错误时退出

echo "🚀 开始部署 E-Plus 系统 (包含预约类别功能)..."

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

# 备份现有数据库（如果存在）
if [ -f "data/eplus_system.db" ]; then
    echo "📦 备份现有数据库..."
    cp data/eplus_system.db "data/eplus_system_backup_$(date +%Y%m%d_%H%M%S).db"
    echo "✅ 数据库备份完成"
fi

# 停止现有容器
echo "🛑 停止现有容器..."
docker-compose down || true

# 构建新镜像
echo "🔨 构建Docker镜像..."
docker-compose build --no-cache

# 启动容器
echo "🚀 启动容器..."
docker-compose up -d

# 等待容器启动
echo "⏳ 等待容器启动..."
sleep 10

# 检查容器状态
if ! docker-compose ps | grep -q "Up"; then
    echo "❌ 容器启动失败"
    docker-compose logs
    exit 1
fi

echo "✅ 容器启动成功"

# 执行数据库迁移
echo "🗄️ 执行数据库迁移..."
chmod +x migrate_appointment_category.sh
./migrate_appointment_category.sh

# 验证迁移结果
echo "🔍 验证迁移结果..."
docker-compose exec app python3 test_appointment_category.py

echo "🎉 部署完成!"
echo ""
echo "📋 部署信息:"
echo "   - 应用URL: http://your-server-ip:5000"
echo "   - 数据库已迁移，包含预约类别功能"
echo "   - 所有现有预约记录的类别已设置为'報告'"
echo ""
echo "🔧 新功能:"
echo "   - 新增预约时可选择预约类别 (報告/第一次/診所套票)"
echo "   - 预约记录表格显示不同颜色的类别标识"
echo "   - 编辑预约时可修改预约类别"
echo ""
echo "📝 注意事项:"
echo "   - 数据库备份保存在 data/ 目录"
echo "   - 如遇问题可回滚到备份文件"
echo "   - 建议定期备份数据库" 