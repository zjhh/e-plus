#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Docker容器内的数据库迁移脚本
用于在Docker容器中执行预约类别字段迁移和会员匯入功能字段迁移
"""

import sqlite3
import os
import sys
from datetime import datetime

# 数据库路径
DATABASE_PATH = 'data/eplus_system.db'

def add_appointment_category_column():
    """为appointments表添加appointment_category字段"""
    conn = None
    try:
        # 检查数据库文件是否存在
        if not os.path.exists(DATABASE_PATH):
            print(f"❌ 数据库文件不存在: {DATABASE_PATH}")
            return False
            
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        print("🔍 检查数据库中的预约类别字段...")
        
        # 检查字段是否已存在
        cursor.execute("PRAGMA table_info(appointments)")
        columns = [column[1] for column in cursor.fetchall()]
        
        if 'appointment_category' not in columns:
            print("正在添加appointment_category字段...")
            cursor.execute('ALTER TABLE appointments ADD COLUMN appointment_category TEXT DEFAULT "報告"')
            conn.commit()
            print("✅ appointment_category字段添加成功")
        else:
            print("✅ appointment_category字段已存在")
        
        # 更新现有记录的预约类别
        print("正在更新现有预约记录的预约类别...")
        cursor.execute('UPDATE appointments SET appointment_category = "報告" WHERE appointment_category IS NULL')
        updated_count = cursor.rowcount
        conn.commit()
        print(f"✅ 已更新 {updated_count} 条预约记录的预约类别为默认值'報告'")
        
        # 验证更新结果
        cursor.execute('SELECT COUNT(*) FROM appointments')
        total_count = cursor.fetchone()[0]
        cursor.execute('SELECT COUNT(*) FROM appointments WHERE appointment_category IS NOT NULL')
        category_count = cursor.fetchone()[0]
        
        print(f"📊 统计信息:")
        print(f"   - 总预约记录数: {total_count}")
        print(f"   - 有预约类别的记录数: {category_count}")
        
        return True
        
    except Exception as e:
        print(f"❌ 错误: {e}")
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()

def fix_stores_table():
    """修复stores表结构，添加fax和email字段"""
    conn = None
    try:
        # 检查数据库文件是否存在
        if not os.path.exists(DATABASE_PATH):
            print(f"❌ 数据库文件不存在: {DATABASE_PATH}")
            return False
            
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        print("🔍 检查stores表结构...")
        
        # 获取当前表结构
        cursor.execute("PRAGMA table_info(stores)")
        columns = [column[1] for column in cursor.fetchall()]
        print(f"当前字段: {', '.join(columns)}")
        
        added_count = 0
        
        # 检查并添加fax字段
        if 'fax' not in columns:
            print("添加字段: fax (TEXT)")
            cursor.execute("ALTER TABLE stores ADD COLUMN fax TEXT")
            added_count += 1
        else:
            print("字段已存在: fax")
        
        # 检查并添加email字段
        if 'email' not in columns:
            print("添加字段: email (TEXT)")
            cursor.execute("ALTER TABLE stores ADD COLUMN email TEXT")
            added_count += 1
        else:
            print("字段已存在: email")
        
        conn.commit()
        
        if added_count > 0:
            print(f"✅ stores表结构修复完成，新增 {added_count} 个字段")
        else:
            print("✅ stores表结构已是最新")
        
        # 显示最终的表结构
        cursor.execute("PRAGMA table_info(stores)")
        final_columns = [column[1] for column in cursor.fetchall()]
        print(f"最终字段: {', '.join(final_columns)}")
        
        return True
        
    except Exception as e:
        print(f"❌ 修复失败: {e}")
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()

def fix_members_table():
    """修复members表结构，添加CSV匯入所需的字段"""
    conn = None
    try:
        # 检查数据库文件是否存在
        if not os.path.exists(DATABASE_PATH):
            print(f"❌ 数据库文件不存在: {DATABASE_PATH}")
            return False
            
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        print("🔍 检查members表结构...")
        
        # 获取当前表结构
        cursor.execute("PRAGMA table_info(members)")
        columns = [column[1] for column in cursor.fetchall()]
        print(f"当前字段数: {len(columns)}")
        
        # 需要添加的字段（与 app.py 中的字段保持一致）
        fields_to_add = [
            ('name_zh', 'TEXT'),
            ('name_en', 'TEXT'),
            ('other_phone', 'TEXT'),
            ('district', 'TEXT'),
            ('area', 'TEXT'),
            ('last_purchase_date', 'DATE'),
            ('id_type', 'TEXT'),
            ('store_id', 'INTEGER'),
            ('occupation', 'TEXT'),
            ('source', 'TEXT'),
            ('source_note', 'TEXT'),
            ('join_date', 'DATE'),
            ('follow_staff', 'TEXT'),
            ('receive_promo', 'TEXT'),
            ('referrer', 'TEXT')
        ]
        
        # 添加缺失的字段
        added_count = 0
        for field_name, field_type in fields_to_add:
            if field_name not in columns:
                print(f"添加字段: {field_name} ({field_type})")
                cursor.execute(f"ALTER TABLE members ADD COLUMN {field_name} {field_type}")
                added_count += 1
            else:
                print(f"字段已存在: {field_name}")
        
        conn.commit()
        
        if added_count > 0:
            print(f"✅ members表结构修复完成，新增 {added_count} 个字段")
        else:
            print("✅ members表结构已是最新")
        
        # 显示最终的表结构
        cursor.execute("PRAGMA table_info(members)")
        final_columns = [column[1] for column in cursor.fetchall()]
        print(f"最终字段数: {len(final_columns)}")
        
        return True
        
    except Exception as e:
        print(f"❌ 修复失败: {e}")
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()

def fix_products_table():
    """修复products表结构，确保CSV导入所需字段存在"""
    conn = None
    try:
        # 检查数据库文件是否存在
        if not os.path.exists(DATABASE_PATH):
            print(f"❌ 数据库文件不存在: {DATABASE_PATH}")
            return False
            
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        print("🔍 检查products表结构...")
        
        # 检查表是否存在
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='products'")
        if not cursor.fetchone():
            print("⚠️ products表不存在，跳过迁移（表可能尚未创建）")
            conn.close()
            return True
        
        # 获取当前表结构
        cursor.execute("PRAGMA table_info(products)")
        columns = [column[1] for column in cursor.fetchall()]
        print(f"当前字段数: {len(columns)}")
        
        added_count = 0
        
        # 检查并添加 created_at 字段
        if 'created_at' not in columns:
            print("添加字段: created_at (TIMESTAMP)")
            cursor.execute("ALTER TABLE products ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
            added_count += 1
        else:
            print("字段已存在: created_at")
        
        # 检查并添加 updated_at 字段
        if 'updated_at' not in columns:
            print("添加字段: updated_at (TIMESTAMP)")
            cursor.execute("ALTER TABLE products ADD COLUMN updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
            added_count += 1
        else:
            print("字段已存在: updated_at")
        
        conn.commit()
        
        if added_count > 0:
            print(f"✅ products表结构修复完成，新增 {added_count} 个字段")
        else:
            print("✅ products表结构已是最新")
        
        return True
        
    except Exception as e:
        print(f"❌ 修复失败: {e}")
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()

def fix_appointments_table():
    """修复appointments表结构，添加预约管理所需的字段"""
    conn = None
    try:
        # 检查数据库文件是否存在
        if not os.path.exists(DATABASE_PATH):
            print(f"❌ 数据库文件不存在: {DATABASE_PATH}")
            return False
            
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        print("🔍 检查appointments表结构...")
        
        # 获取当前表结构
        cursor.execute("PRAGMA table_info(appointments)")
        columns = [column[1] for column in cursor.fetchall()]
        print(f"当前字段: {columns}")
        
        # 需要添加的字段
        fields_to_add = [
            ('gender', 'TEXT'),
            ('id_number', 'TEXT'),
            ('id_type', 'TEXT'),
            ('birthday', 'DATE'),
            ('other_phone', 'TEXT'),
            ('district', 'TEXT'),
            ('occupation', 'TEXT'),
            ('source', 'TEXT'),
            ('source_note', 'TEXT'),
            ('join_date', 'DATE'),
            ('last_purchase_date', 'DATE'),
            ('follow_staff', 'TEXT'),
            ('receive_promo', 'TEXT'),
            ('referrer', 'TEXT'),
            ('service_price', 'REAL'),
            ('room_id', 'INTEGER'),
            ('deposit_date', 'DATE'),
            ('deposit_amount', 'REAL'),
            ('collection_amount', 'REAL'),
            ('balance', 'REAL'),
            ('referrer_name', 'TEXT'),
            ('register_date', 'DATE')
        ]
        
        # 添加缺失的字段
        added_count = 0
        for field_name, field_type in fields_to_add:
            if field_name not in columns:
                print(f"添加字段: {field_name} ({field_type})")
                cursor.execute(f"ALTER TABLE appointments ADD COLUMN {field_name} {field_type}")
                added_count += 1
            else:
                print(f"字段已存在: {field_name}")
        
        conn.commit()
        print(f"✅ appointments表结构修复完成，新增 {added_count} 个字段")
        
        # 显示最终的表结构
        cursor.execute("PRAGMA table_info(appointments)")
        final_columns = [column[1] for column in cursor.fetchall()]
        print(f"最终字段数: {len(final_columns)}")
        
        return True
        
    except Exception as e:
        print(f"❌ 修复失败: {e}")
        import traceback
        traceback.print_exc()
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()

def fix_billing_table():
    """修复billing表结构，添加缺失字段"""
    conn = None
    try:
        if not os.path.exists(DATABASE_PATH):
            return False
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        print("🔍 检查billing表结构...")
        cursor.execute("PRAGMA table_info(billing)")
        columns = [column[1] for column in cursor.fetchall()]
        
        fields_to_add = [
            ('consultant_id', 'INTEGER'),
            ('consultant_name', 'TEXT'),
            ('id_number', 'TEXT'),
            ('items_data', 'TEXT'),
            ('payments_data', 'TEXT'),
            ('referrer', 'TEXT'),
            ('category', 'TEXT')
        ]
        
        added_count = 0
        for field_name, field_type in fields_to_add:
            if field_name not in columns:
                print(f"添加字段: {field_name}")
                cursor.execute(f"ALTER TABLE billing ADD COLUMN {field_name} {field_type}")
                added_count += 1
            else:
                print(f"字段已存在: {field_name}")
        
        conn.commit()
        
        if added_count > 0:
            print(f"✅ billing表修复完成，新增 {added_count} 个字段")
        else:
            print("✅ billing表结构已是最新")
        
        return True
        
    except Exception as e:
        print(f"❌ 修复失败: {e}")
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()

def fix_users_table():
    """修复users表结构，添加缺失字段"""
    conn = None
    try:
        if not os.path.exists(DATABASE_PATH):
            return False
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        print("🔍 检查users表结构...")
        cursor.execute("PRAGMA table_info(users)")
        columns = [column[1] for column in cursor.fetchall()]
        
        fields_to_add = [
            ('store_id', 'INTEGER'),
            ('staff_id', 'INTEGER'),
            ('staff_code', 'TEXT')
        ]
        
        added_count = 0
        for field_name, field_type in fields_to_add:
            if field_name not in columns:
                print(f"添加字段: {field_name}")
                cursor.execute(f"ALTER TABLE users ADD COLUMN {field_name} {field_type}")
                added_count += 1
            else:
                print(f"字段已存在: {field_name}")
        
        conn.commit()
        
        if added_count > 0:
            print(f"✅ users表修复完成，新增 {added_count} 个字段")
        else:
            print("✅ users表结构已是最新")
        
        return True
        
    except Exception as e:
        print(f"❌ 修复失败: {e}")
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()

def fix_package_types_table():
    """修复package_types表结构，添加缺失字段（包括套票导入所需的original_price和package_price）"""
    conn = None
    try:
        if not os.path.exists(DATABASE_PATH):
            return False
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        print("🔍 检查package_types表结构...")
        cursor.execute("PRAGMA table_info(package_types)")
        columns = [column[1] for column in cursor.fetchall()]
        
        # 添加所有套票导入所需的字段
        fields_to_add = [
            ('package_id', 'TEXT'),
            ('main_category', 'TEXT'),
            ('sub_category', 'TEXT'),
            ('original_price', 'REAL DEFAULT 0'),  # 原价字段
            ('package_price', 'REAL DEFAULT 0'),   # 套票价格字段
            ('price', 'REAL DEFAULT 0'),
            ('value', 'REAL DEFAULT 0')
        ]
        
        added_count = 0
        for field_name, field_type in fields_to_add:
            if field_name not in columns:
                print(f"添加字段: {field_name}")
                try:
                    cursor.execute(f"ALTER TABLE package_types ADD COLUMN {field_name} {field_type}")
                    added_count += 1
                except sqlite3.OperationalError as e:
                    if "duplicate column" not in str(e):
                        raise
            else:
                print(f"字段已存在: {field_name}")
        
        # 更新现有记录的预设值（将price值复制到original_price和package_price）
        if added_count > 0:
            print("更新现有记录的预设值...")
            try:
                cursor.execute('''
                    UPDATE package_types 
                    SET original_price = COALESCE(original_price, price, 0),
                        package_price = COALESCE(package_price, price, 0),
                        price = COALESCE(price, original_price, 0),
                        value = COALESCE(value, 1)
                    WHERE original_price IS NULL OR original_price = 0 
                       OR package_price IS NULL OR package_price = 0
                ''')
                updated_rows = cursor.rowcount
                if updated_rows > 0:
                    print(f"✓ 更新了 {updated_rows} 条记录的预设值")
            except Exception as e:
                print(f"更新预设值时出现错误（可能是正常的）: {e}")
        
        conn.commit()
        
        if added_count > 0:
            print(f"✅ package_types表修复完成，新增 {added_count} 个字段")
        else:
            print("✅ package_types表结构已是最新")
        
        return True
        
    except Exception as e:
        print(f"❌ 修复失败: {e}")
        import traceback
        traceback.print_exc()
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()

def fix_package_data_table():
    """修复package_data表结构，添加套票导入所需的字段"""
    conn = None
    try:
        if not os.path.exists(DATABASE_PATH):
            return False
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        print("🔍 检查package_data表结构...")
        
        # 检查表是否存在
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='package_data'")
        if not cursor.fetchone():
            print("⚠️ package_data表不存在，跳过迁移")
            conn.close()
            return True
        
        cursor.execute("PRAGMA table_info(package_data)")
        columns = [column[1] for column in cursor.fetchall()]
        
        # 添加套票导入所需的字段
        fields_to_add = [
            ('original_price', 'REAL DEFAULT 0'),  # 原价字段
            ('package_price', 'REAL DEFAULT 0')    # 套票价格字段
        ]
        
        added_count = 0
        for field_name, field_type in fields_to_add:
            if field_name not in columns:
                print(f"添加字段: {field_name}")
                try:
                    cursor.execute(f"ALTER TABLE package_data ADD COLUMN {field_name} {field_type}")
                    added_count += 1
                except sqlite3.OperationalError as e:
                    if "duplicate column" not in str(e):
                        raise
            else:
                print(f"字段已存在: {field_name}")
        
        # 更新现有记录的预设值
        if added_count > 0:
            print("更新现有记录的预设值...")
            try:
                cursor.execute('''
                    UPDATE package_data 
                    SET original_price = COALESCE(original_price, price, 0),
                        package_price = COALESCE(package_price, price, 0)
                    WHERE original_price IS NULL OR original_price = 0 
                       OR package_price IS NULL OR package_price = 0
                ''')
                updated_rows = cursor.rowcount
                if updated_rows > 0:
                    print(f"✓ 更新了 {updated_rows} 条记录的预设值")
            except Exception as e:
                print(f"更新预设值时出现错误（可能是正常的）: {e}")
        
        conn.commit()
        
        if added_count > 0:
            print(f"✅ package_data表修复完成，新增 {added_count} 个字段")
        else:
            print("✅ package_data表结构已是最新")
        
        return True
        
    except Exception as e:
        print(f"❌ 修复失败: {e}")
        import traceback
        traceback.print_exc()
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()

def fix_package_usage_table():
    """修复package_usage表结构，添加缺失字段"""
    conn = None
    try:
        if not os.path.exists(DATABASE_PATH):
            return False
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        print("🔍 检查package_usage表结构...")
        cursor.execute("PRAGMA table_info(package_usage)")
        columns = [column[1] for column in cursor.fetchall()]
        
        if 'member_id' not in columns:
            print("添加字段: member_id")
            cursor.execute("ALTER TABLE package_usage ADD COLUMN member_id TEXT")
            conn.commit()
            print("✅ package_usage表修复完成")
        else:
            print("✅ package_usage表结构已是最新")
        
        return True
        
    except Exception as e:
        print(f"❌ 修复失败: {e}")
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()

def fix_admin_role_permissions():
    """确保 admin 角色拥有所有权限"""
    conn = None
    try:
        if not os.path.exists(DATABASE_PATH):
            print(f"❌ 数据库文件不存在: {DATABASE_PATH}")
            return False
            
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        print("🔍 检查 admin 角色权限...")
        
        # 获取 admin 角色
        cursor.execute("SELECT id FROM roles WHERE name = 'admin'")
        admin_role = cursor.fetchone()
        if not admin_role:
            print("⚠️ admin 角色不存在，跳过")
            conn.close()
            return True
        
        admin_role_id = admin_role[0]
        
        # 获取所有权限
        cursor.execute("SELECT id, name FROM permissions")
        all_permissions = cursor.fetchall()
        
        # 获取已分配的权限
        cursor.execute("""
            SELECT permission_id 
            FROM role_permissions 
            WHERE role_id = ?
        """, (admin_role_id,))
        existing_perms = set(row[0] for row in cursor.fetchall())
        
        # 分配缺失的权限
        added_count = 0
        for perm_id, perm_name in all_permissions:
            if perm_id not in existing_perms:
                try:
                    cursor.execute("""
                        INSERT INTO role_permissions (role_id, permission_id)
                        VALUES (?, ?)
                    """, (admin_role_id, perm_id))
                    added_count += 1
                except:
                    pass
        
        conn.commit()
        
        if added_count > 0:
            print(f"✅ 为 admin 角色添加了 {added_count} 个权限")
        else:
            print("✅ admin 角色权限已完整")
        
        conn.close()
        return True
        
    except Exception as e:
        print(f"❌ 修复 admin 权限失败: {e}")
        if conn:
            conn.rollback()
            conn.close()
        return False

def verify_migration():
    """验证迁移结果"""
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # 检查stores表字段
        cursor.execute("PRAGMA table_info(stores)")
        store_columns = [column[1] for column in cursor.fetchall()]
        
        required_store_fields = ['fax', 'email']
        missing_store_fields = [field for field in required_store_fields if field not in store_columns]
        
        if missing_store_fields:
            print(f"❌ 迁移失败: stores表缺少字段: {missing_store_fields}")
            return False
        
        # 检查appointments表字段
        cursor.execute("PRAGMA table_info(appointments)")
        appointment_columns = [column[1] for column in cursor.fetchall()]
        
        if 'appointment_category' not in appointment_columns:
            print("❌ 迁移失败: appointment_category字段不存在")
            return False
        
        # 检查appointments表的关键字段
        required_appointment_fields = ['gender', 'id_number', 'id_type', 'service_price', 'room_id']
        missing_appointment_fields = [field for field in required_appointment_fields if field not in appointment_columns]
        
        if missing_appointment_fields:
            print(f"❌ 迁移失败: appointments表缺少字段: {missing_appointment_fields}")
            return False
            
        # 检查members表字段
        cursor.execute("PRAGMA table_info(members)")
        member_columns = [column[1] for column in cursor.fetchall()]
        
        required_member_fields = ['area', 'occupation', 'source', 'source_notes', 'join_date', 'store_id', 'referrer', 'other_phone', 'name_zh', 'name_en']
        missing_fields = [field for field in required_member_fields if field not in member_columns]
        
        if missing_fields:
            print(f"❌ 迁移失败: members表缺少字段: {missing_fields}")
            return False
            
        print("✅ 所有必需字段都已存在")
        print(f"   - stores表字段数: {len(store_columns)}")
        print(f"   - appointments表字段数: {len(appointment_columns)}")
        print(f"   - members表字段数: {len(member_columns)}")
        return True
        
    except Exception as e:
        print(f"❌ 验证失败: {e}")
        return False
    finally:
        if conn:
            conn.close()

def ensure_tables_exist():
    """确保关键表存在（在迁移前调用）"""
    try:
        if not os.path.exists(DATABASE_PATH):
            print(f"⚠️ 数据库文件不存在，跳过表检查")
            return True
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        print("🔍 检查关键表是否存在...")
        
        # 创建 products 表（如果不存在）
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id TEXT UNIQUE,
                product_name TEXT NOT NULL,
                main_category TEXT,
                sub_category TEXT,
                price REAL DEFAULT 0,
                status TEXT DEFAULT '發售中',
                cost REAL DEFAULT 0,
                unit TEXT,
                stock_quantity INTEGER DEFAULT 0,
                safety_stock INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 创建 rooms 表（如果不存在）
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS rooms (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_name TEXT NOT NULL,
                room_type TEXT,
                capacity INTEGER,
                status TEXT DEFAULT 'available',
                store_id INTEGER,
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (store_id) REFERENCES stores(id)
            )
        """)
        
        # 创建 appointment_services 表（如果不存在）
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS appointment_services (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                appointment_id INTEGER NOT NULL,
                service_id INTEGER,
                service_name TEXT,
                service_price REAL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (appointment_id) REFERENCES appointments(id) ON DELETE CASCADE
            )
        """)
        
        conn.commit()
        conn.close()
        print("✅ 关键表检查完成（products, rooms, appointment_services）")
        return True
        
    except Exception as e:
        print(f"⚠️ 表检查失败: {e}")
        return True  # 继续执行，不中断迁移

def create_appointment_packages_table():
    """创建 appointment_packages 表，用于保存预约使用的套票信息"""
    conn = None
    try:
        if not os.path.exists(DATABASE_PATH):
            print(f"数据库文件不存在: {DATABASE_PATH}")
            return False
            
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        print("检查 appointment_packages 表...")
        
        # 检查表是否已存在
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='appointment_packages'")
        if cursor.fetchone():
            print("appointment_packages 表已存在")
            return True
        
        # 创建表
        print("创建 appointment_packages 表...")
        cursor.execute('''
            CREATE TABLE appointment_packages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                appointment_id INTEGER NOT NULL,
                member_package_id INTEGER NOT NULL,
                package_owner_member_id TEXT NOT NULL,
                package_owner_name TEXT,
                package_name TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (appointment_id) REFERENCES appointments(id) ON DELETE CASCADE,
                FOREIGN KEY (member_package_id) REFERENCES member_packages(id)
            )
        ''')
        
        # 创建索引
        print("创建索引...")
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_appointment_packages_appointment_id ON appointment_packages(appointment_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_appointment_packages_member_package_id ON appointment_packages(member_package_id)')
        
        conn.commit()
        print("appointment_packages 表创建成功！")
        
        return True
        
    except Exception as e:
        print(f"创建表失败: {e}")
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()

def fix_appointment_services_nullable():
    """修复 appointment_services 表，允许 service_id 为 NULL
    这样可以支持套票（套票没有对应的 service_id）
    """
    conn = None
    try:
        if not os.path.exists(DATABASE_PATH):
            print(f"数据库文件不存在: {DATABASE_PATH}")
            return False
            
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        print("检查 appointment_services 表结构...")
        
        # 检查表是否存在
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='appointment_services'")
        if not cursor.fetchone():
            print("appointment_services 表不存在，跳过修复")
            return True
        
        # 获取当前表结构
        cursor.execute("PRAGMA table_info(appointment_services)")
        columns = cursor.fetchall()
        
        # 检查 service_id 是否允许 NULL
        service_id_col = None
        for col in columns:
            if col[1] == 'service_id':
                service_id_col = col
                break
        
        if service_id_col and service_id_col[3] == 0:  # notnull = 0 表示允许 NULL
            print("service_id 字段已允许 NULL，无需修复")
            return True
        
        print("需要修复 service_id 字段，允许 NULL...")
        
        # 备份现有数据
        cursor.execute('SELECT COUNT(*) FROM appointment_services')
        count = cursor.fetchone()[0]
        print(f"当前有 {count} 条服务记录")
        
        if count > 0:
            print("备份现有数据...")
            cursor.execute('''
                CREATE TEMPORARY TABLE appointment_services_backup AS 
                SELECT * FROM appointment_services
            ''')
        
        # 删除旧表
        print("删除旧表...")
        cursor.execute('DROP TABLE appointment_services')
        
        # 创建新表（service_id 允许为 NULL）
        print("创建新表（允许 service_id 为 NULL）...")
        cursor.execute('''
            CREATE TABLE appointment_services (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                appointment_id INTEGER NOT NULL,
                service_id INTEGER,
                service_name TEXT NOT NULL,
                service_price REAL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (appointment_id) REFERENCES appointments (id) ON DELETE CASCADE
            )
        ''')
        
        # 重新创建索引
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_appointment_services_appointment_id ON appointment_services(appointment_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_appointment_services_service_id ON appointment_services(service_id)')
        
        # 恢复数据
        if count > 0:
            print("恢复数据...")
            cursor.execute('''
                INSERT INTO appointment_services (id, appointment_id, service_id, service_name, service_price, created_at)
                SELECT id, appointment_id, service_id, service_name, service_price, created_at
                FROM appointment_services_backup
            ''')
            print(f"已恢复 {count} 条记录")
            
            # 删除临时表
            cursor.execute('DROP TABLE appointment_services_backup')
        
        conn.commit()
        print("修复完成！现在可以插入套票服务（service_id 为 NULL）了")
        
        return True
        
    except Exception as e:
        print(f"修复失败: {e}")
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()

def main():
    """主函数"""
    print("开始执行Docker容器内的数据库迁移...")
    print(f"时间: {datetime.now()}")
    print(f"数据库路径: {DATABASE_PATH}")
    
    # 先确保关键表存在
    ensure_tables_exist()
    
    success = True
    
    # 执行预约类别迁移
    print("\n=== 预约类别字段迁移 ===")
    if not add_appointment_category_column():
        success = False
    
    # 执行stores表修复
    print("\n=== stores表结构修复 ===")
    if not fix_stores_table():
        success = False
    
    # 执行members表修复
    print("\n=== members表结构修复 ===")
    if not fix_members_table():
        success = False
    
    # 执行products表修复
    print("\n=== products表结构修复 ===")
    if not fix_products_table():
        success = False
    
    # 执行appointments表修复
    print("\n=== appointments表结构修复 ===")
    if not fix_appointments_table():
        success = False
    
    # 执行billing表修复
    print("\n=== billing表结构修复 ===")
    if not fix_billing_table():
        success = False
    
    # 执行users表修复
    print("\n=== users表结构修复 ===")
    if not fix_users_table():
        success = False
    
    # 执行package_types表修复
    print("\n=== package_types表结构修复 ===")
    if not fix_package_types_table():
        success = False
    
    # 执行package_data表修复
    print("\n=== package_data表结构修复 ===")
    if not fix_package_data_table():
        success = False
    
    # 执行package_usage表修复
    print("\n=== package_usage表结构修复 ===")
    if not fix_package_usage_table():
        success = False
    
    # 执行appointment_services表修复（支持套票）
    print("\n=== appointment_services表结构修复（支持套票）===")
    if not fix_appointment_services_nullable():
        success = False
    
    # 创建appointment_packages表（预约使用套票关系）
    print("\n=== 创建appointment_packages表（预约-套票关系）===")
    if not create_appointment_packages_table():
        success = False
    
    # 修复 admin 角色权限
    print("\n=== admin 角色权限修复 ===")
    if not fix_admin_role_permissions():
        success = False
    
    # 验证迁移结果
    print("\n=== 迁移验证 ===")
    if not verify_migration():
        success = False
    
    if success:
        print("\n✅ 迁移执行成功")
        print("✅ 所有预约记录都有预约类别")
        print("✅ 迁移验证成功")
    else:
        print("\n❌ 迁移执行失败")
        sys.exit(1)

if __name__ == "__main__":
    main() 