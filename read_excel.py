#!/usr/bin/env python3
import pandas as pd
import sys

def read_excel_file(filename):
    """讀取Excel檔案並顯示基本資訊"""
    try:
        # 讀取Excel檔案
        df = pd.read_excel(filename)
        
        print('檔案讀取成功！')
        print(f'表格大小: {df.shape[0]} 行, {df.shape[1]} 列')
        print()
        
        print('欄位名稱:')
        for i, col in enumerate(df.columns):
            print(f'{i+1}. {col}')
        print()
        
        print('前5行資料:')
        print(df.head().to_string())
        print()
        
        # 如果表格不大，顯示所有資料
        if df.shape[0] <= 20:
            print('完整資料:')
            print(df.to_string())
        else:
            print(f'表格較大（{df.shape[0]}行），只顯示前5行。如需查看更多資料，請告知。')
            
        return df
        
    except Exception as e:
        print(f'讀取檔案時發生錯誤: {e}')
        return None

if __name__ == "__main__":
    filename = '系統跟進表 (3.24.25）.xlsx'
    read_excel_file(filename) 