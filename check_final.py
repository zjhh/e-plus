import sqlite3

# 连接到data目录下的数据库
conn = sqlite3.connect('data/eplus_system.db')
cursor = conn.cursor()

# 查看所有表
cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [table[0] for table in cursor.fetchall()]
print('所有表:', tables)

if 'members' in tables:
    # 查看members表记录数
    cursor.execute("SELECT COUNT(*) FROM members")
    count = cursor.fetchone()[0]
    print(f'members表记录数: {count}')
    
    if count > 0:
        # 查看前5条记录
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
else:
    print('members表不存在')

conn.close()