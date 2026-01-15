#!/usr/bin/env python3
"""
安全配置脚本
处理恶意扫描攻击和加强系统安全
"""

import os
import sqlite3
import time
from datetime import datetime, timedelta
import ipaddress

# 数据库路径
DATABASE_PATH = os.getenv('DATABASE_PATH', 'data/eplus_system.db')

def create_security_tables():
    """创建安全相关的数据表"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=60)
        cursor = conn.cursor()
        
        # 创建IP黑名单表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS ip_blacklist (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ip_address TEXT UNIQUE NOT NULL,
                reason TEXT,
                blocked_until TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # 创建访问日志表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS access_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ip_address TEXT NOT NULL,
                user_agent TEXT,
                request_path TEXT,
                request_method TEXT,
                status_code INTEGER,
                response_time REAL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # 创建失败登录尝试表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS failed_login_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ip_address TEXT NOT NULL,
                username TEXT,
                attempt_count INTEGER DEFAULT 1,
                first_attempt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_attempt TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        conn.commit()
        conn.close()
        print("✅ 安全数据表创建完成")
        return True
        
    except Exception as e:
        print(f"❌ 创建安全数据表失败: {e}")
        return False

def analyze_logs_for_attacks():
    """分析日志中的攻击模式"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=60)
        cursor = conn.cursor()
        
        # 分析最近的无效请求
        cursor.execute('''
            SELECT ip_address, COUNT(*) as request_count
            FROM login_logs 
            WHERE success = 0 
            AND login_time > datetime('now', '-1 hour')
            GROUP BY ip_address 
            HAVING request_count > 10
        ''')
        
        suspicious_ips = cursor.fetchall()
        
        for ip, count in suspicious_ips:
            print(f"🚨 可疑IP: {ip}, 失败尝试: {count}次")
            
            # 检查是否已在黑名单中
            cursor.execute('''
                SELECT id FROM ip_blacklist WHERE ip_address = ?
            ''', (ip,))
            
            if not cursor.fetchone():
                # 添加到黑名单，锁定1小时
                block_until = datetime.now() + timedelta(hours=1)
                cursor.execute('''
                    INSERT INTO ip_blacklist (ip_address, reason, blocked_until)
                    VALUES (?, ?, ?)
                ''', (ip, f'多次登录失败: {count}次', block_until))
                print(f"🔒 已将 {ip} 加入黑名单，锁定至 {block_until}")
        
        conn.commit()
        conn.close()
        print("✅ 攻击分析完成")
        return True
        
    except Exception as e:
        print(f"❌ 分析攻击失败: {e}")
        return False

def cleanup_old_logs():
    """清理旧的日志记录"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=60)
        cursor = conn.cursor()
        
        # 清理30天前的访问日志
        cursor.execute('''
            DELETE FROM access_logs 
            WHERE created_at < datetime('now', '-30 days')
        ''')
        
        # 清理7天前的失败登录记录
        cursor.execute('''
            DELETE FROM failed_login_attempts 
            WHERE last_attempt < datetime('now', '-7 days')
        ''')
        
        # 清理过期的黑名单记录
        cursor.execute('''
            DELETE FROM ip_blacklist 
            WHERE blocked_until < datetime('now')
        ''')
        
        conn.commit()
        conn.close()
        print("✅ 旧日志清理完成")
        return True
        
    except Exception as e:
        print(f"❌ 清理日志失败: {e}")
        return False

def create_security_indexes():
    """创建安全相关的索引"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=60)
        cursor = conn.cursor()
        
        # 为IP黑名单创建索引
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_ip_blacklist_ip 
            ON ip_blacklist(ip_address)
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_ip_blacklist_time 
            ON ip_blacklist(blocked_until)
        ''')
        
        # 为访问日志创建索引
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_access_logs_ip 
            ON access_logs(ip_address)
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_access_logs_time 
            ON access_logs(created_at)
        ''')
        
        # 为失败登录创建索引
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_failed_login_ip 
            ON failed_login_attempts(ip_address)
        ''')
        
        conn.commit()
        conn.close()
        print("✅ 安全索引创建完成")
        return True
        
    except Exception as e:
        print(f"❌ 创建安全索引失败: {e}")
        return False

def generate_security_report():
    """生成安全报告"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=60)
        cursor = conn.cursor()
        
        # 统计最近24小时的数据
        cursor.execute('''
            SELECT COUNT(*) FROM login_logs 
            WHERE login_time > datetime('now', '-24 hours')
        ''')
        total_logins = cursor.fetchone()[0]
        
        cursor.execute('''
            SELECT COUNT(*) FROM login_logs 
            WHERE success = 0 AND login_time > datetime('now', '-24 hours')
        ''')
        failed_logins = cursor.fetchone()[0]
        
        cursor.execute('''
            SELECT COUNT(*) FROM ip_blacklist 
            WHERE blocked_until > datetime('now')
        ''')
        active_blacklist = cursor.fetchone()[0]
        
        cursor.execute('''
            SELECT COUNT(DISTINCT ip_address) FROM access_logs 
            WHERE created_at > datetime('now', '-24 hours')
        ''')
        unique_visitors = cursor.fetchone()[0]
        
        conn.close()
        
        print("\n📊 安全报告 (最近24小时)")
        print(f"总登录尝试: {total_logins}")
        print(f"失败登录: {failed_logins}")
        print(f"成功率: {((total_logins - failed_logins) / total_logins * 100):.1f}%" if total_logins > 0 else "0%")
        print(f"活跃黑名单: {active_blacklist}")
        print(f"唯一访问者: {unique_visitors}")
        
        return True
        
    except Exception as e:
        print(f"❌ 生成安全报告失败: {e}")
        return False

def main():
    """主函数"""
    print("🔒 开始安全配置...")
    print(f"⏰ 当前时间: {datetime.now()}")
    
    # 1. 创建安全数据表
    print("\n🔧 步骤1: 创建安全数据表")
    if not create_security_tables():
        return False
    
    # 2. 分析攻击模式
    print("\n🔍 步骤2: 分析攻击模式")
    if not analyze_logs_for_attacks():
        return False
    
    # 3. 清理旧日志
    print("\n🧹 步骤3: 清理旧日志")
    if not cleanup_old_logs():
        return False
    
    # 4. 创建安全索引
    print("\n📊 步骤4: 创建安全索引")
    if not create_security_indexes():
        return False
    
    # 5. 生成安全报告
    print("\n📋 步骤5: 生成安全报告")
    if not generate_security_report():
        return False
    
    print("\n✅ 安全配置完成！")
    print("💡 建议定期运行此脚本以维护系统安全")
    
    return True

if __name__ == "__main__":
    main() 