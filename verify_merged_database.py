import sqlite3

def verify_merged_database():
    conn = sqlite3.connect('data/eplus_system.db')
    cursor = conn.cursor()
    
    print("=== 验证合并后的数据库 ===")
    
    # 检查发票总数
    cursor.execute("SELECT COUNT(*) FROM billing")
    total_count = cursor.fetchone()[0]
    print(f"发票总数: {total_count}")
    
    # 检查最新的10个发票
    cursor.execute('''
        SELECT id, bill_number, customer_name, customer_name_en, member_id, id_number, 
               bill_date, created_at
        FROM billing 
        ORDER BY created_at DESC 
        LIMIT 10
    ''')
    
    bills = cursor.fetchall()
    print(f"\n=== 最新的10个发票 ===")
    for bill in bills:
        print(f"\n发票ID: {bill[0]}")
        print(f"发票编号: {bill[1]}")
        print(f"客户姓名: {bill[2]}")
        print(f"英文姓名: {bill[3]}")
        print(f"会员编号: {bill[4]}")
        print(f"证件号码: {bill[5]}")
        print(f"开单日期: {bill[6]}")
        print(f"创建时间: {bill[7]}")
        
        # 检查对应的会员信息
        if bill[4]:  # member_id
            cursor.execute('''
                SELECT member_id, member_name, name_en, id_number
                FROM members 
                WHERE member_id = ?
            ''', (bill[4],))                                                        
            
            member = cursor.fetchone()
            if member:
                print(f"  对应会员信息:")
                print(f"    会员编号: {member[0]}")
                print(f"    中文姓名: {member[1]}")
                print(f"    英文姓名: {member[2]}")
                print(f"    证件号码: {member[3]}")
                
                # 检查发票中的证件号码是否与会员表中的一致
                if bill[5] and member[3]:
                    if bill[5] == member[3]:
                        print(f"    ✓ 证件号码一致")
                    else:
                        print(f"    ✗ 证件号码不一致: 发票={bill[5]}, 会员={member[3]}")
                elif not bill[5] and member[3]:
                    print(f"    ⚠️ 发票缺少证件号码，会员表有: {member[3]}")
                elif bill[5] and not member[3]:
                    print(f"    ⚠️ 发票有证件号码，会员表没有: {bill[5]}")
                else:
                    print(f"    ⚠️ 双方都没有证件号码")
            else:
                print(f"  ⚠️ 未找到会员信息")
    
    # 检查特定发票
    cursor.execute('''
        SELECT id, bill_number, customer_name, customer_name_en, member_id, id_number, 
               bill_date, created_at
        FROM billing 
        WHERE bill_number IN ('INV-202507-0092', 'INV-202507-0091', 'INV-202507-0090')
        ORDER BY bill_number DESC
    ''')
    
    specific_bills = cursor.fetchall()
    print(f"\n=== 特定发票检查 ===")
    for bill in specific_bills:
        print(f"\n发票ID: {bill[0]}")
        print(f"发票编号: {bill[1]}")
        print(f"客户姓名: {bill[2]}")
        print(f"英文姓名: {bill[3]}")
        print(f"会员编号: {bill[4]}")
        print(f"证件号码: {bill[5]}")
        print(f"开单日期: {bill[6]}")
        print(f"创建时间: {bill[7]}")
    
    # 检查缺少证件号码的发票
    cursor.execute('''
        SELECT id, bill_number, customer_name, customer_name_en, member_id, id_number, 
               bill_date, created_at
        FROM billing 
        WHERE (id_number IS NULL OR id_number = '') AND member_id IS NOT NULL AND member_id != ''
        ORDER BY created_at DESC 
        LIMIT 5
    ''')
    
    missing_id_bills = cursor.fetchall()
    print(f"\n=== 缺少证件号码的发票 ===")
    for bill in missing_id_bills:
        print(f"  {bill[1]} - {bill[2]} - {bill[3]} - 会员: {bill[4]}")
    
    conn.close()

if __name__ == "__main__":
    verify_merged_database() 