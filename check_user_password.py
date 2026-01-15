#!/usr/bin/env python3
import sqlite3

def check_user_password():
    conn = sqlite3.connect('data/eplus_system.db')
    cursor = conn.cursor()
    
    # 检查tst1用户
    cursor.execute('SELECT username, password_hash FROM users WHERE username = "tst1"')
    user = cursor.fetchone()
    
    if user:
        print(f'用户名: {user[0]}')
        print(f'密码哈希: {user[1]}')
        
        # 测试密码
        import hashlib
        test_password = "tst1PWord"
        test_hash = hashlib.sha256(test_password.encode()).hexdigest()
        
        if user[1] == test_hash:
            print("密码匹配: tst1PWord")
        else:
            print("密码不匹配")
            print(f"测试密码哈希: {test_hash}")
    else:
        print("用户tst1不存在")
    
    # 检查其他用户
    cursor.execute('SELECT username, password_hash FROM users LIMIT 5')
    users = cursor.fetchall()
    print("\n前5个用户:")
    for user in users:
        print(f"用户名: {user[0]}, 密码哈希: {user[1][:20]}...")
    
    conn.close()

if __name__ == "__main__":
    check_user_password()