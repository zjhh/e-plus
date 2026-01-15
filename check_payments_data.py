import sqlite3
import os

# 检查data目录下的数据库
db_path = '/app/data/eplus_system.db'
if os.path.exists(db_path):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # 检查最新发票的payments_data字段
    cursor.execute('SELECT bill_number, total_amount, status, payments_data FROM billing ORDER BY id DESC LIMIT 3')
    bills = cursor.fetchall()
    print('=== 最新发票数据 ===')
    for bill in bills:
        print(f'发票号: {bill[0]}, 金额: {bill[1]}, 状态: {bill[2]}')
        if bill[3]:
            print(f'  付款数据: {bill[3]}')
        else:
            print(f'  付款数据: 无')
    
    # 检查付款记录表
    cursor.execute('SELECT COUNT(*) FROM billing_payments')
    payment_count = cursor.fetchone()[0]
    print(f'\n付款记录总数: {payment_count}')
    
    if payment_count > 0:
        cursor.execute('SELECT billing_id, payment_amount, payment_method FROM billing_payments ORDER BY id DESC LIMIT 3')
        payments = cursor.fetchall()
        print('\n=== 最新付款记录 ===')
        for payment in payments:
            print(f'发票ID: {payment[0]}, 付款金额: {payment[1]}, 付款方式: {payment[2]}')
    
    conn.close()
else:
    print(f'数据库文件不存在: {db_path}')