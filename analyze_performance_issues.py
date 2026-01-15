#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
详细性能分析脚本
检查可能导致系统变慢的原因
"""

import sqlite3
import os
import time
from datetime import datetime, timedelta

DATABASE_PATH = 'data/eplus_system.db'

def analyze_performance_issues():
    """分析性能问题"""
    print("🔍 详细性能分析...")
    
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # 1. 检查操作日志表
        print("\n📊 操作日志分析:")
        cursor.execute("SELECT COUNT(*) FROM operation_logs")
        total_logs = cursor.fetchone()[0]
        print(f"  总操作日志: {total_logs:,} 条")
        
        # 检查最近的日志
        cursor.execute("""
            SELECT COUNT(*) FROM operation_logs 
            WHERE created_at >= datetime('now', '-1 day')
        """)
        recent_logs = cursor.fetchone()[0]
        print(f"  最近24小时: {recent_logs:,} 条")
        
        # 检查日志表大小
        cursor.execute("SELECT COUNT(*) FROM operation_logs WHERE details LIKE '%發票%'")
        billing_logs = cursor.fetchone()[0]
        print(f"  发票相关日志: {billing_logs:,} 条")
        
        # 2. 检查数据库锁和并发
        print("\n🔒 数据库锁分析:")
        try:
            cursor.execute("PRAGMA busy_timeout")
            busy_timeout = cursor.fetchone()[0]
            print(f"  忙等待超时: {busy_timeout}ms")
        except:
            print("  忙等待超时: 未设置")
        
        # 3. 检查WAL模式
        cursor.execute("PRAGMA journal_mode")
        journal_mode = cursor.fetchone()[0]
        print(f"  日志模式: {journal_mode}")
        
        # 4. 检查缓存设置
        cursor.execute("PRAGMA cache_size")
        cache_size = cursor.fetchone()[0]
        print(f"  缓存大小: {cache_size} 页")
        
        # 5. 测试发票创建性能
        print("\n⚡ 发票创建性能测试:")
        
        # 测试发票编号生成
        start_time = time.time()
        now = datetime.now()
        year = now.year
        month = now.month
        
        for i in range(10):  # 测试10次
            cursor.execute("""
                SELECT COALESCE(MAX(CAST(SUBSTR(bill_number, -4) AS INTEGER)), 0) + 1
                FROM billing 
                WHERE bill_number LIKE ?
            """, (f'INV-{year:04d}{month:02d}%',))
        
        avg_time = ((time.time() - start_time) * 1000) / 10
        print(f"  发票编号查询平均时间: {avg_time:.2f}ms")
        
        # 6. 检查是否有长时间运行的查询
        print("\n⏱️ 查询性能测试:")
        
        # 测试预约查询
        start_time = time.time()
        cursor.execute('''
            SELECT a.*, s.store_name, m.member_id, m.member_name, m.name_en, m.phone, m.id_number
            FROM appointments a
            LEFT JOIN stores s ON a.store_id = s.id
            LEFT JOIN members m ON a.member_id = m.member_id
            WHERE a.status = '待付款'
        ''')
        appointments = cursor.fetchall()
        query_time = (time.time() - start_time) * 1000
        print(f"  预约查询 ({len(appointments)} 条): {query_time:.2f}ms")
        
        # 7. 检查数据库碎片
        print("\n🧹 数据库碎片分析:")
        cursor.execute("PRAGMA integrity_check")
        integrity = cursor.fetchone()[0]
        if integrity == "ok":
            print("  ✅ 数据库完整性正常")
        else:
            print(f"  ❌ 数据库完整性问题: {integrity}")
        
        # 8. 检查表统计信息
        print("\n📈 表统计信息:")
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = cursor.fetchall()
        
        for table in tables:
            table_name = table[0]
            if table_name and not table_name.startswith('sqlite_'):
                try:
                    cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
                    count = cursor.fetchone()[0]
                    if count > 1000:
                        print(f"  ⚠️  {table_name}: {count:,} 条记录 (较多)")
                    elif count > 100:
                        print(f"  📊 {table_name}: {count:,} 条记录")
                except:
                    pass
        
        # 9. 性能建议
        print("\n💡 性能优化建议:")
        
        if recent_logs > 1000:
            print("  1. 操作日志过多，考虑清理历史日志")
        
        if journal_mode != "wal":
            print("  2. 建议启用WAL模式提高并发性能")
        
        if cache_size < 10000:
            print("  3. 建议增加缓存大小")
        
        if avg_time > 10:
            print("  4. 发票编号查询较慢，检查索引")
        
        if query_time > 100:
            print("  5. 预约查询较慢，优化JOIN查询")
        
        print("  6. 检查应用程序是否有内存泄漏")
        print("  7. 考虑使用连接池")
        print("  8. 检查是否有不必要的数据库连接")
        
        # 10. 检查应用程序启动时间
        print("\n🚀 应用程序启动优化:")
        print("  1. 检查app.py中的初始化代码")
        print("  2. 检查是否有不必要的模块导入")
        print("  3. 检查数据库连接池设置")
        print("  4. 检查日志记录频率")
        
    except Exception as e:
        print(f"❌ 分析失败: {e}")
    finally:
        if conn:
            conn.close()

def check_app_startup_performance():
    """检查应用程序启动性能"""
    print("\n🔍 检查应用程序启动性能...")
    
    # 检查app.py文件大小
    app_size = os.path.getsize('app.py') / 1024  # KB
    print(f"  app.py 文件大小: {app_size:.1f} KB")
    
    # 检查静态文件
    static_files = []
    for root, dirs, files in os.walk('static'):
        for file in files:
            file_path = os.path.join(root, file)
            file_size = os.path.getsize(file_path) / 1024  # KB
            if file_size > 100:  # 大于100KB的文件
                static_files.append((file_path, file_size))
    
    if static_files:
        print("  ⚠️  发现较大的静态文件:")
        for file_path, size in static_files[:5]:  # 只显示前5个
            print(f"    {file_path}: {size:.1f} KB")
    
    # 检查模板文件
    template_files = []
    for root, dirs, files in os.walk('templates'):
        for file in files:
            file_path = os.path.join(root, file)
            file_size = os.path.getsize(file_path) / 1024  # KB
            if file_size > 50:  # 大于50KB的文件
                template_files.append((file_path, file_size))
    
    if template_files:
        print("  ⚠️  发现较大的模板文件:")
        for file_path, size in template_files[:3]:  # 只显示前3个
            print(f"    {file_path}: {size:.1f} KB")

if __name__ == "__main__":
    analyze_performance_issues()
    check_app_startup_performance() 