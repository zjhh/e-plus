#!/usr/bin/env python3
"""
E-Plus 管理系統啟動腳本
"""
import sys
import os

# 添加當前目錄到Python路徑
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from app import app
    
    print("🚀 正在啟動 E-Plus 管理系統...")
    print("🌐 啟動Web伺服器...")
    print("📍 請開啟瀏覽器訪問: http://localhost:5000")
    print("⚠️  按 Ctrl+C 停止伺服器")
    print("-" * 50)
    
    # 啟動Flask應用
    app.run(debug=True, host='0.0.0.0', port=5000)
    
except ImportError as e:
    print(f"❌ 模組載入錯誤: {e}")
    print("請確保已安裝所有必要的套件:")
    print("  pip install flask pandas openpyxl")
    sys.exit(1)
    
except Exception as e:
    print(f"❌ 啟動失敗: {e}")
    sys.exit(1) 