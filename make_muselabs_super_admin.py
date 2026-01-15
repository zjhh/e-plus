import sqlite3

DB_PATH = 'eplus_system.db'
USERNAME = 'muselabs'
SUPER_ADMIN_ROLE = 'super_admin'

def main():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Get user id for muselabs
    cursor.execute("SELECT id FROM users WHERE username = ?", (USERNAME,))
    user_row = cursor.fetchone()
    if not user_row:
        print(f"User '{USERNAME}' not found.")
        return
    user_id = user_row[0]

    # Get role id for super_admin
    cursor.execute("SELECT id FROM roles WHERE name = ?", (SUPER_ADMIN_ROLE,))
    role_row = cursor.fetchone()
    if not role_row:
        print(f"Role '{SUPER_ADMIN_ROLE}' not found.")
        return
    role_id = role_row[0]

    # Update users table
    cursor.execute("UPDATE users SET role = ? WHERE id = ?", (SUPER_ADMIN_ROLE, user_id))

    # Update or insert into user_roles table
    cursor.execute("SELECT id FROM user_roles WHERE user_id = ?", (user_id,))
    user_role_row = cursor.fetchone()
    if user_role_row:
        cursor.execute("UPDATE user_roles SET role_id = ? WHERE user_id = ?", (role_id, user_id))
    else:
        cursor.execute("INSERT INTO user_roles (user_id, role_id) VALUES (?, ?)", (user_id, role_id))

    conn.commit()
    conn.close()
    print(f"User '{USERNAME}' is now a super admin.")

if __name__ == '__main__':
    main() 