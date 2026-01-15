#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据库性能优化脚本
用于优化SQLite数据库性能
"""

import sqlite3
import os
import time

def optimize_database():
    """优化数据库性能"""
    db_path = 'data/eplus_system.db'
    
    # 检查数据库文件是否存在
    if not os.path.exists(db_path):
        print(f"❌ 数据库文件不存在: {db_path}")
        return False
    
    conn = None
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        print("🔧 开始数据库优化...")
        
        # 1. 启用WAL模式（提高并发性能）
        cursor.execute("PRAGMA journal_mode=WAL;")
        print("✅ 启用WAL模式")
        
        # 2. 设置同步模式为NORMAL（提高写入性能）
        cursor.execute("PRAGMA synchronous=NORMAL;")
        print("✅ 设置同步模式为NORMAL")
        
        # 3. 设置缓存大小
        cursor.execute("PRAGMA cache_size=-64000;")
        print("✅ 设置缓存大小")
        
        # 4. 设置页面大小
        cursor.execute("PRAGMA page_size=4096;")
        print("✅ 设置页面大小")
        
        # 5. 执行VACUUM（清理碎片）
        print("正在执行VACUUM...")
        cursor.execute("VACUUM;")
        print("✅ 执行VACUUM完成")
        
        # 6. 重新分析统计信息
        cursor.execute("ANALYZE;")
        print("✅ 重新分析统计信息")
        
        conn.commit()
        print("✅ 数据库优化完成")
        return True
        
    except Exception as e:
        print(f"❌ 数据库优化失败: {e}")
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()

def check_database_health():
    """检查数据库健康状况"""
    db_path = 'data/eplus_system.db'
    
    if not os.path.exists(db_path):
        print(f"❌ 数据库文件不存在: {db_path}")
        return False
    
    conn = None
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        print("🔍 检查数据库健康状况...")
        
        # 检查表数量
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
        tables = cursor.fetchall()
        print(f"📊 数据库表数量: {len(tables)}")
        
        # 检查主要表的数据量
        main_tables = ['members', 'appointments', 'billing', 'users']
        for table in main_tables:
            try:
                cursor.execute(f"SELECT COUNT(*) FROM {table};")
                count = cursor.fetchone()[0]
                print(f"📊 {table}表记录数: {count}")
            except:
                print(f"⚠️ {table}表不存在或无法访问")
        
        # 检查数据库大小
        db_size = os.path.getsize(db_path)
        print(f"📊 数据库文件大小: {db_size / (1024*1024):.2f} MB")
        
        print("✅ 数据库健康检查完成")
        return True
        
    except Exception as e:
        print(f"❌ 数据库健康检查失败: {e}")
        return False
    finally:
        if conn:
            conn.close()

def main():
    """主函数"""
    print("开始数据库性能优化流程...")
    
    # 检查数据库健康状态
    if not check_database_health():
        print("❌ 数据库健康检查失败")
        return False
    
    # 执行优化
    if not optimize_database():
        print("❌ 数据库优化失败")
        return False
    
    # 再次检查健康状态
    print("\n🔍 优化后健康检查...")
    check_database_health()
    
    print("✅ 数据库性能优化流程完成")
    return True

if __name__ == "__main__":
    main()