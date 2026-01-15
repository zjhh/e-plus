import sqlite3
import os

# 检查所有数据库文件
db_files = ['database.db', 'eplus.db', 'eplus_system.db', 'eplus_system_backup.db']

for db_file in db_files:
    if os.path.exists(db_file):
        print(f'\n=== {db_file} ===')
        try:
            conn = sqlite3.connect(db_file)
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
                    cursor.execute("SELECT member_id, member_name FROM members LIMIT 3")
                    members = cursor.fetchall()
                    print('前3条会员数据:')
                    for member in members:
                        print(f'  ID: {member[0]}, 名称: {member[1]}')
            
            conn.close()
        except Exception as e:
            print(f'错误: {e}')
    else:
        print(f'{db_file} 不存在')