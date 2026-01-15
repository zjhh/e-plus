#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
检查用户权限 - 用于诊断权限问题
"""

import sqlite3
import sys

DATABASE_PATH = 'data/eplus_system.db'

def check_user_permissions(username):
    """检查指定用户的权限"""
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        print("=" * 60)
        print(f"  检查用户权限: {username}")
        print("=" * 60)
        
        # 获取用户信息
        cursor.execute("SELECT id, username, role, full_name FROM users WHERE username = ?", (username,))
        user = cursor.fetchone()
        if not user:
            print(f"❌ 用户不存在: {username}")
            conn.close()
            return
        
        user_id = user['id']
        print(f"\n用户信息:")
        print(f"  ID: {user_id}")
        print(f"  用户名: {user['username']}")
        print(f"  角色: {user['role']}")
        print(f"  姓名: {user['full_name']}")
        
        # 获取用户的角色
        cursor.execute("""
            SELECT r.name, r.display_name
            FROM roles r
            JOIN user_roles ur ON r.id = ur.role_id
            WHERE ur.user_id = ?
        """, (user_id,))
        user_roles = cursor.fetchall()
        
        print(f"\n分配的角色 ({len(user_roles)}):")
        if user_roles:
            for role in user_roles:
                print(f"  - {role['name']} ({role['display_name']})")
        else:
            print("  ⚠️ 未分配任何角色")
        
        # 获取用户的所有权限（通过角色）
        cursor.execute("""
            SELECT DISTINCT p.name, p.display_name, p.module, p.action
            FROM permissions p
            JOIN role_permissions rp ON p.id = rp.permission_id
            JOIN user_roles ur ON rp.role_id = ur.role_id
            WHERE ur.user_id = ?
            ORDER BY p.module, p.action
        """, (user_id,))
        permissions = cursor.fetchall()
        
        print(f"\n拥有的权限 ({len(permissions)}):")
        
        # 按模块分组显示
        modules = {}
        for perm in permissions:
            module = perm['module']
            if module not in modules:
                modules[module] = []
            modules[module].append(perm['action'])
        
        for module, actions in sorted(modules.items()):
            has_create = 'create' in actions
            status = "✅" if has_create else "⚠️"
            print(f"  {status} {module}: {', '.join(sorted(actions))}")
        
        # 检查关键权限
        print(f"\n关键权限检查:")
        key_permissions = [
            'product.view',
            'product.create',
            'product.update',
            'product.delete',
            'package_data.view',
            'package_data.create',
            'service.view',
            'service.create'
        ]
        
        perm_names = [p['name'] for p in permissions]
        for key_perm in key_permissions:
            has_perm = key_perm in perm_names
            status = "✅" if has_perm else "❌"
            print(f"  {status} {key_perm}")
        
        conn.close()
        
    except Exception as e:
        print(f"❌ 错误: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    username = sys.argv[1] if len(sys.argv) > 1 else 'muselabs'
    check_user_permissions(username)

