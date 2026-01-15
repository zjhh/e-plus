import sqlite3

conn = sqlite3.connect('eplus_system.db')
cursor = conn.cursor()
cursor.execute('''SELECT a.id, a.staff_id, typeof(a.staff_id), s.id, typeof(s.id), s.name_zh FROM appointments a LEFT JOIN staff s ON CAST(a.staff_id AS TEXT) = CAST(s.id AS TEXT) WHERE a.id = 26''')
rows = cursor.fetchall()
for row in rows:
    print(row)
conn.close() 