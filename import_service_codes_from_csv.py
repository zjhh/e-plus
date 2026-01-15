#!/usr/bin/env python3
"""
从 eplus product and code.csv 导入服务码到数据库
根据服务名称匹配，更新 services 表的 service_code 字段
"""
import sqlite3
import csv
import os
import sys

# 数据库路径
DATABASE_PATH = os.getenv('DATABASE_PATH', 'data/eplus_system.db')

def import_service_codes():
    """从CSV文件导入服务码"""
    csv_file = 'app/eplus product and code.csv'
    
    if not os.path.exists(csv_file):
        print(f"❌ 找不到CSV文件: {csv_file}")
        return False
    
    # 读取CSV文件
    service_code_map = {}
    try:
        with open(csv_file, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                item_name = row.get('項目名稱:', '').strip()
                code = row.get('Code', '').strip()
                if item_name and code:
                    service_code_map[item_name] = code
    except Exception as e:
        print(f"❌ 读取CSV文件失败: {e}")
        return False
    
    print(f"✅ 成功读取 {len(service_code_map)} 条服务码映射")
    
    # 连接数据库
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # 确保 service_code 字段存在
        cursor.execute("PRAGMA table_info(services)")
        columns = [col[1] for col in cursor.fetchall()]
        if 'service_code' not in columns:
            cursor.execute('ALTER TABLE services ADD COLUMN service_code TEXT')
            print("✅ 已添加 service_code 字段")
        
        # 获取所有服务
        cursor.execute('SELECT id, service_name FROM services')
        services = cursor.fetchall()
        
        updated_count = 0
        not_found_count = 0
        
        for service_id, service_name in services:
            if not service_name:
                continue
            
            # 精确匹配
            if service_name in service_code_map:
                code = service_code_map[service_name]
                cursor.execute('UPDATE services SET service_code = ? WHERE id = ?', (code, service_id))
                updated_count += 1
                print(f"✅ 更新: {service_name} -> {code}")
            else:
                # 模糊匹配：检查服务名称是否包含映射表中的关键字，或反之
                matched = False
                for map_name, code in service_code_map.items():
                    if service_name in map_name or map_name in service_name:
                        cursor.execute('UPDATE services SET service_code = ? WHERE id = ?', (code, service_id))
                        updated_count += 1
                        print(f"✅ 模糊匹配更新: {service_name} -> {code} (匹配: {map_name})")
                        matched = True
                        break
                
                if not matched:
                    not_found_count += 1
                    print(f"⚠️  未找到匹配: {service_name}")
        
        conn.commit()
        conn.close()
        
        print(f"\n🎉 导入完成！")
        print(f"   - 成功更新: {updated_count} 条")
        print(f"   - 未找到匹配: {not_found_count} 条")
        
        return True
        
    except Exception as e:
        print(f"❌ 数据库操作失败: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    print("=" * 50)
    print("导入服务码到数据库")
    print("=" * 50)
    
    success = import_service_codes()
    
    if success:
        print("\n✅ 导入成功完成！")
        sys.exit(0)
    else:
        print("\n❌ 导入失败！")
        sys.exit(1)

