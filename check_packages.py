import sqlite3
import os

# 检查数据库文件路径
db_path = 'data/eplus_system.db'
if os.path.exists(db_path):
    print(f'数据库文件存在: {db_path}')
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # 检查套票相关表
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE '%package%'")
    tables = cursor.fetchall()
    print('套票相关表:')
    for table in tables:
        print(f'  {table[0]}')
    
    # 检查member_packages表是否存在
    if 'member_packages' in [t[0] for t in tables]:
        # 检查表结构
        cursor.execute("PRAGMA table_info(member_packages)")
        print('\nmember_packages表结构:')
        for col in cursor.fetchall():
            print(f'  {col[1]} ({col[2]})')
        
        # 检查是否有套票数据
        cursor.execute("SELECT COUNT(*) FROM member_packages")
        count = cursor.fetchone()[0]
        print(f'\nmember_packages表记录数: {count}')
        
        # 如果有数据，显示前几条
        if count > 0:
            cursor.execute("SELECT * FROM member_packages LIMIT 5")
            print('\n前5条套票记录:')
            for row in cursor.fetchall():
                print(f'  {row}')
    else:
        print('\nmember_packages表不存在')
    
    conn.close()
else:
    print(f'数据库文件不存在: {db_path}')