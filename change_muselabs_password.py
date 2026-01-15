import sqlite3
import hashlib

DB_PATH = 'eplus_system.db'
USERNAME = 'muselabs'
NEW_PASSWORD = 'newpassword123'

password_hash = hashlib.sha256(NEW_PASSWORD.encode()).hexdigest()

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()
cursor.execute("UPDATE users SET password_hash = ? WHERE username = ?", (password_hash, USERNAME))
conn.commit()
conn.close()
print(f"Password for user '{USERNAME}' has been updated.") 