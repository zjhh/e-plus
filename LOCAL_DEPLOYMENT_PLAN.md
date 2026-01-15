# 本地部署计划 - 从本地到服务器

## 🎯 目标
将本地的 `chris0987/eplus-system:latest` 镜像部署到服务器 8.210.93.236

## 🚫 当前限制
- 本地环境无法直接SSH到服务器
- 需要从本地执行部署操作

## ✅ 已完成的工作

### 1. 镜像准备
- ✅ 镜像构建完成：`chris0987/eplus-system:latest`
- ✅ 镜像已推送到Docker Hub
- ✅ 镜像大小：2.66GB

### 2. 部署文件准备
- ✅ `server_deploy_commands.sh` - 服务器端部署脚本
- ✅ `DEPLOYMENT_GUIDE.md` - 详细部署指南
- ✅ `DEPLOYMENT_SUMMARY.md` - 部署总结

## 🚀 实际可行的部署方案

### 方案一：手动部署（推荐）

1. **在本地完成推送**（已完成）
   ```bash
   docker push chris0987/eplus-system:latest
   ```

2. **手动SSH到服务器执行部署**
   
   需要您在服务器上执行以下命令：
   ```bash
   # SSH登录服务器
   ssh root@8.210.93.236
   
   # 在服务器上执行部署脚本
   wget -O deploy.sh https://raw.githubusercontent.com/chris0987/eplus-system/main/server_deploy_commands.sh
   chmod +x deploy.sh
   ./deploy.sh
   ```

### 方案二：分步骤部署

**步骤1：本地准备**
```bash
# 确保镜像已推送
docker push chris0987/eplus-system:latest
```

**步骤2：服务器端执行**
```bash
# 登录服务器后执行
docker pull chris0987/eplus-system:latest
docker stop eplus-app 2>/dev/null || true
docker rm eplus-app 2>/dev/null || true
docker run -d --name eplus-app -p 5500:5500 -v /root/eplus/data:/app/data -v /root/eplus/uploads:/app/uploads --restart unless-stopped chris0987/eplus-system:latest
```

### 方案三：使用部署包（已完成）

已创建完整的部署包，位于 `deployment_package/` 目录，包含：

1. **部署脚本** (`server_deploy_commands.sh`)
   - 自动拉取镜像
   - 停止并删除旧容器
   - 启动新容器
   - 验证部署状态

2. **部署文档**
   - `README.md` - 快速部署指南
   - `DEPLOYMENT_GUIDE.md` - 详细部署说明
   - `DEPLOYMENT_SUMMARY.md` - 部署总结

**使用方法：**

1. **上传部署包到服务器**
   ```bash
   # 使用 scp 上传整个部署包目录
   scp -r deployment_package root@8.210.93.236:/root/
   ```

2. **SSH登录服务器并执行部署**
   ```bash
   ssh root@8.210.93.236
   cd /root/deployment_package
   chmod +x server_deploy_commands.sh
   ./server_deploy_commands.sh
   ```

3. **或者直接使用部署脚本**
   ```bash
   # 在服务器上直接下载并执行
   wget -O deploy.sh https://raw.githubusercontent.com/chris0987/eplus-system/main/deployment_package/server_deploy_commands.sh
   chmod +x deploy.sh
   ./deploy.sh
   ```

## 📋 部署包内容

```
deployment_package/
├── README.md                    # 快速部署指南
├── DEPLOYMENT_GUIDE.md          # 详细部署指南
├── DEPLOYMENT_SUMMARY.md        # 部署总结
└── server_deploy_commands.sh    # 自动部署脚本
```

## ✅ 验证部署

部署完成后，请验证：

1. **检查容器状态**
   ```bash
   docker ps | grep eplus-app
   ```

2. **查看容器日志**
   ```bash
   docker logs --tail 50 eplus-app
   ```

3. **访问应用**
   - URL: http://8.210.93.236:5500
   - 应该能看到登录页面

4. **检查端口监听**
   ```bash
   netstat -tlnp | grep 5500
   ```

## 🔧 故障排查

如果部署遇到问题：

1. **容器无法启动**
   ```bash
   docker logs eplus-app
   docker inspect eplus-app
   ```

2. **端口被占用**
   ```bash
   # 检查端口占用
   netstat -tlnp | grep 5500
   # 或修改端口映射
   docker run -d --name eplus-app -p 5501:5500 ...
   ```

3. **数据卷权限问题**
   ```bash
   # 确保目录存在并有正确权限
   mkdir -p /root/eplus/data /root/eplus/uploads
   chmod -R 755 /root/eplus
   ```

4. **磁盘空间不足**
   ```bash
   df -h
   docker system df
   ```

## 📝 注意事项

1. **首次部署前准备**
   - 确保服务器已安装 Docker
   - 确保防火墙开放 5500 端口
   - 确保有足够的磁盘空间（至少 5GB）

2. **数据备份**
   - 如果服务器上已有旧版本，建议先备份数据：
   ```bash
   cp -r /root/eplus/data /root/eplus/data.backup
   ```

3. **环境变量**
   - 生产环境建议设置 `SECRET_KEY` 环境变量
   - 可以通过 `-e` 参数传递给容器：
   ```bash
   docker run -d --name eplus-app \
     -e SECRET_KEY=your-secret-key-here \
     -p 5500:5500 \
     ...
   ```

## 🎯 下一步

部署完成后，建议：

1. 测试所有主要功能
2. 配置定期备份
3. 设置监控和日志收集
4. 配置域名和SSL证书（如需要）