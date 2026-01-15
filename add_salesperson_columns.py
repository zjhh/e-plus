import sqlite3

conn = sqlite3.connect('eplus_system.db')
cursor = conn.cursor()

# 檢查欄位是否已存在
cursor.execute("PRAGMA table_info(billing)")
columns = [col[1] for col in cursor.fetchall()]

if 'salesperson_id' not in columns:
    cursor.execute("ALTER TABLE billing ADD COLUMN salesperson_id INTEGER")
    print('已新增 salesperson_id 欄位')
else:
    print('salesperson_id 已存在')

if 'salesperson_name' not in columns:
    cursor.execute("ALTER TABLE billing ADD COLUMN salesperson_name TEXT")
    print('已新增 salesperson_name 欄位')
else:
    print('salesperson_name 已存在')

conn.commit()
conn.close() 