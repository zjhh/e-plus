#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import urllib.request
import urllib.parse
import json

def clear_logs_via_api():
    """通過API清空系統記錄"""
    
    base_url = "http://127.0.0.1:5000"
    
    # 1. 登入
    print("🔐 登入系統...")
    login_data = {
        'username': 'muselabs',
        'password': 'muselabs123'
    }
    
    # 發送登入請求
    data = urllib.parse.urlencode(login_data).encode('utf-8')
    req = urllib.request.Request(f"{base_url}/login", data=data, method='POST')
    req.add_header('Content-Type', 'application/x-www-form-urlencoded')
    
    try:
        with urllib.request.urlopen(req) as response:
            if response.getcode() == 200:
                print("✅ 登入成功")
            else:
                print("❌ 登入失敗")
                return False
    except Exception as e:
        print(f"❌ 登入失敗: {e}")
        return False
    
    # 2. 清空系統記錄
    print("\n🧹 清空系統記錄...")
    
    # 發送DELETE請求清空操作記錄
    req = urllib.request.Request(f"{base_url}/api/logs?type=operation", method='DELETE')
    
    try:
        with urllib.request.urlopen(req) as response:
            result = json.loads(response.read().decode('utf-8'))
            if result.get('success'):
                print("✅ 操作記錄已清空")
            else:
                print(f"❌ 清空操作記錄失敗: {result.get('message')}")
                return False
    except Exception as e:
        print(f"❌ 清空操作記錄失敗: {e}")
        return False
    
    # 3. 清空登入記錄
    print("\n🧹 清空登入記錄...")
    
    req = urllib.request.Request(f"{base_url}/api/logs?type=login", method='DELETE')
    
    try:
        with urllib.request.urlopen(req) as response:
            result = json.loads(response.read().decode('utf-8'))
            if result.get('success'):
                print("✅ 登入記錄已清空")
            else:
                print(f"❌ 清空登入記錄失敗: {result.get('message')}")
                return False
    except Exception as e:
        print(f"❌ 清空登入記錄失敗: {e}")
        return False
    
    print("\n🎉 所有系統記錄已清空")
    return True

if __name__ == "__main__":
    print("🧹 通過API清空系統記錄")
    print("=" * 50)
    
    success = clear_logs_via_api()
    
    print("\n" + "=" * 50)
    if success:
        print("🎉 操作完成")
    else:
        print("❌ 操作失敗") 