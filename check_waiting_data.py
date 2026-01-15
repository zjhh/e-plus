#!/usr/bin/env python3
"""
检查等候区预约数据完整性的脚本
用于诊断打印标签中房间、备注和服务信息为空的问题
"""

import sqlite3
import os

def check_waiting_appointments():
    """检查等候区预约数据完整性"""
    
    # 数据库文件路径
    db_path = os.path.join(os.path.dirname(__file__), '..', 'eplus_system.db')
    
    if not os.path.exists(db_path):
        print(f"错误: 数据库文件不存在: {db_path}")
        return
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        print("=== 等候区预约数据完整性检查 ===\n")
        
        # 查询等候区预约记录
        query = """
        SELECT 
            a.id, 
            a.customer_name,
            a.room_id,
            a.room_name,
            a.service_name,
            a.notes,
            a.status,
            COUNT(aps.id) as service_count
        FROM appointments a
        LEFT JOIN appointment_services aps ON a.id = aps.appointment_id
        WHERE a.status = 'waiting'
        GROUP BY a.id
        ORDER BY a.id
        LIMIT 20
        """
        
        cursor.execute(query)
        appointments = cursor.fetchall()
        
        if not appointments:
            print("⚠️  没有找到等候区预约记录")
            return
        
        print(f"📊 找到 {len(appointments)} 条等候区预约记录\n")
        
        # 统计数据完整性
        total_count = len(appointments)
        room_name_missing = 0
        service_name_missing = 0
        notes_missing = 0
        service_relation_missing = 0
        
        for appt in appointments:
            appt_id, customer_name, room_id, room_name, service_name, notes, status, service_count = appt
            
            print(f"📋 预约ID: {appt_id}")
            print(f"   客户姓名: {customer_name}")
            print(f"   房间ID: {room_id}")
            print(f"   房间名称: {room_name or '❌ 缺失'}")
            print(f"   服务名称: {service_name or '❌ 缺失'}")
            print(f"   备注: {notes or '❌ 缺失'}")
            print(f"   关联服务数量: {service_count}")
            print(f"   状态: {status}")
            
            # 统计缺失情况
            if not room_name:
                room_name_missing += 1
            if not service_name:
                service_name_missing += 1
            if not notes:
                notes_missing += 1
            if service_count == 0:
                service_relation_missing += 1
            
            print()
        
        # 输出统计结果
        print("=== 数据完整性统计 ===")
        print(f"总预约数: {total_count}")
        print(f"房间名称缺失: {room_name_missing} ({room_name_missing/total_count*100:.1f}%)")
        print(f"服务名称缺失: {service_name_missing} ({service_name_missing/total_count*100:.1f}%)")
        print(f"备注缺失: {notes_missing} ({notes_missing/total_count*100:.1f}%)")
        print(f"服务关联缺失: {service_relation_missing} ({service_relation_missing/total_count*100:.1f}%)")
        
        # 检查房间表
        print("\n=== 房间表检查 ===")
        cursor.execute("SELECT COUNT(*) FROM rooms")
        room_count = cursor.fetchone()[0]
        print(f"房间表记录数: {room_count}")
        
        if room_count > 0:
            cursor.execute("SELECT id, room_name FROM rooms LIMIT 5")
            rooms = cursor.fetchall()
            print("前5个房间:")
            for room in rooms:
                print(f"  房间ID: {room[0]}, 房间名称: {room[1]}")
        
        # 检查预约服务关联表
        print("\n=== 预约服务关联表检查 ===")
        cursor.execute("SELECT COUNT(*) FROM appointment_services")
        service_relation_count = cursor.fetchone()[0]
        print(f"预约服务关联记录数: {service_relation_count}")
        
        if service_relation_count > 0:
            cursor.execute("""
                SELECT aps.appointment_id, aps.service_name, a.customer_name 
                FROM appointment_services aps
                JOIN appointments a ON aps.appointment_id = a.id
                WHERE a.status = 'waiting'
                LIMIT 5
            """)
            relations = cursor.fetchall()
            if relations:
                print("等候区预约的服务关联:")
                for rel in relations:
                    print(f"  预约ID: {rel[0]}, 服务: {rel[1]}, 客户: {rel[2]}")
        
        # 修复建议
        print("\n=== 修复建议 ===")
        if room_name_missing > 0:
            print("🔧 建议: 为等候区预约分配房间")
        if service_name_missing > 0 or service_relation_missing > 0:
            print("🔧 建议: 检查预约服务关联")
        if notes_missing > 0:
            print("🔧 建议: 为预约添加备注信息")
        
        if room_name_missing == 0 and service_name_missing == 0 and notes_missing == 0:
            print("✅ 数据完整性良好，问题可能在前端显示逻辑")
        
        conn.close()
        
    except Exception as e:
        print(f"❌ 检查过程中出错: {e}")

if __name__ == "__main__":
    check_waiting_appointments()