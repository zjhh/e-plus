#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Delete all records from the billing table
"""

import sqlite3
import os

# Database path
DATABASE_PATH = 'eplus_system.db'

def delete_all_billing_records():
    """Delete all records from the billing table"""
    
    if not os.path.exists(DATABASE_PATH):
        print(f"❌ Database file not found: {DATABASE_PATH}")
        return
    
    try:
        # Connect to database
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # First, count the records
        cursor.execute("SELECT COUNT(*) FROM billing")
        count = cursor.fetchone()[0]
        
        print(f"📊 Found {count} billing records")
        
        if count == 0:
            print("✅ No billing records to delete")
            return
        
        # Confirm deletion
        confirm = input(f"⚠️  Are you sure you want to delete all {count} billing records? (yes/no): ")
        
        if confirm.lower() != 'yes':
            print("❌ Operation cancelled")
            return
        
        # Delete all records
        cursor.execute("DELETE FROM billing")
        
        # Commit the changes
        conn.commit()
        
        # Verify deletion
        cursor.execute("SELECT COUNT(*) FROM billing")
        new_count = cursor.fetchone()[0]
        
        print(f"✅ Successfully deleted {count} billing records")
        print(f"📊 Remaining records: {new_count}")
        
        # Close connection
        conn.close()
        
    except Exception as e:
        print(f"❌ Error: {e}")
        if 'conn' in locals():
            conn.close()

if __name__ == "__main__":
    print("🗑️  Billing Records Deletion Tool")
    print("=" * 40)
    delete_all_billing_records() 