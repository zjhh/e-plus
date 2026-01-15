import sqlite3

# 连接eplus_system_backup.db数据库
conn = sqlite3.connect('eplus_system_backup.db')
cursor = conn.cursor()

# 搜索包含'11'的会员编号
cursor.execute("SELECT member_id, member_name FROM members WHERE member_id LIKE '%11%'")
members_with_11 = cursor.fetchall()

print('包含11的会员编号:')
for member in members_with_11:
    print(f'ID: {member[0]}, 名称: {member[1]}')

# 搜索以'C'开头的会员编号
cursor.execute("SELECT member_id, member_name FROM members WHERE member_id LIKE 'C%'")
members_with_c = cursor.fetchall()

print('\n以C开头的会员编号:')
for member in members_with_c:
    print(f'ID: {member[0]}, 名称: {member[1]}')

# 显示所有会员数据
cursor.execute("SELECT member_id, member_name FROM members")
all_members = cursor.fetchall()

print(f'\n所有会员数据 (共{len(all_members)}条):')
for member in all_members:
    print(f'ID: {member[0]}, 名称: {member[1]}')

conn.close()