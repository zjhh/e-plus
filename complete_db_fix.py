#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
完整的数据库字段修复脚本
根据代码分析结果，添加所有缺失的字段
"""

import sqlite3
import sys

DATABASE_PATH = 'data/eplus_system.db'

def fix_all_tables():
    """修复所有表的缺失字段"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=30)
        cursor = conn.cursor()
        
        print("=" * 80)
        print("开始修复所有数据库表字段")
        print("=" * 80)
        print()
        
        # 1. 创建 appointment_services 表（完全缺失）
        print("[1/8] 修复 appointment_services 表...")
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS appointment_services (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                appointment_id INTEGER NOT NULL,
                service_id INTEGER,
                service_name TEXT,
                service_price REAL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (appointment_id) REFERENCES appointments(id) ON DELETE CASCADE
            )
        ''')
        print("    [OK] appointment_services 表已创建")
        
        # 2. 修复 appointments 表
        print("[2/8] 修复 appointments 表...")
        cursor.execute("PRAGMA table_info(appointments)")
        appt_cols = [col[1] for col in cursor.fetchall()]
        
        appt_fields = [
            ('gender', 'TEXT'),
            ('id_type', 'TEXT'),
            ('id_number', 'TEXT'),
            ('room_id', 'INTEGER'),
            ('service_price', 'REAL DEFAULT 0'),
            ('deposit_date', 'DATE'),
            ('deposit_amount', 'REAL DEFAULT 0'),
            ('collection_amount', 'REAL DEFAULT 0'),
            ('balance', 'REAL DEFAULT 0'),
            ('referrer_name', 'TEXT'),
            ('register_date', 'DATE')
        ]
        
        added = 0
        for field, ftype in appt_fields:
            if field not in appt_cols:
                cursor.execute(f'ALTER TABLE appointments ADD COLUMN {field} {ftype}')
                print(f"    [+] 添加字段: {field}")
                added += 1
        print(f"    [OK] appointments 表已修复，新增 {added} 个字段")
        
        # 3. 修复 billing 表
        print("[3/8] 修复 billing 表...")
        cursor.execute("PRAGMA table_info(billing)")
        billing_cols = [col[1] for col in cursor.fetchall()]
        
        billing_fields = [
            ('consultant_id', 'INTEGER'),
            ('consultant_name', 'TEXT'),
            ('id_number', 'TEXT'),
            ('items_data', 'TEXT'),
            ('payments_data', 'TEXT'),
            ('referrer', 'TEXT'),
            ('category', 'TEXT')
        ]
        
        added = 0
        for field, ftype in billing_fields:
            if field not in billing_cols:
                cursor.execute(f'ALTER TABLE billing ADD COLUMN {field} {ftype}')
                print(f"    [+] 添加字段: {field}")
                added += 1
        print(f"    [OK] billing 表已修复，新增 {added} 个字段")
        
        # 4. 修复 members 表（source_notes 可能是遗留问题）
        print("[4/8] 修复 members 表...")
        cursor.execute("PRAGMA table_info(members)")
        member_cols = [col[1] for col in cursor.fetchall()]
        
        # 检查是否有 source_notes，如果有就重命名或跳过
        if 'source_notes' in member_cols and 'source_note' not in member_cols:
            print("    [!] 发现 source_notes 字段（应为 source_note），但 SQLite 不支持重命名字段")
            print("    [!] 建议在应用代码中兼容两种字段名")
        print(f"    [OK] members 表已是最新")
        
        # 5. 修复 package_types 表
        print("[5/8] 修复 package_types 表...")
        cursor.execute("PRAGMA table_info(package_types)")
        pkg_cols = [col[1] for col in cursor.fetchall()]
        
        pkg_fields = [
            ('package_id', 'TEXT'),
            ('main_category', 'TEXT'),
            ('sub_category', 'TEXT'),
            ('price', 'REAL DEFAULT 0'),
            ('value', 'REAL DEFAULT 0')
        ]
        
        added = 0
        for field, ftype in pkg_fields:
            if field not in pkg_cols:
                cursor.execute(f'ALTER TABLE package_types ADD COLUMN {field} {ftype}')
                print(f"    [+] 添加字段: {field}")
                added += 1
        print(f"    [OK] package_types 表已修复，新增 {added} 个字段")
        
        # 6. 修复 package_usage 表
        print("[6/8] 修复 package_usage 表...")
        cursor.execute("PRAGMA table_info(package_usage)")
        usage_cols = [col[1] for col in cursor.fetchall()]
        
        if 'member_id' not in usage_cols:
            cursor.execute('ALTER TABLE package_usage ADD COLUMN member_id TEXT')
            print("    [+] 添加字段: member_id")
        print(f"    [OK] package_usage 表已修复")
        
        # 7. 修复 users 表
        print("[7/8] 修复 users 表...")
        cursor.execute("PRAGMA table_info(users)")
        user_cols = [col[1] for col in cursor.fetchall()]
        
        user_fields = [
            ('store_id', 'INTEGER'),
            ('staff_id', 'INTEGER'),
            ('staff_code', 'TEXT')
        ]
        
        added = 0
        for field, ftype in user_fields:
            if field not in user_cols:
                cursor.execute(f'ALTER TABLE users ADD COLUMN {field} {ftype}')
                print(f"    [+] 添加字段: {field}")
                added += 1
        print(f"    [OK] users 表已修复，新增 {added} 个字段")
        
        # 8. 创建缺失的索引
        print("[8/8] 创建缺失的索引...")
        try:
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_appointments_date ON appointments(appointment_date)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_appointments_store ON appointments(store_id)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_appointments_member ON appointments(member_id)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_billing_member ON billing(member_id)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_members_phone ON members(phone)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_members_store ON members(store_id)')
            print("    [OK] 索引已创建")
        except Exception as e:
            print(f"    [!] 索引创建警告: {e}")
        
        conn.commit()
        
        print()
        print("=" * 80)
        print("[OK] 所有表修复完成！")
        print("=" * 80)
        print()
        
        # 显示修复后的表信息
        print("修复后的表统计：")
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        tables = cursor.fetchall()
        print(f"  总表数: {len(tables)}")
        
        for table in tables:
            table_name = table[0]
            if not table_name.startswith('sqlite_'):
                cursor.execute(f"PRAGMA table_info({table_name})")
                cols = cursor.fetchall()
                print(f"  - {table_name}: {len(cols)} 个字段")
        
        conn.close()
        print()
        print("[OK] 数据库修复完成，请重启应用")
        
    except Exception as e:
        print(f"[X] 错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == '__main__':
    fix_all_tables()


