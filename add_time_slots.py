import sqlite3

DB_PATH = 'eplus_system.db'
conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

# 取得所有分店 id
stores = cursor.execute('SELECT id FROM stores').fetchall()

# 產生時段列表（09:00~12:45、14:00~17:15，每 15 分鐘一筆）
slots = []
for h in list(range(9, 13)) + list(range(14, 18)):
    for m in range(0, 60, 15):
        if h == 12 and m > 45:
            continue
        if h == 17 and m > 15:
            continue
        slots.append(f'{h:02d}:{m:02d}')

count = 0
for store in stores:
    for slot in slots:
        cursor.execute('INSERT INTO time_slots (slot_time, store_id, room_count, max_appointments) VALUES (?, ?, ?, ?)', (slot, store[0], 1, 5))
        count += 1
conn.commit()
conn.close()
print(f'已為所有分店新增 {count} 筆時段資料') 