#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sqlite3

conn = sqlite3.connect('data/eplus_system.db')
cursor = conn.cursor()

print("=== 会员C000017套票检查 ===\n")

# 检查会员
cursor.execute("SELECT member_id, member_name FROM members WHERE member_id = 'C000017'")
member = cursor.fetchone()
print(f"会员信息: {member}")

# 检查套票表是否存在
cursor.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='member_packages'")
has_table = cursor.fetchone()[0]
print(f"\nmember_packages表存在: {has_table > 0}")

if has_table:
    # 检查该会员的套票
    cursor.execute("""
        SELECT COUNT(*) FROM member_packages WHERE member_id = 'C000017'
    """)
    count = cursor.fetchone()[0]
    print(f"C000017的套票数量: {count}")
    
    if count > 0:
        cursor.execute("""
            SELECT id, package_type_id, remaining_services, status 
            FROM member_packages 
            WHERE member_id = 'C000017'
        """)
        packages = cursor.fetchall()
        print("\n套票详情:")
        for pkg in packages:
            print(f"  ID: {pkg[0]}, 类型ID: {pkg[1]}, 剩余次数: {pkg[2]}, 状态: {pkg[3]}")

conn.close()
