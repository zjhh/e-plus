#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
會員資料批量導入工具
用於從Excel文件導入會員的出生日期、性別和身份證號碼等資料
"""

import pandas as pd
import sqlite3
from datetime import datetime
import os

def import_member_personal_data(excel_file_path, sheet_name=0):
    """
    從Excel文件導入會員個人資料
    
    Excel文件應包含以下列：
    - 會員編號 (member_id)
    - 會員姓名 (member_name) - 可選，用於驗證
    - 出生日期 (birthday) - 格式：YYYY-MM-DD
    - 性別 (gender) - 男/女/其他
    - 身份證號碼 (id_number)
    """
    
    if not os.path.exists(excel_file_path):
        print(f"❌ Excel文件不存在: {excel_file_path}")
        return False
    
    try:
        # 讀取Excel文件
        print(f"📖 正在讀取Excel文件: {excel_file_path}")
        df = pd.read_excel(excel_file_path, sheet_name=sheet_name)
        
        # 檢查必要的列
        required_columns = ['會員編號']
        missing_columns = [col for col in required_columns if col not in df.columns]
        if missing_columns:
            print(f"❌ Excel文件缺少必要列: {missing_columns}")
            print(f"   現有列: {list(df.columns)}")
            return False
        
        # 連接資料庫
        conn = sqlite3.connect('eplus_system.db')
        cursor = conn.cursor()
        
        updated_count = 0
        not_found_count = 0
        error_count = 0
        
        print(f"🔄 開始處理 {len(df)} 筆會員資料...")
        
        for index, row in df.iterrows():
            try:
                member_id = str(row['會員編號']).strip()
                if not member_id or member_id == 'nan':
                    continue
                
                # 檢查會員是否存在
                cursor.execute("SELECT member_id, member_name FROM members WHERE member_id = ?", (member_id,))
                existing_member = cursor.fetchone()
                
                if not existing_member:
                    print(f"⚠️  會員不存在: {member_id}")
                    not_found_count += 1
                    continue
                
                # 準備更新資料
                update_fields = []
                update_values = []
                
                # 處理出生日期
                if '出生日期' in df.columns and pd.notna(row['出生日期']):
                    birthday = row['出生日期']
                    if isinstance(birthday, datetime):
                        birthday = birthday.strftime('%Y-%m-%d')
                    elif isinstance(birthday, str):
                        birthday = birthday.strip()
                    
                    if birthday:
                        update_fields.append('birthday = ?')
                        update_values.append(birthday)
                
                # 處理性別
                if '性別' in df.columns and pd.notna(row['性別']):
                    gender = str(row['性別']).strip()
                    if gender in ['男', '女', '其他']:
                        update_fields.append('gender = ?')
                        update_values.append(gender)
                
                # 處理身份證號碼
                if '身份證號碼' in df.columns and pd.notna(row['身份證號碼']):
                    id_number = str(row['身份證號碼']).strip()
                    if id_number:
                        update_fields.append('id_number = ?')
                        update_values.append(id_number)
                
                # 處理電話
                if '電話' in df.columns and pd.notna(row['電話']):
                    phone = str(row['電話']).strip()
                    if phone:
                        update_fields.append('phone = ?')
                        update_values.append(phone)
                
                # 處理電子郵件
                if '電子郵件' in df.columns and pd.notna(row['電子郵件']):
                    email = str(row['電子郵件']).strip()
                    if email:
                        update_fields.append('email = ?')
                        update_values.append(email)
                
                # 處理地址
                if '地址' in df.columns and pd.notna(row['地址']):
                    address = str(row['地址']).strip()
                    if address:
                        update_fields.append('address = ?')
                        update_values.append(address)
                
                # 如果有資料需要更新
                if update_fields:
                    update_fields.append('updated_at = datetime("now", "localtime")')
                    update_values.append(member_id)
                    
                    sql = f"UPDATE members SET {', '.join(update_fields)} WHERE member_id = ?"
                    cursor.execute(sql, update_values)
                    
                    print(f"✅ 已更新會員: {member_id} ({existing_member[1]})")
                    updated_count += 1
                else:
                    print(f"ℹ️  會員 {member_id} 無需更新")
                
            except Exception as e:
                print(f"❌ 處理會員 {member_id} 時發生錯誤: {e}")
                error_count += 1
        
        # 提交變更
        conn.commit()
        conn.close()
        
        print(f"\n📊 導入完成統計:")
        print(f"   成功更新: {updated_count} 位會員")
        print(f"   找不到會員: {not_found_count} 位")
        print(f"   處理錯誤: {error_count} 位")
        
        return True
        
    except Exception as e:
        print(f"❌ 導入過程發生錯誤: {e}")
        return False

def create_sample_template():
    """創建範例Excel模板"""
    template_data = {
        '會員編號': ['C016993', 'C018107', 'C7962'],
        '會員姓名': ['張三', '李四', '王五'],
        '出生日期': ['1990-01-15', '1985-03-22', '1992-07-10'],
        '性別': ['男', '女', '男'],
        '身份證號碼': ['A123456789', 'B987654321', 'C456789123'],
        '電話': ['+852 1234 5678', '+852 9876 5432', '+852 5555 1234'],
        '電子郵件': ['zhang@example.com', 'li@example.com', 'wang@example.com'],
        '地址': ['香港中環金融街1號', '香港銅鑼灣怡和街2號', '香港尖沙咀廣東道3號']
    }
    
    df = pd.DataFrame(template_data)
    filename = '會員資料導入模板.xlsx'
    df.to_excel(filename, index=False)
    print(f"📝 已創建範例模板: {filename}")
    return filename

if __name__ == "__main__":
    print("🚀 會員資料批量導入工具")
    print("=" * 50)
    
    # 檢查是否有現成的Excel文件
    possible_files = [
        '會員資料.xlsx',
        '會員個人資料.xlsx',
        '會員基本資料.xlsx',
        '會員資料導入.xlsx'
    ]
    
    excel_file = None
    for file in possible_files:
        if os.path.exists(file):
            excel_file = file
            break
    
    if excel_file:
        print(f"📂 找到Excel文件: {excel_file}")
        confirm = input("是否使用此文件進行導入？(y/N): ")
        if confirm.lower() == 'y':
            import_member_personal_data(excel_file)
        else:
            excel_file = None
    
    if not excel_file:
        print("\n選擇操作:")
        print("1. 指定Excel文件路徑進行導入")
        print("2. 創建範例模板")
        
        choice = input("請選擇 (1-2): ")
        
        if choice == '1':
            file_path = input("請輸入Excel文件路徑: ")
            if os.path.exists(file_path):
                import_member_personal_data(file_path)
            else:
                print("❌ 文件不存在")
        
        elif choice == '2':
            create_sample_template()
            print("\n📖 使用說明:")
            print("1. 填入會員編號（必須）")
            print("2. 填入其他需要更新的資料")
            print("3. 運行此腳本並選擇選項1進行導入")
        
        else:
            print("❌ 無效選擇") 