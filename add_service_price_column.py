import sqlite3

conn = sqlite3.connect('eplus_system.db')
cursor = conn.cursor()
try:
    cursor.execute("ALTER TABLE appointments ADD COLUMN service_price REAL;")
    print("service_price 欄位已新增")
except Exception as e:
    print("錯誤：", e)
conn.commit()
conn.close()

times = []
h, m = 9, 0
while h < 17 or (h == 17 and m <= 0):
    t1 = f'{h:02d}:{m:02d}'
    m2 = m + 15
    h2 = h + m2 // 60
    m2 = m2 % 60
    t2 = f'{h2:02d}:{m2:02d}'
    # 排除 13:00-14:00
    if not (h == 13 and m >= 0 and m < 60):
        times.append(f'{t1}-{t2}')
    h, m = h2, m2
    if h > 17 or (h == 17 and m > 15):
        break
for slot in times:
    cursor.execute('INSERT INTO time_slots (slot_time, store_id, room_count, max_appointments) VALUES (?, ?, ?, ?)', (slot, 1, 1, 1))
conn.commit()
conn.close()
print('已批量新增時段') 