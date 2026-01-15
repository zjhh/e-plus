#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sqlite3
from datetime import datetime

def clear_operation_logs():
    """清空系統記錄表中的所有數據"""
    
    try:
        # 連接到資料庫
        conn = sqlite3.connect('eplus_system.db')
        cursor = conn.cursor()
        
        # 先檢查現有記錄數
        cursor.execute('SELECT COUNT(*) FROM operation_logs')
        current_count = cursor.fetchone()[0]
        
        print(f"📊 當前系統記錄數: {current_count}")
        
        if current_count == 0:
            print("✅ 系統記錄表已經是空的")
            return
        
        # 確認是否要清空
        print(f"⚠️  即將清空 {current_count} 條系統記錄")
        confirm = input("確定要清空所有系統記錄嗎？(y/N): ")
        
        if confirm.lower() != 'y':
            print("❌ 操作已取消")
            return
        
        # 清空表
        cursor.execute('DELETE FROM operation_logs')
        
        # 重置自增ID
        cursor.execute('DELETE FROM sqlite_sequence WHERE name="operation_logs"')
        
        # 提交更改
        conn.commit()
        
        # 驗證清空結果
        cursor.execute('SELECT COUNT(*) FROM operation_logs')
        new_count = cursor.fetchone()[0]
        
        print(f"✅ 系統記錄表已清空")
        print(f"📊 清空後記錄數: {new_count}")
        
        conn.close()
        
    except Exception as e:
        print(f"❌ 清空系統記錄失敗: {e}")
        if 'conn' in locals():
            conn.close()

if __name__ == "__main__":
    print("🧹 清空系統記錄表")
    print("=" * 50)
    clear_operation_logs()
    print("=" * 50)
    print("🎉 操作完成") 