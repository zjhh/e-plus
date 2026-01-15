#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
快速性能优化脚本
解决启动慢和发票创建慢的问题
"""

import os
import sqlite3
from datetime import datetime

def optimize_database():
    """优化数据库设置"""
    print("🔧 优化数据库设置...")
    
    conn = None
    try:
        conn = sqlite3.connect('data/eplus_system.db')
        cursor = conn.cursor()
        
        # 设置更激进的优化参数
        optimizations = [
            ('PRAGMA journal_mode = WAL', 'WAL模式'),
            ('PRAGMA synchronous = NORMAL', '同步模式'),
            ('PRAGMA cache_size = 100000', '缓存大小'),
            ('PRAGMA temp_store = MEMORY', '临时存储'),
            ('PRAGMA mmap_size = 536870912', '内存映射'),
            ('PRAGMA page_size = 4096', '页面大小'),
            ('PRAGMA auto_vacuum = INCREMENTAL', '自动清理'),
            ('PRAGMA busy_timeout = 10000', '忙等待超时')
        ]
        
        for sql, description in optimizations:
            try:
                cursor.execute(sql)
                print(f"  ✅ {description}")
            except Exception as e:
                print(f"  ❌ {description}: {e}")
        
        conn.commit()
        print("  ✅ 数据库优化完成")
        
    except Exception as e:
        print(f"  ❌ 数据库优化失败: {e}")
    finally:
        if conn:
            conn.close()

def check_static_files():
    """检查静态文件"""
    print("\n📁 检查静态文件...")
    
    # 检查ccc.json文件
    ccc_path = 'static/ccc.json'
    if os.path.exists(ccc_path):
        file_size = os.path.getsize(ccc_path) / (1024 * 1024)  # MB
        print(f"  ccc.json大小: {file_size:.2f} MB")
        
        if file_size > 1:
            print("  ⚠️  文件过大，建议优化:")
            print("    1. 将ccc.json移到数据库")
            print("    2. 按需加载字符映射")
            print("    3. 使用压缩格式")
    
    # 检查其他大文件
    large_files = []
    for root, dirs, files in os.walk('static'):
        for file in files:
            file_path = os.path.join(root, file)
            file_size = os.path.getsize(file_path) / 1024  # KB
            if file_size > 100:  # 大于100KB
                large_files.append((file_path, file_size))
    
    if large_files:
        print("\n  📁 发现大文件:")
        for file_path, size in large_files:
            print(f"    {file_path}: {size:.1f} KB")

def create_simple_optimized_billing():
    """创建简化的优化发票创建函数"""
    print("\n⚡ 创建优化的发票创建函数...")
    
    optimized_code = '''# 优化的发票创建函数
@app.route('/api/billing/auto_create_fast', methods=['POST'])
def api_auto_create_billing_fast():
    """從預約自動創建發票 - 快速版本"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': '未登入'}), 401
    
    data = request.get_json()
    appointment_id = data.get('appointment_id')
    billing_date = data.get('billing_date')
    
    if not appointment_id:
        return jsonify({'success': False, 'error': '缺少預約ID'}), 400
    
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=60)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 设置优化参数
        cursor.execute('PRAGMA journal_mode = WAL')
        cursor.execute('PRAGMA cache_size = 100000')
        cursor.execute('PRAGMA temp_store = MEMORY')
        cursor.execute('PRAGMA busy_timeout = 10000')
        
        # 开始事务
        cursor.execute('BEGIN TRANSACTION')
        
        # 获取预约信息
        cursor.execute('''
            SELECT a.*, s.store_name, m.member_id, m.member_name, m.name_en, m.phone, m.id_number
            FROM appointments a
            LEFT JOIN stores s ON a.store_id = s.id
            LEFT JOIN members m ON a.member_id = m.member_id
            WHERE a.id = ?
        ''', (appointment_id,))
        appointment = cursor.fetchone()
        
        if not appointment:
            cursor.execute('ROLLBACK')
            return jsonify({'success': False, 'error': '找不到預約記錄'}), 404
        
        # 生成发票编号
        now = datetime.now()
        year = now.year
        month = now.month
        
        cursor.execute("""
            SELECT COALESCE(MAX(CAST(SUBSTR(bill_number, -4) AS INTEGER)), 0) + 1
            FROM billing 
            WHERE bill_number LIKE ?
        """, (f'INV-{year:04d}{month:02d}%',))
        next_sequence = cursor.fetchone()[0]
        bill_number = f'INV-{year:04d}{month:02d}-{next_sequence:04d}'
        
        # 获取用户分店ID
        user_store_id = None
        cursor.execute('SELECT store_id FROM users WHERE id = ? LIMIT 1', (session['user_id'],))
        user_result = cursor.fetchone()
        if user_result and user_result[0]:
            user_store_id = user_result[0]
        
        final_store_id = user_store_id if user_store_id else appointment['store_id']
        
        # 创建发票记录
        cursor.execute('''
            INSERT INTO billing (
                bill_number, member_id, customer_name, customer_phone, 
                bill_date, store_id, status, created_at, updated_at,
                customer_name_en, id_number, total_amount
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            bill_number,
            appointment['member_id'] or '',
            appointment['customer_name'] or '',
            appointment['customer_phone'] or appointment['phone'] or '',
            billing_date or now.strftime('%Y-%m-%d'),
            final_store_id,
            '待付款',
            now,
            now,
            appointment['name_en'] or '',
            appointment['id_number'] or '',
            0.0
        ))
        
        bill_id = cursor.lastrowid
        
        # 更新预约状态
        cursor.execute('''
            UPDATE appointments 
            SET status = '完成', updated_at = ? 
            WHERE id = ?
        ''', (now, appointment_id))
        
        # 异步记录操作日志
        try:
            log_operation(session['user_id'], 'create', 'billing', f'自動創建發票: {bill_number}')
        except Exception as e:
            print(f"日志记录失败: {e}")
        
        # 提交事务
        cursor.execute('COMMIT')
        
        return jsonify({
            'success': True, 
            'bill_id': bill_id,
            'bill_number': bill_number,
            'message': '發票創建成功'
        })
        
    except Exception as e:
        if conn:
            conn.rollback()
        print(f"Auto create billing API error: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    
    finally:
        if conn:
            conn.close()
'''
    
    # 将优化代码写入文件
    with open('fast_billing_function.py', 'w', encoding='utf-8') as f:
        f.write(optimized_code)
    
    print("  ✅ 已创建快速发票创建函数")
    print("  📝 文件: fast_billing_function.py")

def main():
    """主函数"""
    print("🚀 E-Plus 快速性能优化")
    print("=" * 40)
    
    # 执行优化
    optimize_database()
    check_static_files()
    create_simple_optimized_billing()
    
    print("\n🎉 优化完成！")
    print("\n📋 优化总结:")
    print("  1. ✅ 数据库设置优化")
    print("  2. ✅ 创建快速发票创建函数")
    print("  3. ⚠️  静态文件优化建议")
    
    print("\n💡 下一步操作:")
    print("  1. 重启应用程序")
    print("  2. 测试新的发票创建API: /api/billing/auto_create_fast")
    print("  3. 监控性能改进")
    print("  4. 考虑将ccc.json移到数据库")

if __name__ == "__main__":
    main() 