import sqlite3
import shutil
import os

def sync_docker_permissions():
    """同步 Docker 環境中的數據庫權限"""
    
    print("同步 Docker 環境中的數據庫權限")
    print("=" * 50)
    
    # 源數據庫（本地開發環境）
    source_db = 'eplus_system.db'
    
    # 目標數據庫路徑
    target_paths = [
        './data/eplus_system.db',     # 本地掛載路徑
        '/app/data/eplus_system.db'   # Docker 容器內路徑
    ]
    
    if not os.path.exists(source_db):
        print(f"❌ 源數據庫文件不存在: {source_db}")
        return
    
    print(f"源數據庫: {source_db}")
    
    # 檢查目標路徑
    for target_path in target_paths:
        target_dir = os.path.dirname(target_path)
        
        # 創建目錄（如果不存在）
        if not os.path.exists(target_dir):
            try:
                os.makedirs(target_dir)
                print(f"✅ 創建目錄: {target_dir}")
            except Exception as e:
                print(f"❌ 創建目錄失敗: {target_dir}, 錯誤: {e}")
                continue
        
        # 複製數據庫文件
        try:
            shutil.copy2(source_db, target_path)
            print(f"✅ 複製數據庫到: {target_path}")
            
            # 驗證複製結果
            if os.path.exists(target_path):
                print(f"✅ 驗證成功: {target_path}")
                
                # 檢查權限
                conn = sqlite3.connect(target_path)
                cursor = conn.cursor()
                
                # 檢查 tst1 用戶的 appointment 權限
                cursor.execute('''
                    SELECT COUNT(*)
                    FROM user_roles ur
                    JOIN role_permissions rp ON ur.role_id = rp.role_id
                    JOIN permissions p ON rp.permission_id = p.id
                    JOIN users u ON ur.user_id = u.id
                    WHERE u.username = 'tst1' AND p.module = 'appointment'
                ''')
                count = cursor.fetchone()[0]
                
                if count > 0:
                    print(f"✅ tst1 用戶有 {count} 個 appointment 權限")
                else:
                    print("❌ tst1 用戶沒有 appointment 權限")
                
                conn.close()
            else:
                print(f"❌ 驗證失敗: {target_path}")
                
        except Exception as e:
            print(f"❌ 複製失敗: {target_path}, 錯誤: {e}")
    
    print("\n同步完成！")
    print("請重新啟動 Docker 容器以應用更改。")

if __name__ == "__main__":
    sync_docker_permissions() 