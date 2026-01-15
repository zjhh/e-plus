#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
分析代码中使用的所有数据库字段
"""

import re
import os

def extract_insert_fields(file_path):
    """提取 INSERT INTO 语句中的字段"""
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 匹配 INSERT INTO table_name (field1, field2, ...) VALUES
    pattern = r'INSERT\s+INTO\s+(\w+)\s*\((.*?)\)\s*VALUES'
    matches = re.findall(pattern, content, re.IGNORECASE | re.DOTALL)
    
    table_fields = {}
    for table_name, fields_str in matches:
        fields = [f.strip() for f in fields_str.split(',')]
        fields = [f for f in fields if f and not f.startswith('?')]
        
        if table_name not in table_fields:
            table_fields[table_name] = set()
        table_fields[table_name].update(fields)
    
    return table_fields

def extract_create_table_fields(file_path):
    """提取 CREATE TABLE 语句中的字段"""
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 匹配 CREATE TABLE table_name (...)
    pattern = r'CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+(\w+)\s*\((.*?)\)'
    matches = re.findall(pattern, content, re.IGNORECASE | re.DOTALL)
    
    table_fields = {}
    for table_name, fields_str in matches:
        # 提取字段名（每行的第一个单词）
        field_lines = fields_str.split('\n')
        fields = []
        for line in field_lines:
            line = line.strip()
            if line and not line.startswith('--') and not line.startswith('FOREIGN') and not line.startswith('UNIQUE'):
                # 提取字段名（第一个单词）
                parts = line.split()
                if parts and not parts[0].upper() in ['PRIMARY', 'FOREIGN', 'UNIQUE', 'CHECK', 'DEFAULT']:
                    field_name = parts[0].strip(',')
                    if field_name:
                        fields.append(field_name)
        
        if table_name not in table_fields:
            table_fields[table_name] = set()
        table_fields[table_name].update(fields)
    
    return table_fields

def analyze_database_schema():
    """分析数据库表结构"""
    app_file = 'app.py'
    
    print("=" * 80)
    print("数据库字段完整性分析")
    print("=" * 80)
    print()
    
    # 提取 INSERT 中使用的字段
    print("[1/2] 分析 INSERT 语句中使用的字段...")
    insert_fields = extract_insert_fields(app_file)
    
    # 提取 CREATE TABLE 中定义的字段
    print("[2/2] 分析 CREATE TABLE 语句中定义的字段...")
    create_fields = extract_create_table_fields(app_file)
    
    print()
    print("=" * 80)
    print("字段对比结果")
    print("=" * 80)
    print()
    
    # 对比每个表
    all_tables = set(list(insert_fields.keys()) + list(create_fields.keys()))
    
    for table in sorted(all_tables):
        print(f"\n【表: {table}】")
        print("-" * 80)
        
        insert_cols = insert_fields.get(table, set())
        create_cols = create_fields.get(table, set())
        
        # 使用但未定义的字段
        missing = insert_cols - create_cols
        if missing:
            print(f"[X] 缺失字段（在 INSERT 中使用但未在 CREATE TABLE 中定义）:")
            for field in sorted(missing):
                print(f"   - {field}")
        
        # 定义的字段
        if create_cols:
            print(f"[OK] 已定义字段 ({len(create_cols)} 个):")
            for field in sorted(create_cols):
                marker = "[!]" if field in missing else "   "
                print(f"   {marker} {field}")
        
        if not create_cols and not insert_cols:
            print("   [INFO] 未找到相关定义")

if __name__ == '__main__':
    analyze_database_schema()

