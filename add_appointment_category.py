#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
为appointments表添加appointment_category字段的迁移脚本
"""

import sqlite3
import os

# 数据库路径
DATABASE_PATH = 'data/eplus_system.db'

def add_appointment_category_column():
    """为appointments表添加appointment_category字段"""
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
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
        
    except Exception as e:
        print(f"❌ 错误: {e}")
        if conn:
            conn.rollback()
    finally:
        if conn:
            conn.close()

if __name__ == "__main__":
    print("开始执行预约类别字段迁移...")
    add_appointment_category_column()
    print("迁移完成!") 