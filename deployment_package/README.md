# 部署包说明

## 📦 部署内容
- ✅ Docker镜像已构建：`chris0987/eplus-system:latest`
- ✅ 镜像已推送到Docker Hub
- ✅ 部署脚本已准备完成

## 🚀 部署步骤

### 1. SSH登录服务器
```bash
ssh root@8.210.93.236
```

### 2. 执行部署脚本
```bash
# 给脚本执行权限
chmod +x server_deploy_commands.sh

# 执行部署
./server_deploy_commands.sh
```

### 或者手动执行命令
```bash
# 拉取镜像
docker pull chris0987/eplus-system:latest

# 停止旧容器
docker stop eplus-app 2>/dev/null || true
docker rm eplus-app 2>/dev/null || true

# 启动新容器
docker run -d --name eplus-app \
  -p 5500:5500 \
  -v /root/eplus/data:/app/data \
  -v /root/eplus/uploads:/app/uploads \
  --restart unless-stopped \
  chris0987/eplus-system:latest

# 验证部署
docker ps | grep eplus-app
```

### 3. 访问应用
- URL: http://8.210.93.236:5500

## 📋 配置文件说明
- `server_deploy_commands.sh` - 自动部署脚本
- `DEPLOYMENT_GUIDE.md` - 详细部署指南
- `DEPLOYMENT_SUMMARY.md` - 部署总结

## 🔧 故障排查
```bash
# 查看容器状态
docker ps

# 查看容器日志
docker logs eplus-app

# 重启容器
docker restart eplus-app

# 进入容器
docker exec -it eplus-app /bin/bash
```

## 📞 支持
如有问题，请检查：
1. 服务器防火墙是否开放5500端口
2. Docker服务是否正常运行
3. 磁盘空间是否充足