import sqlite3

# 连接数据库
conn = sqlite3.connect('database.db')
cursor = conn.cursor()

# 查看所有表
cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = cursor.fetchall()
print('所有表:', [table[0] for table in tables])

# 如果members表存在，查看其结构
if any('members' in str(table) for table in tables):
    cursor.execute("PRAGMA table_info(members)")
    columns = cursor.fetchall()
    print('\nmembers表结构:')
    for col in columns:
        print(f'字段: {col[1]}, 类型: {col[2]}')
    
    # 查看members表中的数据数量
    cursor.execute("SELECT COUNT(*) FROM members")
    count = cursor.fetchone()[0]
    print(f'\nmembers表记录数: {count}')
    
    # 查看前5条数据
    if count > 0:
        cursor.execute("SELECT member_id, member_name FROM members LIMIT 5")
        members = cursor.fetchall()
        print('\n前5条会员数据:')
        for member in members:
            print(f'ID: {member[0]}, 名称: {member[1]}')
else:
    print('\nmembers表不存在')

conn.close()