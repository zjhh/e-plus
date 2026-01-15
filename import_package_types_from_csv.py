#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
從CSV檔案匯入套票資料到package_types表格（正確欄位對應）
"""

import csv
import sqlite3
import os
import codecs

def import_package_types_from_csv():
    """從CSV檔案匯入套票資料"""
    
    csv_file = '套票資料列表_20250703.csv'
    db_path = 'eplus_system.db'
    
    if not os.path.exists(csv_file):
        print(f"❌ CSV檔案不存在: {csv_file}")
        return
    
    if not os.path.exists(db_path):
        print(f"❌ 資料庫檔案不存在: {db_path}")
        return
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        print("🔍 開始匯入套票資料...")
        
        # 先清空現有資料（可選）
        cursor.execute('DELETE FROM package_types')
        print("🗑️ 已清空現有套票資料")
        
        # 讀取CSV檔案，處理BOM
        with codecs.open(csv_file, 'r', encoding='utf-8-sig') as file:
            csv_reader = csv.DictReader(file)
            
            imported_count = 0
            skipped_count = 0
            
            for row in csv_reader:
                try:
                    package_id = row['套票編號'].strip()
                    package_name = row['套票名稱'].strip()
                    main_category = row['主類別'].strip()
                    sub_category = row['次類別'].strip()
                    price = float(row['售價']) if row['售價'].strip() else 0
                    value = float(row['套票值']) if row['套票值'].strip() else price
                    validity_days = int(row['預設有效期']) if row['預設有效期'].strip() else 12
                    status = row['狀態'].strip() if row['狀態'].strip() else '發售中'
                    
                    # 驗證必要欄位
                    if not package_id or not package_name or not main_category:
                        print(f"⚠️ 跳過資料：缺少必要欄位 - {row}")
                        skipped_count += 1
                        continue
                    
                    # 插入資料
                    cursor.execute('''
                        INSERT INTO package_types (
                            package_id, package_name, main_category, sub_category, price, value, validity_days, status, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                    ''', (package_id, package_name, main_category, sub_category, price, value, validity_days, status))
                    
                    imported_count += 1
                    if imported_count % 50 == 0:
                        print(f"📊 已匯入 {imported_count} 筆資料...")
                except Exception as e:
                    print(f"❌ 匯入失敗 - {row}: {e}")
                    skipped_count += 1
                    continue
        
        # 提交變更
        conn.commit()
        
        print(f"\n✅ 匯入完成！")
        print(f"📊 成功匯入: {imported_count} 筆")
        print(f"⚠️ 跳過: {skipped_count} 筆")
        
        # 驗證匯入結果
        cursor.execute('SELECT COUNT(*) FROM package_types')
        total_count = cursor.fetchone()[0]
        print(f"📋 資料庫總計: {total_count} 筆套票資料")
        
        # 顯示前幾筆資料作為範例
        cursor.execute('SELECT package_id, package_name, price, value, status FROM package_types LIMIT 5')
        sample_data = cursor.fetchall()
        print(f"\n📋 範例資料:")
        for row in sample_data:
            print(f"  {row[0]} - {row[1]} 售價:{row[2]} 套票值:{row[3]} 狀態:{row[4]}")
        
        conn.close()
        
    except Exception as e:
        print(f"❌ 匯入過程發生錯誤: {e}")
        if 'conn' in locals():
            conn.close()

if __name__ == "__main__":
    import_package_types_from_csv() 