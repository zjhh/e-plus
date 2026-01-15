#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试账单创建功能
用于诊断 /api/billing/auto_create 的 500 错误
"""

import sqlite3
import os
from datetime import datetime

# 数据库路径
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_PATH = os.path.join(SCRIPT_DIR, 'data', 'eplus_system.db')

def test_billing_creation():
    """测试账单创建流程"""
    print("=" * 60)
    print("测试账单创建功能")
    print("=" * 60)
    
    if not os.path.exists(DATABASE_PATH):
        print(f"[ERROR] 数据库文件不存在: {DATABASE_PATH}")
        return False
    
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 1. 检查是否有预约记录
        print("\n[1] 检查预约记录...")
        cursor.execute('SELECT COUNT(*) as count FROM appointments')
        appt_count = cursor.fetchone()['count']
        print(f"    预约记录总数: {appt_count}")
        
        if appt_count == 0:
            print("[WARN] 没有预约记录，无法测试")
            return False
        
        # 2. 获取一个测试预约
        print("\n[2] 获取测试预约...")
        cursor.execute('''
            SELECT a.*, s.store_name, m.member_id, m.member_name, m.name_en, m.phone, m.id_number
            FROM appointments a
            LEFT JOIN stores s ON a.store_id = s.id
            LEFT JOIN members m ON a.member_id = m.member_id
            WHERE a.status != '完成'
            LIMIT 1
        ''')
        appointment = cursor.fetchone()
        
        if not appointment:
            print("[WARN] 没有未完成的预约记录")
            cursor.execute('SELECT * FROM appointments LIMIT 1')
            appointment = cursor.fetchone()
        
        if not appointment:
            print("[ERROR] 找不到任何预约记录")
            return False
        
        appt_dict = dict(appointment)
        print(f"    预约ID: {appt_dict['id']}")
        print(f"    客户名称: {appt_dict.get('customer_name', 'N/A')}")
        print(f"    会员ID: {appt_dict.get('member_id', 'N/A')}")
        print(f"    状态: {appt_dict.get('status', 'N/A')}")
        
        # 3. 检查客户名称
        print("\n[3] 检查客户名称...")
        customer_name = appt_dict.get('customer_name') or appt_dict.get('member_name') or '未知客户'
        if not customer_name or customer_name.strip() == '':
            customer_name = '未知客户'
        print(f"    最终客户名称: {customer_name}")
        
        # 4. 检查 billing 表结构
        print("\n[4] 检查 billing 表结构...")
        cursor.execute("PRAGMA table_info(billing)")
        columns = cursor.fetchall()
        
        required_fields = {
            'bill_number': False,
            'customer_name': False,
            'member_id': False,
            'bill_date': False,
            'store_id': False,
            'status': False,
            'total_amount': False
        }
        
        print("    必需字段检查:")
        for col in columns:
            col_dict = dict(col)
            col_name = col_dict['name']
            col_notnull = col_dict['notnull']
            
            if col_name in required_fields:
                required_fields[col_name] = True
                null_status = "NOT NULL" if col_notnull else "NULL"
                print(f"      [OK] {col_name} ({null_status})")
        
        missing_fields = [field for field, found in required_fields.items() if not found]
        if missing_fields:
            print(f"    [ERROR] 缺少字段: {', '.join(missing_fields)}")
            return False
        
        # 5. 模拟创建账单（不实际插入）
        print("\n[5] 模拟创建账单...")
        now = datetime.now()
        year = now.year
        month = now.month
        
        # 生成发票编号
        cursor.execute("""
            SELECT COALESCE(MAX(CAST(SUBSTR(bill_number, -4) AS INTEGER)), 0) + 1
            FROM billing 
            WHERE bill_number LIKE ?
            LIMIT 1
        """, (f'INV-{year:04d}{month:02d}%',))
        next_sequence = cursor.fetchone()[0]
        bill_number = f'INV-{year:04d}{month:02d}-{next_sequence:04d}'
        
        print(f"    生成的发票编号: {bill_number}")
        
        # 准备数据
        member_id_val = appt_dict.get('member_id') or ''
        customer_phone_val = appt_dict.get('customer_phone') or appt_dict.get('phone') or ''
        name_en_val = appt_dict.get('name_en') or ''
        id_number_val = appt_dict.get('id_number') or ''
        store_id_val = appt_dict.get('store_id') or 1
        
        print(f"    会员ID: {member_id_val}")
        print(f"    客户名称: {customer_name}")
        print(f"    客户电话: {customer_phone_val}")
        print(f"    分店ID: {store_id_val}")
        
        # 6. 测试插入（使用事务，不提交）
        print("\n[6] 测试插入（事务模式）...")
        cursor.execute('BEGIN TRANSACTION')
        
        try:
            cursor.execute('''
                INSERT INTO billing (
                    bill_number, member_id, customer_name, customer_phone, 
                    bill_date, store_id, status, created_at, updated_at,
                    customer_name_en, id_number, total_amount
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                bill_number,
                member_id_val,
                customer_name,
                customer_phone_val,
                now.strftime('%Y-%m-%d'),
                store_id_val,
                '待付款',
                now,
                now,
                name_en_val,
                id_number_val,
                0.0
            ))
            
            test_bill_id = cursor.lastrowid
            print(f"    [SUCCESS] 测试插入成功，bill_id={test_bill_id}")
            
            # 回滚测试数据
            cursor.execute('ROLLBACK')
            print("    [INFO] 测试数据已回滚（不会保存到数据库）")
            
        except Exception as insert_error:
            cursor.execute('ROLLBACK')
            print(f"    [ERROR] 插入失败: {insert_error}")
            return False
        
        # 7. 总结
        print("\n" + "=" * 60)
        print("[SUCCESS] 所有测试通过！")
        print("=" * 60)
        print("\n建议:")
        print("  1. 重启 Flask 应用")
        print("  2. 尝试在候诊区创建账单")
        print("  3. 查看终端日志输出")
        print()
        
        return True
        
    except Exception as e:
        print(f"\n[ERROR] 测试失败: {e}")
        import traceback
        print(traceback.format_exc())
        return False
    finally:
        if conn:
            conn.close()

if __name__ == "__main__":
    success = test_billing_creation()
    exit(0 if success else 1)

