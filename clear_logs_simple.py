import sqlite3

conn = sqlite3.connect('eplus_system.db')
cursor = conn.cursor()

cursor.execute('SELECT COUNT(*) FROM operation_logs')
count = cursor.fetchone()[0]
print(f"當前記錄數: {count}")

cursor.execute('DELETE FROM operation_logs')
cursor.execute('DELETE FROM sqlite_sequence WHERE name="operation_logs"')
conn.commit()

cursor.execute('SELECT COUNT(*) FROM operation_logs')
new_count = cursor.fetchone()[0]
print(f"清空後記錄數: {new_count}")

conn.close()
print("完成") 