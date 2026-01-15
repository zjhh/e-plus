import sqlite3

def verify_appointment_services():
    print("=== 验证appointment_services表 ===")
    
    try:
        conn = sqlite3.connect('data/eplus_system.db')
        cursor = conn.cursor()
        
        # 检查表是否存在
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='appointment_services'")
        if cursor.fetchone():
            print("✅ appointment_services表存在")
            
            # 检查记录数
            cursor.execute("SELECT COUNT(*) FROM appointment_services")
            count = cursor.fetchone()[0]
            print(f"✅ 记录数: {count}")
            
            # 检查最近的记录
            cursor.execute("SELECT appointment_id, service_name FROM appointment_services ORDER BY id DESC LIMIT 3")
            records = cursor.fetchall()
            print("最近的记录:")
            for record in records:
                print(f"  预约ID: {record[0]} - 服务: {record[1]}")
        else:
            print("❌ appointment_services表不存在")
        
        conn.close()
        
    except Exception as e:
        print(f"❌ 错误: {e}")

if __name__ == "__main__":
    verify_appointment_services() 