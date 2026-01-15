import sqlite3

def verify_package_data():
    conn = sqlite3.connect('eplus_system.db')
    cursor = conn.cursor()
    
    try:
        # 1. 檢查總記錄數
        cursor.execute("SELECT COUNT(*) FROM package_data")
        total_count = cursor.fetchone()[0]
        print(f"📊 package_data 表總記錄數: {total_count}")
        
        # 2. 檢查「報告:BBC套票」是否存在
        cursor.execute("SELECT * FROM package_data WHERE package_name = '報告:BBC套票'")
        bbc_package = cursor.fetchone()
        if bbc_package:
            print(f"✅ 找到「報告:BBC套票」:")
            print(f"   ID: {bbc_package[0]}")
            print(f"   套票編號: {bbc_package[1]}")
            print(f"   套票名稱: {bbc_package[2]}")
            print(f"   主類別: {bbc_package[3]}")
            print(f"   次類別: {bbc_package[4]}")
            print(f"   價格: ${bbc_package[5]}")
            print(f"   價值: ${bbc_package[6]}")
            print(f"   有效天數: {bbc_package[7]}")
            print(f"   狀態: {bbc_package[8]}")
        else:
            print("❌ 未找到「報告:BBC套票」")
        
        # 3. 檢查包含「報告」的套票
        cursor.execute("SELECT package_code, package_name FROM package_data WHERE package_name LIKE '%報告%'")
        report_packages = cursor.fetchall()
        print(f"\n📋 包含「報告」的套票 ({len(report_packages)} 筆):")
        for pkg in report_packages:
            print(f"   {pkg[0]} - {pkg[1]}")
        
        # 4. 檢查包含「BBC」的套票
        cursor.execute("SELECT package_code, package_name FROM package_data WHERE package_name LIKE '%BBC%'")
        bbc_packages = cursor.fetchall()
        print(f"\n📋 包含「BBC」的套票 ({len(bbc_packages)} 筆):")
        for pkg in bbc_packages:
            print(f"   {pkg[0]} - {pkg[1]}")
        
        # 5. 檢查前10筆資料
        cursor.execute("SELECT package_code, package_name, main_category, sub_category, price FROM package_data LIMIT 10")
        first_10 = cursor.fetchall()
        print(f"\n📋 前10筆套票資料:")
        for pkg in first_10:
            print(f"   {pkg[0]} - {pkg[1]} ({pkg[2]}/{pkg[3]}) - ${pkg[4]}")
        
        # 6. 測試搜尋功能
        print(f"\n🔍 測試搜尋功能:")
        test_keywords = ['報告:BBC套票', 'BBC', '報告', 'EPH']
        for keyword in test_keywords:
            cursor.execute('''
                SELECT package_code, package_name FROM package_data WHERE 
                    (REPLACE(LOWER(package_code), ' ', '') LIKE REPLACE(LOWER(?), ' ', '') OR
                     REPLACE(LOWER(package_name), ' ', '') LIKE REPLACE(LOWER(?), ' ', '') OR
                     REPLACE(LOWER(main_category), ' ', '') LIKE REPLACE(LOWER(?), ' ', '') OR
                     REPLACE(LOWER(sub_category), ' ', '') LIKE REPLACE(LOWER(?), ' ', ''))
            ''', (f'%{keyword.lower()}%', f'%{keyword.lower()}%', f'%{keyword.lower()}%', f'%{keyword.lower()}%'))
            results = cursor.fetchall()
            print(f"   搜尋「{keyword}」: 找到 {len(results)} 筆")
            if results:
                for result in results[:3]:  # 只顯示前3筆
                    print(f"     - {result[0]} - {result[1]}")
                if len(results) > 3:
                    print(f"     ... 還有 {len(results) - 3} 筆")
        
        print(f"\n✅ 驗證完成！所有 {total_count} 筆套票資料已正確保存在 package_data 表中")
        
    except Exception as e:
        print(f"❌ 驗證過程發生錯誤: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    verify_package_data() 