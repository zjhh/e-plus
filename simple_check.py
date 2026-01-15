import sqlite3

conn = sqlite3.connect('eplus_system.db')
cursor = conn.cursor()

cursor.execute('SELECT COUNT(*) FROM operation_logs WHERE module = "appointment_records"')
count = cursor.fetchone()[0]

print(f"appointment_records 模組記錄數: {count}")

cursor.execute('SELECT COUNT(*) FROM operation_logs WHERE module = "appointment"')
count2 = cursor.fetchone()[0]

print(f"appointment 模組記錄數: {count2}")

conn.close() 