#!/bin/bash

# 修正后的Docker运行命令
docker run -d \
--name e-plus \
--restart unless-stopped \
-p 5500:5500 \
-v eplus-sys-storage:/app/data \
-e FLASK_ENV=production \
-e DATABASE_PATH=/app/data/eplus_system.db \
-e PYTHONPATH=/app \
-e TZ=Asia/Shanghai \
henryz123/e-plus2.1:3.7.25

# 注意：
# 1. 卷挂载改为：-v eplus-sys-storage:/app/data (匹配DATABASE_PATH)
# 2. 移除了gunicorn命令，使用Dockerfile中的CMD
# 3. 添加了时区设置 