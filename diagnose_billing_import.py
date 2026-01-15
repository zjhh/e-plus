#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
診斷發票導入問題 - 檢查為什麼數據刷新後不見
"""
import sqlite3
import os
from datetime import datetime

DATABASE_PATH = 'data/eplus_system.db'

def check_database_file():
    """檢查數據庫文件"""
    print("\n=== 檢查數據庫文件 ===")
    
    if os.path.exists(DATABASE_PATH):
        file_size = os.path.getsize(DATABASE_PATH)
        file_mtime = datetime.fromtimestamp(os.path.getmtime(DATABASE_PATH))
        print(f"✅ 數據庫文件存在: {DATABASE_PATH}")
        print(f"   大小: {file_size:,} 字節")
        print(f"   最後修改時間: {file_mtime}")
        
        # 檢查文件權限
        if os.access(DATABASE_PATH, os.R_OK):
            print(f"   ✅ 可讀")
        else:
            print(f"   ❌ 不可讀")
            
        if os.access(DATABASE_PATH, os.W_OK):
            print(f"   ✅ 可寫")
        else:
            print(f"   ❌ 不可寫")
    else:
        print(f"❌ 數據庫文件不存在: {DATABASE_PATH}")
        return False
    
    return True

def check_billing_table():
    """檢查billing表結構和數據"""
    print("\n=== 檢查billing表 ===")
    
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        # 檢查表是否存在
        cursor.execute("""
            SELECT name FROM sqlite_master 
            WHERE type='table' AND name='billing'
        """)
        
        if not cursor.fetchone():
            print("❌ billing表不存在")
            conn.close()
            return False
        
        print("✅ billing表存在")
        
        # 檢查記錄數量
        cursor.execute("SELECT COUNT(*) FROM billing")
        count = cursor.fetchone()[0]
        print(f"   記錄總數: {count}")
        
        # 檢查最近的記錄
        cursor.execute("""
            SELECT id, bill_number, bill_date, customer_name, total_amount, status, created_at
            FROM billing
            ORDER BY created_at DESC
            LIMIT 5
        """)
        
        recent_records = cursor.fetchall()
        if recent_records:
            print(f"\n   最近的5條記錄:")
            for record in recent_records:
                print(f"     ID: {record[0]}, 單號: {record[1]}, 日期: {record[2]}, "
                      f"客戶: {record[3]}, 金額: {record[4]}, 狀態: {record[5]}, "
                      f"創建時間: {record[6]}")
        else:
            print("   ⚠️ 沒有記錄")
        
        # 檢查今天的記錄
        today = datetime.now().strftime('%Y-%m-%d')
        cursor.execute("""
            SELECT COUNT(*) FROM billing
            WHERE DATE(created_at) = ?
        """, (today,))
        today_count = cursor.fetchone()[0]
        print(f"\n   今天創建的記錄數: {today_count}")
        
        conn.close()
        return True
        
    except Exception as e:
        print(f"❌ 檢查billing表時出錯: {e}")
        return False

def check_transaction_log():
    """檢查operation_logs表，查看導入操作記錄"""
    print("\n=== 檢查操作日誌 ===")
    
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        # 檢查最近的導入操作
        cursor.execute("""
            SELECT user_id, username, action, module, details, created_at
            FROM operation_logs
            WHERE module = 'billing' AND action = 'import'
            ORDER BY created_at DESC
            LIMIT 5
        """)
        
        logs = cursor.fetchall()
        if logs:
            print(f"✅ 找到 {len(logs)} 條導入日誌:")
            for log in logs:
                print(f"   用戶: {log[1]}, 操作: {log[2]}, 詳情: {log[4]}, 時間: {log[5]}")
        else:
            print("⚠️ 沒有找到導入操作日誌")
        
        conn.close()
        
    except Exception as e:
        print(f"⚠️ 檢查操作日誌時出錯: {e}")

def test_write_permission():
    """測試數據庫寫入權限"""
    print("\n=== 測試數據庫寫入權限 ===")
    
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        # 嘗試插入一條測試記錄
        test_bill_number = f"TEST-{datetime.now().strftime('%Y%m%d%H%M%S')}"
        
        cursor.execute("""
            INSERT INTO billing (
                bill_number, customer_name, bill_date, status, 
                total_amount, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            test_bill_number,
            '測試客戶',
            datetime.now().strftime('%Y-%m-%d'),
            '測試',
            0,
            datetime.now(),
            datetime.now()
        ))
        
        # 提交事務
        conn.commit()
        print(f"✅ 成功插入測試記錄: {test_bill_number}")
        
        # 查詢剛插入的記錄
        cursor.execute("SELECT * FROM billing WHERE bill_number = ?", (test_bill_number,))
        record = cursor.fetchone()
        
        if record:
            print(f"✅ 成功查詢到測試記錄")
        else:
            print(f"❌ 無法查詢到剛插入的記錄")
        
        # 刪除測試記錄
        cursor.execute("DELETE FROM billing WHERE bill_number = ?", (test_bill_number,))
        conn.commit()
        print(f"✅ 已刪除測試記錄")
        
        conn.close()
        return True
        
    except Exception as e:
        print(f"❌ 寫入測試失敗: {e}")
        if conn:
            conn.rollback()
            conn.close()
        return False

def check_database_locks():
    """檢查數據庫鎖定狀態"""
    print("\n=== 檢查數據庫鎖定狀態 ===")
    
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        # 嘗試獲取寫鎖
        cursor.execute("BEGIN IMMEDIATE")
        conn.commit()
        print("✅ 數據庫沒有被鎖定")
        
        conn.close()
        return True
        
    except sqlite3.OperationalError as e:
        print(f"⚠️ 數據庫可能被鎖定: {e}")
        return False
    except Exception as e:
        print(f"❌ 檢查鎖定狀態時出錯: {e}")
        return False

def main():
    print("=" * 60)
    print("發票導入問題診斷工具")
    print("=" * 60)
    
    # 執行所有檢查
    checks = [
        ("數據庫文件", check_database_file),
        ("billing表", check_billing_table),
        ("操作日誌", check_transaction_log),
        ("寫入權限", test_write_permission),
        ("數據庫鎖定", check_database_locks),
    ]
    
    results = {}
    for check_name, check_func in checks:
        try:
            results[check_name] = check_func()
        except Exception as e:
            print(f"\n❌ 執行 {check_name} 檢查時發生錯誤: {e}")
            results[check_name] = False
    
    # 總結
    print("\n" + "=" * 60)
    print("診斷總結")
    print("=" * 60)
    
    all_passed = all(results.values())
    
    if all_passed:
        print("✅ 所有檢查通過，數據庫運行正常")
        print("\n可能的原因：")
        print("1. 前端查詢條件過濾了數據（檢查店鋪、日期、狀態等篩選）")
        print("2. 瀏覽器緩存問題（嘗試強制刷新 Ctrl+F5）")
        print("3. 時區問題導致日期顯示不正確")
    else:
        print("❌ 發現問題：")
        for check_name, result in results.items():
            if not result:
                print(f"   - {check_name} 檢查失敗")
        
        print("\n建議：")
        print("1. 檢查數據庫文件權限")
        print("2. 確認應用程序有寫入權限")
        print("3. 檢查是否有其他進程正在使用數據庫")
        print("4. 查看應用程序日誌了解詳細錯誤")
    
    print("\n" + "=" * 60)

if __name__ == '__main__':
    main()

