#!/usr/bin/env python3
import os
import re
import sqlite3
from datetime import datetime


DATABASE_PATH = os.getenv('DATABASE_PATH', 'data/eplus_system.db')


def to_int_or_none(value):
    try:
        if value is None:
            return None
        s = str(value).strip()
        if s == '':
            return None
        return int(s)
    except Exception:
        return None


def normalize_members(apply_changes: bool = False):
    conn = sqlite3.connect(DATABASE_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    print(f"Connecting DB: {DATABASE_PATH}")

    # Build store name -> id mapping
    cursor.execute('SELECT id, store_name FROM stores')
    store_rows = cursor.fetchall()
    store_name_to_id = {row['store_name']: row['id'] for row in store_rows}
    print(f"Loaded stores: {len(store_rows)}")

    # Build staff maps
    cursor.execute('SELECT id, staff_code, name_zh FROM staff')
    staff_rows = cursor.fetchall()
    staff_code_to_id = {}
    staff_name_to_id = {}
    for row in staff_rows:
        if row['staff_code']:
            staff_code_to_id[str(row['staff_code']).strip()] = row['id']
        if row['name_zh']:
            staff_name_to_id[str(row['name_zh']).strip()] = row['id']
    print(f"Loaded staff: {len(staff_rows)}")

    # Fix users.staff_id via staff_code if missing
    cursor.execute('SELECT id, staff_id, staff_code FROM users')
    users = cursor.fetchall()
    fix_users = []
    for u in users:
        if (u['staff_id'] is None or str(u['staff_id']).strip() == '') and (u['staff_code']):
            sid = staff_code_to_id.get(str(u['staff_code']).strip())
            if sid:
                fix_users.append((sid, u['id']))
    print(f"Users to backfill staff_id: {len(fix_users)}")
    if apply_changes and fix_users:
        cursor.executemany('UPDATE users SET staff_id=? WHERE id=?', fix_users)

    # Scan members
    cursor.execute('SELECT member_id, store_id, follow_staff FROM members')
    members = cursor.fetchall()
    fix_store = []
    fix_follow = []

    staff_pattern = re.compile(r'^(?P<code>[A-Za-z0-9]+)(?:\s+.+)?$')

    for m in members:
        mid = m['member_id']
        store_id = m['store_id']
        follow_staff = m['follow_staff']

        # Normalize store_id: accept numeric; if not numeric, try store name mapping
        numeric_store_id = to_int_or_none(store_id)
        if numeric_store_id is None and store_id:
            name = str(store_id).strip()
            mapped = store_name_to_id.get(name)
            if mapped:
                fix_store.append((mapped, mid))

        # Normalize follow_staff to staff.id
        target_staff_id = to_int_or_none(follow_staff)
        if target_staff_id is None and follow_staff:
            s = str(follow_staff).strip()
            # Extract staff_code from formats like "EMP006 Sales1"
            mcode = staff_pattern.match(s)
            code = mcode.group('code') if mcode else None
            # Prefer code mapping
            if code and code in staff_code_to_id:
                target_staff_id = staff_code_to_id[code]
            # Fallback to name mapping when string equals name
            if target_staff_id is None and s in staff_name_to_id:
                target_staff_id = staff_name_to_id[s]
            if target_staff_id is not None:
                fix_follow.append((target_staff_id, mid))

    print(f"Members to fix store_id: {len(fix_store)}")
    print(f"Members to fix follow_staff: {len(fix_follow)}")

    if apply_changes:
        if fix_store:
            cursor.executemany('UPDATE members SET store_id=?, updated_at=CURRENT_TIMESTAMP WHERE member_id=?', fix_store)
        if fix_follow:
            cursor.executemany('UPDATE members SET follow_staff=?, updated_at=CURRENT_TIMESTAMP WHERE member_id=?', fix_follow)
        conn.commit()
        print("Changes committed")
    else:
        print("Dry run only. Use --apply to write changes.")

    # Quick report for one store (optional)
    cursor.execute('SELECT store_name, id FROM stores')
    stores = cursor.fetchall()
    for s in stores:
        cursor.execute('SELECT COUNT(*) FROM members WHERE CAST(store_id AS TEXT)=CAST(? AS TEXT)', (s['id'],))
        cnt = cursor.fetchone()[0]
        print(f"Store {s['store_name']} (id={s['id']}): {cnt} members after normalize")

    conn.close()


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Normalize members.store_id to numeric and follow_staff to staff.id')
    parser.add_argument('--apply', action='store_true', help='Apply changes to database')
    args = parser.parse_args()
    start = datetime.now()
    normalize_members(apply_changes=args.apply)
    print(f"Done in {(datetime.now()-start).total_seconds():.2f}s")


