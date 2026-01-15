#!/bin/bash

# E-Plus系统部署脚本 - 适配现有配置 (端口5500) - 更新版

set -e  # 遇到错误时退出

echo "🚀 开始部署E-Plus系统 (端口5500)..."

# 镜像信息 (修正镜像名称)
IMAGE_NAME="henryz123/e-plus2.1:6.8.25_appointment_cat"

echo "📦 使用镜像: $IMAGE_NAME"

# 停止并删除现有容器
echo "🛑 停止现有容器..."
docker stop e-plus || true
docker rm e-plus || true

# 创建Docker卷 (如果不存在)
echo "📁 确保Docker卷存在..."
docker volume create eplus-sys-storage || true

# 备份现有数据库
echo "📦 备份现有数据库..."
BACKUP_DIR="/tmp/eplus-backup-$(date +%Y%m%d_%H%M%S)"
mkdir -p $BACKUP_DIR

# 从卷中复制数据库文件进行备份
docker run --rm -v eplus-sys-storage:/data -v $BACKUP_DIR:/backup alpine cp -r /data /backup/ 2>/dev/null || echo "没有找到现有数据库文件"

# 启动新容器
echo "🚀 启动新容器..."
docker run -d \
  --name e-plus \
  --restart unless-stopped \
  -p 5500:5500 \
  -v eplus-sys-storage:/app/data \
  -e FLASK_ENV=production \
  -e DATABASE_PATH=/app/data/eplus_system.db \
  -e PYTHONPATH=/app \
  -e TZ=Asia/Hong_Kong \
  $IMAGE_NAME

# 等待容器启动
echo "⏳ 等待容器启动..."
sleep 15

# 检查容器状态
if ! docker ps | grep -q "e-plus"; then
    echo "❌ 容器启动失败"
    echo "查看日志:"
    docker logs e-plus
    exit 1
fi

echo "✅ 容器启动成功"

# 执行数据库迁移
echo "🗄️ 执行数据库迁移..."
docker exec e-plus python3 -c "
import sqlite3
import os
import sys

DATABASE_PATH = 'data/eplus_system.db'

try:
    if not os.path.exists(DATABASE_PATH):
        print('⚠️ 数据库文件不存在，将在首次使用时创建')
        sys.exit(0)
        
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    print('🔍 检查数据库中的预约类别字段...')
    
    # 检查appointments表是否存在
    cursor.execute(\"SELECT name FROM sqlite_master WHERE type='table' AND name='appointments'\")
    if not cursor.fetchone():
        print('⚠️ appointments表不存在，将在首次使用时创建')
        conn.close()
        sys.exit(0)
    
    cursor.execute('PRAGMA table_info(appointments)')
    columns = [column[1] for column in cursor.fetchall()]
    
    if 'appointment_category' not in columns:
        print('正在添加appointment_category字段...')
        cursor.execute('ALTER TABLE appointments ADD COLUMN appointment_category TEXT DEFAULT \"報告\"')
        conn.commit()
        print('✅ appointment_category字段添加成功')
    else:
        print('✅ appointment_category字段已存在')
    
    print('正在更新现有预约记录的预约类别...')
    cursor.execute('UPDATE appointments SET appointment_category = \"報告\" WHERE appointment_category IS NULL OR appointment_category = \"\"')
    updated_count = cursor.rowcount
    conn.commit()
    
    if updated_count > 0:
        print(f'✅ 已更新 {updated_count} 条预约记录的预约类别为默认值\"報告\"')
    else:
        print('✅ 所有预约记录都已有预约类别')
    
    cursor.execute('SELECT COUNT(*) FROM appointments')
    total_count = cursor.fetchone()[0]
    cursor.execute('SELECT COUNT(*) FROM appointments WHERE appointment_category IS NOT NULL AND appointment_category != \"\"')
    category_count = cursor.fetchone()[0]
    
    print(f'📊 统计信息:')
    print(f'   - 总预约记录数: {total_count}')
    print(f'   - 有预约类别的记录数: {category_count}')
    
    conn.close()
    print('✅ 数据库迁移完成')
    
except Exception as e:
    print(f'❌ 数据库迁移失败: {e}')
    import traceback
    traceback.print_exc()
"

# 获取服务器IP
SERVER_IP=$(curl -s ifconfig.me 2>/dev/null || curl -s ipinfo.io/ip 2>/dev/null || hostname -I | awk '{print $1}' || echo "your-server-ip")

echo ""
echo "🎉 部署完成!"
echo ""
echo "📋 部署信息:"
echo "   - 应用URL: http://$SERVER_IP:5500"
echo "   - 容器名称: e-plus"
echo "   - 端口: 5500 (外部) -> 5500 (容器内部)"
echo "   - 镜像: $IMAGE_NAME"
echo "   - 数据卷: eplus-sys-storage"
echo ""
echo "🔧 新功能 - 预约类别:"
echo "   - 新增预约时可选择预约类别 (報告/第一次/診所套票)"
echo "   - 预约记录表格显示不同颜色的类别标识"
echo "   - 编辑预约时可修改预约类别"
echo ""
echo "📝 管理命令:"
echo "   - 查看日志: docker logs -f e-plus"
echo "   - 重启容器: docker restart e-plus"
echo "   - 停止容器: docker stop e-plus"
echo "   - 进入容器: docker exec -it e-plus bash"
echo "   - 查看容器状态: docker ps | grep e-plus"
echo ""
echo "📦 数据备份保存在: $BACKUP_DIR"
echo "💡 提示: 如需恢复数据，请联系管理员"