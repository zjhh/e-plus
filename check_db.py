import sqlite3
import os

# 检查可用的数据库文件
db_files = [f for f in os.listdir('.') if f.endswith('.db')]
print("找到的数据库文件:", db_files)

# 尝试连接每个数据库
for db_file in db_files:
    print(f"\n=== 检查 {db_file} ===")
    try:
        conn = sqlite3.connect(db_file)
        cursor = conn.cursor()
        
        # 获取所有表
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = cursor.fetchall()
        print("表列表:", [t[0] for t in tables])
        
        # 检查appointments表
        if 'appointments' in [t[0] for t in tables]:
            cursor.execute("SELECT COUNT(*) FROM appointments")
            count = cursor.fetchone()[0]
            print(f"appointments表记录数: {count}")
            
            if count > 0:
                cursor.execute("SELECT id, customer_name, status FROM appointments LIMIT 3")
                appointments = cursor.fetchall()
                print("前3条预约记录:")
                for appt in appointments:
                    print(f"  ID: {appt[0]}, 客户: {appt[1]}, 状态: {appt[2]}")
        
        conn.close()
    except Exception as e:
        print(f"错误: {e}")

# 检查应用配置
print(f"\n=== 检查应用配置 ===")
if os.path.exists('app.py'):
    with open('app.py', 'r', encoding='utf-8') as f:
        content = f.read()
        if 'DATABASE_PATH' in content:
            import re
            matches = re.findall(r'DATABASE_PATH\s*=\s*[\"\'](.*?)[\"\']', content)
            print("数据库路径配置:", matches)