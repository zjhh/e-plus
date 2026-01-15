#!/usr/bin/env python3
import sqlite3

def ensure_print_logs_table(db_path):
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS appointment_print_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            appointment_id INTEGER NOT NULL,
            printed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            printed_by INTEGER,
            print_type TEXT,
            payload TEXT,
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (appointment_id) REFERENCES appointments(id)
        )
    ''')
    cur.execute('CREATE INDEX IF NOT EXISTS idx_print_logs_appointment_id ON appointment_print_logs(appointment_id)')
    conn.commit()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='appointment_print_logs'")
    print('appointment_print_logs exists:', bool(cur.fetchone()))
    conn.close()

if __name__ == '__main__':
    ensure_print_logs_table(r'app/data/eplus_system.db')

