#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sqlite3
import os
from datetime import datetime, timedelta

def add_test_appointments():
    """为尖沙咀分店添加测试预约记录"""
    
    # 数据库路径
    db_path = 'data/eplus_system.db'
    if not os.path.exists(db_path):
        print(f"数据库文件不存在: {db_path}")
        return
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # 检查尖沙咀分店是否存在
        cursor.execute('SELECT id, store_name FROM stores WHERE id = 2')
        store = cursor.fetchone()
        if not store:
            print("尖沙咀分店不存在")
            return
        
        print(f"为分店添加测试预约记录: {store[1]} (ID: {store[0]})")
        
        # 获取今天的日期
        today = datetime.now().date()
        
        # 测试预约数据
        test_appointments = [
            {
                'customer_name': '测试客户1',
                'customer_phone': '12345678',
                'gender': '女',
                'appointment_date': today.strftime('%Y-%m-%d'),
                'appointment_time': '09:00',
                'store_id': 2,
                'status': '已預約',
                'service_name': '面部护理',
                'room_id': 1,
                'staff_id': 1,
                'notes': '测试预约记录1'
            },
            {
                'customer_name': '测试客户2',
                'customer_phone': '87654321',
                'gender': '男',
                'appointment_date': today.strftime('%Y-%m-%d'),
                'appointment_time': '10:30',
                'store_id': 2,
                'status': '已通知',
                'service_name': '按摩服务',
                'room_id': 2,
                'staff_id': 2,
                'notes': '测试预约记录2'
            },
            {
                'customer_name': '测试客户3',
                'customer_phone': '11223344',
                'gender': '女',
                'appointment_date': (today + timedelta(days=1)).strftime('%Y-%m-%d'),
                'appointment_time': '14:00',
                'store_id': 2,
                'status': '已預約',
                'service_name': '美容服务',
                'room_id': 1,
                'staff_id': 1,
                'notes': '测试预约记录3'
            }
        ]
        
        # 插入测试预约记录
        for appointment in test_appointments:
            cursor.execute('''
                INSERT INTO appointments (
                    customer_name, customer_phone, gender, appointment_date, 
                    appointment_time, store_id, status, service_name, 
                    room_id, staff_id, notes, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            ''', (
                appointment['customer_name'],
                appointment['customer_phone'],
                appointment['gender'],
                appointment['appointment_date'],
                appointment['appointment_time'],
                appointment['store_id'],
                appointment['status'],
                appointment['service_name'],
                appointment['room_id'],
                appointment['staff_id'],
                appointment['notes']
            ))
        
        conn.commit()
        print(f"成功添加 {len(test_appointments)} 条测试预约记录")
        
        # 验证添加的记录
        cursor.execute('''
            SELECT id, customer_name, appointment_date, appointment_time, store_id, status 
            FROM appointments 
            WHERE store_id = 2 
            ORDER BY created_at DESC 
            LIMIT 5
        ''')
        
        recent_appointments = cursor.fetchall()
        print(f"\n尖沙咀分店最近的预约记录:")
        for appt in recent_appointments:
            print(f"ID: {appt[0]}, 客户: {appt[1]}, 日期: {appt[2]}, 时间: {appt[3]}, 状态: {appt[5]}")
        
        conn.close()
        
    except Exception as e:
        print(f"添加测试预约记录失败: {e}")
        if conn:
            conn.close()

if __name__ == '__main__':
    add_test_appointments() 