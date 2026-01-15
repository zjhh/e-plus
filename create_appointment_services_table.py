import sqlite3

def create_appointment_services_table():
    print("=== 创建appointment_services表 ===")
    
    conn = sqlite3.connect('data/eplus_system.db')
    cursor = conn.cursor()
    
    # 创建appointment_services表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS appointment_services (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            appointment_id INTEGER NOT NULL,
            service_id INTEGER,
            service_name TEXT NOT NULL,
            service_price REAL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (appointment_id) REFERENCES appointments(id) ON DELETE CASCADE,
            FOREIGN KEY (service_id) REFERENCES services(id)
        )
    ''')
    
    print("✅ appointment_services表已创建")
    
    # 检查表结构
    cursor.execute("PRAGMA table_info(appointment_services)")
    columns = cursor.fetchall()
    print("表结构:")
    for col in columns:
        print(f"  {col[1]} ({col[2]})")
    
    # 检查是否有数据需要迁移
    try:
        # 尝试从其他数据库复制数据
        source_conn = sqlite3.connect('eplus_system.db')
        source_cursor = source_conn.cursor()
        
        source_cursor.execute("SELECT COUNT(*) FROM appointment_services")
        source_count = source_cursor.fetchone()[0]
        
        if source_count > 0:
            print(f"\n发现 {source_count} 条appointment_services记录需要迁移")
            
            # 获取源数据
            source_cursor.execute('''
                SELECT appointment_id, service_id, service_name, service_price, created_at
                FROM appointment_services
            ''')
            
            source_data = source_cursor.fetchall()
            
            # 插入到目标数据库
            for row in source_data:
                cursor.execute('''
                    INSERT INTO appointment_services 
                    (appointment_id, service_id, service_name, service_price, created_at)
                    VALUES (?, ?, ?, ?, ?)
                ''', row)
            
            conn.commit()
            print(f"✅ 已迁移 {len(source_data)} 条记录")
        else:
            print("源数据库中没有appointment_services数据")
        
        source_conn.close()
        
    except Exception as e:
        print(f"迁移数据时出错: {e}")
    
    # 验证表创建
    cursor.execute("SELECT COUNT(*) FROM appointment_services")
    count = cursor.fetchone()[0]
    print(f"\n✅ appointment_services表现在有 {count} 条记录")
    
    conn.close()
    print("\n✅ appointment_services表创建完成！")

if __name__ == "__main__":
    create_appointment_services_table() 