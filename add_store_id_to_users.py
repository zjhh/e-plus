import sqlite3

DB_PATH = 'eplus_system.db'

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

# Check if store_id column exists
cursor.execute("PRAGMA table_info(users)")
columns = [col[1] for col in cursor.fetchall()]
if 'store_id' not in columns:
    cursor.execute("ALTER TABLE users ADD COLUMN store_id INTEGER")
    print("Added store_id column to users table.")
else:
    print("store_id column already exists in users table.")

conn.commit()
conn.close() 