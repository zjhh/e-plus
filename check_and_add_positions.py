#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
检查并添加必需的职位（顧問、介紹人）
"""

import sqlite3
import os

# 数据库路径（与app.py保持一致）
import os
DATABASE_PATH = os.path.join(os.path.dirname(__file__), 'data', 'eplus_system.db')

def check_and_add_positions():
    """检查并添加必需的职位"""
    if not os.path.exists(DATABASE_PATH):
        print(f"❌ 数据库文件不存在: {DATABASE_PATH}")
        return False
    
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    # 确保positions表存在
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS positions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 需要添加的职位
    required_positions = ['顧問', '介紹人']
    
    added_count = 0
    existing_count = 0
    
    for position_name in required_positions:
        # 检查职位是否已存在
        cursor.execute('SELECT id FROM positions WHERE name = ?', (position_name,))
        existing = cursor.fetchone()
        
        if existing:
            print(f"✅ 职位 '{position_name}' 已存在 (ID: {existing[0]})")
            existing_count += 1
        else:
            # 添加职位
            try:
                cursor.execute('INSERT INTO positions (name) VALUES (?)', (position_name,))
                position_id = cursor.lastrowid
                print(f"✅ 已添加职位 '{position_name}' (ID: {position_id})")
                added_count += 1
            except sqlite3.IntegrityError:
                print(f"⚠️ 职位 '{position_name}' 添加失败（可能已存在）")
    
    conn.commit()
    conn.close()
    
    print(f"\n📊 总结:")
    print(f"   - 已存在: {existing_count} 个职位")
    print(f"   - 新添加: {added_count} 个职位")
    print(f"   - 总计: {len(required_positions)} 个必需职位")
    
    return added_count > 0 or existing_count == len(required_positions)

if __name__ == '__main__':
    print("🔍 检查并添加必需的职位...")
    print("=" * 50)
    success = check_and_add_positions()
    print("=" * 50)
    if success:
        print("✅ 职位检查完成！")
    else:
        print("❌ 职位检查失败！")
