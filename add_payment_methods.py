import sqlite3
import os
from datetime import datetime

def add_default_payment_methods():
    """Add default payment methods to the database"""
    DATABASE_PATH = 'eplus_system.db'
    
    if not os.path.exists(DATABASE_PATH):
        print(f"❌ Database file {DATABASE_PATH} not found")
        return
    
    conn = sqlite3.connect(DATABASE_PATH, timeout=10)
    cursor = conn.cursor()
    
    # Default payment methods to add
    default_payment_methods = [
        ('現金', 0.0, '啟用'),
        ('VISA', 0.0, '啟用'),
        ('MASTER', 0.0, '啟用'),
        ('銀聯', 0.0, '啟用'),
        ('AE', 0.0, '啟用'),
        ('預付訂金', 0.0, '啟用'),
        ('醫療券', 0.0, '啟用'),
        ('診所套票', 0.0, '啟用'),
        ('Alipay', 0.0, '啟用'),
        ('WeChat Pay', 0.0, '啟用'),
        ('payme', 0.0, '啟用'),
        ('雲閃付', 0.0, '啟用'),
        ('OCTOPUS', 0.0, '啟用'),
        ('EPS', 0.0, '啟用'),
        ('轉數快', 0.0, '啟用'),
        ('欠款', 0.0, '啟用'),  # This is the new payment method the user requested
        ('other', 0.0, '啟用')
    ]
    
    now = datetime.now()
    
    try:
        # Check if payment methods already exist
        cursor.execute('SELECT COUNT(*) FROM payment_methods')
        count = cursor.fetchone()[0]
        
        if count > 0:
            print(f"ℹ️ Found {count} existing payment methods")
            # Check if "欠款" already exists
            cursor.execute('SELECT COUNT(*) FROM payment_methods WHERE payment_method_name = ?', ('欠款',))
            debt_count = cursor.fetchone()[0]
            
            if debt_count == 0:
                print("➕ Adding '欠款' payment method...")
                cursor.execute('''
                    INSERT INTO payment_methods (payment_method_name, processing_fee, status, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                ''', ('欠款', 0.0, '啟用', now, now))
                print("✅ '欠款' payment method added successfully")
            else:
                print("✅ '欠款' payment method already exists")
        else:
            print("➕ Adding all default payment methods...")
            for method_name, processing_fee, status in default_payment_methods:
                cursor.execute('''
                    INSERT INTO payment_methods (payment_method_name, processing_fee, status, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                ''', (method_name, processing_fee, status, now, now))
            print(f"✅ Added {len(default_payment_methods)} default payment methods")
        
        conn.commit()
        
        # Display all payment methods for verification
        cursor.execute('SELECT payment_method_name, status FROM payment_methods ORDER BY id')
        methods = cursor.fetchall()
        print("\n📋 Current payment methods:")
        for method in methods:
            print(f"  - {method[0]} ({method[1]})")
        
    except Exception as e:
        print(f"❌ Error adding payment methods: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == "__main__":
    add_default_payment_methods() 