# Docker 部署更新说明 - 修复大型CSV导入问题

## 🎯 问题描述
导入大型CSV文件时出现 `ERR_CONNECTION_CLOSED` 错误

## ✅ 已修复的问题

### 1. 使用生产级WSGI服务器（Gunicorn）
- ❌ 旧配置：使用 Flask 开发服务器（`python app.py`）
- ✅ 新配置：使用 Gunicorn（`gunicorn -c gunicorn_docker.py app:app`）

### 2. 超时时间优化
- ❌ 旧配置：默认30秒超时
- ✅ 新配置：1800秒（30分钟）超时

### 3. 上传文件大小限制
- ❌ 旧配置：10MB (`MAX_CONTENT_LENGTH=10485760`)
- ✅ 新配置：1000MB (`MAX_CONTENT_LENGTH=1048576000`)

### 4. 健康检查优化
- ✅ 间隔时间：从30秒增加到60秒
- ✅ 超时时间：从10秒增加到30秒

## 📋 更新的文件

1. **app/Dockerfile** - 安装并配置Gunicorn
2. **app/gunicorn_docker.py** - Gunicorn配置文件（新增）
3. **app/docker-compose.yml** - 生产环境配置
4. **app/docker-compose.production.yml** - 生产环境配置
5. **app/app.py** - 数据库和批量处理优化

## 🚀 如何更新部署

### 方式一：重新构建镜像（推荐）

```bash
# 1. 进入应用目录
cd app

# 2. 停止现有容器
docker-compose down

# 3. 重新构建镜像
docker-compose build --no-cache

# 4. 启动新容器
docker-compose up -d

# 5. 查看日志
docker-compose logs -f
```

### 方式二：直接拉取新镜像（如果已推送到仓库）

```bash
# 1. 停止现有容器
cd app
docker-compose down

# 2. 拉取最新镜像
docker-compose pull

# 3. 启动容器
docker-compose up -d

# 4. 查看日志
docker-compose logs -f
```

### 方式三：更新配置文件（快速测试）

如果只是想快速测试配置变更：

```bash
# 1. 停止容器
docker-compose down

# 2. 修改环境变量
docker-compose up -d

# 3. 查看日志
docker-compose logs -f
```

## 📊 验证更新

### 1. 检查容器状态
```bash
docker ps | grep e-plus
```

应该看到类似输出：
```
CONTAINER ID   IMAGE                              STATUS         PORTS
xxxxx          chris0987/eplus-system:latest      Up 2 minutes   0.0.0.0:5500->5500/tcp
```

### 2. 检查日志中的Gunicorn启动信息
```bash
docker-compose logs | grep -A 10 "E-Plus 系统启动中"
```

应该看到类似输出：
```
============================================================
🚀 E-Plus 系统启动中...
============================================================
📊 Workers: 2
⏱️ Request Timeout: 1800秒 (30分钟)
🔗 Bind: 0.0.0.0:5500
📝 Log Level: info
============================================================
✅ Gunicorn 已就绪，开始接受请求
```

### 3. 测试CSV导入

导入测试文件并观察日志：
```bash
# 实时查看日志
docker-compose logs -f app
```

应该看到进度输出：
```
📄 CSV文件大小: XX.XX MB
📊 開始處理CSV文件...
⏳ 進度: 已處理 50 行，成功 48 條，失敗 2 條
✅ 批量提交完成: 已處理 100 條記錄，成功 96 條，失敗 4 條
🎉 最終提交完成!
📊 導入完成統計: 總共處理 1000 行，成功 980 條，失敗 20 條
```

## 🔧 配置参数说明

### Gunicorn 配置（gunicorn_docker.py）

| 参数 | 值 | 说明 |
|------|-----|------|
| `workers` | 2-4 | Worker进程数（生产环境建议4个） |
| `timeout` | 1800秒 | 请求超时时间（30分钟） |
| `graceful_timeout` | 1800秒 | 优雅关闭超时 |
| `keepalive` | 5秒 | Keep-Alive连接超时 |
| `max_requests` | 2000 | 每个worker处理请求数后重启 |

### 环境变量

| 变量名 | 开发环境 | 生产环境 | 说明 |
|--------|---------|---------|------|
| `MAX_CONTENT_LENGTH` | 1048576000 | 1048576000 | 1000MB上传限制 |
| `GUNICORN_WORKERS` | 2 | 4 | Worker进程数 |
| `GUNICORN_LOG_LEVEL` | info | info | 日志级别 |

## 🎯 性能优化建议

### 1. Docker资源限制

在 docker-compose.yml 中添加资源限制：

```yaml
services:
  app:
    # ... 其他配置 ...
    deploy:
      resources:
        limits:
          cpus: '2.0'      # 最多使用2个CPU核心
          memory: 2G       # 最多使用2GB内存
        reservations:
          cpus: '0.5'      # 至少保留0.5个CPU核心
          memory: 512M     # 至少保留512MB内存
```

### 2. 数据库卷优化

确保数据库使用命名卷而不是绑定挂载：
```yaml
volumes:
  eplus-sys-storage:
    driver: local
    driver_opts:
      type: none
      o: bind
      device: /var/lib/docker/volumes/eplus-data
```

### 3. Nginx反向代理（如果使用）

如果在Docker前面使用Nginx，需要配置：

```nginx
location / {
    proxy_pass http://localhost:5500;
    proxy_read_timeout 1800s;
    proxy_send_timeout 1800s;
    proxy_connect_timeout 60s;
    client_max_body_size 1000M;
    client_body_timeout 1800s;
    proxy_buffering off;
}
```

## 🐛 故障排除

### 问题1：容器启动失败

```bash
# 查看详细日志
docker-compose logs app

# 检查配置文件
docker-compose config
```

### 问题2：仍然超时

```bash
# 检查Gunicorn是否正常运行
docker-compose exec app ps aux | grep gunicorn

# 应该看到主进程和worker进程
# root  1  gunicorn: master [app:app]
# root  X  gunicorn: worker [app:app]
```

### 问题3：导入卡住不动

```bash
# 进入容器检查
docker-compose exec app bash

# 查看数据库连接
ps aux | grep python

# 查看磁盘空间
df -h
```

## 📝 回滚方法

如果更新后出现问题，可以快速回滚：

```bash
# 1. 停止容器
docker-compose down

# 2. 使用旧镜像
docker-compose pull chris0987/eplus-system:previous

# 3. 修改 docker-compose.yml，指定旧版本
# image: chris0987/eplus-system:previous

# 4. 启动
docker-compose up -d
```

## ✨ 预期效果

更新后，您应该能够：

- ✅ 导入大型CSV文件（>100MB）
- ✅ 看到实时处理进度
- ✅ 批量提交避免超时
- ✅ 详细的错误日志
- ✅ 稳定的长时间运行

## 📞 支持

如有问题，请检查：
1. Docker容器日志：`docker-compose logs -f`
2. 应用输出：批量提交进度信息
3. 系统资源：`docker stats`
4. 数据库文件：`docker-compose exec app ls -lh /app/data/`

