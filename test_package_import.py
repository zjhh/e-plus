#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
測試發票導入時自動創建套票功能
"""
import sqlite3
from datetime import datetime

DATABASE_PATH = 'data/eplus_system.db'

def check_package_types():
    """檢查套票類型表"""
    print("\n=== 檢查套票類型表 ===")
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT id, package_id, package_name, value, validity_days, status
        FROM package_types
        WHERE status = '啟用'
        LIMIT 10
    ''')
    
    results = cursor.fetchall()
    if results:
        print(f"找到 {len(results)} 個啟用的套票類型：")
        for row in results:
            print(f"  ID: {row[0]}, 編號: {row[1]}, 名稱: {row[2]}, 次數: {row[3]}, 有效期: {row[4]}天")
    else:
        print("⚠️ 未找到啟用的套票類型")
    
    conn.close()

def check_member_packages(member_id=None):
    """檢查會員套票記錄"""
    print(f"\n=== 檢查會員套票記錄 {f'(會員: {member_id})' if member_id else ''} ===")
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    if member_id:
        cursor.execute('''
            SELECT mp.id, mp.member_id, pt.package_name, mp.total_services, 
                   mp.used_services, mp.remaining_services, mp.status,
                   mp.purchase_date, mp.expiry_date, mp.notes
            FROM member_packages mp
            JOIN package_types pt ON mp.package_type_id = pt.id
            WHERE mp.member_id = ?
            ORDER BY mp.created_at DESC
            LIMIT 10
        ''', (member_id,))
    else:
        cursor.execute('''
            SELECT mp.id, mp.member_id, pt.package_name, mp.total_services, 
                   mp.used_services, mp.remaining_services, mp.status,
                   mp.purchase_date, mp.expiry_date, mp.notes
            FROM member_packages mp
            JOIN package_types pt ON mp.package_type_id = pt.id
            WHERE mp.notes LIKE '%從發票導入%'
            ORDER BY mp.created_at DESC
            LIMIT 10
        ''')
    
    results = cursor.fetchall()
    if results:
        print(f"找到 {len(results)} 個套票記錄：")
        for row in results:
            print(f"\n  套票ID: {row[0]}")
            print(f"  會員編號: {row[1]}")
            print(f"  套票名稱: {row[2]}")
            print(f"  總次數: {row[3]}, 已使用: {row[4]}, 剩餘: {row[5]}")
            print(f"  狀態: {row[6]}")
            print(f"  購買日期: {row[7]}, 到期日期: {row[8]}")
            print(f"  備註: {row[9]}")
    else:
        print("未找到從發票導入的套票記錄")
    
    conn.close()

def check_billing_items_with_package_category():
    """檢查發票中分類為套票的項目"""
    print("\n=== 檢查發票中的套票項目 ===")
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT id, bill_number, member_id, customer_name, bill_date, items_data
        FROM billing
        WHERE items_data LIKE '%套票%'
        ORDER BY created_at DESC
        LIMIT 5
    ''')
    
    results = cursor.fetchall()
    if results:
        print(f"找到 {len(results)} 張包含套票項目的發票：")
        for row in results:
            print(f"\n  發票ID: {row[0]}")
            print(f"  發票編號: {row[1]}")
            print(f"  會員編號: {row[2]}")
            print(f"  客戶名稱: {row[3]}")
            print(f"  發票日期: {row[4]}")
            
            # 解析項目數據
            import json
            try:
                items = json.loads(row[5]) if row[5] else []
                for item in items:
                    if '套票' in item.get('category', ''):
                        print(f"    - 項目: {item.get('name')}, 分類: {item.get('category')}, 數量: {item.get('quantity')}")
            except:
                pass
    else:
        print("未找到包含套票項目的發票")
    
    conn.close()

def create_test_csv():
    """創建測試用的CSV文件"""
    print("\n=== 創建測試CSV文件 ===")
    
    csv_content = """單據日期,單據編號,相關發票,單據類型,購買分店,會員編號,會員名稱,項目分類,項目名稱,到期日,數量,單價,項目金額
2025-10-12,TEST001,,,測試分店,C000001,測試會員,套票,測試套票A,,1,1000,1000
2025-10-12,TEST002,,,測試分店,C000002,測試會員2,服務,普通服務,,1,500,500
2025-10-12,TEST003,,,測試分店,C000001,測試會員,購買套票,測試套票B,,2,800,1600
"""
    
    with open('test_package_import.csv', 'w', encoding='utf-8-sig') as f:
        f.write(csv_content)
    
    print("✅ 測試CSV文件已創建: test_package_import.csv")
    print("\n可以通過以下步驟測試：")
    print("1. 確保數據庫中存在套票類型（package_types表中要有對應的套票）")
    print("2. 在系統中導入 test_package_import.csv 文件")
    print("3. 檢查是否自動創建了會員套票記錄")
    print("4. 在套票系統中查詢會員 C000001 和 C000002 的套票")

def main():
    print("=" * 60)
    print("套票自動導入功能測試工具")
    print("=" * 60)
    
    # 檢查套票類型
    check_package_types()
    
    # 檢查會員套票記錄
    check_member_packages()
    
    # 檢查發票中的套票項目
    check_billing_items_with_package_category()
    
    # 創建測試CSV
    create_test_csv()
    
    print("\n" + "=" * 60)
    print("測試完成！")
    print("=" * 60)

if __name__ == '__main__':
    main()

