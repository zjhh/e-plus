#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
驗證套票類別複製到服務類別的結果
"""

import sqlite3
import os

def verify_copy_result():
    """驗證複製結果"""
    
    db_path = 'eplus_system.db'
    
    if not os.path.exists(db_path):
        print(f"❌ 資料庫檔案不存在: {db_path}")
        return
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        print("🔍 驗證複製結果...")
        print("=" * 50)
        
        # 查詢套票類別數量
        cursor.execute('SELECT COUNT(*) FROM package_categories')
        package_count = cursor.fetchone()[0]
        print(f"📊 套票類別表格: {package_count} 筆資料")
        
        # 查詢服務類別數量
        cursor.execute('SELECT COUNT(*) FROM service_categories')
        service_count = cursor.fetchone()[0]
        print(f"📊 服務類別表格: {service_count} 筆資料")
        
        # 檢查是否所有套票類別都已複製到服務類別
        cursor.execute('''
            SELECT COUNT(*) FROM package_categories pc
            WHERE EXISTS (
                SELECT 1 FROM service_categories sc 
                WHERE sc.main_category = pc.main_category 
                AND sc.sub_category = pc.sub_category
            )
        ''')
        copied_count = cursor.fetchone()[0]
        print(f"📋 已複製的類別: {copied_count} 筆")
        
        if copied_count == package_count:
            print("✅ 所有套票類別都已成功複製到服務類別！")
        else:
            print(f"⚠️  有 {package_count - copied_count} 筆資料未成功複製")
        
        # 顯示一些範例資料
        print("\n📋 服務類別表格中的範例資料（前10筆）:")
        cursor.execute('SELECT main_category, sub_category FROM service_categories ORDER BY id ASC LIMIT 10')
        examples = cursor.fetchall()
        
        for i, (main_cat, sub_cat) in enumerate(examples, 1):
            print(f"  {i}. {main_cat} - {sub_cat}")
        
        # 檢查是否有重複資料
        cursor.execute('''
            SELECT main_category, sub_category, COUNT(*) as count
            FROM service_categories 
            GROUP BY main_category, sub_category 
            HAVING COUNT(*) > 1
        ''')
        duplicates = cursor.fetchall()
        
        if duplicates:
            print(f"\n⚠️  發現 {len(duplicates)} 筆重複資料:")
            for main_cat, sub_cat, count in duplicates[:5]:  # 只顯示前5筆
                print(f"  {main_cat} - {sub_cat} (重複 {count} 次)")
        else:
            print("\n✅ 沒有發現重複資料")
        
    except Exception as e:
        print(f"❌ 驗證過程中發生錯誤: {e}")
    finally:
        if 'conn' in locals():
            conn.close()

if __name__ == "__main__":
    verify_copy_result() 