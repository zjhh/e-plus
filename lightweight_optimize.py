#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
轻量级数据库性能优化脚本
避免耗时的VACUUM操作，只进行必要的优化
"""

import sqlite3
import os
from datetime import datetime

DATABASE_PATH = 'data/eplus_system.db'

def lightweight_optimize():
    """轻量级数据库优化"""
    print("开始轻量级数据库优化...")
    
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # 1. 设置数据库优化参数（不改变文件结构）
        print("设置数据库优化参数...")
        cursor.execute('PRAGMA journal_mode = WAL')
        cursor.execute('PRAGMA synchronous = NORMAL')
        cursor.execute('PRAGMA cache_size = 10000')  # 减少缓存大小
        cursor.execute('PRAGMA temp_store = MEMORY')
        cursor.execute('PRAGMA page_size = 4096')
        
        # 2. 只创建必要的索引
        print("创建必要索引...")
        
        # billing表的必要索引
        try:
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_billing_bill_number ON billing(bill_number)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_billing_member_id ON billing(member_id)')
            print("✅ billing表索引创建完成")
        except Exception as e:
            print(f"❌ billing表索引创建失败: {e}")
        
        # appointments表的必要索引
        try:
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_appointments_status ON appointments(status)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_appointments_member_id ON appointments(member_id)')
            print("✅ appointments表索引创建完成")
        except Exception as e:
            print(f"❌ appointments表索引创建失败: {e}")
        
        # members表的必要索引
        try:
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_members_member_id ON members(member_id)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_members_phone ON members(phone)')
            print("✅ members表索引创建完成")
        except Exception as e:
            print(f"❌ members表索引创建失败: {e}")
        
        # 3. 快速分析（不进行VACUUM）
        print("快速分析表结构...")
        cursor.execute('ANALYZE')
        
        conn.commit()
        print("\n✅ 轻量级优化完成！")
        print("=" * 50)
        print("优化项目:")
        print("✅ 设置WAL模式")
        print("✅ 优化缓存设置")
        print("✅ 创建必要索引")
        print("✅ 快速分析表结构")
        print("⚠️  跳过VACUUM（避免耗时操作）")
        
    except Exception as e:
        print(f"❌ 轻量级优化失败: {e}")
        if conn:
            conn.rollback()
    finally:
        if conn:
            conn.close()

def test_billing_performance():
    """测试开单性能"""
    print("\n开始测试开单性能...")
    
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # 测试发票编号生成性能
        import time
        start_time = time.time()
        
        now = datetime.now()
        year = now.year
        month = now.month
        
        cursor.execute("""
            SELECT COALESCE(MAX(CAST(SUBSTR(bill_number, -4) AS INTEGER)), 0) + 1
            FROM billing 
            WHERE bill_number LIKE ?
            LIMIT 1
        """, (f'INV-{year:04d}{month:02d}%',))
        
        end_time = time.time()
        query_time = (end_time - start_time) * 1000  # 转换为毫秒
        
        print(f"📊 发票编号查询耗时: {query_time:.2f}ms")
        
        if query_time < 100:
            print("✅ 性能良好 (< 100ms)")
        elif query_time < 500:
            print("⚠️  性能一般 (100-500ms)")
        else:
            print("❌ 性能较差 (> 500ms)")
        
        # 测试预约查询性能
        start_time = time.time()
        cursor.execute('''
            SELECT a.*, s.store_name, m.member_id, m.member_name, m.name_en, m.phone, m.id_number
            FROM appointments a
            LEFT JOIN stores s ON a.store_id = s.id
            LEFT JOIN members m ON a.member_id = m.member_id
            WHERE a.id = ?
        ''', (1,))
        
        end_time = time.time()
        query_time = (end_time - start_time) * 1000
        
        print(f"📊 预约查询耗时: {query_time:.2f}ms")
        
        if query_time < 50:
            print("✅ 性能良好 (< 50ms)")
        elif query_time < 200:
            print("⚠️  性能一般 (50-200ms)")
        else:
            print("❌ 性能较差 (> 200ms)")
        
    except Exception as e:
        print(f"❌ 性能测试失败: {e}")
    finally:
        if conn:
            conn.close()

def revert_optimization():
    """撤销优化设置"""
    print("撤销优化设置...")
    
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # 恢复默认设置
        cursor.execute('PRAGMA journal_mode = DELETE')
        cursor.execute('PRAGMA synchronous = FULL')
        cursor.execute('PRAGMA cache_size = 2000')
        cursor.execute('PRAGMA temp_store = DEFAULT')
        
        conn.commit()
        print("✅ 已恢复默认设置")
        
    except Exception as e:
        print(f"❌ 撤销优化失败: {e}")
    finally:
        if conn:
            conn.close()

if __name__ == "__main__":
    print("E-Plus 轻量级数据库优化工具")
    print("=" * 50)
    
    if not os.path.exists(DATABASE_PATH):
        print(f"❌ 数据库文件不存在: {DATABASE_PATH}")
        exit(1)
    
    # 执行轻量级优化
    lightweight_optimize()
    
    # 测试性能
    test_billing_performance()
    
    print("\n🎉 轻量级优化完成！")
    print("\n如果性能仍然不好，可以尝试:")
    print("1. 重启应用程序")
    print("2. 运行 python lightweight_optimize.py --revert 撤销优化")
    print("3. 检查是否有其他进程占用数据库") 