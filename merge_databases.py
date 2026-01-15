import sqlite3
import os
import shutil
from datetime import datetime

def merge_databases():
    source_db = 'eplus_system.db'
    target_db = 'data/eplus_system.db'
    
    print("=== 数据库合并工具 ===")
    
    # 检查源数据库
    if not os.path.exists(source_db):
        print(f"❌ 源数据库不存在: {source_db}")
        return
    
    # 检查目标数据库
    if not os.path.exists(target_db):
        print(f"❌ 目标数据库不存在: {target_db}")
        return
    
    print(f"源数据库: {source_db}")
    print(f"目标数据库: {target_db}")
    
    # 创建备份
    backup_path = f"data/eplus_system_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
    shutil.copy2(target_db, backup_path)
    print(f"✓ 已创建备份: {backup_path}")
    
    # 连接两个数据库
    source_conn = sqlite3.connect(source_db)
    target_conn = sqlite3.connect(target_db)
    
    source_cursor = source_conn.cursor()
    target_cursor = target_conn.cursor()
    
    # 检查源数据库中的发票数据
    source_cursor.execute("SELECT COUNT(*) FROM billing")
    source_count = source_cursor.fetchone()[0]
    print(f"源数据库发票数量: {source_count}")
    
    # 检查目标数据库中的发票数量
    target_cursor.execute("SELECT COUNT(*) FROM billing")
    target_count = target_cursor.fetchone()[0]
    print(f"目标数据库发票数量: {target_count}")
    
    # 获取源数据库中的新发票（不在目标数据库中的）
    source_cursor.execute('''
        SELECT id, bill_number, customer_name, customer_name_en, member_id, id_number, 
               bill_date, created_at
        FROM billing 
        ORDER BY created_at DESC
    ''')
    
    source_bills = source_cursor.fetchall()
    print(f"\n源数据库中的发票:")
    for bill in source_bills:
        print(f"  {bill[1]} - {bill[2]} - {bill[3]} - {bill[5]}")
    
    # 检查目标数据库中是否已有这些发票
    target_cursor.execute('''
        SELECT bill_number FROM billing
    ''')
    
    existing_bills = {row[0] for row in target_cursor.fetchall()}
    print(f"\n目标数据库中已有的发票编号: {len(existing_bills)}")
    
    # 找出需要合并的发票
    new_bills = []
    for bill in source_bills:
        if bill[1] not in existing_bills:
            new_bills.append(bill)
    
    print(f"\n需要合并的新发票数量: {len(new_bills)}")
    for bill in new_bills:
        print(f"  {bill[1]} - {bill[2]} - {bill[3]} - {bill[5]}")
    
    if new_bills:
        print(f"\n开始合并发票数据...")
        
        # 获取目标数据库的下一个ID
        target_cursor.execute("SELECT MAX(id) FROM billing")
        max_id = target_cursor.fetchone()[0] or 0
        
        # 插入新发票
        for i, bill in enumerate(new_bills):
            new_id = max_id + i + 1
            target_cursor.execute('''
                INSERT INTO billing (
                    id, bill_number, customer_name, customer_name_en, member_id, id_number,
                    bill_date, created_at, updated_at, status, total_amount
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                new_id,
                bill[1],  # bill_number
                bill[2],  # customer_name
                bill[3],  # customer_name_en
                bill[4],  # member_id
                bill[5],  # id_number
                bill[6],  # bill_date
                bill[7],  # created_at
                bill[7],  # updated_at (使用created_at)
                '待付款',  # status
                0.0       # total_amount
            ))
            print(f"  ✓ 已合并发票: {bill[1]}")
        
        target_conn.commit()
        print(f"✓ 合并完成！")
    else:
        print("没有新的发票需要合并")
    
    # 验证合并结果
    target_cursor.execute("SELECT COUNT(*) FROM billing")
    final_count = target_cursor.fetchone()[0]
    print(f"\n合并后目标数据库发票总数: {final_count}")
    
    # 显示最新的发票
    target_cursor.execute('''
        SELECT id, bill_number, customer_name, customer_name_en, member_id, id_number, 
               bill_date, created_at
        FROM billing 
        ORDER BY created_at DESC 
        LIMIT 10
    ''')
    
    final_bills = target_cursor.fetchall()
    print(f"\n合并后最新的10个发票:")
    for bill in final_bills:
        print(f"  {bill[1]} - {bill[2]} - {bill[3]} - {bill[5]}")
    
    source_conn.close()
    target_conn.close()
    
    print(f"\n✅ 数据库合并完成！")
    print(f"📁 备份文件: {backup_path}")
    print(f"🎯 现在整个应用程序将使用: {target_db}")

if __name__ == "__main__":
    merge_databases() 