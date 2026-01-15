import sqlite3

conn = sqlite3.connect('eplus_system.db')
cursor = conn.cursor()
cursor.execute('SELECT id, staff_code, name_zh, name_en, position FROM staff WHERE id=1')
row = cursor.fetchone()
if row:
    print(f'id: {row[0]}, staff_code: {row[1]}, name_zh: {row[2]}, name_en: {row[3]}, position: {row[4]}')
else:
    print('查無 id=1 的員工資料')
conn.close() 