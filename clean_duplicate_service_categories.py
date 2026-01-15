#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
清理服務類別表格中的重複資料
"""

import sqlite3
import os

def clean_duplicate_service_categories():
    """清理重複的服務類別資料"""
    
    db_path = 'eplus_system.db'
    
    if not os.path.exists(db_path):
        print(f"❌ 資料庫檔案不存在: {db_path}")
        return
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        print("🔍 檢查重複資料...")
        
        # 查找重複資料
        cursor.execute('''
            SELECT main_category, sub_category, COUNT(*) as count
            FROM service_categories 
            GROUP BY main_category, sub_category 
            HAVING COUNT(*) > 1
        ''')
        duplicates = cursor.fetchall()
        
        if not duplicates:
            print("✅ 沒有發現重複資料")
            return
        
        print(f"📋 發現 {len(duplicates)} 筆重複資料:")
        for main_cat, sub_cat, count in duplicates:
            print(f"  {main_cat} - {sub_cat} (重複 {count} 次)")
        
        # 清理重複資料，保留ID最小的記錄
        print("\n🔄 正在清理重複資料...")
        
        for main_cat, sub_cat, count in duplicates:
            # 查找該類別的所有記錄，按ID排序
            cursor.execute('''
                SELECT id FROM service_categories 
                WHERE main_category = ? AND sub_category = ?
                ORDER BY id ASC
            ''', (main_cat, sub_cat))
            
            ids = [row[0] for row in cursor.fetchall()]
            # 保留第一個ID，刪除其餘的
            ids_to_delete = ids[1:]
            
            for id_to_delete in ids_to_delete:
                cursor.execute('DELETE FROM service_categories WHERE id = ?', (id_to_delete,))
                print(f"  ✅ 已刪除重複記錄 ID: {id_to_delete} ({main_cat} - {sub_cat})")
        
        # 提交變更
        conn.commit()
        
        # 驗證清理結果
        cursor.execute('SELECT COUNT(*) FROM service_categories')
        final_count = cursor.fetchone()[0]
        print(f"\n📊 清理完成！服務類別表格現在共有 {final_count} 筆資料")
        
        # 再次檢查是否還有重複
        cursor.execute('''
            SELECT main_category, sub_category, COUNT(*) as count
            FROM service_categories 
            GROUP BY main_category, sub_category 
            HAVING COUNT(*) > 1
        ''')
        remaining_duplicates = cursor.fetchall()
        
        if not remaining_duplicates:
            print("✅ 重複資料已完全清理！")
        else:
            print(f"⚠️  仍有 {len(remaining_duplicates)} 筆重複資料")
        
    except Exception as e:
        print(f"❌ 清理過程中發生錯誤: {e}")
        if 'conn' in locals():
            conn.rollback()
    finally:
        if 'conn' in locals():
            conn.close()

if __name__ == "__main__":
    print("🚀 開始清理服務類別重複資料...")
    print("=" * 50)
    clean_duplicate_service_categories()
    print("=" * 50)
    print("✨ 操作完成！") 