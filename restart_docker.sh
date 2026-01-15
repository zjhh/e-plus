#!/bin/bash

echo "重新啟動 E-Plus Docker 容器"
echo "=========================="

# 停止現有容器
echo "停止現有容器..."
docker-compose down

# 重新構建並啟動
echo "重新構建並啟動容器..."
docker-compose up --build -d

# 檢查容器狀態
echo "檢查容器狀態..."
docker-compose ps

echo "重啟完成！"
echo "請訪問 http://localhost:5500 查看系統" 