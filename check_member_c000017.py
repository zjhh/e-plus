#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sqlite3

def check_member_c000017():
    """检查会员C000017的套票情况"""
    
    try:
        # 检查data目录下的数据库
        conn = sqlite3.connect('data/eplus_system.db')
        cursor = conn.cursor()
        
        print("=== 检查会员 C000017 (data/eplus_system.db) ===")
        
        # 1. 检查会员是否存在
        cursor.execute("SELECT * FROM members WHERE member_id = ?", ('C000017',))
        member = cursor.fetchone()
        
        if member:
            print("✅ 会员存在")
            print(f"  会员ID: {member[0]}")
            print(f"  姓名: {member[1]}")
            print(f"  其他信息: {member[2:] if len(member) > 2 else '无'}")
        else:
            print("❌ 会员不存在")
            return
        
        # 2. 检查套票记录
        print("\n=== 套票记录检查 ===")
        cursor.execute("""
            SELECT mp.*, pt.package_name 
            FROM member_packages mp 
            LEFT JOIN package_types pt ON mp.package_type_id = pt.id 
            WHERE mp.member_id = ?
        """, ('C000017',))
        
        packages = cursor.fetchall()
        
        if packages:
            print(f"✅ 找到 {len(packages)} 条套票记录")
            for i, pkg in enumerate(packages, 1):
                print(f"\n套票 {i}:")
                print(f"  ID: {pkg[0]}")
                print(f"  会员ID: {pkg[1]}")
                print(f"  套票类型ID: {pkg[2]}")
                print(f"  购买日期: {pkg[3]}")
                print(f"  到期日期: {pkg[4]}")
                print(f"  总次数: {pkg[5]}")
                print(f"  已用次数: {pkg[6]}")
                print(f"  剩余次数: {pkg[7]}")
                print(f"  状态: {pkg[8]}")
                print(f"  购买金额: {pkg[9]}")
                print(f"  套票名称: {pkg[11] if len(pkg) > 11 else '未知'}")
        else:
            print("❌ 没有找到套票记录")
            
        # 2.1 检查是否有member_packages表
        print("\n=== 检查member_packages表 ===")
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='member_packages'")
        table_exists = cursor.fetchone()
        if table_exists:
            print("✅ member_packages表存在")
            cursor.execute("SELECT COUNT(*) FROM member_packages")
            count = cursor.fetchone()[0]
            print(f"member_packages表中有 {count} 条记录")
        else:
            print("❌ member_packages表不存在")
        
        # 3. 检查所有套票类型
        print("\n=== 可用套票类型 ===")
        cursor.execute("SELECT id, package_name, value, validity_days FROM package_types")
        package_types = cursor.fetchall()
        
        if package_types:
            print(f"找到 {len(package_types)} 种套票类型:")
            for pt in package_types:
                print(f"  ID: {pt[0]}, 名称: {pt[1]}, 价值: {pt[2]}, 有效期: {pt[3]}天")
        
        # 4. 检查所有会员
        print("\n=== 所有会员列表 ===")
        cursor.execute("SELECT member_id, member_name FROM members ORDER BY member_id")
        all_members = cursor.fetchall()
        
        if all_members:
            print(f"总共有 {len(all_members)} 个会员:")
            for member in all_members:
                print(f"  {member[0]}: {member[1]}")
        else:
            print("没有找到任何会员")
        
        # 5. 检查以C开头的会员
        print("\n=== 以C开头的会员 ===")
        cursor.execute("SELECT member_id, member_name FROM members WHERE member_id LIKE 'C%' ORDER BY member_id")
        c_members = cursor.fetchall()
        
        if c_members:
            print(f"找到 {len(c_members)} 个以C开头的会员:")
            for member in c_members:
                print(f"  {member[0]}: {member[1]}")
        else:
            print("没有找到以C开头的会员")
        
        # 6. 检查是否有其他数据库文件
        print("\n=== 检查其他数据库文件 ===")
        import os
        db_files = ['eplus_system.db', 'eplus.db', 'database.db']
        for db_file in db_files:
            if os.path.exists(db_file):
                size = os.path.getsize(db_file)
                print(f"  {db_file}: {size} 字节")
        
        conn.close()
        
    except Exception as e:
        print(f"检查过程中出错: {e}")

if __name__ == "__main__":
    check_member_c000017()
