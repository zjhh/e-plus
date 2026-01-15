#!/bin/bash

echo "🚀 开始部署 E-Plus 系统..."

# 检查是否在正确的目录
if [ ! -f "app.py" ]; then
    echo "❌ 错误: 请在项目根目录运行此脚本"
    exit 1
fi

# 检查数据库文件是否存在
if [ ! -f "data/eplus_system.db" ]; then
    echo "⚠️  警告: 数据库文件不存在，将创建新数据库"
    mkdir -p data
    touch data/eplus_system.db
fi

# 运行数据库优化
echo "📊 运行数据库优化..."
python optimize_database_performance.py

if [ $? -eq 0 ]; then
    echo "✅ 数据库优化完成"
else
    echo "❌ 数据库优化失败"
    exit 1
fi

# 检查Docker是否安装
if command -v docker &> /dev/null; then
    echo "🐳 使用Docker部署..."
    
    # 构建Docker镜像
    echo "🔨 构建Docker镜像..."
    docker build -t eplus-app .
    
    # 停止现有容器
    echo "🛑 停止现有容器..."
    docker-compose down
    
    # 启动新容器
    echo "🚀 启动新容器..."
    docker-compose up -d
    
    echo "✅ 部署完成！"
    echo "🌐 访问地址: http://localhost:5000"
    
else
    echo "🐍 使用Python直接部署..."
    
    # 检查Python依赖
    echo "📦 检查Python依赖..."
    pip install -r requirements.txt
    
    # 启动应用
    echo "🚀 启动应用..."
    python app.py
fi

echo "🎉 部署完成！" 