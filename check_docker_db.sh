#!/bin/bash

echo "=== 检查Docker容器状态 ==="
docker ps | grep e-plus

echo -e "\n=== 检查Docker卷 ==="
docker volume ls | grep eplus-sys-storage

echo -e "\n=== 检查容器内数据库文件 ==="
docker exec e-plus ls -la /app/data/

echo -e "\n=== 检查容器内数据库内容 ==="
docker exec e-plus sqlite3 /app/data/eplus_system.db "SELECT COUNT(*) FROM appointments;"

echo -e "\n=== 检查今天的预约记录 ==="
docker exec e-plus sqlite3 /app/data/eplus_system.db "SELECT id, customer_name, appointment_date, appointment_time, status, store_id FROM appointments WHERE appointment_date = '$(date +%Y-%m-%d)' ORDER BY appointment_time;"

echo -e "\n=== 检查最近的预约记录 ==="
docker exec e-plus sqlite3 /app/data/eplus_system.db "SELECT id, customer_name, appointment_date, appointment_time, status, store_id, created_at FROM appointments ORDER BY created_at DESC LIMIT 5;"

echo -e "\n=== 检查tst1用户信息 ==="
docker exec e-plus sqlite3 /app/data/eplus_system.db "SELECT username, role, store_id FROM users WHERE username = 'tst1';"

echo -e "\n=== 检查容器时区 ==="
docker exec e-plus date

echo -e "\n=== 检查容器内应用日志 ==="
docker logs e-plus --tail 20 