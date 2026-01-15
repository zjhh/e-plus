import os
import sqlite3

# 检查data目录下的eplus_system.db
data_db = 'data/eplus_system.db'
if os.path.exists(data_db):
    print(f'=== {data_db} ===')
    conn = sqlite3.connect(data_db)
    cursor = conn.cursor()
    
    # 查看所有表
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = cursor.fetchall()
    print('所有表:', [table[0] for table in tables])
    
    # 检查members表
    if any('members' in str(table) for table in tables):
        cursor.execute("SELECT COUNT(*) FROM members")
        count = cursor.fetchone()[0]
        print(f'members表记录数: {count}')
        
        if count > 0:
            cursor.execute("SELECT member_id, member_name FROM members LIMIT 5")
            members = cursor.fetchall()
            print('前5条会员数据:')
            for member in members:
                print(f'  ID: {member[0]}, 名称: {member[1]}')
        
        # 搜索包含11的会员编号
        cursor.execute("SELECT member_id, member_name FROM members WHERE member_id LIKE '%11%'")
        members_with_11 = cursor.fetchall()
        print(f'\n包含11的会员编号 ({len(members_with_11)}条):')
        for member in members_with_11:
            print(f'  ID: {member[0]}, 名称: {member[1]}')
        
        # 搜索以C开头的会员编号
        cursor.execute("SELECT member_id, member_name FROM members WHERE member_id LIKE 'C%'")
        members_with_c = cursor.fetchall()
        print(f'\n以C开头的会员编号 ({len(members_with_c)}条):')
        for member in members_with_c:
            print(f'  ID: {member[0]}, 名称: {member[1]}')
    
    conn.close()
else:
    print(f'{data_db} 不存在')