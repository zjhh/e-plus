import sqlite3

def add_id_number_to_billing():
    conn = sqlite3.connect('data/eplus_system.db')
    cursor = conn.cursor()
    
    try:
        # 检查id_number字段是否已存在
        cursor.execute("PRAGMA table_info(billing)")
        columns = [col[1] for col in cursor.fetchall()]
        
        if 'id_number' not in columns:
            print("添加id_number字段到billing表...")
            cursor.execute("ALTER TABLE billing ADD COLUMN id_number TEXT")
            print("✓ id_number字段已添加")
        else:
            print("✓ id_number字段已存在")
        
        # 更新现有发票的id_number，从members表获取
        print("更新现有发票的证件号码...")
        cursor.execute('''
            UPDATE billing 
            SET id_number = (
                SELECT m.id_number 
                FROM members m 
                WHERE m.member_id = billing.member_id
            )
            WHERE billing.member_id IS NOT NULL 
            AND billing.member_id != ''
            AND billing.id_number IS NULL
        ''')
        
        updated_count = cursor.rowcount
        print(f"✓ 已更新 {updated_count} 条发票记录的证件号码")
        
        conn.commit()
        
        # 验证更新结果
        cursor.execute('''
            SELECT id, bill_number, customer_name, customer_name_en, member_id, id_number
            FROM billing 
            WHERE id_number IS NOT NULL AND id_number != ''
            ORDER BY created_at DESC 
            LIMIT 5
        ''')
        
        bills = cursor.fetchall()
        print("\n=== 更新后的发票数据（有证件号码的） ===")
        for bill in bills:
            print(f"发票ID: {bill[0]}, 编号: {bill[1]}, 客户: {bill[2]}, 英文姓名: {bill[3]}, 会员编号: {bill[4]}, 证件号码: {bill[5]}")
        
    except Exception as e:
        print(f"错误: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == "__main__":
    add_id_number_to_billing() 