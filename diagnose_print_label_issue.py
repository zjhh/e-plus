#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sqlite3
import os

def diagnose_print_label_issue():
    """诊断打印标签问题"""
    
    db_path = 'data/eplus_system.db'
    if not os.path.exists(db_path):
        print(f"❌ 数据库文件不存在: {db_path}")
        return
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    print("=== 等候区打印标签问题诊断 ===")
    
    # 1. 检查等候区预约记录
    print("\n🔍 1. 检查等候区预约记录:")
    cursor.execute('''
        SELECT id, customer_name, room_id, room_name, service_name, notes, status
        FROM appointments 
        WHERE status IN ('已預約', '已通知', '到達')
        ORDER BY appointment_date DESC, appointment_time DESC
        LIMIT 10
    ''')
    
    appointments = cursor.fetchall()
    if not appointments:
        print("   ❌ 没有找到等候区预约记录")
    else:
        print(f"   ✅ 找到 {len(appointments)} 条等候区预约记录")
        for appt in appointments:
            print(f"      ID: {appt[0]}, 客户: {appt[1]}, 房间ID: {appt[2]}, 房间名称: '{appt[3]}', 服务名称: '{appt[4]}', 备注: '{appt[5]}', 状态: {appt[6]}")
    
    # 2. 检查预约服务关联
    print("\n🔍 2. 检查预约服务关联:")
    cursor.execute('''
        SELECT aps.appointment_id, aps.service_name, a.customer_name
        FROM appointment_services aps
        JOIN appointments a ON aps.appointment_id = a.id
        WHERE a.status IN ('已預約', '已通知', '到達')
        LIMIT 10
    ''')
    
    services = cursor.fetchall()
    if not services:
        print("   ❌ 没有找到预约服务关联记录")
    else:
        print(f"   ✅ 找到 {len(services)} 条预约服务关联记录")
        for svc in services:
            print(f"      预约ID: {svc[0]}, 服务名称: '{svc[1]}', 客户: {svc[2]}")
    
    # 3. 检查房间表
    print("\n🔍 3. 检查房间表:")
    cursor.execute('SELECT id, room_name, notes FROM rooms LIMIT 10')
    rooms = cursor.fetchall()
    if not rooms:
        print("   ❌ 没有找到房间记录")
    else:
        print(f"   ✅ 找到 {len(rooms)} 条房间记录")
        for room in rooms:
            print(f"      房间ID: {room[0]}, 房间名称: '{room[1]}', 备注: '{room[2]}'")
    
    # 4. 检查字段完整性
    print("\n🔍 4. 检查字段完整性:")
    if appointments:
        empty_room_count = sum(1 for appt in appointments if not appt[3])
        empty_service_count = sum(1 for appt in appointments if not appt[4])
        empty_notes_count = sum(1 for appt in appointments if not appt[5])
        
        print(f"   房间名称为空的预约: {empty_room_count}/{len(appointments)}")
        print(f"   服务名称为空的预约: {empty_service_count}/{len(appointments)}")
        print(f"   备注为空的预约: {empty_notes_count}/{len(appointments)}")
    
    # 5. 修复建议
    print("\n💡 5. 修复建议:")
    
    if not appointments:
        print("   📝 建议: 添加测试预约记录到等候区")
        print("     运行: python add_test_appointments.py")
    else:
        if empty_room_count > 0:
            print("   📝 建议: 为预约记录分配房间")
            print("     在等候区页面点击'更新状态'按钮，选择房间")
        
        if empty_service_count > 0:
            print("   📝 建议: 为预约记录添加服务")
            print("     在预约管理页面编辑预约，添加服务项目")
        
        if empty_notes_count > 0:
            print("   📝 建议: 为预约记录添加备注")
            print("     在等候区页面直接输入备注内容")
    
    conn.close()
    print("\n✅ 诊断完成")

if __name__ == '__main__':
    diagnose_print_label_issue()