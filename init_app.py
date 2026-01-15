#!/usr/bin/env python3
"""
E-Plus Application Initialization Script
This script ensures the database is properly initialized before starting the application.
"""

import os
import sys
import sqlite3

# Add the app directory to Python path
sys.path.insert(0, '/app')

# Import the database initialization function
from app import init_database, DATABASE_PATH

def ensure_database_initialized():
    """Ensure the database exists with all data - copy from image if needed"""
    print("🔍 Checking database setup...")
    
    # Path to the database with test data included in the Docker image
    source_db_path = "/app/eplus_system.db"
    
    print(f"🔍 Checking database paths:")
    print(f"  Target: {DATABASE_PATH}")
    print(f"  Source: {source_db_path}")
    print(f"  Source exists: {os.path.exists(source_db_path)}")
    print(f"  Target exists: {os.path.exists(DATABASE_PATH)}")
    
    # Always ensure the data directory exists with proper permissions
    data_dir = os.path.dirname(DATABASE_PATH)
    os.makedirs(data_dir, exist_ok=True)
    print(f"✅ Data directory created: {data_dir}")
    
    # Check if database already exists in the volume and has data
    if os.path.exists(DATABASE_PATH):
        try:
            conn = sqlite3.connect(DATABASE_PATH, timeout=10)
            cursor = conn.cursor()
            
            # Check if users table exists and has data
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='users'")
            if cursor.fetchone():
                cursor.execute("SELECT COUNT(*) FROM users")
                user_count = cursor.fetchone()[0]
                
                if user_count > 0:
                    cursor.execute("SELECT COUNT(*) FROM members")
                    member_count = cursor.fetchone()[0]
                    
                    print(f"✅ Database already exists with {user_count} users and {member_count} members")
                    conn.close()
                    return
            
            conn.close()
            print("⚠️ Database exists but has no users, will reinitialize")
        except Exception as e:
            print(f"⚠️ Database check failed: {e}")
    
    # Try to copy the database with test data from image to volume
    if os.path.exists(source_db_path):
        print("📋 Copying database with test data to volume...")
        try:
            import shutil
            
            # Remove existing empty/broken database if it exists
            if os.path.exists(DATABASE_PATH):
                os.remove(DATABASE_PATH)
                print("🗑️ Removed existing database file")
            
            # Copy the database file
            shutil.copy2(source_db_path, DATABASE_PATH)
            print("✅ Database file copied successfully")
            
            # Set proper permissions (important for Linux)
            os.chmod(DATABASE_PATH, 0o664)
            print("✅ Database permissions set")
            
            # Verify the copied database
            conn = sqlite3.connect(DATABASE_PATH, timeout=10)
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM users")
            user_count = cursor.fetchone()[0]
            
            cursor.execute("SELECT COUNT(*) FROM members")
            member_count = cursor.fetchone()[0]
            
            # Show sample users for verification
            cursor.execute("SELECT username FROM users LIMIT 5")
            sample_users = [row[0] for row in cursor.fetchall()]
            
            print(f"✅ Database ready with {user_count} users and {member_count} members")
            print(f"📋 Sample users: {', '.join(sample_users)}")
            conn.close()
            
        except Exception as e:
            print(f"❌ Database copy failed: {e}")
            print("🔧 Falling back to fresh database initialization...")
            
            # Fallback to creating fresh database
            try:
                if os.path.exists(DATABASE_PATH):
                    os.remove(DATABASE_PATH)
                init_database()
                print("✅ Fresh database initialized successfully")
            except Exception as init_error:
                print(f"❌ Database initialization also failed: {init_error}")
                sys.exit(1)
    else:
        print("⚠️ Source database not found in Docker image, creating fresh database...")
        try:
            init_database()
            print("✅ Fresh database initialized successfully")
        except Exception as e:
            print(f"❌ Database initialization failed: {e}")
            sys.exit(1)

if __name__ == "__main__":
    ensure_database_initialized()
    print("🚀 Database ready - starting application...") 