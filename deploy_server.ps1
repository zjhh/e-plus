# PowerShell 部署脚本

Write-Host "🚀 开始部署到服务器 8.210.93.236..." -ForegroundColor Green

# 设置镜像信息
$imageName = "chris0987/eplus-system"
$tag = "latest"

Write-Host "📦 镜像名称: $imageName" -ForegroundColor Cyan
Write-Host "🏷️ 标签: $tag" -ForegroundColor Cyan

# 推送到Docker Hub
Write-Host "📤 推送到 Docker Hub..." -ForegroundColor Yellow
docker push "$imageName`:$tag"

if ($LASTEXITCODE -eq 0) {
    Write-Host "✅ 镜像推送成功" -ForegroundColor Green
    
    # 创建部署命令
    $deployCommands = @"
# 拉取最新镜像
docker pull $imageName`:$tag

# 停止并删除现有容器
docker stop eplus-app 2>/dev/null
docker rm eplus-app 2>/dev/null

# 启动新容器
docker run -d --name eplus-app `
  -p 5500:5500 `
  -v /root/eplus/data:/app/data `
  -v /root/eplus/uploads:/app/uploads `
  --restart unless-stopped `
  $imageName`:$tag

# 查看容器状态
docker ps | grep eplus-app

# 查看容器日志
docker logs --tail 20 eplus-app
"@

    Write-Host "🚀 请在服务器上执行以下命令:" -ForegroundColor Yellow
    Write-Host "1. SSH登录服务器: ssh root@8.210.93.236" -ForegroundColor White
    Write-Host "2. 执行以下部署命令:" -ForegroundColor White
    Write-Host $deployCommands -ForegroundColor Cyan
    
    # 将命令保存到文件
    $deployCommands | Out-File -FilePath "server_deploy_commands.sh" -Encoding UTF8
    Write-Host "✅ 部署命令已保存到 server_deploy_commands.sh" -ForegroundColor Green
    
    Write-Host "🎉 镜像推送完成！" -ForegroundColor Green
    Write-Host "请手动SSH到服务器执行部署命令" -ForegroundColor Yellow
    Write-Host "应用应该可以通过 http://8.210.93.236:5500 访问" -ForegroundColor Cyan
} else {
    Write-Host "❌ 镜像推送失败" -ForegroundColor Red
    exit 1
}

Write-Host "按任意键退出..."
$null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")