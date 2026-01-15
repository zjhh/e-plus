import sqlite3

DB_PATH = 'eplus_system.db'
SUPER_ADMIN_ROLE = 'super_admin'

def main():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Get super_admin role id
    cursor.execute("SELECT id FROM roles WHERE name = ?", (SUPER_ADMIN_ROLE,))
    row = cursor.fetchone()
    if not row:
        print("super_admin role not found.")
        return
    super_admin_role_id = row[0]

    # Get all permission ids
    cursor.execute("SELECT id FROM permissions")
    all_permission_ids = [r[0] for r in cursor.fetchall()]

    # Assign all permissions to super_admin role if not already assigned
    for perm_id in all_permission_ids:
        cursor.execute("""
            INSERT OR IGNORE INTO role_permissions (role_id, permission_id)
            VALUES (?, ?)
        """, (super_admin_role_id, perm_id))

    conn.commit()
    conn.close()
    print("All permissions have been assigned to the super_admin role.")

if __name__ == '__main__':
    main() 