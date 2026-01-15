#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
检查最近的导入操作和记录
"""
import sqlite3
from datetime import datetime, timedelta

DATABASE_PATH = 'data/eplus_system.db'

def check_recent_imports():
    """检查最近1小时内的导入操作"""
    print("\n=== 检查最近1小时的导入操作 ===")
    
    conn = sqlite3.connect(DATABASE_PATH, timeout=10)
    cursor = conn.cursor()
    
    # 检查最近1小时的操作日志
    one_hour_ago = (datetime.now() - timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S')
    
    cursor.execute("""
        SELECT user_id, username, action, module, details, created_at
        FROM operation_logs
        WHERE module = 'billing' 
        AND created_at >= ?
        ORDER BY created_at DESC
    """, (one_hour_ago,))
    
    logs = cursor.fetchall()
    
    if logs:
        print(f"✅ 找到 {len(logs)} 条最近的发票操作:")
        for log in logs:
            print(f"   {log[5]} - 用户: {log[1]}, 操作: {log[2]}, 详情: {log[4]}")
    else:
        print("⚠️ 最近1小时没有发票操作记录")
    
    # 检查最近1小时创建的发票
    cursor.execute("""
        SELECT id, bill_number, customer_name, bill_date, total_amount, status, created_at
        FROM billing
        WHERE created_at >= ?
        ORDER BY created_at DESC
    """, (one_hour_ago,))
    
    recent_bills = cursor.fetchall()
    
    print(f"\n=== 最近1小时创建的发票记录 ===")
    if recent_bills:
        print(f"✅ 找到 {len(recent_bills)} 条记录:")
        for bill in recent_bills:
            print(f"   ID: {bill[0]}, 单号: {bill[1]}, 客户: {bill[2]}, "
                  f"日期: {bill[3]}, 金额: {bill[4]}, 状态: {bill[5]}, "
                  f"创建时间: {bill[6]}")
    else:
        print("⚠️ 最近1小时没有创建新的发票记录")
        print("\n这说明：")
        print("1. 导入操作可能失败了（没有commit）")
        print("2. 或者导入时发生了错误（触发了rollback）")
        print("3. 或者数据被导入到了其他数据库文件")
    
    conn.close()

def check_all_database_files():
    """检查所有可能的数据库文件"""
    print("\n=== 检查所有数据库文件 ===")
    
    import os
    import glob
    
    # 查找所有.db文件
    db_files = glob.glob('*.db') + glob.glob('data/*.db')
    
    print(f"找到 {len(db_files)} 个数据库文件:")
    for db_file in db_files:
        if os.path.exists(db_file):
            size = os.path.getsize(db_file)
            mtime = datetime.fromtimestamp(os.path.getmtime(db_file))
            print(f"   {db_file}:")
            print(f"      大小: {size:,} 字节")
            print(f"      修改时间: {mtime}")
            
            # 检查是否是最近修改的
            if (datetime.now() - mtime).total_seconds() < 3600:  # 1小时内
                print(f"      ⚠️ 这个文件在最近1小时内被修改过！")
                
                # 检查这个文件中的记录
                try:
                    conn = sqlite3.connect(db_file, timeout=10)
                    cursor = conn.cursor()
                    
                    # 检查是否有billing表
                    cursor.execute("""
                        SELECT name FROM sqlite_master 
                        WHERE type='table' AND name='billing'
                    """)
                    
                    if cursor.fetchone():
                        cursor.execute("SELECT COUNT(*) FROM billing")
                        count = cursor.fetchone()[0]
                        print(f"      billing表记录数: {count}")
                    
                    conn.close()
                except:
                    pass

def main():
    print("=" * 60)
    print("检查最近的导入操作")
    print("=" * 60)
    
    check_recent_imports()
    check_all_database_files()
    
    print("\n" + "=" * 60)
    print("建议：")
    print("=" * 60)
    print("1. 在导入时查看浏览器控制台（F12）的Network标签")
    print("2. 查看服务器控制台的输出（是否有错误信息）")
    print("3. 尝试导入一个只有1-2条记录的测试CSV")
    print("4. 检查CSV文件格式是否正确")
    print("=" * 60)

if __name__ == '__main__':
    main()

