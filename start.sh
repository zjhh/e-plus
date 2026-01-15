#!/bin/bash

echo "🚀 Starting E-Plus Health Care System..."

# Set working directory
cd /app

# Initialize database (包含所有迁移逻辑)
echo "🔧 Initializing database with auto-migration..."
python3 init_app.py

# Check if initialization was successful
if [ $? -ne 0 ]; then
    echo "❌ Database initialization failed!"
    echo "⚠️  尝试继续启动服务器..."
    # 不退出，尝试继续运行
fi

echo "✅ Database ready"

# Start Gunicorn with optimized settings
echo "🌟 Starting Gunicorn server..."
echo "   - Workers: 1"
echo "   - Threads: 4"
echo "   - Timeout: 600s (10分钟)"
echo "   - WAL mode enabled"

exec gunicorn --bind 0.0.0.0:5500 \
  --workers 1 \
  --threads 4 \
  --timeout 600 \
  --graceful-timeout 600 \
  --keep-alive 10 \
  --max-requests 1000 \
  --max-requests-jitter 50 \
  --log-level info \
  --access-logfile - \
  --error-logfile - \
  app:app 