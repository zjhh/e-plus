#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
從CSV檔案匯入產品資料到products表格
"""

import csv
import sqlite3
import os
import codecs
from datetime import datetime

def import_products_from_csv():
    """從CSV檔案匯入產品資料"""
    
    csv_file = '產品資料列表_20250703.csv'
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
        
        print("🔍 開始匯入產品資料...")
        
        # 先清空現有資料（可選）
        cursor.execute('DELETE FROM products')
        print("🗑️ 已清空現有產品資料")
        
        # 讀取CSV檔案，處理BOM
        with codecs.open(csv_file, 'r', encoding='utf-8-sig') as file:
            csv_reader = csv.DictReader(file)
            
            imported_count = 0
            skipped_count = 0
            
            for row in csv_reader:
                try:
                    # 提取資料
                    product_id = row.get('產品編號', '').strip()
                    product_name = row.get('產品名稱', '').strip()
                    main_category = row.get('主類別', '').strip()
                    sub_category = row.get('次類別', '').strip()
                    price_str = row.get('售價', '0').strip()
                    status = row.get('狀態', '發售中').strip()
                    
                    # 驗證必填欄位
                    if not product_id or not product_name or not main_category:
                        print(f"⚠️ 跳過資料不完整: {product_id} - {product_name}")
                        skipped_count += 1
                        continue
                    
                    # 處理價格
                    try:
                        price = float(price_str) if price_str else 0.0
                    except ValueError:
                        price = 0.0
                    
                    # 插入資料庫
                    now = datetime.now()
                    cursor.execute('''
                        INSERT INTO products (product_id, product_name, main_category, sub_category, price, status, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (product_id, product_name, main_category, sub_category, price, status, now, now))
                    
                    imported_count += 1
                    
                    # 顯示前幾筆資料作為範例
                    if imported_count <= 5:
                        print(f"✅ {product_id} - {product_name} 售價:{price} 狀態:{status}")
                    
                except Exception as e:
                    print(f"❌ 匯入失敗: {row.get('產品編號', 'Unknown')} - {e}")
                    skipped_count += 1
                    continue
        
        conn.commit()
        conn.close()
        
        print(f"\n📊 匯入完成!")
        print(f"✅ 成功匯入: {imported_count} 筆")
        print(f"⚠️ 跳過: {skipped_count} 筆")
        
    except Exception as e:
        print(f"❌ 匯入過程發生錯誤: {e}")
        if 'conn' in locals():
            conn.close()

if __name__ == "__main__":
    import_products_from_csv() 