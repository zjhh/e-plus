#!/bin/bash

echo "🚀 开始部署权限修复到服务器 8.210.93.236..."

# 服务器信息
SERVER="root@8.210.93.236"
CONTAINER_ID="24a65b503f93"

echo ""
echo "📦 步骤 1: 构建 Docker 镜像..."
docker build -t chris0987/eplus-system:latest .

if [ $? -ne 0 ]; then
    echo "❌ 镜像构建失败"
    exit 1
fi

echo ""
echo "📤 步骤 2: 推送镜像到 Docker Hub..."
docker push chris0987/eplus-system:latest

if [ $? -ne 0 ]; then
    echo "❌ 镜像推送失败"
    exit 1
fi

echo ""
echo "🚀 步骤 3: 在服务器上更新..."
ssh $SERVER << 'ENDSSH'
echo "拉取最新镜像..."
docker pull chris0987/eplus-system:latest

echo ""
echo "停止并删除旧容器..."
docker stop 24a65b503f93
docker rm 24a65b503f93

echo ""
echo "启动新容器..."
docker run -d \
    --name eplus-app \
    -p 5500:5500 \
    -v /root/eplus/data:/app/data \
    -v /root/eplus/uploads:/app/uploads \
    --restart unless-stopped \
    chris0987/eplus-system:latest

echo ""
echo "等待容器启动..."
sleep 5

echo ""
echo "查看容器状态..."
docker ps | grep eplus

echo ""
echo "查看启动日志（包含数据库迁移信息）..."
docker logs --tail 30 $(docker ps -q --filter "ancestor=chris0987/eplus-system:latest")

echo ""
echo "检查权限是否添加成功..."
docker exec $(docker ps -q --filter "ancestor=chris0987/eplus-system:latest") python3 -c "
import sqlite3
conn = sqlite3.connect('/app/data/eplus_system.db')
c = conn.cursor()
c.execute('SELECT COUNT(*) FROM permissions WHERE name LIKE \"store.%\"')
store_count = c.fetchone()[0]
c.execute('SELECT COUNT(*) FROM permissions WHERE name LIKE \"%.import\"')
import_count = c.fetchone()[0]
print(f'✅ store 权限数量: {store_count}')
print(f'✅ import 权限数量: {import_count}')
conn.close()
"

echo ""
echo "检查 stores 表结构..."
docker exec $(docker ps -q --filter "ancestor=chris0987/eplus-system:latest") python3 -c "
import sqlite3
conn = sqlite3.connect('/app/data/eplus_system.db')
c = conn.cursor()
c.execute('PRAGMA table_info(stores)')
cols = [col[1] for col in c.fetchall()]
print('✅ stores 表字段:', ', '.join(cols))
print('✅ fax 字段存在:', 'fax' in cols)
print('✅ email 字段存在:', 'email' in cols)
conn.close()
"

ENDSSH

if [ $? -eq 0 ]; then
    echo ""
    echo "✅ 部署成功！"
    echo ""
    echo "📋 接下来："
    echo "1. 访问 http://8.210.93.236:5500"
    echo "2. 用 muselabs 账号登录"
    echo "3. 测试分店管理和CSV导入功能"
    echo ""
else
    echo "❌ 部署失败"
    exit 1
fi











