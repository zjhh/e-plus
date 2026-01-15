import sqlite3
from datetime import datetime, timedelta

def create_test_appointment():
    conn = sqlite3.connect('data/eplus_system.db')
    cursor = conn.cursor()
    
    # 获取一个存在的会员编号
    cursor.execute('SELECT member_id, member_name, name_en, id_number FROM members WHERE name_en IS NOT NULL AND name_en != "" LIMIT 1')
    member = cursor.fetchone()
    
    if not member:
        print("没有找到有英文姓名的会员")
        return
    
    member_id, member_name, name_en, id_number = member
    print(f"使用会员: {member_id} - {member_name} ({name_en}) - {id_number}")
    
    # 创建测试预约
    today = datetime.now().strftime('%Y-%m-%d')
    tomorrow = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')
    
    # 检查是否已有相同会员的预约
    cursor.execute('SELECT id FROM appointments WHERE member_id = ? AND appointment_date = ?', (member_id, tomorrow))
    existing = cursor.fetchone()
    
    if existing:
        print(f"会员 {member_id} 在 {tomorrow} 已有预约，ID: {existing[0]}")
        # 更新状态为到达
        cursor.execute('UPDATE appointments SET status = "到達" WHERE id = ?', (existing[0],))
        print(f"已更新预约状态为到达")
    else:
        # 创建新预约
        cursor.execute('''
            INSERT INTO appointments (
                member_id, customer_name, appointment_date, appointment_time, 
                service_name, status, store_id, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            member_id, member_name, tomorrow, '10:00:00',
            '测试服务', '到達', 1, datetime.now(), datetime.now()
        ))
        print(f"已创建测试预约，ID: {cursor.lastrowid}")
    
    conn.commit()
    conn.close()
    print("测试预约创建完成")

if __name__ == "__main__":
    create_test_appointment() 