#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
複製套票類別資料到服務類別
將 package_categories 表格中的所有主類別和次類別資料複製到 service_categories 表格
"""

import sqlite3
import os
from datetime import datetime

def copy_package_categories_to_service_categories():
    """將套票類別資料複製到服務類別"""
    
    # 資料庫檔案路徑
    db_path = 'eplus_system.db'
    
    if not os.path.exists(db_path):
        print(f"❌ 資料庫檔案不存在: {db_path}")
        return
    
    try:
        # 連接到資料庫
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        print("🔍 正在檢查套票類別資料...")
        
        # 查詢套票類別資料
        cursor.execute('SELECT main_category, sub_category FROM package_categories ORDER BY id ASC')
        package_categories = cursor.fetchall()
        
        if not package_categories:
            print("❌ 套票類別表格中沒有資料")
            return
        
        print(f"📋 找到 {len(package_categories)} 筆套票類別資料")
        
        # 檢查服務類別表格中是否已存在相同資料
        print("🔍 檢查服務類別表格中的現有資料...")
        cursor.execute('SELECT main_category, sub_category FROM service_categories')
        existing_service_categories = cursor.fetchall()
        
        # 將現有資料轉換為集合以便快速查找
        existing_set = set(existing_service_categories)
        
        # 過濾出需要新增的資料
        new_categories = []
        for main_cat, sub_cat in package_categories:
            if (main_cat, sub_cat) not in existing_set:
                new_categories.append((main_cat, sub_cat))
        
        if not new_categories:
            print("✅ 所有套票類別資料已存在於服務類別表格中")
            return
        
        print(f"📝 準備新增 {len(new_categories)} 筆新資料到服務類別表格")
        
        # 顯示要新增的資料（只顯示前10筆作為範例）
        print("\n📋 要新增的類別資料範例（前10筆）:")
        for i, (main_cat, sub_cat) in enumerate(new_categories[:10], 1):
            print(f"  {i}. 主類別: {main_cat}, 次類別: {sub_cat}")
        if len(new_categories) > 10:
            print(f"  ... 還有 {len(new_categories) - 10} 筆資料")
        
        # 開始複製資料
        print("\n🔄 正在複製資料...")
        current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        success_count = 0
        for main_cat, sub_cat in new_categories:
            try:
                cursor.execute('''
                    INSERT INTO service_categories (main_category, sub_category, created_at, updated_at)
                    VALUES (?, ?, ?, ?)
                ''', (main_cat, sub_cat, current_time, current_time))
                success_count += 1
                if success_count <= 10:  # 只顯示前10筆的詳細資訊
                    print(f"  ✅ 已新增: {main_cat} - {sub_cat}")
            except Exception as e:
                print(f"  ❌ 新增失敗: {main_cat} - {sub_cat}, 錯誤: {e}")
        
        # 提交變更
        conn.commit()
        
        print(f"\n✅ 複製完成！成功新增 {success_count} 筆資料到服務類別表格")
        
        # 顯示最終統計
        cursor.execute('SELECT COUNT(*) FROM service_categories')
        total_service_categories = cursor.fetchone()[0]
        print(f"📊 服務類別表格現在共有 {total_service_categories} 筆資料")
        
    except Exception as e:
        print(f"❌ 發生錯誤: {e}")
        if 'conn' in locals():
            conn.rollback()
    finally:
        if 'conn' in locals():
            conn.close()

if __name__ == "__main__":
    print("🚀 開始複製套票類別資料到服務類別...")
    print("=" * 50)
    copy_package_categories_to_service_categories()
    print("=" * 50)
    print("✨ 操作完成！") 