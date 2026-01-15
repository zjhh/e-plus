import sqlite3
import pandas as pd
from datetime import datetime

def import_packages_from_csv():
    conn = sqlite3.connect('eplus_system.db')
    cursor = conn.cursor()
    
    try:
        # 1. 刪除現有的測試套票資料
        print("🗑️  刪除現有測試套票資料...")
        cursor.execute("DELETE FROM package_data WHERE package_code IN ('PA1', 'PA2', 'PA3')")
        deleted_count = cursor.rowcount
        print(f"✅ 已刪除 {deleted_count} 筆測試資料")
        
        # 2. 讀取 CSV 檔案
        print("📖 讀取套票資料列表_20250703.csv...")
        df = pd.read_csv('套票資料列表_20250703.csv')
        print(f"📊 CSV 檔案包含 {len(df)} 筆資料")
        
        # 3. 顯示 CSV 欄位名稱
        print(f"📋 CSV 欄位: {list(df.columns)}")
        
        # 4. 匯入資料到 package_data 表
        print("📥 開始匯入套票資料...")
        imported_count = 0
        
        for index, row in df.iterrows():
            try:
                # 根據 CSV 欄位名稱調整，這裡使用常見的欄位名稱
                package_code = str(row.get('套票編號', row.get('package_code', ''))).strip()
                package_name = str(row.get('套票名稱', row.get('package_name', ''))).strip()
                main_category = str(row.get('主類別', row.get('main_category', ''))).strip()
                sub_category = str(row.get('次類別', row.get('sub_category', ''))).strip()
                price = float(row.get('價格', row.get('price', 0)))
                value = float(row.get('價值', row.get('value', price)))  # 如果沒有價值欄位，使用價格
                validity_days = int(row.get('有效天數', row.get('validity_days', 365)))
                status = str(row.get('狀態', row.get('status', '啟用'))).strip()
                
                # 檢查必要欄位
                if not package_code or not package_name:
                    print(f"⚠️  跳過第 {index+1} 筆資料：缺少套票編號或名稱")
                    continue
                
                # 插入資料
                cursor.execute('''
                    INSERT INTO package_data (package_code, package_name, main_category, sub_category, 
                                             price, value, validity_days, status, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (package_code, package_name, main_category, sub_category, 
                      price, value, validity_days, status, datetime.now(), datetime.now()))
                
                imported_count += 1
                print(f"✅ 已匯入: {package_code} - {package_name}")
                
            except Exception as e:
                print(f"❌ 匯入第 {index+1} 筆資料失敗: {e}")
                print(f"   資料內容: {row.to_dict()}")
        
        # 5. 提交變更
        conn.commit()
        print(f"🎉 匯入完成！共匯入 {imported_count} 筆套票資料")
        
        # 6. 驗證匯入結果
        cursor.execute("SELECT COUNT(*) FROM package_data")
        total_count = cursor.fetchone()[0]
        print(f"📊 package_data 表總計: {total_count} 筆資料")
        
        # 7. 顯示前5筆資料
        cursor.execute("SELECT package_code, package_name, main_category, sub_category, price FROM package_data LIMIT 5")
        rows = cursor.fetchall()
        print("📋 前5筆套票資料:")
        for row in rows:
            print(f"   {row[0]} - {row[1]} ({row[2]}/{row[3]}) - ${row[4]}")
        
    except FileNotFoundError:
        print("❌ 找不到檔案：套票資料列表_20250703.csv")
        print("請確認 CSV 檔案存在於當前目錄")
    except Exception as e:
        print(f"❌ 匯入過程發生錯誤: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == "__main__":
    import_packages_from_csv() 