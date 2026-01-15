#!/bin/bash

# 快速服务器部署脚本 - 适用于已拉取镜像的情况

set -e  # 遇到错误时退出

echo "🚀 开始部署E-Plus系统 (使用已拉取的镜像)..."

# 镜像信息
IMAGE_NAME="henryz123/e-plus2.1:6.8.25_appointment_cat"

echo "📦 使用镜像: $IMAGE_NAME"

# 创建项目目录
PROJECT_DIR="/opt/eplus-system"
echo "📁 创建项目目录: $PROJECT_DIR"
mkdir -p $PROJECT_DIR
cd $PROJECT_DIR

# 创建必要的目录
mkdir -p data uploads

# 备份现有数据库（如果存在）
if [ -f "data/eplus_system.db" ]; then
    echo "📦 备份现有数据库..."
    cp data/eplus_system.db "data/eplus_system_backup_$(date +%Y%m%d_%H%M%S).db"
    echo "✅ 数据库备份完成"
fi

# 创建docker-compose.yml文件
echo "📝 创建docker-compose配置..."
cat > docker-compose.yml << EOF
version: '3.8'

services:
  eplus-app:
    image: $IMAGE_NAME
    container_name: eplus-system
    ports:
      - "5000:5000"
    volumes:
      - ./data:/app/data
      - ./uploads:/app/uploads
    environment:
      - FLASK_APP=app.py
      - FLASK_ENV=production
      - DATABASE_PATH=/app/data/eplus_system.db
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:5000/"] || exit 1
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 40s

volumes:
  eplus-data:
    driver: local
EOF

# 停止现有容器
echo "🛑 停止现有容器..."
docker-compose down || true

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

# 创建数据库迁移脚本并执行
echo "🗄️ 执行数据库迁移..."
cat > migrate_db.py << 'EOF'
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sqlite3
import os
import sys
from datetime import datetime

DATABASE_PATH = 'data/eplus_system.db'

def add_appointment_category_column():
    conn = None
    try:
        if not os.path.exists(DATABASE_PATH):
            print(f"❌ 数据库文件不存在: {DATABASE_PATH}")
            return False
            
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        print("🔍 检查数据库中的预约类别字段...")
        
        cursor.execute("PRAGMA table_info(appointments)")
        columns = [column[1] for column in cursor.fetchall()]
        
        if 'appointment_category' not in columns:
            print("正在添加appointment_category字段...")
            cursor.execute('ALTER TABLE appointments ADD COLUMN appointment_category TEXT DEFAULT "報告"')
            conn.commit()
            print("✅ appointment_category字段添加成功")
        else:
            print("✅ appointment_category字段已存在")
        
        print("正在更新现有预约记录的预约类别...")
        cursor.execute('UPDATE appointments SET appointment_category = "報告" WHERE appointment_category IS NULL')
        updated_count = cursor.rowcount
        conn.commit()
        print(f"✅ 已更新 {updated_count} 条预约记录的预约类别为默认值'報告'")
        
        cursor.execute('SELECT COUNT(*) FROM appointments')
        total_count = cursor.fetchone()[0]
        cursor.execute('SELECT COUNT(*) FROM appointments WHERE appointment_category IS NOT NULL')
        category_count = cursor.fetchone()[0]
        
        print(f"📊 统计信息:")
        print(f"   - 总预约记录数: {total_count}")
        print(f"   - 有预约类别的记录数: {category_count}")
        
        return True
        
    except Exception as e:
        print(f"❌ 错误: {e}")
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()

if __name__ == "__main__":
    print("开始执行数据库迁移...")
    print(f"时间: {datetime.now()}")
    
    if add_appointment_category_column():
        print("✅ 迁移执行成功")
        sys.exit(0)
    else:
        print("❌ 迁移执行失败")
        sys.exit(1)
EOF

# 执行数据库迁移
docker-compose exec -T eplus-app python3 -c "$(cat migrate_db.py)"

# 获取服务器IP
SERVER_IP=$(curl -s ifconfig.me 2>/dev/null || curl -s ipinfo.io/ip 2>/dev/null || echo "your-server-ip")

echo ""
echo "🎉 部署完成!"
echo ""
echo "📋 部署信息:"
echo "   - 应用URL: http://$SERVER_IP:5000"
echo "   - 容器名称: eplus-system"
echo "   - 项目目录: $PROJECT_DIR"
echo "   - 镜像: $IMAGE_NAME"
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

# 清理临时文件
rm -f migrate_db.py