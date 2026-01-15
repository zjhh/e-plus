# 部署指南 - Docker Hub 推送到服务器

## 当前状态
✅ Docker镜像已构建完成：`chris0987/eplus-system:latest`  
✅ 镜像已推送到Docker Hub  
📋 准备部署到服务器：8.210.93.236

## 部署步骤

### 1. 服务器登录
```bash
ssh root@8.210.93.236
```

### 2. 拉取最新镜像
```bash
docker pull chris0987/eplus-system:latest
```

### 3. 停止现有容器（如果存在）
```bash
docker stop eplus-app
docker rm eplus-app
```

### 4. 启动新容器
```bash
docker run -d --name eplus-app \
  -p 5500:5500 \
  -v /root/eplus/data:/app/data \
  -v /root/eplus/uploads:/app/uploads \
  --restart unless-stopped \
  chris0987/eplus-system:latest
```

### 5. 验证部署
```bash
# 查看容器状态
docker ps | grep eplus-app

# 查看容器日志
docker logs --tail 20 eplus-app

# 检查端口监听
netstat -tlnp | grep 5500
```

### 6. 访问应用
应用应该可以通过以下地址访问：
- HTTP: http://8.210.93.236:5500

## 容器配置说明

- **端口映射**: 5500 (主机) → 5500 (容器)
- **数据卷**:
  - `/root/eplus/data` → `/app/data` (数据库文件)
  - `/root/eplus/uploads` → `/app/uploads` (上传文件)
- **重启策略**: `unless-stopped` (除非手动停止，否则总是重启)
- **环境变量**: 
  - `FLASK_APP=app.py`
  - `FLASK_ENV=production`
  - `DATABASE_PATH=/app/data/eplus_system.db`

## 故障排查

### 查看容器日志
```bash
docker logs eplus-app
```

### 进入容器
```bash
docker exec -it eplus-app /bin/bash
```

### 检查数据库
```bash
# 进入容器后
python -c "
import sqlite3
conn = sqlite3.connect('/app/data/eplus_system.db')
cursor = conn.cursor()
cursor.execute('SELECT COUNT(*) FROM members')
print(f'Members count: {cursor.fetchone()[0]}')
conn.close()
"
```

### 重启容器
```bash
docker restart eplus-app
```

## 镜像信息
- **仓库**: chris0987/eplus-system
- **标签**: latest
- **镜像ID**: 449686e42d64
- **大小**: 2.66GB
- **构建时间**: 约1小时前

## 注意事项
1. 确保服务器防火墙允许5500端口访问
2. 确保Docker服务正在运行
3. 确保有足够的磁盘空间
4. 数据卷路径需要提前在服务器上创建