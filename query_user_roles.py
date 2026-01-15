import sqlite3

DATABASE_PATH = 'eplus_system.db'

def query_user_roles():
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute('''
            SELECT u.username, r.name
            FROM users u
            LEFT JOIN user_roles ur ON u.id = ur.user_id
            LEFT JOIN roles r ON ur.role_id = r.id
            ORDER BY u.username
        ''')

        users = cursor.fetchall()

        if not users:
            print("No users found in the database.")
            return

        print(f"{'Username':<20} {'Role':<20}")
        print(f"{'='*20} {'='*20}")
        for user in users:
            username = user['username'] if user['username'] else 'N/A'
            role_name = user['name'] if user['name'] else 'No Role Assigned'
            print(f"{username:<20} {role_name:<20}")

    except sqlite3.Error as e:
        print(f"Database error: {e}")
    finally:
        if conn:
            conn.close()

if __name__ == '__main__':
    query_user_roles()