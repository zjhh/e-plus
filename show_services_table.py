import sqlite3

DB_PATH = 'eplus_system.db'

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

# 插入一筆測試資料
cursor.execute('''
    INSERT INTO services (service_name, category, subcategory, price, duration_minutes, status)
    VALUES (?, ?, ?, ?, ?, ?)
''', ('測試服務', '主類A', '次類B', 100, 60, '使用中'))
conn.commit()

cursor.execute('SELECT id, service_name, category, subcategory FROM services')
rows = cursor.fetchall()

print('services 表部分資料:')
for row in rows:
    print(row)

conn.close() 