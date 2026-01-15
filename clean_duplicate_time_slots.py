import sqlite3

DB_PATH = 'eplus_system.db'

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

# 找出所有分店的重複 slot_time
cursor.execute('''
    SELECT store_id, slot_time, COUNT(*) as cnt
    FROM time_slots
    GROUP BY store_id, slot_time
    HAVING cnt > 1
''')
dups = cursor.fetchall()
print(f'發現 {len(dups)} 組重複時段')

total_deleted = 0
for store_id, slot_time, cnt in dups:
    # 找出該組所有 id，保留最小 id，其餘刪除
    cursor.execute('''
        SELECT id FROM time_slots
        WHERE store_id=? AND slot_time=?
        ORDER BY id ASC
    ''', (store_id, slot_time))
    ids = [row[0] for row in cursor.fetchall()]
    keep_id = ids[0]
    del_ids = ids[1:]
    if del_ids:
        cursor.executemany('DELETE FROM time_slots WHERE id=?', [(i,) for i in del_ids])
        total_deleted += len(del_ids)
        print(f'store_id={store_id}, slot_time={slot_time} 刪除 {len(del_ids)} 筆')
conn.commit()
conn.close()
print(f'已刪除 {total_deleted} 筆重複時段，只保留唯一 (store_id, slot_time)') 