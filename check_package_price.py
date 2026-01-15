#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查套票价格问题"""

import sqlite3

# 连接数据库
conn = sqlite3.connect('data/eplus_system.db', timeout=10)
cursor = conn.cursor()

print("=" * 60)
print("检查 DXT 套票类型")
print("=" * 60)

# 查询DXT套票
cursor.execute('''
    SELECT package_id, package_name, price, value, validity_days 
    FROM package_types 
    WHERE package_name LIKE '%DXT%' OR package_id LIKE '%DXT%'
''')
rows = cursor.fetchall()

if rows:
    print(f"\n找到 {len(rows)} 个匹配的套票类型:\n")
    for row in rows:
        print(f"套票ID: {row[0]}")
        print(f"套票名称: {row[1]}")
        print(f"价格: {row[2]}")
        print(f"次数/值: {row[3]}")
        print(f"有效期(天): {row[4]}")
        print("-" * 40)
else:
    print("\n❌ 未找到 DXT 套票类型！")
    print("\n这就是为什么导入时金额为0的原因。")
    print("\n解决方案：")
    print("1. 在套票管理中创建 DXT 套票类型")
    print("2. 设置正确的价格（例如：$1100）")
    print("3. 重新导入CSV文件")

# 查询所有套票类型
print("\n" + "=" * 60)
print("所有套票类型列表（前20个）")
print("=" * 60 + "\n")

cursor.execute('''
    SELECT package_id, package_name, price 
    FROM package_types 
    ORDER BY id DESC 
    LIMIT 20
''')
all_packages = cursor.fetchall()

if all_packages:
    for pkg in all_packages:
        print(f"ID: {pkg[0]:20s} 名称: {pkg[1]:30s} 价格: ${pkg[2] if pkg[2] else '未设置'}")
else:
    print("套票类型表为空")

# 检查发票INV-202510-1013的项目数据
print("\n" + "=" * 60)
print("检查发票 INV-202510-1013 的项目数据")
print("=" * 60 + "\n")

cursor.execute('''
    SELECT items_data, total_amount 
    FROM billing 
    WHERE bill_number = 'INV-202510-1013'
''')
bill = cursor.fetchone()

if bill:
    import json
    items_data = bill[0]
    total_amount = bill[1]
    
    print(f"发票总金额: ${total_amount}")
    print(f"\n项目数据:")
    
    if items_data:
        try:
            items = json.loads(items_data)
            for i, item in enumerate(items, 1):
                print(f"\n项目 {i}:")
                print(f"  类别: {item.get('category', '')}")
                print(f"  名称: {item.get('name', '')}")
                print(f"  数量: {item.get('quantity', 0)}")
                print(f"  金额: ${item.get('amount', 0)}")
                print(f"  小计: ${item.get('subtotal', 0)}")
        except:
            print("  无法解析项目数据")
    else:
        print("  项目数据为空")
else:
    print("未找到该发票")

conn.close()

print("\n" + "=" * 60)
print("检查完成")
print("=" * 60)

