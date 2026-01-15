#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
解鎖被鎖定的賬號
"""

import sqlite3
import os

# 配置
DATABASE_PATH = "data/eplus_system.db"

def unlock_account(username):
    """解鎖指定賬號"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        # 檢查賬號是否存在
        cursor.execute('SELECT id, username, status, failed_login_attempts, locked_until FROM users WHERE username = ?', (username,))
        user = cursor.fetchone()
        
        if not user:
            print(f"❌ 賬號 {username} 不存在")
            return False
            
        user_id, db_username, status, failed_attempts, locked_until = user
        
        print(f"📋 賬號信息:")
        print(f"   - 用戶名: {db_username}")
        print(f"   - 狀態: {status}")
        print(f"   - 失敗次數: {failed_attempts}")
        print(f"   - 鎖定時間: {locked_until}")
        
        # 解鎖賬號
        cursor.execute('''
            UPDATE users 
            SET failed_login_attempts = 0, locked_until = NULL 
            WHERE username = ?
        ''', (username,))
        
        conn.commit()
        conn.close()
        
        print(f"✅ 賬號 {username} 已成功解鎖")
        return True
        
    except Exception as e:
        print(f"❌ 解鎖賬號時發生錯誤: {e}")
        return False

def list_locked_accounts():
    """列出所有被鎖定的賬號"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT username, failed_login_attempts, locked_until, status 
            FROM users 
            WHERE locked_until IS NOT NULL OR failed_login_attempts > 0
        ''')
        
        locked_accounts = cursor.fetchall()
        
        if locked_accounts:
            print("🔒 被鎖定的賬號列表:")
            for account in locked_accounts:
                username, failed_attempts, locked_until, status = account
                print(f"   - {username}: 失敗{failed_attempts}次, 鎖定時間: {locked_until}, 狀態: {status}")
        else:
            print("✅ 沒有被鎖定的賬號")
            
        conn.close()
        
    except Exception as e:
        print(f"❌ 檢查鎖定賬號時發生錯誤: {e}")

if __name__ == "__main__":
    print("=== 賬號解鎖工具 ===")
    
    # 列出被鎖定的賬號
    list_locked_accounts()
    
    print("\n--- 解鎖 tst1 賬號 ---")
    unlock_account("tst1")
    
    print("\n--- 解鎖後檢查 ---")
    list_locked_accounts() 