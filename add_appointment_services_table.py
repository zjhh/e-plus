#!/usr/bin/env python3
"""
添加预约服务关联表，支持多服务预约
"""
import sqlite3
import os

# 使用环境变量或默认路径
DATABASE_PATH = os.getenv('DATABASE_PATH', 'eplus_system.db')

def create_appointment_services_table():
    """创建预约服务关联表"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    try:
        # 创建预约服务关联表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS appointment_services (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                appointment_id INTEGER NOT NULL,
                service_id INTEGER NOT NULL,
                service_name TEXT NOT NULL,
                service_price REAL NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (appointment_id) REFERENCES appointments (id) ON DELETE CASCADE,
                FOREIGN KEY (service_id) REFERENCES services (id) ON DELETE CASCADE
            )
        ''')
        
        # 创建索引以提高查询性能
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_appointment_services_appointment_id ON appointment_services(appointment_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_appointment_services_service_id ON appointment_services(service_id)')
        
        conn.commit()
        print("✅ 预约服务关联表创建成功")
        
        # 检查是否已有预约数据需要迁移
        cursor.execute('SELECT COUNT(*) FROM appointments WHERE service_id IS NOT NULL')
        count = cursor.fetchone()[0]
        
        if count > 0:
            print(f"发现 {count} 条现有预约记录，开始迁移数据...")
            
            # 迁移现有预约的服务数据到新表
            cursor.execute('''
                INSERT INTO appointment_services (appointment_id, service_id, service_name, service_price)
                SELECT id, service_id, service_name, COALESCE(service_price, 0)
                FROM appointments 
                WHERE service_id IS NOT NULL AND service_name IS NOT NULL
            ''')
            
            migrated_count = cursor.rowcount
            conn.commit()
            print(f"✅ 成功迁移 {migrated_count} 条服务记录")
        
        return True
        
    except Exception as e:
        print(f"❌ 创建表失败: {e}")
        conn.rollback()
        return False
    finally:
        conn.close()

def test_appointment_services():
    """测试预约服务关联表"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    try:
        # 检查表是否存在
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='appointment_services'")
        if cursor.fetchone():
            print("✅ 预约服务关联表存在")
            
            # 检查表结构
            cursor.execute('PRAGMA table_info(appointment_services)')
            columns = cursor.fetchall()
            print("表结构:")
            for col in columns:
                print(f"  {col[1]} ({col[2]})")
            
            # 检查数据
            cursor.execute('SELECT COUNT(*) FROM appointment_services')
            count = cursor.fetchone()[0]
            print(f"当前有 {count} 条服务记录")
            
            if count > 0:
                cursor.execute('''
                    SELECT aps.id, aps.appointment_id, aps.service_name, aps.service_price, 
                           a.customer_name, a.appointment_date
                    FROM appointment_services aps
                    JOIN appointments a ON aps.appointment_id = a.id
                    LIMIT 5
                ''')
                records = cursor.fetchall()
                print("示例数据:")
                for record in records:
                    print(f"  ID: {record[0]}, 预约ID: {record[1]}, 服务: {record[2]}, 价格: {record[3]}, 客户: {record[4]}, 日期: {record[5]}")
            
        else:
            print("❌ 预约服务关联表不存在")
            
    except Exception as e:
        print(f"❌ 测试失败: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    print(f"数据库路径: {DATABASE_PATH}")
    print("开始创建预约服务关联表...")
    
    if create_appointment_services_table():
        print("\n测试预约服务关联表...")
        test_appointment_services()
    else:
        print("创建表失败，请检查错误信息") 