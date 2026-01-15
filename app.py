#!/usr/bin/env python3
from flask import Flask, render_template, request, jsonify, redirect, url_for, session, send_file
import pandas as pd
import sqlite3
import json
from datetime import datetime, timedelta
import os
import hashlib
from werkzeug.security import generate_password_hash, check_password_hash
import re
from werkzeug.middleware.proxy_fix import ProxyFix
from flask import abort
import time
try:
    from PIL import Image
except ImportError:
    Image = None
try:
    from paddleocr import PaddleOCR
    # 延遲初始化，避免啟動時加載重模型
    paddle_ocr = None
    PaddleOCR_class = PaddleOCR
    print("✅ PaddleOCR 模組載入完成（延遲初始化）")
except ImportError:
    PaddleOCR = None
    PaddleOCR_class = None
    paddle_ocr = None
    print("❌ PaddleOCR 未安裝")
except Exception as e:
    PaddleOCR = None
    PaddleOCR_class = None
    paddle_ocr = None
    print(f"❌ PaddleOCR 模組載入失敗: {e}")

def init_paddle_ocr():
    """按需初始化PaddleOCR，避免啟動時延遲"""
    global paddle_ocr
    if paddle_ocr is None and PaddleOCR_class is not None:
        try:
            print("🚀 首次初始化PaddleOCR...")
            init_start = datetime.now()
            
            # 嘗試最快的配置
            try:
                paddle_ocr = PaddleOCR_class(use_gpu=False)
                print("✅ 使用CPU配置")
            except:
                paddle_ocr = PaddleOCR_class()
                print("✅ 使用默認配置")
                
            init_time = (datetime.now() - init_start).total_seconds()
            print(f"⏱️ PaddleOCR初始化耗時: {init_time:.2f}秒")
            
        except Exception as e:
            print(f"❌ PaddleOCR初始化失敗: {e}")
            paddle_ocr = None
    return paddle_ocr
try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None
    np = None
import io
import base64
import traceback
import pytz

app = Flask(__name__)
# 秘鑰：優先使用環境變數，未設置則警告並使用舊預設值（請務必在生產環境設置 SECRET_KEY）
_env_secret = os.getenv('SECRET_KEY')
if not _env_secret:
    print("⚠️ 警告：未設置環境變數 SECRET_KEY，將使用預設值。請在生產環境務必設置一個強隨機密鑰！")
app.secret_key = _env_secret or 'eplus_system_secret_key_2024'

# 配置會話
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=24)
# 依據環境設置 Secure：生產預設 true，本地(FLASK_ENV=development 或未設) 預設 false，可用環境變數覆蓋
_env = os.getenv('FLASK_ENV', 'production').lower()
_secure_default = 'true' if _env == 'production' else 'false'
app.config['SESSION_COOKIE_SECURE'] = os.getenv('SESSION_COOKIE_SECURE', _secure_default).lower() == 'true'
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = os.getenv('SESSION_COOKIE_SAMESITE', 'Lax')
app.config['PREFERRED_URL_SCHEME'] = os.getenv('PREFERRED_URL_SCHEME', 'https')
# 限制上傳大小（預設 10MB，可用 MAX_CONTENT_LENGTH 覆蓋，單位：位元組）
try:
    app.config['MAX_CONTENT_LENGTH'] = int(os.getenv('MAX_CONTENT_LENGTH', str(1000 * 1024 * 1024)))
except Exception:
    app.config['MAX_CONTENT_LENGTH'] = 1000 * 1024 * 1024

# 反向代理適配（Caddy/Nginx）：信任一層代理的頭資訊
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)

# 全域安全響應頭
@app.after_request
def _set_security_headers(resp):
    try:
        resp.headers['X-Content-Type-Options'] = 'nosniff'
        resp.headers['X-Frame-Options'] = 'DENY'
        resp.headers['Referrer-Policy'] = 'no-referrer'
        # 關閉舊版 XSS 過濾器，避免誤傷（現代瀏覽器以 CSP 為主）
        resp.headers['X-XSS-Protection'] = '0'
        # 基礎 CSP（如遇前端資源受限可調整）
        # 允許 jsDelivr 與 code.jquery 的 CSS/JS/字體
        csp = (
            "default-src 'self'; "
            "img-src 'self' data: blob:; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://code.jquery.com; "
            "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://code.jquery.com; "
            "font-src 'self' data: https://cdn.jsdelivr.net; "
            "connect-src 'self' https://cdn.jsdelivr.net https://code.jquery.com; "
            "frame-ancestors 'none'"
        )
        resp.headers['Content-Security-Policy'] = csp
    finally:
        return resp

# 檔名清理工具：過濾危險字元，限制長度
def sanitize_filename(name):
    if not name:
        return 'unknown'
    safe = re.sub(r'[^0-9A-Za-z\u4e00-\u9fff._-]+', '_', str(name))
    return safe[:100]

def safe_float(value, default=0.0):
    """將輸入安全地轉為浮點數"""
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    try:
        value_str = str(value).strip()
        if value_str == '':
            return default
        value_str = value_str.replace(',', '')
        return float(value_str)
    except (ValueError, TypeError):
        return default

# 添加 min 和 max 函數到 Jinja2 環境 - 確保正確註冊
app.jinja_env.globals.update(min=min, max=max, abs=abs)

# 全局變量：存儲最近的記錄以避免重複記錄
# 格式: {(user_id, action, module): timestamp}
recent_logs = {}
# 去重時間間隔（秒）
DEDUP_INTERVAL = 30  # 30秒內同一用戶同一操作只記錄一次

def normalize_time_string(value):
    """將各種格式的時間字串正規化為 HH:MM"""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.strftime('%H:%M')
    if isinstance(value, (int, float)):
        # 將數值視為小時 (例如 9 或 930)
        hours = int(value)
        minutes = int(round((float(value) - hours) * 60))
        hours = max(0, min(hours, 23))
        minutes = max(0, min(minutes, 59))
        return f'{hours:02d}:{minutes:02d}'

    text = str(value).strip()
    if not text:
        return None

    text_norm = (
        text.replace('：', ':')
            .replace('﹕', ':')
            .replace('．', ':')
            .replace('.', ':')
            .replace('時', ':')
            .replace('点', ':')
            .replace('點', ':')
            .replace('分', '')
            .replace('時段', '')
            .replace('時間', '')
    )
    text_norm_lower = text_norm.lower()

    is_pm = any(keyword in text_norm_lower for keyword in ['pm', '下午', '晚上', '傍晚'])
    is_am = any(keyword in text_norm_lower for keyword in ['am', '上午', '早上', '清晨'])

    cleaned = re.sub(r'[^0-9:]', '', text_norm)
    cleaned = cleaned.strip(':')

    hour = None
    minute = 0
    direct_match = re.match(r'^(\d{1,2})(?::(\d{1,2}))?$', cleaned)
    if direct_match:
        hour = int(direct_match.group(1))
        minute = int(direct_match.group(2) or 0)
    else:
        digits = re.findall(r'\d+', cleaned)
        if digits:
            hour = int(digits[0])
            if len(digits) > 1:
                minute = int(digits[1])

    if hour is None:
        try:
            parsed = pd.to_datetime(text, errors='coerce')
            if pd.isna(parsed):
                return None
            return parsed.strftime('%H:%M')
        except Exception:
            return None

    if is_pm and hour < 12:
        hour += 12
    if is_am and hour == 12:
        hour = 0

    hour = max(0, min(hour, 23))
    minute = max(0, min(minute, 59))
    return f'{hour:02d}:{minute:02d}'

def ensure_print_logs_table(cursor):
    cursor.execute('''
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
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_print_logs_appointment_id ON appointment_print_logs(appointment_id)')

def ensure_print_records_table(cursor, conn=None):
    """確保 print_records 表存在"""
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS print_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            record_id TEXT UNIQUE NOT NULL,
            id_number TEXT,
            name_zh TEXT,
            name_en TEXT,
            is_member TEXT,
            store_id TEXT,
            member_id TEXT,
            temp_member_id TEXT,
            id_type TEXT,
            birthday TEXT,
            age TEXT,
            gender TEXT,
            selected_services TEXT,
            modified_label_content TEXT,
            print_date TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    # 為print_records表添加modified_label_content字段（如果不存在）
    try:
        cursor.execute("PRAGMA table_info(print_records)")
        print_record_columns = [column[1] for column in cursor.fetchall()]
        if 'modified_label_content' not in print_record_columns:
            cursor.execute('ALTER TABLE print_records ADD COLUMN modified_label_content TEXT')
            print("✅ 已添加 print_records.modified_label_content 字段")
    except Exception as e:
        print(f"⚠️ 檢查 print_records 字段時出錯: {e}")
    
    if conn:
        conn.commit()

# 資料庫檔案路徑
# 智能检测数据库路径：优先使用环境变量，然后尝试多个可能的路径
_default_db_path = os.getenv('DATABASE_PATH', '')
if _default_db_path and os.path.exists(_default_db_path):
    DATABASE_PATH = _default_db_path
else:
    # 尝试多个可能的路径
    _possible_paths = [
        'data/eplus_system.db',  # 从app目录运行
        'app/data/eplus_system.db',  # 从extracted_source目录运行
        os.path.join(os.path.dirname(__file__), 'data', 'eplus_system.db')  # 相对于app.py的位置
    ]
    DATABASE_PATH = None
    for path in _possible_paths:
        if os.path.exists(path):
            DATABASE_PATH = path
            break
    # 如果都不存在，使用默认路径（会自动创建）
    if not DATABASE_PATH:
        DATABASE_PATH = os.path.join(os.path.dirname(__file__), 'data', 'eplus_system.db')

print(f"🗄️  DATABASE_PATH設定為: {DATABASE_PATH}")
print(f"🗄️  當前工作目錄: {os.getcwd()}")
print(f"🗄️  絕對路徑: {os.path.abspath(DATABASE_PATH)}")
print(f"🗄️  文件存在: {os.path.exists(DATABASE_PATH)}")

def init_database():
    """初始化資料庫結構"""
    # 确保数据目录存在
    os.makedirs(os.path.dirname(DATABASE_PATH), exist_ok=True)
    
    # 使用更长的超时和更宽松的设置
    conn = sqlite3.connect(DATABASE_PATH, timeout=60, check_same_thread=False)
    cursor = conn.cursor()
    
    # 设置数据库为WAL模式，避免锁定
    try:
        cursor.execute('PRAGMA journal_mode=WAL')
        cursor.execute('PRAGMA synchronous=NORMAL')
        cursor.execute('PRAGMA busy_timeout=60000')  # 60秒
        cursor.execute('PRAGMA temp_store=MEMORY')
    except Exception as pragma_err:
        print(f"⚠️ PRAGMA设置警告: {pragma_err}")
    
    # 建立系統跟進表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS system_tracking (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            原始資料 TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 建立付款報表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS payment_report (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            單據日期 DATE,
            單據編號 TEXT,
            會員編號 TEXT,
            會員名稱 TEXT,
            付款金額 REAL,
            付款方式 TEXT,
            原始資料 TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 建立發票項目表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS invoice_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            單據日期 DATE,
            單據編號 TEXT,
            項目名稱 TEXT,
            項目分類 TEXT,
            項目金額 REAL,
            折扣 REAL DEFAULT 0,
            原始資料 TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 建立會員表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_id TEXT UNIQUE,
            member_name TEXT,
            phone TEXT,
            email TEXT,
            address TEXT,
            total_amount REAL DEFAULT 0,
            visit_count INTEGER DEFAULT 0,
            last_visit DATE,
            status TEXT DEFAULT '活躍',
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            birthday DATE,
            gender TEXT,
            id_number TEXT
        )
    ''')
    
    # 建立服務人員表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS staff (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            staff_code TEXT NOT NULL,
            name_zh TEXT NOT NULL,
            name_en TEXT,
            id_number TEXT,
            birth TEXT,
            position TEXT,
            gender TEXT,
            phone TEXT,
            email TEXT,
            address TEXT,
            join_date TEXT,
            leave_date TEXT
        )
    ''')
    
    # 建立服務項目表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS services (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            service_id TEXT,
            service_name TEXT NOT NULL,
            category TEXT,
            subcategory TEXT,
            price REAL DEFAULT 0,
            duration_minutes INTEGER DEFAULT 60,
            description TEXT,
            status TEXT DEFAULT '啟用',
            service_code TEXT,
            device_number TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 建立套票類型表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS package_types (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            package_id TEXT UNIQUE,
            package_name TEXT NOT NULL,
            package_description TEXT,
            main_category TEXT,
            sub_category TEXT,
            original_price REAL DEFAULT 0,
            package_price REAL DEFAULT 0,
            price REAL DEFAULT 0,
            value REAL DEFAULT 1,
            service_count INTEGER DEFAULT 1,
            validity_days INTEGER DEFAULT 365,
            status TEXT DEFAULT '啟用',
            invoice_item_name TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 建立會員套票表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS member_packages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_id TEXT,
            package_type_id INTEGER,
            purchase_date DATE,
            expiry_date DATE,
            total_services INTEGER,
            used_services INTEGER DEFAULT 0,
            remaining_services INTEGER,
            status TEXT DEFAULT '有效',
            purchase_amount REAL,
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (package_type_id) REFERENCES package_types(id),
            FOREIGN KEY (member_id) REFERENCES members(member_id)
        )
    ''')
    
    # 建立套票使用記錄表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS package_usage (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_package_id INTEGER,
            usage_date DATE,
            service_description TEXT,
            staff_name TEXT,
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (member_package_id) REFERENCES member_packages(id)
        )
    ''')
    
    # 建立預約使用套票關係表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS appointment_packages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            appointment_id INTEGER NOT NULL,
            member_package_id INTEGER NOT NULL,
            package_owner_member_id TEXT NOT NULL,
            package_owner_name TEXT,
            package_name TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (appointment_id) REFERENCES appointments(id) ON DELETE CASCADE,
            FOREIGN KEY (member_package_id) REFERENCES member_packages(id)
        )
    ''')
    
    # 建立預約資料表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_id TEXT,
            customer_name TEXT NOT NULL,
            customer_phone TEXT,
            customer_email TEXT,
            appointment_date DATE NOT NULL,
            appointment_time TIME NOT NULL,
            service_id INTEGER,
            service_name TEXT,
            staff_id INTEGER,
            staff_name TEXT,
            duration_minutes INTEGER DEFAULT 60,
            status TEXT DEFAULT '已預約',
            notes TEXT,
            reminder_sent BOOLEAN DEFAULT 0,
            store_id INTEGER,
            appointment_category TEXT DEFAULT '報告',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    ensure_print_logs_table(cursor)
    conn.commit()
    
    # 建立預約打印紀錄表
    cursor.execute('''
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
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_print_logs_appointment_id ON appointment_print_logs(appointment_id)')
    
    # 創建索引
    # 建立報告報表表（Report Report）
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS report_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bill_id INTEGER NOT NULL,
            bill_number TEXT NOT NULL,
            member_id TEXT,
            inspection_item_code TEXT,
            report_status TEXT DEFAULT '等待報告',
            collection_status INTEGER DEFAULT 0,
            remarks TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (bill_id) REFERENCES billing(id)
        )
    ''')
    
    # ✅ 檢查並創建報告報表表（如果不存在）
    try:
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS report_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                bill_id INTEGER NOT NULL,
                bill_number TEXT NOT NULL,
                member_id TEXT,
                inspection_item_code TEXT,
                report_status TEXT DEFAULT '等待報告',
                collection_status INTEGER DEFAULT 0,
                remarks TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (bill_id) REFERENCES billing(id)
            )
        ''')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_report_reports_bill_id ON report_reports(bill_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_report_reports_bill_number ON report_reports(bill_number)')
        print("✅ 報告報表表已創建或已存在")
    except Exception as e:
        print(f"⚠️ 創建報告報表表時出錯: {e}")
    
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_members_id ON members(member_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_members_name ON members(member_name)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_payment_member ON payment_report(會員編號)')
    
    # 創建出入貨記錄表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS stock_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            store TEXT NOT NULL,
            employee TEXT NOT NULL,
            product_id TEXT NOT NULL,
            product_name TEXT,
            quantity INTEGER NOT NULL,
            unit TEXT,
            cost REAL,
            unit_price REAL,
            supplier_customer TEXT,
            notes TEXT,
            type TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 創建換領信表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS vouchers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            serial_number TEXT UNIQUE NOT NULL,
            member_id TEXT NOT NULL,
            member_name TEXT,
            voucher_type TEXT NOT NULL,
            value REAL NOT NULL,
            issue_date DATE NOT NULL,
            expiry_date DATE NOT NULL,
            use_date DATE,
            status TEXT DEFAULT '未使用',
            notes TEXT,
            qr_code_data TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 創建換領信索引
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_voucher_serial ON vouchers(serial_number)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_voucher_member ON vouchers(member_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_voucher_status ON vouchers(status)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_voucher_type ON vouchers(voucher_type)')
    
    # 在 init_database() 里添加 stores 表建表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS stores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            store_name TEXT NOT NULL,
            store_type TEXT,
            phone TEXT,
            address TEXT,
            fax TEXT,
            email TEXT,
            manager TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 为已存在的 stores 表添加缺失字段（数据库迁移）
    try:
        cursor.execute("PRAGMA table_info(stores)")
        columns = [column[1] for column in cursor.fetchall()]
        
        if 'fax' not in columns:
            cursor.execute('ALTER TABLE stores ADD COLUMN fax TEXT')
            print("✅ 已添加 stores.fax 字段")
        
        if 'email' not in columns:
            cursor.execute('ALTER TABLE stores ADD COLUMN email TEXT')
            print("✅ 已添加 stores.email 字段")
    except Exception as e:
        print(f"⚠️ 迁移 stores 表时出错: {e}")
    
    # 为 members 表添加缺失字段（关键！）
    try:
        cursor.execute("PRAGMA table_info(members)")
        member_columns = [column[1] for column in cursor.fetchall()]
        
        # 需要添加的字段列表
        fields_to_add = {
            'name_zh': 'TEXT',
            'name_en': 'TEXT',
            'other_phone': 'TEXT',
            'district': 'TEXT',
            'area': 'TEXT',
            'last_purchase_date': 'DATE',
            'id_type': 'TEXT',
            'store_id': 'INTEGER',
            'occupation': 'TEXT',
            'source': 'TEXT',
            'source_note': 'TEXT',
            'join_date': 'DATE',
            'follow_staff': 'TEXT',
            'receive_promo': 'TEXT',
            'referrer': 'TEXT',
            'service_id': 'TEXT',
            'service_price': 'REAL',
            'deposit_date': 'TEXT',
            'deposit_amount': 'REAL',
            'collection_amount': 'REAL',
            'balance': 'REAL',
            'referrer_name': 'TEXT',
            'register_date': 'TEXT',
            'source_notes': 'TEXT'
        }
        
        added_count = 0
        for field_name, field_type in fields_to_add.items():
            if field_name not in member_columns:
                try:
                    cursor.execute(f'ALTER TABLE members ADD COLUMN {field_name} {field_type}')
                    print(f"✅ 已添加 members.{field_name} 字段")
                    added_count += 1
                except sqlite3.OperationalError as field_err:
                    # 字段可能已存在，跳过
                    if "duplicate column" not in str(field_err).lower():
                        print(f"⚠️ 添加字段 {field_name} 失败: {field_err}")
        
        if added_count > 0:
            print(f"✅ members 表共添加 {added_count} 个字段")
    except Exception as e:
        print(f"⚠️ 迁移 members 表时出错（非致命）: {e}")
        # 继续执行，不中断初始化
    
    # 建立服務資料類別表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS service_categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            main_category TEXT NOT NULL,
            sub_category TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 建立 product_categories 資料表
    cursor.execute('''CREATE TABLE IF NOT EXISTS product_categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        main_category TEXT NOT NULL,
        sub_category TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')
    
    # 建立產品資料表
    cursor.execute('''CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id TEXT UNIQUE,
        product_name TEXT NOT NULL,
        main_category TEXT,
        sub_category TEXT,
        price REAL DEFAULT 0,
        status TEXT DEFAULT '發售中',
        cost REAL DEFAULT 0,
        unit TEXT,
        stock_quantity INTEGER DEFAULT 0,
        safety_stock INTEGER DEFAULT 0,
        service_code TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')
    
    # 建立休假類別表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS leave_types (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 在資料庫初始化時建立 package_categories 資料表
    cursor.execute('''CREATE TABLE IF NOT EXISTS package_categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        main_category TEXT NOT NULL,
        sub_category TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')
    
    # 建立 package_data 資料表
    cursor.execute('''CREATE TABLE IF NOT EXISTS package_data (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        package_code TEXT NOT NULL UNIQUE,
        package_name TEXT NOT NULL,
        main_category TEXT NOT NULL,
        sub_category TEXT NOT NULL,
        original_price REAL DEFAULT 0,
        package_price REAL DEFAULT 0,
        price REAL NOT NULL DEFAULT 0,
        value REAL NOT NULL DEFAULT 0,
        validity_days INTEGER DEFAULT 365,
        status TEXT DEFAULT '啟用',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')
    
    # 建立職位表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS positions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 建立休假員工資料表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS duty_staff_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            staff_code TEXT NOT NULL,
            name_zh TEXT NOT NULL,
            position TEXT,
            leave_start_date DATE NOT NULL,
            leave_end_date DATE,
            leave_type TEXT NOT NULL,
            leave_start_period TEXT,
            leave_end_period TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 新增預約時段資料表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS time_slots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slot_time TEXT NOT NULL,
            store_id INTEGER NOT NULL,
            room_count INTEGER NOT NULL,
            max_appointments INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 套票資料表已在前面建立，這裡不需要重複建立
    
    # 建立付款方式表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS payment_methods (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            payment_method_name TEXT NOT NULL,
            processing_fee REAL DEFAULT 0,
            status TEXT DEFAULT '啟用',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 建立帳單表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS billing (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bill_number TEXT UNIQUE,
            customer_name TEXT NOT NULL,
            name_en TEXT,
            customer_phone TEXT,
            customer_email TEXT,
            member_id TEXT,
            service_name TEXT,
            service_price REAL DEFAULT 0,
            appointment_id INTEGER,
            store_id INTEGER,
            staff_id INTEGER,
            staff_name TEXT,
            salesperson_id INTEGER,
            salesperson_name TEXT,
            bill_date DATE,
            due_date DATE,
            total_amount REAL DEFAULT 0,
            status TEXT DEFAULT '待付款',
            payment_method TEXT,
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (appointment_id) REFERENCES appointments(id),
            FOREIGN KEY (store_id) REFERENCES stores(id),
            FOREIGN KEY (staff_id) REFERENCES staff(id)
        )
    ''')
    
    # 檢查並添加缺失的欄位
    cursor.execute("PRAGMA table_info(billing)")
    existing_columns = [column[1] for column in cursor.fetchall()]
    
    if 'name_en' not in existing_columns:
        cursor.execute('ALTER TABLE billing ADD COLUMN name_en TEXT')
        print("✅ 已添加 name_en 欄位")
    
    if 'member_id' not in existing_columns:
        cursor.execute('ALTER TABLE billing ADD COLUMN member_id TEXT')
        print("✅ 已添加 member_id 欄位")
    
    if 'items_data' not in existing_columns:
        cursor.execute('ALTER TABLE billing ADD COLUMN items_data TEXT')
        print("✅ 已添加 items_data 欄位")
    
    if 'payments_data' not in existing_columns:
        cursor.execute('ALTER TABLE billing ADD COLUMN payments_data TEXT')
        print("✅ 已添加 payments_data 欄位")
    
    if 'consultant_id' not in existing_columns:
        cursor.execute('ALTER TABLE billing ADD COLUMN consultant_id INTEGER')
        print("✅ 已添加 consultant_id 欄位")
    
    if 'consultant_name' not in existing_columns:
        cursor.execute('ALTER TABLE billing ADD COLUMN consultant_name TEXT')
        print("✅ 已添加 consultant_name 欄位")
    
    if 'id_number' not in existing_columns:
        cursor.execute('ALTER TABLE billing ADD COLUMN id_number TEXT')
        print("✅ 已添加 id_number 欄位")
    
    if 'total_discount' not in existing_columns:
        cursor.execute('ALTER TABLE billing ADD COLUMN total_discount REAL DEFAULT 0')
        print("✅ 已添加 total_discount 欄位")
    

    
    # 建立用戶表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            full_name TEXT,
            email TEXT,
            role TEXT DEFAULT 'user',
            status TEXT DEFAULT 'active',
            last_login TIMESTAMP,
            failed_login_attempts INTEGER DEFAULT 0,
            locked_until TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 建立權限表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS permissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            display_name TEXT NOT NULL,
            description TEXT,
            module TEXT NOT NULL,
            action TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 建立角色表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS roles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            display_name TEXT NOT NULL,
            description TEXT,
            record_scope TEXT DEFAULT 'all',
            is_system_role BOOLEAN DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 建立角色權限關聯表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS role_permissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role_id INTEGER NOT NULL,
            permission_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (role_id) REFERENCES roles (id) ON DELETE CASCADE,
            FOREIGN KEY (permission_id) REFERENCES permissions (id) ON DELETE CASCADE,
            UNIQUE(role_id, permission_id)
        )
    ''')
    
    # --- 確保 users/roles 缺失欄位自動補齊（向後相容）---
    # users: staff_id, staff_code, store_id（若缺少）
    cursor.execute("PRAGMA table_info(users)")
    users_existing_columns = [column[1] for column in cursor.fetchall()]
    if 'store_id' not in users_existing_columns:
        try:
            cursor.execute('ALTER TABLE users ADD COLUMN store_id INTEGER')
            print("✅ 已添加 users.store_id 欄位")
        except Exception as _:
            pass
    if 'staff_id' not in users_existing_columns:
        try:
            cursor.execute('ALTER TABLE users ADD COLUMN staff_id INTEGER')
            print("✅ 已添加 users.staff_id 欄位")
        except Exception as _:
            pass
    if 'staff_code' not in users_existing_columns:
        try:
            cursor.execute('ALTER TABLE users ADD COLUMN staff_code TEXT')
            print("✅ 已添加 users.staff_code 欄位")
        except Exception as _:
            pass

    # services: service_code（若缺少）
    cursor.execute("PRAGMA table_info(services)")
    services_existing_columns = [column[1] for column in cursor.fetchall()]
    if 'service_code' not in services_existing_columns:
        try:
            cursor.execute('ALTER TABLE services ADD COLUMN service_code TEXT')
            print("✅ 已添加 services.service_code 欄位")
        except Exception as _:
            pass
    
    # products: service_code（若缺少）
    cursor.execute("PRAGMA table_info(products)")
    products_existing_columns = [column[1] for column in cursor.fetchall()]
    if 'service_code' not in products_existing_columns:
        try:
            cursor.execute('ALTER TABLE products ADD COLUMN service_code TEXT')
            print("✅ 已添加 products.service_code 欄位")
        except Exception as _:
            pass
    
    # roles: record_scope（若缺少）
    cursor.execute("PRAGMA table_info(roles)")
    roles_existing_columns = [column[1] for column in cursor.fetchall()]
    if 'record_scope' not in roles_existing_columns:
        try:
            cursor.execute("ALTER TABLE roles ADD COLUMN record_scope TEXT DEFAULT 'all'")
            print("✅ 已添加 roles.record_scope 欄位，預設為 all")
        except Exception as _:
            pass

    # 建立用戶角色關聯表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS user_roles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            role_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
            FOREIGN KEY (role_id) REFERENCES roles (id) ON DELETE CASCADE,
            UNIQUE(user_id, role_id)
        )
    ''')
    
    # 建立用戶權限關聯表（直接權限，覆蓋角色權限）
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS user_permissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            permission_id INTEGER NOT NULL,
            granted BOOLEAN DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
            FOREIGN KEY (permission_id) REFERENCES permissions (id) ON DELETE CASCADE,
            UNIQUE(user_id, permission_id)
        )
    ''')
    
    # 建立登入日誌表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS login_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            username TEXT NOT NULL,
            ip_address TEXT,
            user_agent TEXT,
            login_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            success BOOLEAN DEFAULT 0,
            failure_reason TEXT,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
        )
    ''')
    
    # 建立操作日誌表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS operation_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            username TEXT NOT NULL,
            action TEXT NOT NULL,
            module TEXT NOT NULL,
            target_id TEXT,
            target_type TEXT,
            details TEXT,
            ip_address TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
        )
    ''')
    
    # 建立打印記錄表
    ensure_print_records_table(cursor, conn)
    
    # 初始化系統角色
    cursor.execute('SELECT COUNT(*) FROM roles')
    role_count = cursor.fetchone()[0]
    
    if role_count == 0:
        system_roles = [
            ('super_admin', '超級管理員', '擁有系統所有權限', 1),
            ('admin', '管理員', '擁有大部分管理權限', 1),
            ('manager', '經理', '擁有部門管理權限', 1),
            ('user', '一般用戶', '基本操作權限', 1),
            ('viewer', '檢視者', '僅有檢視權限', 1)
        ]
        
        for role_name, display_name, description, is_system in system_roles:
            cursor.execute('''
                INSERT INTO roles (name, display_name, description, is_system_role)
                VALUES (?, ?, ?, ?)
            ''', (role_name, display_name, description, is_system))
        
        print("✅ 已創建系統角色")
    
    # 初始化系統權限
    cursor.execute('SELECT COUNT(*) FROM permissions')
    permission_count = cursor.fetchone()[0]
    
    if permission_count == 0:
        system_permissions = [
            # 用戶管理權限
            ('user.view', '檢視用戶', '檢視用戶列表和詳情', 'user', 'view'),
            ('user.create', '創建用戶', '創建新用戶帳號', 'user', 'create'),
            ('user.edit', '編輯用戶', '編輯用戶資料', 'user', 'edit'),
            ('user.delete', '刪除用戶', '刪除用戶帳號', 'user', 'delete'),
            ('user.manage_roles', '管理用戶角色', '分配和管理用戶角色', 'user', 'manage_roles'),
            
            # 角色管理權限
            ('role.view', '檢視角色', '檢視角色列表和詳情', 'role', 'view'),
            ('role.create', '創建角色', '創建新角色', 'role', 'create'),
            ('role.edit', '編輯角色', '編輯角色資料', 'role', 'edit'),
            ('role.delete', '刪除角色', '刪除角色', 'role', 'delete'),
            ('role.manage_permissions', '管理角色權限', '分配和管理角色權限', 'role', 'manage_permissions'),
            
            # 會員管理權限
            ('member.view', '檢視會員', '檢視會員列表和詳情', 'member', 'view'),
            ('member.create', '創建會員', '創建新會員', 'member', 'create'),
            ('member.edit', '編輯會員', '編輯會員資料', 'member', 'edit'),
            ('member.delete', '刪除會員', '刪除會員', 'member', 'delete'),
            ('member.export', '匯出會員', '匯出會員資料', 'member', 'export'),
            
            # 員工管理權限
            ('staff.view', '檢視員工', '檢視員工列表和詳情', 'staff', 'view'),
            ('staff.create', '創建員工', '創建新員工', 'staff', 'create'),
            ('staff.edit', '編輯員工', '編輯員工資料', 'staff', 'edit'),
            ('staff.delete', '刪除員工', '刪除員工', 'staff', 'delete'),
            
            # 服務管理權限
            ('service.view', '檢視服務', '檢視服務列表和詳情', 'service', 'view'),
            ('service.create', '創建服務', '創建新服務', 'service', 'create'),
            ('service.edit', '編輯服務', '編輯服務資料', 'service', 'edit'),
            ('service.delete', '刪除服務', '刪除服務', 'service', 'delete'),
            
            # 預約管理權限
            ('appointment.view', '檢視預約', '檢視預約列表和詳情', 'appointment', 'view'),
            ('appointment.create', '創建預約', '創建新預約', 'appointment', 'create'),
            ('appointment.edit', '編輯預約', '編輯預約資料', 'appointment', 'edit'),
            ('appointment.delete', '刪除預約', '刪除預約', 'appointment', 'delete'),
            ('appointment.manage_schedule', '管理排程', '管理預約排程', 'appointment', 'manage_schedule'),
            
            # 帳單管理權限
            ('billing.view', '檢視帳單', '檢視帳單列表和詳情', 'billing', 'view'),
            ('billing.create', '創建帳單', '創建新帳單', 'billing', 'create'),
            ('billing.edit', '編輯帳單', '編輯帳單資料', 'billing', 'edit'),
            ('billing.delete', '刪除帳單', '刪除帳單', 'billing', 'delete'),
            ('billing.process_payment', '處理付款', '處理帳單付款', 'billing', 'process_payment'),
            
            # 庫存管理權限
            ('inventory.view', '檢視庫存', '檢視庫存列表和詳情', 'inventory', 'view'),
            ('inventory.create', '創建庫存', '創建新庫存項目', 'inventory', 'create'),
            ('inventory.edit', '編輯庫存', '編輯庫存資料', 'inventory', 'edit'),
            ('inventory.delete', '刪除庫存', '刪除庫存項目', 'inventory', 'delete'),
            ('inventory.adjust', '調整庫存', '調整庫存數量', 'inventory', 'adjust'),
            
            # 報表權限
            ('report.view', '檢視報表', '檢視各種報表', 'report', 'view'),
            ('report.export', '匯出報表', '匯出報表資料', 'report', 'export'),
            ('report.generate', '生成報表', '生成新報表', 'report', 'generate'),
            
            # 系統設定權限
            ('settings.view', '檢視設定', '檢視系統設定', 'settings', 'view'),
            ('settings.edit', '編輯設定', '編輯系統設定', 'settings', 'edit'),
            ('settings.manage_system', '管理系統', '管理系統級別設定', 'settings', 'manage_system'),
            
            # 日誌權限
            ('log.view', '檢視日誌', '檢視系統日誌', 'log', 'view'),
            ('log.export', '匯出日誌', '匯出日誌資料', 'log', 'export'),
            
            # 憑證管理權限
            ('voucher.view', '檢視憑證', '檢視憑證列表和詳情', 'voucher', 'view'),
            ('voucher.create', '創建憑證', '創建新憑證', 'voucher', 'create'),
            ('voucher.edit', '編輯憑證', '編輯憑證資料', 'voucher', 'edit'),
            ('voucher.delete', '刪除憑證', '刪除憑證', 'voucher', 'delete'),
            ('voucher.verify', '驗證憑證', '驗證憑證有效性', 'voucher', 'verify'),
            # 預約記錄權限
            ('appointment_records.view', '查看預約記錄', '查看預約記錄列表和詳情', 'appointment_records', 'view'),
            ('appointment_records.create', '創建預約記錄', '創建新預約記錄', 'appointment_records', 'create'),
            ('appointment_records.edit', '編輯預約記錄', '編輯預約記錄資料', 'appointment_records', 'edit'),
            ('appointment_records.delete', '刪除預約記錄', '刪除預約記錄', 'appointment_records', 'delete'),
            # 打印標籤權限
            ('print_labels.view', '查看打印標籤', '查看打印標籤頁面', 'print_labels', 'view'),
            ('print_labels.create', '創建打印標籤', '創建新打印標籤記錄', 'print_labels', 'create'),
            ('print_labels.edit', '編輯打印標籤', '編輯打印標籤記錄', 'print_labels', 'edit'),
            ('print_labels.delete', '刪除打印標籤', '刪除打印標籤記錄', 'print_labels', 'delete'),
        ]
        
        for perm_name, display_name, description, module, action in system_permissions:
            cursor.execute('''
                INSERT INTO permissions (name, display_name, description, module, action)
                VALUES (?, ?, ?, ?, ?)
            ''', (perm_name, display_name, description, module, action))
        
        print("✅ 已創建系統權限")
    
    # 為系統角色分配權限
    cursor.execute('SELECT COUNT(*) FROM role_permissions')
    role_permission_count = cursor.fetchone()[0]
    
    if role_permission_count == 0:
        # 超級管理員擁有所有權限
        cursor.execute('SELECT id FROM roles WHERE name = "super_admin"')
        super_admin_role_id = cursor.fetchone()[0]
        cursor.execute('SELECT id FROM permissions')
        all_permissions = cursor.fetchall()
        
        for perm_id in all_permissions:
            cursor.execute('''
                INSERT INTO role_permissions (role_id, permission_id)
                VALUES (?, ?)
            ''', (super_admin_role_id, perm_id[0]))
        
        # 管理員權限（除了系統管理）
        admin_permissions = [
            'user.view', 'user.create', 'user.edit', 'user.manage_roles',
            'role.view', 'role.create', 'role.edit', 'role.manage_permissions',
            'member.view', 'member.create', 'member.edit', 'member.delete', 'member.export',
            'staff.view', 'staff.create', 'staff.edit', 'staff.delete',
            'service.view', 'service.create', 'service.edit', 'service.delete',
            'appointment.view', 'appointment.create', 'appointment.edit', 'appointment.delete', 'appointment.manage_schedule',
            'billing.view', 'billing.create', 'billing.edit', 'billing.delete', 'billing.process_payment',
            'inventory.view', 'inventory.create', 'inventory.edit', 'inventory.delete', 'inventory.adjust',
            'report.view', 'report.export', 'report.generate',
            'settings.view', 'settings.edit',
            'log.view', 'log.export',
            'voucher.view', 'voucher.create', 'voucher.edit', 'voucher.delete', 'voucher.verify',
            'appointment_records.view', 'appointment_records.create', 'appointment_records.edit', 'appointment_records.delete',
            'print_labels.view', 'print_labels.create', 'print_labels.edit', 'print_labels.delete',
        ]
        
        cursor.execute('SELECT id FROM roles WHERE name = "admin"')
        admin_role_id = cursor.fetchone()[0]
        
        for perm_name in admin_permissions:
            cursor.execute('SELECT id FROM permissions WHERE name = ?', (perm_name,))
            perm_id = cursor.fetchone()
            if perm_id:
                cursor.execute('''
                    INSERT INTO role_permissions (role_id, permission_id)
                    VALUES (?, ?)
                ''', (admin_role_id, perm_id[0]))
        
        # 經理權限
        manager_permissions = [
            'member.view', 'member.create', 'member.edit',
            'staff.view', 'staff.create', 'staff.edit',
            'service.view', 'service.create', 'service.edit',
            'appointment.view', 'appointment.create', 'appointment.edit', 'appointment.manage_schedule',
            'billing.view', 'billing.create', 'billing.edit', 'billing.process_payment',
            'inventory.view', 'inventory.create', 'inventory.edit', 'inventory.adjust',
            'report.view', 'report.export',
            'voucher.view', 'voucher.create', 'voucher.edit', 'voucher.verify',
            'appointment_records.view', 'appointment_records.create', 'appointment_records.edit', 'appointment_records.delete',
            'print_labels.view', 'print_labels.create', 'print_labels.edit', 'print_labels.delete',
        ]
        
        cursor.execute('SELECT id FROM roles WHERE name = "manager"')
        manager_role_id = cursor.fetchone()[0]
        
        for perm_name in manager_permissions:
            cursor.execute('SELECT id FROM permissions WHERE name = ?', (perm_name,))
            perm_id = cursor.fetchone()
            if perm_id:
                cursor.execute('''
                    INSERT INTO role_permissions (role_id, permission_id)
                    VALUES (?, ?)
                ''', (manager_role_id, perm_id[0]))
        
        # 一般用戶權限
        user_permissions = [
            'member.view', 'member.create', 'member.edit',
            'appointment.view', 'appointment.create', 'appointment.edit',
            'billing.view', 'billing.create', 'billing.edit',
            'inventory.view',
            'report.view',
            'voucher.view', 'voucher.verify',
            'appointment_records.view', 'appointment_records.create', 'appointment_records.edit', 'appointment_records.delete',
            'print_labels.view', 'print_labels.create', 'print_labels.edit', 'print_labels.delete',
        ]
        
        cursor.execute('SELECT id FROM roles WHERE name = "user"')
        user_role_id = cursor.fetchone()[0]
        
        for perm_name in user_permissions:
            cursor.execute('SELECT id FROM permissions WHERE name = ?', (perm_name,))
            perm_id = cursor.fetchone()
            if perm_id:
                cursor.execute('''
                    INSERT INTO role_permissions (role_id, permission_id)
                    VALUES (?, ?)
                ''', (user_role_id, perm_id[0]))
        
        # 檢視者權限
        viewer_permissions = [
            'member.view', 'staff.view', 'service.view', 'appointment.view',
            'billing.view', 'inventory.view', 'report.view', 'voucher.view',
            'appointment_records.view', 'print_labels.view',
        ]
        
        cursor.execute('SELECT id FROM roles WHERE name = "viewer"')
        viewer_role_id = cursor.fetchone()[0]
        
        for perm_name in viewer_permissions:
            cursor.execute('SELECT id FROM permissions WHERE name = ?', (perm_name,))
            perm_id = cursor.fetchone()
            if perm_id:
                cursor.execute('''
                    INSERT INTO role_permissions (role_id, permission_id)
                    VALUES (?, ?)
                ''', (viewer_role_id, perm_id[0]))
        
        print("✅ 已分配角色權限")
    
    # 檢查是否已有預設用戶，如果沒有則創建
    cursor.execute('SELECT COUNT(*) FROM users')
    user_count = cursor.fetchone()[0]
    
    if user_count == 0:
        # 創建預設用戶帳號
        default_users = [
            ('central1', 'central1PWord', 'Central Admin', 'central@muselab.com', 'super_admin'),
            ('jordan1', 'jordan1PWord', 'Jordan Manager', 'jordan@muselab.com', 'manager'),
            ('tst1', 'tst1PWord', 'Test User', 'test@muselab.com', 'user'),
            ('admin1', 'admin1PWord', 'System Admin', 'admin@muselab.com', 'admin'),
            ('muselabs', 'musePWord', 'Muselab Admin', 'muselab@muselab.com', 'admin')
        ]
        
        for username, password, full_name, email, role_name in default_users:
            password_hash = hashlib.sha256(password.encode()).hexdigest()
            cursor.execute('''
                INSERT INTO users (username, password_hash, full_name, email, role)
                VALUES (?, ?, ?, ?, ?)
            ''', (username, password_hash, full_name, email, role_name))
            
            # 獲取用戶ID和角色ID
            user_id = cursor.lastrowid
            cursor.execute('SELECT id FROM roles WHERE name = ?', (role_name,))
            role_id = cursor.fetchone()[0]
            
            # 分配角色給用戶
            cursor.execute('''
                INSERT INTO user_roles (user_id, role_id)
                VALUES (?, ?)
            ''', (user_id, role_id))
        
        print("✅ 已創建預設用戶帳號")
    
    # 初始化預設權限
    default_permissions = [
        # 用戶管理權限
        ('user.view', '查看用戶', '查看用戶列表和詳情', 'user', 'view'),
        ('user.create', '創建用戶', '創建新用戶帳號', 'user', 'create'),
        ('user.update', '更新用戶', '更新用戶資料和狀態', 'user', 'update'),
        ('user.delete', '刪除用戶', '刪除用戶帳號', 'user', 'delete'),
        ('user.manage_roles', '管理用戶角色', '為用戶分配和管理角色', 'user', 'manage_roles'),
        
        # 角色管理權限
        ('role.view', '查看角色', '查看角色列表和詳情', 'role', 'view'),
        ('role.create', '創建角色', '創建新角色', 'role', 'create'),
        ('role.update', '更新角色', '更新角色資料和權限', 'role', 'update'),
        ('role.delete', '刪除角色', '刪除角色', 'role', 'delete'),
        ('role.manage_permissions', '管理角色權限', '為角色分配和管理權限', 'role', 'manage_permissions'),
        
        # 權限管理權限
        ('permission.view', '查看權限', '查看權限列表', 'permission', 'view'),
        ('permission.manage', '管理權限', '管理系統權限', 'permission', 'manage'),
        
        # 會員管理權限
        ('member.view', '查看會員', '查看會員列表和詳情', 'member', 'view'),
        ('member.create', '創建會員', '創建新會員', 'member', 'create'),
        ('member.update', '更新會員', '更新會員資料', 'member', 'update'),
        ('member.delete', '刪除會員', '刪除會員', 'member', 'delete'),
        ('member.import', '匯入會員', '從CSV匯入會員資料', 'member', 'import'),
        
        # 員工管理權限
        ('staff.view', '查看員工', '查看員工列表和詳情', 'staff', 'view'),
        ('staff.create', '創建員工', '創建新員工', 'staff', 'create'),
        ('staff.update', '更新員工', '更新員工資料', 'staff', 'update'),
        ('staff.delete', '刪除員工', '刪除員工', 'staff', 'delete'),
        
        # 服務管理權限
        ('service.view', '查看服務', '查看服務列表和詳情', 'service', 'view'),
        ('service.create', '創建服務', '創建新服務', 'service', 'create'),
        ('service.update', '更新服務', '更新服務資料', 'service', 'update'),
        ('service.delete', '刪除服務', '刪除服務', 'service', 'delete'),
        ('service.import', '匯入服務', '從CSV匯入服務資料', 'service', 'import'),
        
        # 預約管理權限
        ('appointment.view', '查看預約', '查看預約列表和詳情', 'appointment', 'view'),
        ('appointment.create', '創建預約', '創建新預約', 'appointment', 'create'),
        ('appointment.update', '更新預約', '更新預約資料', 'appointment', 'update'),
        ('appointment.delete', '刪除預約', '刪除預約', 'appointment', 'delete'),
        
        # 帳單管理權限
        ('billing.view', '查看帳單', '查看帳單列表和詳情', 'billing', 'view'),
        ('billing.create', '創建帳單', '創建新帳單', 'billing', 'create'),
        ('billing.update', '更新帳單', '更新帳單資料', 'billing', 'update'),
        ('billing.delete', '刪除帳單', '刪除帳單', 'billing', 'delete'),
        ('billing.import', '匯入帳單', '從CSV匯入帳單資料', 'billing', 'import'),
        
        # 庫存管理權限
        ('inventory.view', '查看庫存', '查看庫存列表和詳情', 'inventory', 'view'),
        ('inventory.create', '創建庫存', '創建新庫存項目', 'inventory', 'create'),
        ('inventory.update', '更新庫存', '更新庫存資料', 'inventory', 'update'),
        ('inventory.delete', '刪除庫存', '刪除庫存項目', 'inventory', 'delete'),
        
        # 報表管理權限
        ('report.view', '查看報表', '查看各種報表', 'report', 'view'),
        ('report.export', '導出報表', '導出報表數據', 'report', 'export'),
        
        # 系統設定權限
        ('settings.view', '查看設定', '查看系統設定', 'settings', 'view'),
        ('settings.update', '更新設定', '更新系統設定', 'settings', 'update'),
        
        # 日誌管理權限
        ('log.view', '查看日誌', '查看系統日誌', 'log', 'view'),
        ('log.export', '導出日誌', '導出日誌數據', 'log', 'export'),
        
        # 憑證管理權限
        ('voucher.view', '查看憑證', '查看憑證列表和詳情', 'voucher', 'view'),
        ('voucher.create', '創建憑證', '創建新憑證', 'voucher', 'create'),
        ('voucher.update', '更新憑證', '更新憑證資料', 'voucher', 'update'),
        ('voucher.delete', '刪除憑證', '刪除憑證', 'voucher', 'delete'),
        # 預約記錄權限
        ('appointment_records.view', '查看預約記錄', '查看預約記錄列表和詳情', 'appointment_records', 'view'),
        ('appointment_records.create', '創建預約記錄', '創建新預約記錄', 'appointment_records', 'create'),
        ('appointment_records.edit', '編輯預約記錄', '編輯預約記錄資料', 'appointment_records', 'edit'),
        ('appointment_records.delete', '刪除預約記錄', '刪除預約記錄', 'appointment_records', 'delete'),
        # 打印標籤權限
        ('print_labels.view', '查看打印標籤', '查看打印標籤頁面', 'print_labels', 'view'),
        ('print_labels.create', '創建打印標籤', '創建新打印標籤記錄', 'print_labels', 'create'),
        ('print_labels.edit', '編輯打印標籤', '編輯打印標籤記錄', 'print_labels', 'edit'),
        ('print_labels.delete', '刪除打印標籤', '刪除打印標籤記錄', 'print_labels', 'delete'),
        # 等候區權限
        ('waiting_area.view', '查看等候區', '查看等候區頁面與列表', 'waiting_area', 'view'),
        ('waiting_area.create', '創建等候區', '新增等候區記錄', 'waiting_area', 'create'),
        ('waiting_area.update', '更新等候區', '更新等候區記錄', 'waiting_area', 'update'),
        ('waiting_area.delete', '刪除等候區', '刪除等候區記錄', 'waiting_area', 'delete'),
        # 分店管理權限
        ('store.view', '查看分店', '查看分店列表和詳情', 'store', 'view'),
        ('store.create', '創建分店', '創建新分店', 'store', 'create'),
        ('store.update', '更新分店', '更新分店資料', 'store', 'update'),
        ('store.delete', '刪除分店', '刪除分店', 'store', 'delete'),
        # 房間管理權限
        ('room.view', '查看房間', '查看房間列表和詳情', 'room', 'view'),
        ('room.create', '創建房間', '創建新房間', 'room', 'create'),
        ('room.update', '更新房間', '更新房間資料', 'room', 'update'),
        ('room.delete', '刪除房間', '刪除房間', 'room', 'delete'),
        # 套票管理權限
        ('package.view', '查看套票', '查看套票列表和詳情', 'package', 'view'),
        ('package.create', '創建套票', '創建新套票', 'package', 'create'),
        ('package.update', '更新套票', '更新套票資料', 'package', 'update'),
        ('package.delete', '刪除套票', '刪除套票', 'package', 'delete'),
        ('package.import', '匯入套票', '從CSV匯入套票資料', 'package', 'import'),
        # 產品管理權限
        ('product.view', '查看產品', '查看產品列表和詳情', 'product', 'view'),
        ('product.create', '創建產品', '創建新產品', 'product', 'create'),
        ('product.update', '更新產品', '更新產品資料', 'product', 'update'),
        ('product.delete', '刪除產品', '刪除產品', 'product', 'delete'),
        ('product.import', '匯入產品', '從CSV匯入產品資料', 'product', 'import'),
        # 服務類別管理權限
        ('service_category.view', '查看服務類別', '查看服務類別列表', 'service_category', 'view'),
        ('service_category.create', '創建服務類別', '創建新服務類別', 'service_category', 'create'),
        ('service_category.update', '更新服務類別', '更新服務類別', 'service_category', 'update'),
        ('service_category.delete', '刪除服務類別', '刪除服務類別', 'service_category', 'delete'),
        # 產品類別管理權限
        ('product_category.view', '查看產品類別', '查看產品類別列表', 'product_category', 'view'),
        ('product_category.create', '創建產品類別', '創建新產品類別', 'product_category', 'create'),
        ('product_category.update', '更新產品類別', '更新產品類別', 'product_category', 'update'),
        ('product_category.delete', '刪除產品類別', '刪除產品類別', 'product_category', 'delete'),
        # 套票類別管理權限
        ('package_category.view', '查看套票類別', '查看套票類別列表', 'package_category', 'view'),
        ('package_category.create', '創建套票類別', '創建新套票類別', 'package_category', 'create'),
        ('package_category.update', '更新套票類別', '更新套票類別', 'package_category', 'update'),
        ('package_category.delete', '刪除套票類別', '刪除套票類別', 'package_category', 'delete'),
        # 員工休假管理權限
        ('staff_leave.view', '查看員工休假', '查看員工休假列表', 'staff_leave', 'view'),
        ('staff_leave.create', '創建員工休假', '創建新員工休假記錄', 'staff_leave', 'create'),
        ('staff_leave.update', '更新員工休假', '更新員工休假記錄', 'staff_leave', 'update'),
        ('staff_leave.delete', '刪除員工休假', '刪除員工休假記錄', 'staff_leave', 'delete'),
    ]
    
    for perm in default_permissions:
        cursor.execute('''
            INSERT OR IGNORE INTO permissions (name, display_name, description, module, action)
            VALUES (?, ?, ?, ?, ?)
        ''', perm)
    
    # 初始化預設角色（已移除自動插入 admin、manager、staff、viewer 等角色）
    default_roles = [
        ('admin', '系統管理員', '擁有系統所有權限的超級管理員', 1),
        # ('manager', '經理', '擁有大部分管理權限的經理', 1),
        # ('staff', '員工', '擁有基本操作權限的員工', 1),
        # ('viewer', '查看者', '只有查看權限的用戶', 1),
    ]
    
    for role in default_roles:
        cursor.execute('''
            INSERT OR IGNORE INTO roles (name, display_name, description, is_system_role)
            VALUES (?, ?, ?, ?)
        ''', role)
    
    # 為預設角色分配權限（只針對 admin）
    role_permissions = {
        'admin': [p[0] for p in default_permissions],  # 所有權限
        # 'manager': [...],
        # 'staff': [...],
        # 'viewer': [...],
    }
    
    for role_name, permissions in role_permissions.items():
        cursor.execute('SELECT id FROM roles WHERE name = ?', (role_name,))
        role_id = cursor.fetchone()[0]
        for perm_name in permissions:
            cursor.execute('SELECT id FROM permissions WHERE name = ?', (perm_name,))
            perm_id = cursor.fetchone()[0]
            cursor.execute('''
                INSERT OR IGNORE INTO role_permissions (role_id, permission_id)
                VALUES (?, ?)
            ''', (role_id, perm_id))
    
    # 創建預設管理員帳號（已移除自動補全 admin 用戶）
    # admin_password = generate_password_hash('admin123')
    # cursor.execute('''
    #     INSERT OR IGNORE INTO users (username, password_hash, full_name, email, role, status)
    #     VALUES ('admin', ?, '系統管理員', 'admin@eplus.com', 'admin', 'active')
    # ''', (admin_password,))
    
    # 為管理員分配admin角色（已移除自動分配）
    # cursor.execute('SELECT id FROM users WHERE username = ?', ('admin',))
    # admin_user_id = cursor.fetchone()[0]
    # cursor.execute('SELECT id FROM roles WHERE name = ?', ('admin',))
    # admin_role_id = cursor.fetchone()[0]
    # cursor.execute('''
    #     INSERT OR IGNORE INTO user_roles (user_id, role_id)
    #     VALUES (?, ?)
    # ''', (admin_user_id, admin_role_id))
    
    # 建立預約服務項目表 (關鍵！用於保存預約的服務)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS appointment_services (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            appointment_id INTEGER NOT NULL,
            service_id INTEGER,
            service_name TEXT NOT NULL,
            service_price REAL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (appointment_id) REFERENCES appointments(id) ON DELETE CASCADE
        )
    ''')
    
    # 創建預約負責員工關聯表（支持多個負責員工）
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS appointment_staff (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            appointment_id INTEGER NOT NULL,
            staff_id INTEGER NOT NULL,
            staff_name TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (appointment_id) REFERENCES appointments(id) ON DELETE CASCADE,
            FOREIGN KEY (staff_id) REFERENCES staff(id)
        )
    ''')
    
    # 創建索引
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_appointment_services_appointment_id ON appointment_services(appointment_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_appointment_services_service_id ON appointment_services(service_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_appointment_packages_appointment_id ON appointment_packages(appointment_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_appointment_packages_member_package_id ON appointment_packages(member_package_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_appointment_staff_appointment_id ON appointment_staff(appointment_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_appointment_staff_staff_id ON appointment_staff(staff_id)')
    
    print("✅ 已創建 appointment_services, appointment_packages 和 appointment_staff 表")
    
    # 為 appointments 表添加缺失字段
    try:
        cursor.execute("PRAGMA table_info(appointments)")
        appt_columns = [column[1] for column in cursor.fetchall()]
        
        appt_fields_to_add = {
            'gender': 'TEXT',
            'id_number': 'TEXT',
            'id_type': 'TEXT',
            'birthday': 'DATE',
            'name_en': 'TEXT',  # 使用现有的name_en字段，而不是customer_name_en
            'other_phone': 'TEXT',
            'district': 'TEXT',
            'occupation': 'TEXT',
            'source': 'TEXT',
            'source_note': 'TEXT',
            'join_date': 'DATE',
            'last_purchase_date': 'DATE',
            'follow_staff': 'TEXT',
            'receive_promo': 'TEXT',
            'referrer': 'TEXT',
            'service_price': 'REAL',
            'room_id': 'INTEGER',
            'deposit_date': 'DATE',
            'deposit_amount': 'REAL',
            'collection_amount': 'REAL',
            'balance': 'REAL',
            'referrer_name': 'TEXT',
            'register_date': 'DATE'
        }
        
        appt_added_count = 0
        for field_name, field_type in appt_fields_to_add.items():
            if field_name not in appt_columns:
                try:
                    cursor.execute(f'ALTER TABLE appointments ADD COLUMN {field_name} {field_type}')
                    appt_added_count += 1
                    print(f"✅ 已添加字段 appointments.{field_name}")
                    conn.commit()  # 立即提交，确保字段被添加
                except sqlite3.OperationalError as field_err:
                    error_msg = str(field_err).lower()
                    if "duplicate column" in error_msg or "already exists" in error_msg:
                        print(f"ℹ️ 字段 appointments.{field_name} 已存在")
                    else:
                        print(f"⚠️ 添加appointments.{field_name}失败: {field_err}")
                        import traceback
                        traceback.print_exc()
        
        if appt_added_count > 0:
            print(f"✅ appointments 表添加了 {appt_added_count} 个字段")
            conn.commit()  # 确保提交迁移
    except Exception as e:
        print(f"⚠️ 迁移 appointments 表时出错（非致命）: {e}")
        import traceback
        traceback.print_exc()
    
    # 為 package_usage 表添加 member_id 字段
    try:
        cursor.execute("PRAGMA table_info(package_usage)")
        pkg_usage_columns = [column[1] for column in cursor.fetchall()]
        
        if 'member_id' not in pkg_usage_columns:
            try:
                cursor.execute('ALTER TABLE package_usage ADD COLUMN member_id TEXT')
                print("✅ 已添加 package_usage.member_id 字段")
            except sqlite3.OperationalError as field_err:
                if "duplicate column" not in str(field_err).lower():
                    print(f"⚠️ 添加member_id失败: {field_err}")
    except Exception as e:
        print(f"⚠️ 迁移 package_usage 表时出错（非致命）: {e}")
    
    # 為 member_packages 表添加 purchase_invoice_number 字段
    try:
        cursor.execute("PRAGMA table_info(member_packages)")
        member_pkg_columns = [column[1] for column in cursor.fetchall()]
        
        if 'purchase_invoice_number' not in member_pkg_columns:
            try:
                cursor.execute('ALTER TABLE member_packages ADD COLUMN purchase_invoice_number TEXT')
                print("✅ 已添加 member_packages.purchase_invoice_number 字段")
            except sqlite3.OperationalError as field_err:
                if "duplicate column" not in str(field_err).lower():
                    print(f"⚠️ 添加purchase_invoice_number失败: {field_err}")
    except Exception as e:
        print(f"⚠️ 迁移 member_packages 表时出错（非致命）: {e}")
    
    # 為 package_usage 表添加 usage_invoice_number 字段
    try:
        cursor.execute("PRAGMA table_info(package_usage)")
        pkg_usage_columns = [column[1] for column in cursor.fetchall()]
        
        if 'usage_invoice_number' not in pkg_usage_columns:
            try:
                cursor.execute('ALTER TABLE package_usage ADD COLUMN usage_invoice_number TEXT')
                print("✅ 已添加 package_usage.usage_invoice_number 字段")
            except sqlite3.OperationalError as field_err:
                if "duplicate column" not in str(field_err).lower():
                    print(f"⚠️ 添加usage_invoice_number失败: {field_err}")
    except Exception as e:
        print(f"⚠️ 迁移 package_usage 表时出错（非致命）: {e}")
    
    # 為 users 表添加缺失字段
    try:
        cursor.execute("PRAGMA table_info(users)")
        user_columns = [column[1] for column in cursor.fetchall()]
        
        user_fields_to_add = {
            'store_id': 'INTEGER',
            'staff_id': 'INTEGER',
            'staff_code': 'TEXT'
        }
        
        for field_name, field_type in user_fields_to_add.items():
            if field_name not in user_columns:
                try:
                    cursor.execute(f'ALTER TABLE users ADD COLUMN {field_name} {field_type}')
                    print(f"✅ 已添加 users.{field_name} 字段")
                except sqlite3.OperationalError as field_err:
                    if "duplicate column" not in str(field_err).lower():
                        print(f"⚠️ 添加users.{field_name}失败: {field_err}")
    except Exception as e:
        print(f"⚠️ 迁移 users 表时出错（非致命）: {e}")
    
    # 提交并关闭
    try:
        conn.commit()
        print("✅ 資料庫結構初始化完成")
    except Exception as commit_err:
        print(f"⚠️ 提交事务失败: {commit_err}")
        try:
            conn.rollback()
        except:
            pass
    finally:
        try:
            conn.close()
        except:
            pass

def check_and_fix_database_structure():
    """检查并自动修复数据库结构，确保支持套票自动付款功能"""
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        print("[*] 开始检查数据库结构...")
        
        # 1. 检查并修复 billing 表
        try:
            cursor.execute('PRAGMA table_info(billing)')
            columns = cursor.fetchall()
            column_names = [col[1] for col in columns]
            
            # 添加 payment_method 字段
            if 'payment_method' not in column_names:
                print("[*] 添加 billing.payment_method 字段...")
                cursor.execute('ALTER TABLE billing ADD COLUMN payment_method TEXT DEFAULT NULL')
                print("[+] billing.payment_method 字段添加成功")
            
            # 添加 payment_date 字段
            if 'payment_date' not in column_names:
                print("[*] 添加 billing.payment_date 字段...")
                cursor.execute('ALTER TABLE billing ADD COLUMN payment_date TEXT DEFAULT NULL')
                print("[+] billing.payment_date 字段添加成功")
            
            # 添加 appointment_id 字段
            if 'appointment_id' not in column_names:
                print("[*] 添加 billing.appointment_id 字段...")
                cursor.execute('ALTER TABLE billing ADD COLUMN appointment_id INTEGER DEFAULT NULL')
                print("[+] billing.appointment_id 字段添加成功")
                
        except Exception as e:
            print(f"[WARN] 检查 billing 表时出错: {e}")
        
        # 2. 检查并创建 appointment_packages 表
        try:
            cursor.execute('''
                SELECT name FROM sqlite_master 
                WHERE type='table' AND name='appointment_packages'
            ''')
            
            if not cursor.fetchone():
                print("[*] 创建 appointment_packages 表...")
                cursor.execute('''
                    CREATE TABLE appointment_packages (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        appointment_id INTEGER NOT NULL,
                        member_package_id INTEGER NOT NULL,
                        package_owner_member_id TEXT,
                        package_owner_name TEXT,
                        package_name TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY (appointment_id) REFERENCES appointments (id) ON DELETE CASCADE,
                        FOREIGN KEY (member_package_id) REFERENCES member_packages (id) ON DELETE CASCADE
                    )
                ''')
                
                cursor.execute('''
                    CREATE INDEX IF NOT EXISTS idx_appointment_packages_appointment 
                    ON appointment_packages(appointment_id)
                ''')
                cursor.execute('''
                    CREATE INDEX IF NOT EXISTS idx_appointment_packages_member_package 
                    ON appointment_packages(member_package_id)
                ''')
                
                print("[+] appointment_packages 表创建成功")
        except Exception as e:
            print(f"[WARN] 检查 appointment_packages 表时出错: {e}")
        
        # 3. 检查并创建 package_usage 表
        try:
            cursor.execute('''
                SELECT name FROM sqlite_master 
                WHERE type='table' AND name='package_usage'
            ''')
            
            if not cursor.fetchone():
                print("[*] 创建 package_usage 表...")
                cursor.execute('''
                    CREATE TABLE package_usage (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        member_package_id INTEGER NOT NULL,
                        usage_date TEXT NOT NULL,
                        service_description TEXT,
                        staff_name TEXT,
                        notes TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY (member_package_id) REFERENCES member_packages (id) ON DELETE CASCADE
                    )
                ''')
                
                cursor.execute('''
                    CREATE INDEX IF NOT EXISTS idx_package_usage_member_package 
                    ON package_usage(member_package_id)
                ''')
                cursor.execute('''
                    CREATE INDEX IF NOT EXISTS idx_package_usage_date 
                    ON package_usage(usage_date)
                ''')
                
                print("[+] package_usage 表创建成功")
        except Exception as e:
            print(f"[WARN] 检查 package_usage 表时出错: {e}")
        
        # 4. 修复汇入发票的付款记录问题
        try:
            print("[*] 检查汇入发票的付款记录...")
            
            # 查找状态为"待付款"但实际应该是"已付款"的汇入发票
            cursor.execute('''
                SELECT id, bill_number, total_amount, status, notes
                FROM billing 
                WHERE status = "待付款"
                AND (notes LIKE "%汇入%" OR notes LIKE "%import%" OR notes LIKE "%已付款%")
            ''')
            
            imported_bills = cursor.fetchall()
            if imported_bills:
                print(f"[*] 发现 {len(imported_bills)} 个汇入发票需要修复付款记录")
                
                for bill in imported_bills:
                    bill_id, bill_number, total_amount, status, notes = bill
                    print(f"[*] 修复发票: {bill_number}, 金额: {total_amount}")
                    
                    # 1. 添加付款记录到billing_payments表
                    cursor.execute('''
                        INSERT INTO billing_payments (billing_id, payment_method, payment_amount, payment_date, created_at)
                        VALUES (?, "現金", ?, date("now"), datetime("now"))
                    ''', (bill_id, total_amount))
                    
                    # 2. 更新payments_data字段
                    payments_data = f'[{{"method": "現金", "amount": {total_amount}, "date": "{bill_number.split("-")[1]}-{bill_number.split("-")[2]}"}}]'
                    cursor.execute('''
                        UPDATE billing SET payments_data = ?, status = "已付款" WHERE id = ?
                    ''', (payments_data, bill_id))
                
                print(f"[+] 已修复 {len(imported_bills)} 个汇入发票的付款记录")
            else:
                print("[+] 没有发现需要修复的汇入发票")
                
        except Exception as e:
            print(f"[WARN] 修复汇入发票付款记录时出错: {e}")
        
        # 5. 修复付款金额超过应付金额的问题
        try:
            print("[*] 检查付款金额超过应付金额的发票...")
            
            # 查找付款金额超过应付金额的发票
            cursor.execute('''
                SELECT b.id, b.bill_number, b.total_amount, 
                       COALESCE(SUM(bp.payment_amount), 0) as total_paid
                FROM billing b
                LEFT JOIN billing_payments bp ON b.id = bp.billing_id
                WHERE b.status = "已付款"
                GROUP BY b.id, b.bill_number, b.total_amount
                HAVING total_paid > b.total_amount
            ''')
            
            problematic_bills = cursor.fetchall()
            if problematic_bills:
                print(f"[*] 发现 {len(problematic_bills)} 个发票付款金额超过应付金额")
                
                for bill in problematic_bills:
                    bill_id, bill_number, total_amount, total_paid = bill
                    print(f"[*] 修复发票: {bill_number}, 应付: {total_amount}, 已付: {total_paid}")
                    
                    # 删除错误的付款记录
                    cursor.execute('DELETE FROM billing_payments WHERE billing_id = ?', (bill_id,))
                    
                    # 添加正确的付款记录
                    cursor.execute('''
                        INSERT INTO billing_payments (billing_id, payment_method, payment_amount, payment_date, created_at)
                        VALUES (?, "現金", ?, date("now"), datetime("now"))
                    ''', (bill_id, total_amount))
                    
                    # 更新payments_data字段
                    payments_data = f'[{{"method": "現金", "amount": {total_amount}, "date": "2022-11-29"}}]'
                    cursor.execute('UPDATE billing SET payments_data = ? WHERE id = ?', (payments_data, bill_id))
                
                print(f"[+] 已修复 {len(problematic_bills)} 个发票的付款金额")
            else:
                print("[+] 没有发现付款金额超过应付金额的发票")
                
        except Exception as e:
            print(f"[WARN] 修复付款金额问题时出错: {e}")
        
        # 6. 检查并修复 appointments 表字段
        try:
            print("[*] 检查 appointments 表结构...")
            cursor.execute('PRAGMA table_info(appointments)')
            appt_columns = [column[1] for column in cursor.fetchall()]
            
            # 检查 name_en 字段（数据库中已存在此字段）
            if 'name_en' not in appt_columns:
                print("[*] 添加 appointments.name_en 字段...")
                cursor.execute('ALTER TABLE appointments ADD COLUMN name_en TEXT')
                conn.commit()
                print("[+] appointments.name_en 字段添加成功")
            else:
                print("[+] appointments.name_en 字段已存在")
                
        except Exception as e:
            print(f"[WARN] 检查 appointments 表时出错: {e}")
        
        # 7. 修复项目小计和总金额计算错误
        try:
            print("[*] 检查项目小计和总金额计算错误...")
            
            # 查找有项目数据的发票
            cursor.execute('''
                SELECT id, bill_number, total_amount, items_data
                FROM billing 
                WHERE items_data IS NOT NULL AND items_data != ''
            ''')
            
            bills_with_items = cursor.fetchall()
            if bills_with_items:
                print(f"[*] 发现 {len(bills_with_items)} 个发票有项目数据，检查小计计算...")
                
                for bill in bills_with_items:
                    bill_id, bill_number, total_amount, items_data = bill
                    try:
                        items = json.loads(items_data)
                        needs_update = False
                        new_total = 0
                        
                        for item in items:
                            amount = float(item.get("amount", 0))
                            discount = float(item.get("discount", 0))
                            # 重新计算小计
                            subtotal = amount - abs(discount)
                            if subtotal < 0:
                                subtotal = 0
                            
                            # 检查是否需要更新
                            if abs(float(item.get("subtotal", 0)) - subtotal) > 0.01:
                                item["subtotal"] = subtotal
                                needs_update = True
                                print(f"[*] 修复项目小计: {item.get('name', '')} -> {subtotal}")
                            
                            new_total += subtotal
                        
                        # 如果项目数据需要更新
                        if needs_update:
                            updated_items_data = json.dumps(items, ensure_ascii=False)
                            cursor.execute('UPDATE billing SET items_data = ? WHERE id = ?', (updated_items_data, bill_id))
                            print(f"[*] 已更新发票 {bill_number} 的项目数据")
                        
                        # 检查总金额是否需要更新
                        if abs(total_amount - new_total) > 0.01:
                            cursor.execute('UPDATE billing SET total_amount = ? WHERE id = ?', (new_total, bill_id))
                            print(f"[*] 修复总金额: {bill_number} -> {new_total}")
                            
                            # 如果状态是已付款，更新付款记录
                            cursor.execute('SELECT status FROM billing WHERE id = ?', (bill_id,))
                            status = cursor.fetchone()[0]
                            if status == "已付款":
                                # 删除旧的付款记录
                                cursor.execute('DELETE FROM billing_payments WHERE billing_id = ?', (bill_id,))
                                # 添加新的付款记录
                                cursor.execute('''
                                    INSERT INTO billing_payments (billing_id, payment_method, payment_amount, payment_date, created_at)
                                    VALUES (?, "現金", ?, date("now"), datetime("now"))
                                ''', (bill_id, new_total))
                                # 更新payments_data
                                payments_data = f'[{{"method": "現金", "amount": {new_total}, "date": "2022-11-29"}}]'
                                cursor.execute('UPDATE billing SET payments_data = ? WHERE id = ?', (payments_data, bill_id))
                                print(f"[*] 已更新发票 {bill_number} 的付款记录")
                    
                    except Exception as e:
                        print(f"[WARN] 处理发票 {bill_number} 时出错: {e}")
                
                print(f"[+] 已检查并修复项目小计和总金额计算")
            else:
                print("[+] 没有发现需要检查的发票")
                
        except Exception as e:
            print(f"[WARN] 修复项目小计和总金额时出错: {e}")
        
        conn.commit()
        print("[+] ✅ 数据库结构检查完成")
        
    except Exception as e:
        print(f"[ERROR] 数据库结构检查失败: {e}")
        if conn:
            conn.rollback()
    finally:
        if conn:
            conn.close()

def clean_dataframe_columns(df):
    """清理DataFrame的列名，移除未命名列和空列"""
    # 移除 Unnamed 開頭的列
    df = df.loc[:, ~df.columns.str.contains('^Unnamed')]
    # 移除完全空白的列
    df = df.dropna(axis=1, how='all')
    # 移除完全空白的行
    df = df.dropna(axis=0, how='all')
    return df

def import_excel_to_sqlite():
    """將Excel資料導入SQLite資料庫"""
    try:
        print("🔄 開始將Excel資料導入SQLite...")
        
        # 首先確保數據庫結構存在
        init_database()
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        
        # 清空現有資料（只有在表存在時才清空）
        cursor = conn.cursor()
        try:
            cursor.execute('DELETE FROM system_tracking')
            cursor.execute('DELETE FROM payment_report')
            cursor.execute('DELETE FROM invoice_items')
            cursor.execute('DELETE FROM members')
        except sqlite3.OperationalError:
            # 如果表不存在，忽略錯誤
            pass
        
        # 導入系統跟進表
        if os.path.exists('系統跟進表 (3.24.25）.xlsx'):
            try:
                df = pd.read_excel('系統跟進表 (3.24.25）.xlsx')
                df = clean_dataframe_columns(df)
                
                # 只保存原始資料JSON
                system_data = []
                for _, row in df.iterrows():
                    system_data.append({
                        '原始資料': row.to_json()
                    })
                
                if system_data:
                    df_clean = pd.DataFrame(system_data)
                    df_clean.to_sql('system_tracking', conn, if_exists='append', index=False)
                    print(f"✅ 系統跟進表導入完成：{len(df_clean)} 筆記錄")
            except Exception as e:
                print(f"❌ 系統跟進表導入失敗: {e}")
        
        # 導入付款報表
        if os.path.exists('e_plus付款報表 (1).xlsx'):
            try:
                df = pd.read_excel('e_plus付款報表 (1).xlsx')
                df = clean_dataframe_columns(df)
                df = df.dropna(subset=['單據日期', '單據編號'])
                df['單據日期'] = pd.to_datetime(df['單據日期'], errors='coerce')
                
                # 準備要插入的資料
                payment_data = []
                for _, row in df.iterrows():
                    payment_data.append({
                        '單據日期': row.get('單據日期'),
                        '單據編號': row.get('單據編號'),
                        '會員編號': row.get('會員編號'),
                        '會員名稱': row.get('會員名稱'),
                        '付款金額': row.get('付款金額'),
                        '付款方式': row.get('付款方式'),
                        '原始資料': row.to_json()
                    })
                
                if payment_data:
                    df_clean = pd.DataFrame(payment_data)
                    df_clean.to_sql('payment_report', conn, if_exists='append', index=False)
                    print(f"✅ 付款報表導入完成：{len(df_clean)} 筆記錄")
            except Exception as e:
                print(f"❌ 付款報表導入失敗: {e}")
        
        # 導入發票項目報表
        if os.path.exists('e_plus發票項目報表 (2).xlsx'):
            try:
                df = pd.read_excel('e_plus發票項目報表 (2).xlsx')
                df = clean_dataframe_columns(df)
                df = df.dropna(subset=['單據日期', '單據編號'])
                df['單據日期'] = pd.to_datetime(df['單據日期'], errors='coerce')
                
                # 準備要插入的資料
                invoice_data = []
                for _, row in df.iterrows():
                    invoice_data.append({
                        '單據日期': row.get('單據日期'),
                        '單據編號': row.get('單據編號'),
                        '項目名稱': row.get('項目名稱'),
                        '項目分類': row.get('項目分類'),
                        '項目金額': row.get('項目金額'),
                        '折扣': row.get('折扣金額', 0),
                        '原始資料': row.to_json()
                    })
                
                if invoice_data:
                    df_clean = pd.DataFrame(invoice_data)
                    df_clean.to_sql('invoice_items', conn, if_exists='append', index=False)
                    print(f"✅ 發票項目報表導入完成：{len(df_clean)} 筆記錄")
            except Exception as e:
                print(f"❌ 發票項目報表導入失敗: {e}")
        
        # 提取並導入會員資料
        extract_and_import_members(conn)
        
        conn.commit()
        conn.close()
        print("🎉 所有Excel資料導入SQLite完成！")
        return True
        
    except Exception as e:
        print(f"❌ 導入資料時發生錯誤: {e}")
        return False

def extract_and_import_members(conn):
    """從付款報表提取會員資料並導入資料庫"""
    cursor = conn.cursor()
    
    # 從付款報表獲取會員資料
    query = '''
        SELECT 會員編號, 會員名稱, 
               COUNT(*) as visit_count,
               SUM(付款金額) as total_amount,
               MAX(單據日期) as last_visit
        FROM payment_report 
        WHERE 會員編號 IS NOT NULL AND 會員名稱 IS NOT NULL
        GROUP BY 會員編號, 會員名稱
    '''
    
    cursor.execute(query)
    members_data = cursor.fetchall()
    
    for member in members_data:
        member_id, member_name, visit_count, total_amount, last_visit = member
        
        if member_id and member_name:
            status = '活躍' if visit_count > 0 else '非活躍'
            
            cursor.execute('''
                INSERT OR REPLACE INTO members 
                (member_id, member_name, total_amount, visit_count, last_visit, status)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (member_id, member_name, total_amount or 0, visit_count or 0, last_visit, status))
    
    print(f"✅ 會員資料提取完成：{len(members_data)} 位會員")

def get_data_from_db(table_name, limit=None, offset=0, filters=None):
    """從資料庫獲取資料"""
    # 1) 表名白名單：從 sqlite_master 讀取一次後快取；也可寫死映射
    conn = sqlite3.connect(DATABASE_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        valid_tables = {row[0] for row in cursor.fetchall()}
    except Exception:
        valid_tables = set()
    
    if table_name not in valid_tables:
        conn.close()
        abort(400, description='不合法的資料表')

    # 2) 分頁參數安全化
    try:
        safe_limit = int(limit) if limit is not None else 50
    except Exception:
        safe_limit = 50
    try:
        safe_offset = int(offset) if offset is not None else 0
    except Exception:
        safe_offset = 0
    # 設定合理上限
    if safe_limit < 1:
        safe_limit = 1
    if safe_limit > 500:
        safe_limit = 500
    if safe_offset < 0:
        safe_offset = 0

    # 3) 生成查詢：不直接拼接 where 欄位，僅允許 LIKE 的鍵依據現有欄位過濾
    #    先讀欄位集合
    try:
        cursor.execute(f"PRAGMA table_info({table_name})")
        allowed_columns = {row[1] for row in cursor.fetchall()}
    except Exception:
        allowed_columns = set()

    base_sql = f"SELECT * FROM {table_name}"
    where_clauses = []
    params = []
    
    # 添加篩選條件
    if filters:
        for key, value in filters.items():
            if value and key in allowed_columns:
                where_clauses.append(f"{key} LIKE ?")
                params.append(f"%{value}%")
        
        if where_clauses:
            base_sql += " WHERE " + " AND ".join(where_clauses)
    
    # 添加排序
    order_sql = ""
    if table_name == 'payment_report':
        order_sql = " ORDER BY 單據日期 DESC"
    elif table_name == 'invoice_items':
        order_sql = " ORDER BY 單據日期 DESC"
    elif table_name == 'members':
        # 僅允許固定欄位排序，避免注入
        order_sql = " ORDER BY total_amount DESC"
    
    # 添加分頁
    # 使用參數化的 LIMIT/OFFSET
    query = base_sql + order_sql + " LIMIT ? OFFSET ?"
    params.extend([safe_limit, safe_offset])
    
    cursor.execute(query, params)
    results = cursor.fetchall()
    
    # 獲取總記錄數
    count_query = f"SELECT COUNT(*) FROM {table_name}"
    if filters:
        where_clauses = []
        count_params = []
        for key, value in filters.items():
            if value and key in allowed_columns:
                where_clauses.append(f"{key} LIKE ?")
                count_params.append(f"%{value}%")
        
        if where_clauses:
            count_query += " WHERE " + " AND ".join(where_clauses)
        cursor.execute(count_query, count_params)
    else:
        cursor.execute(count_query)
    
    total_count = cursor.fetchone()[0]
    
    conn.close()
    
    # 轉換為字典列表並處理日期格式
    data = []
    for row in results:
        row_dict = dict(row)
        # 處理日期欄位
        for key, value in row_dict.items():
            if key in ['單據日期', 'last_visit', 'created_at', 'updated_at'] and value:
                # 如果是字符串，嘗試轉換為datetime
                if isinstance(value, str):
                    try:
                        # 嘗試不同的日期格式
                        for date_format in ['%Y-%m-%d %H:%M:%S', '%Y-%m-%d', '%m/%d/%Y', '%d/%m/%Y']:
                            try:
                                row_dict[key] = datetime.strptime(value, date_format)
                                break
                            except ValueError:
                                continue
                        else:
                            # 如果都無法解析，保持原值
                            row_dict[key] = value
                    except:
                        row_dict[key] = value
        data.append(row_dict)
    
    return data, total_count

def login_required(f):
    """登入驗證裝飾器"""
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            # 檢查是否為API請求
            if request.path.startswith('/api/'):
                return jsonify({'success': False, 'message': '請先登入'}), 401
            else:
                return redirect(url_for('login'))
        return f(*args, **kwargs)
    decorated_function.__name__ = f.__name__
    return decorated_function

def permission_required(permission_name):
    """權限檢查裝飾器"""
    def decorator(f):
        def decorated_function(*args, **kwargs):
            if 'user_id' not in session:
                return redirect(url_for('login'))
            
            if not has_permission(session['user_id'], permission_name):
                return jsonify({'success': False, 'message': '權限不足'}), 403
            return f(*args, **kwargs)
        decorated_function.__name__ = f.__name__
        return decorated_function
    return decorator

def permission_required_any(permission_names):
    """權限檢查裝飾器（擁有任一指定權限即可）
    使用方式：@permission_required_any(['user.view', 'role.view'])
    """
    def decorator(f):
        def decorated_function(*args, **kwargs):
            if 'user_id' not in session:
                return redirect(url_for('login'))
            user_id = session['user_id']
            for name in permission_names:
                if has_permission(user_id, name):
                    return f(*args, **kwargs)
            return jsonify({'success': False, 'message': '權限不足'}), 403
        decorated_function.__name__ = f.__name__
        return decorated_function
    return decorator

def role_required(role_name):
    """角色檢查裝飾器"""
    def decorator(f):
        def decorated_function(*args, **kwargs):
            if 'user_id' not in session:
                return redirect(url_for('login'))
            
            if not has_role(session['user_id'], role_name):
                return jsonify({'success': False, 'message': '角色權限不足'}), 403
            return f(*args, **kwargs)
        decorated_function.__name__ = f.__name__
        return decorated_function
    return decorator

def has_permission(user_id, permission_name):
    """檢查用戶是否有指定權限"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        # 獲取用戶的角色
        cursor.execute('''
            SELECT r.name 
            FROM roles r 
            JOIN user_roles ur ON r.id = ur.role_id 
            WHERE ur.user_id = ?
        ''', (user_id,))
        roles = [row[0] for row in cursor.fetchall()]
        
        # 只有超級管理員擁有所有權限（admin 不再繞過）
        if 'super_admin' in roles:
            conn.close()
            return True
        
        # 檢查特定權限
        cursor.execute('''
            SELECT COUNT(*) 
            FROM permissions p 
            JOIN role_permissions rp ON p.id = rp.permission_id 
            JOIN user_roles ur ON rp.role_id = ur.role_id 
            WHERE ur.user_id = ? AND p.name = ?
        ''', (user_id, permission_name))
        
        count = cursor.fetchone()[0]
        conn.close()
        return count > 0
    except Exception as e:
        print(f"權限檢查錯誤: {e}")
        return False

def is_super_admin(user_id):
    """檢查用戶是否為超級管理員"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        # 方法1: 檢查 users.role 字段
        cursor.execute('SELECT role FROM users WHERE id = ?', (user_id,))
        user_role_result = cursor.fetchone()
        
        if user_role_result and user_role_result[0]:
            user_role = user_role_result[0]
            if user_role in ['super_admin', 'admin']:
                conn.close()
                return True
        
        # 方法2: 檢查 user_roles 表
        cursor.execute('''
            SELECT r.name 
            FROM user_roles ur
            JOIN roles r ON ur.role_id = r.id
            WHERE ur.user_id = ?
        ''', (user_id,))
        
        roles = cursor.fetchall()
        for role in roles:
            if role[0] in ['super_admin', 'admin']:
                conn.close()
                return True
        
        # 方法3: 兼容性检查 - 硬编码的超级管理员账户
        cursor.execute('SELECT username FROM users WHERE id = ?', (user_id,))
        username_result = cursor.fetchone()
        
        if username_result:
            username = username_result[0]
            super_admin_accounts = ['admin1', 'muselabs']
            if username in super_admin_accounts:
                conn.close()
                return True
        
        conn.close()
        return False
        
    except Exception as e:
        print(f"檢查超級管理員權限時發生錯誤: {e}")
        return False

def get_user_store_id(user_id):
    """獲取用戶對應的商店ID。
    優先讀 users.store_id；若為空，根據用戶名映射到商店名稱再查 stores 表獲取ID。
    超級管理員返回 None（表示不受限）。
    """
    try:
        # 首先檢查是否為超級管理員
        if is_super_admin(user_id):
            print(f"[DEBUG] get_user_store_id: 用戶 {user_id} 是超級管理員，返回 None（無分店限制）")
            return None
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()

        cursor.execute('SELECT username, COALESCE(store_id, 0) FROM users WHERE id = ?', (user_id,))
        result = cursor.fetchone()
        if not result:
            print(f"[DEBUG] get_user_store_id: 找不到用戶ID {user_id}")
            conn.close()
            return None

        username, store_id = result[0], result[1]
        print(f"[DEBUG] get_user_store_id: 用戶名 {username}, users.store_id={store_id}")

        # 若 users.store_id 已設置，直接返回
        if store_id and int(store_id) > 0:
            conn.close()
            return int(store_id)

        # 從用戶名推測商店名稱，再查ID（兼容舊邏輯）
        username_to_store = {
            'tst1': '尖沙咀',
            'jordan1': '佐敦',
            'central1': '中環',
        }
        store_name = username_to_store.get(username)
        if not store_name:
            conn.close()
            return None

        cursor.execute('SELECT id FROM stores WHERE store_name = ?', (store_name,))
        row = cursor.fetchone()
        conn.close()
        return row[0] if row else None

    except Exception as e:
        print(f"獲取用戶商店ID時發生錯誤: {e}")
        return None

def has_role(user_id, role_name):
    """檢查用戶是否有指定角色"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT COUNT(*) FROM user_roles ur
            JOIN roles r ON ur.role_id = r.id
            WHERE ur.user_id = ? AND r.name = ?
        ''', (user_id, role_name))
        
        has_role = cursor.fetchone()[0] > 0
        conn.close()
        
        return has_role
    except Exception as e:
        print(f"角色檢查錯誤: {e}")
        return False

def user_has_own_scope(user_id: int):
    """檢查用戶是否有 only-own 記錄範圍，
    回傳 (only_own: bool, staff_id: Optional[int], staff_code: Optional[str], staff_name: Optional[str])."""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT record_scope FROM roles r JOIN user_roles ur ON r.id = ur.role_id WHERE ur.user_id = ?",
            (user_id,)
        )
        scopes = [row[0] for row in cursor.fetchall()]
        only_own = any((s or 'all') == 'own' for s in scopes)
        staff_id = None
        staff_code = None
        staff_name = None
        if only_own:
            cursor.execute('SELECT staff_id, staff_code FROM users WHERE id = ?', (user_id,))
            row = cursor.fetchone()
            if row:
                staff_id = row[0]
                staff_code = row[1]
                # 若缺少 staff_id，嘗試由 staff_code 反查
                if (staff_id is None or staff_id == '') and staff_code:
                    try:
                        cursor.execute('SELECT id, name_zh FROM staff WHERE staff_code = ?', (staff_code,))
                        srow = cursor.fetchone()
                        if srow:
                            staff_id = srow[0]
                            if srow[1]:
                                staff_name = srow[1]
                    except Exception:
                        pass
                # 盡可能取到員工姓名
                try:
                    if staff_id:
                        cursor.execute('SELECT name_zh FROM staff WHERE id = ?', (staff_id,))
                        srow = cursor.fetchone()
                        if srow and srow[0]:
                            staff_name = srow[0]
                    if not staff_name and staff_code:
                        cursor.execute('SELECT name_zh FROM staff WHERE staff_code = ?', (staff_code,))
                        srow = cursor.fetchone()
                        if srow and srow[0]:
                            staff_name = srow[0]
                except Exception:
                    pass
        conn.close()
        return only_own, staff_id, staff_code, staff_name
    except Exception as e:
        print(f"user_has_own_scope 判斷錯誤: {e}")
        return False, None, None, None

@app.context_processor
def inject_only_own_record():
    try:
        uid = session.get('user_id')
        if not uid:
            return dict(only_own_record=False)
        only_own, _sid, _scode, _sname = user_has_own_scope(uid)
        return dict(only_own_record=only_own)
    except Exception:
        return dict(only_own_record=False)

def get_user_permissions(user_id):
    """獲取用戶的所有權限（支持 user_roles 表和 users.role 字段兩種方式）"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        all_role_permissions = []
        
        # 方法1: 從 user_roles 表獲取角色權限
        try:
            cursor.execute('''
                SELECT DISTINCT p.name, p.display_name, p.module, p.action
                FROM user_roles ur
                JOIN role_permissions rp ON ur.role_id = rp.role_id
                JOIN permissions p ON rp.permission_id = p.id
                WHERE ur.user_id = ?
            ''', (user_id,))
            
            all_role_permissions.extend(cursor.fetchall())
        except Exception as e:
            print(f"從 user_roles 表獲取權限失敗: {e}")
        
        # 方法2: 從 users.role 字段獲取角色權限（兼容舊系統）
        try:
            cursor.execute('SELECT role FROM users WHERE id = ?', (user_id,))
            user_role_result = cursor.fetchone()
            
            if user_role_result and user_role_result[0]:
                role_name = user_role_result[0]
                cursor.execute('''
                    SELECT DISTINCT p.name, p.display_name, p.module, p.action
                    FROM roles r
                    JOIN role_permissions rp ON r.id = rp.role_id
                    JOIN permissions p ON rp.permission_id = p.id
                    WHERE r.name = ?
                ''', (role_name,))
                
                all_role_permissions.extend(cursor.fetchall())
        except Exception as e:
            print(f"從 users.role 字段獲取權限失敗: {e}")
        
        # 獲取直接權限
        direct_permissions = []
        try:
            cursor.execute('''
                SELECT p.name, p.display_name, p.module, p.action, up.granted
                FROM user_permissions up
                JOIN permissions p ON up.permission_id = p.id
                WHERE up.user_id = ?
            ''', (user_id,))
            
            direct_permissions = cursor.fetchall()
        except Exception as e:
            print(f"獲取直接權限失敗: {e}")
        
        conn.close()
        
        # 合併權限，直接權限覆蓋角色權限
        permissions = {}
        
        # 先添加角色權限（去重）
        for perm in all_role_permissions:
            perm_name = perm[0]
            if perm_name not in permissions:
                permissions[perm_name] = {
                    'name': perm[0],
                    'display_name': perm[1],
                    'module': perm[2],
                    'action': perm[3],
                    'granted': True
                }
        
        # 直接權限覆蓋
        for perm in direct_permissions:
            permissions[perm[0]] = {
                'name': perm[0],
                'display_name': perm[1],
                'module': perm[2],
                'action': perm[3],
                'granted': perm[4] == 1
            }
        
        return list(permissions.values())
        
    except Exception as e:
        print(f"獲取用戶權限錯誤: {e}")
        import traceback
        traceback.print_exc()
        return []

def _current_user_has_permission(permission_name: str) -> bool:
    try:
        uid = session.get('user_id')
        if not uid:
            return False
        perms = get_user_permissions(uid)
        # perms 是 list，轉成 name 集合
        names = {p.get('name') for p in perms}
        return permission_name in names
    except Exception:
        return False

@app.context_processor
def inject_permission_helpers():
    def is_current_user_super_admin():
        """检查当前用户是否为超级管理员"""
        user_id = session.get('user_id')
        if not user_id:
            return False
        return is_super_admin(user_id)
    
    def is_current_user_admin():
        """检查当前用户是否为管理员"""
        user_id = session.get('user_id')
        if not user_id:
            return False
        
        # 检查是否为超级管理员
        if is_super_admin(user_id):
            return True
        
        # 检查会话中的角色
        session_role = session.get('role', '')
        if session_role in ['admin', 'super_admin']:
            return True
        
        # 检查用户名
        session_username = session.get('username', '')
        if session_username in ['admin1', 'muselabs']:
            return True
        
        return False
    
    return dict(
        has_permission=_current_user_has_permission,
        is_super_admin=is_current_user_super_admin,
        is_admin=is_current_user_admin
    )

def log_operation(user_id, action, module, details):
    """記錄操作日誌（非阻塞、快速失敗）"""
    try:
        # 強制 module 小寫、去空格、複數轉單數
        module = (module or '').strip().lower()
        # 常見複數自動轉單數
        plural_map = {
            'appointments': 'appointment',
            'services': 'service',
            'members': 'member',
            'staffs': 'staff',
            'roles': 'role',
            'users': 'user',
            'rooms': 'room',
            'stores': 'store',
            'products': 'product',
            'packages': 'package',
            'billings': 'billing',
            'vouchers': 'voucher',
            'logs': 'log',
            'permissions': 'permission',
            'print_labels': 'print_labels',
            'appointment_records': 'appointment_records',
            'reports': 'report',
            'settings': 'settings',
            'inventory': 'inventory'
        }
        if module in plural_map:
            module = plural_map[module]
        
        # 去重檢查：同一用戶同一操作同一模組在短時間內只記錄一次
        current_time = datetime.now()
        log_key = (user_id, action, module)
        
        # 檢查是否在去重時間間隔內
        if log_key in recent_logs:
            last_time = recent_logs[log_key]
            time_diff = (current_time - last_time).total_seconds()
            if time_diff < DEDUP_INTERVAL:
                # 在去重時間內，跳過記錄
                return
        
        # 更新最近記錄時間
        recent_logs[log_key] = current_time
        
        # 清理過期的記錄（超過1小時的記錄）
        cleanup_time = current_time - timedelta(hours=1)
        expired_keys = [key for key, timestamp in recent_logs.items() if timestamp < cleanup_time]
        for key in expired_keys:
            del recent_logs[key]
        
        # ⚡ 使用极短的超时时间（1秒），快速失败，不阻塞主流程
        conn = sqlite3.connect(DATABASE_PATH, timeout=1)
        cursor = conn.cursor()
        
        # 设置WAL模式以提高并发性能
        cursor.execute('PRAGMA journal_mode=WAL')
        cursor.execute('PRAGMA synchronous=NORMAL')
        cursor.execute('PRAGMA cache_size=10000')
        
        # 獲取用戶名
        cursor.execute('SELECT username FROM users WHERE id = ?', (user_id,))
        row = cursor.fetchone()
        username = row[0] if row else 'unknown'
        # 獲取IP地址
        ip_address = request.remote_addr
        cursor.execute('''
            INSERT INTO operation_logs (user_id, username, action, module, details, ip_address, created_at)
            VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ''', (user_id, username, action, module, details, ip_address))
        conn.commit()
        conn.close()
    except sqlite3.OperationalError as e:
        # ⚡ 数据库繁忙时直接跳过，不等待
        if "database is locked" in str(e).lower() or "timeout" in str(e).lower():
            # 静默跳过，不打印日志（避免日志爆炸）
            pass
        else:
            print(f"[WARN] 日志记录失败: {e}")
    except Exception as e:
        # 其他错误也静默跳过
        pass

def log_login_attempt(username, success, failure_reason=None, user_id=None):
    """記錄登入嘗試"""
    # 任何情況下都不阻塞登入流程：最短超時、無重試、鎖定即放棄
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=2)
        cursor = conn.cursor()
        # WAL/性能參數（快速執行）
        cursor.execute('PRAGMA journal_mode=WAL')
        cursor.execute('PRAGMA synchronous=NORMAL')
        cursor.execute('PRAGMA cache_size=10000')
        ip_address = request.remote_addr
        cursor.execute('''
            INSERT INTO login_logs (username, success, ip_address, failure_reason, login_time)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
        ''', (username, success, ip_address, failure_reason))
        conn.commit()
        conn.close()
    except sqlite3.OperationalError as e:
        if "database is locked" in str(e):
            # 放棄記錄，避免影響用戶體驗
            print("login_logs 寫入被鎖定，已略過")
        else:
            print(f"記錄登入日誌錯誤: {e}")
    except Exception as e:
        print(f"記錄登入日誌錯誤: {e}")

@app.route('/login', methods=['GET', 'POST'])
def login():
    """登入頁面"""
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        if not username or not password:
            log_login_attempt(username, False, '用戶名或密碼為空')
            return render_template('login.html', error='請輸入用戶名和密碼')
        
        try:
            conn = sqlite3.connect(DATABASE_PATH, timeout=10)
            cursor = conn.cursor()
            
            # 查詢用戶
            cursor.execute('''
                SELECT u.id, u.username, u.password_hash, u.full_name, u.role, u.status, u.failed_login_attempts, u.locked_until
                FROM users u WHERE u.username = ?
            ''', (username,))
            user = cursor.fetchone()
            
            if not user:
                log_login_attempt(username, False, '用戶不存在')
                conn.close()
                return render_template('login.html', error='用戶名或密碼錯誤')
            
            user_id, db_username, password_hash, full_name, old_role, status, failed_attempts, locked_until = user
            
            # 獲取新角色系統的角色
            cursor.execute('''
                SELECT r.name 
                FROM user_roles ur 
                JOIN roles r ON ur.role_id = r.id 
                WHERE ur.user_id = ?
            ''', (user_id,))
            
            role_result = cursor.fetchone()
            role = role_result[0] if role_result else old_role  # 使用新角色，如果沒有則回退到舊角色
            
            # 檢查帳號狀態
            if status != 'active':
                log_login_attempt(username, False, '帳號已停用', user_id)
                conn.close()
                return render_template('login.html', error='帳號已停用，請聯繫管理員')
            
            # 檢查帳號是否被鎖定
            if locked_until:
                from datetime import datetime
                locked_time = datetime.fromisoformat(locked_until.replace('Z', '+00:00'))
                current_time = datetime.now()
                if current_time < locked_time:
                    remaining_minutes = int((locked_time - current_time).total_seconds() / 60)
                    log_login_attempt(username, False, f'帳號被鎖定，剩餘{remaining_minutes}分鐘', user_id)
                    conn.close()
                    return render_template('login.html', error=f'帳號已被鎖定，請{remaining_minutes}分鐘後再試')
                else:
                    # 鎖定時間已過，重置失敗次數
                    cursor.execute('''
                        UPDATE users 
                        SET failed_login_attempts = 0, locked_until = NULL 
                        WHERE id = ?
                    ''', (user_id,))
            
            # 驗證密碼
            from werkzeug.security import check_password_hash
            password_valid = False
            try:
                if check_password_hash(password_hash, password):
                    password_valid = True
            except Exception:
                pass
            # 兼容舊 sha256 方式
            if not password_valid and password_hash == hashlib.sha256(password.encode()).hexdigest():
                password_valid = True
            if password_valid:
                # 登入成功
                session.permanent = True  # 設置永久會話
                session['user_id'] = user_id
                session['username'] = db_username
                session['full_name'] = full_name
                session['role'] = role
                # 重置失敗次數和鎖定狀態
                cursor.execute('''
                    UPDATE users 
                    SET failed_login_attempts = 0, locked_until = NULL, last_login = CURRENT_TIMESTAMP 
                    WHERE id = ?
                ''', (user_id,))
                # 記錄成功登入
                # log_login_attempt(username, True)  # 移除這行，避免同時寫入
                conn.commit()
                conn.close()
                log_operation(user_id, 'login', 'user', f'用戶 {db_username} 登入')
                
                # 根據角色決定登入後的重定向頁面
                # super_admin -> 首頁；其他所有角色 -> 會員管理
                if role == 'super_admin':
                    return redirect(url_for('index'))
                else:
                    return redirect(url_for('members'))
            else:
                # 登入失敗
                failed_attempts += 1
                max_attempts = 5  # 最大失敗次數
                lock_duration = 30  # 鎖定時間（分鐘）
                if failed_attempts >= max_attempts:
                    # 鎖定帳號
                    from datetime import datetime, timedelta
                    locked_until = (datetime.now() + timedelta(minutes=lock_duration)).isoformat()
                    cursor.execute('''
                        UPDATE users 
                        SET failed_login_attempts = ?, locked_until = ? 
                        WHERE id = ?
                    ''', (failed_attempts, locked_until, user_id))
                    log_login_attempt(username, False, f'密碼錯誤，帳號已鎖定{lock_duration}分鐘', user_id)
                    conn.commit()
                    conn.close()
                    return render_template('login.html', error=f'密碼錯誤次數過多，帳號已被鎖定{lock_duration}分鐘')
                else:
                    # 更新失敗次數
                    cursor.execute('''
                        UPDATE users 
                        SET failed_login_attempts = ? 
                        WHERE id = ?
                    ''', (failed_attempts, user_id))
                    log_login_attempt(username, False, f'密碼錯誤，失敗次數：{failed_attempts}', user_id)
                    conn.commit()
                    conn.close()
                    return render_template('login.html', error=f'用戶名或密碼錯誤（還剩{max_attempts - failed_attempts}次機會）')
                
        except Exception as e:
            print(f"登入錯誤: {e}")
            if 'conn' in locals():
                conn.close()
            log_login_attempt(username, False, f'系統錯誤：{str(e)}')
            return render_template('login.html', error='登入時發生錯誤，請稍後再試')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    """登出"""
    try:
        user_id = session.get('user_id')
        username = session.get('username')
        if user_id:
            log_operation(user_id, 'logout', 'user', f'用戶 {username} 登出')
    except Exception as e:
        print(f'登出日誌記錄失敗: {e}')
    session.clear()
    return redirect(url_for('login'))

@app.route('/api/forgot-password', methods=['POST'])
def forgot_password():
    """忘記密碼API"""
    try:
        data = request.get_json()
        username = data.get('username')
        email = data.get('email')
        
        if not username or not email:
            return jsonify({'success': False, 'message': '請提供用戶名和電郵地址'})
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        # 檢查用戶是否存在
        cursor.execute('SELECT id, full_name FROM users WHERE username = ? AND email = ? AND status = "active"', (username, email))
        user = cursor.fetchone()
        
        if user:
            # 生成臨時密碼
            import random
            import string
            temp_password = ''.join(random.choices(string.ascii_letters + string.digits, k=8))
            password_hash = hashlib.sha256(temp_password.encode()).hexdigest()
            
            # 更新用戶密碼
            cursor.execute('UPDATE users SET password_hash = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?', (password_hash, user[0]))
            conn.commit()
            
            conn.close()
            
            return jsonify({
                'success': True, 
                'message': f'密碼已重置。新密碼為：{temp_password}。請登入後立即修改密碼。'
            })
        else:
            conn.close()
            return jsonify({'success': False, 'message': '用戶名或電郵地址不正確'})
            
    except Exception as e:
        print(f"忘記密碼錯誤: {e}")
        return jsonify({'success': False, 'message': '重置密碼時發生錯誤'})

@app.route('/favicon.ico')
def favicon():
    """返回favicon，避免404错误"""
    return '', 204

@app.route('/bodycheck2.html')
def bodycheck2():
    """提供體檢頁面 (bodycheck2.html)"""
    try:
        # 獲取當前目錄的路徑
        current_dir = os.path.dirname(os.path.abspath(__file__))
        bodycheck2_path = os.path.join(current_dir, 'bodycheck2.html')
        
        if os.path.exists(bodycheck2_path):
            return send_file(bodycheck2_path)
        else:
            abort(404, description="體檢頁面文件不存在")
    except Exception as e:
        print(f"❌ 提供體檢頁面時發生錯誤: {e}")
        import traceback
        traceback.print_exc()
        abort(500, description="無法提供體檢頁面")

@app.route('/')
@login_required
def index():
    """主頁面"""
    try:
        # 使用SQLite資料庫獲取統計資訊
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        # 獲取各種統計資料
        cursor.execute("SELECT COUNT(*) FROM payment_report")
        total_payments = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM invoice_items")
        total_invoices = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM system_tracking")
        total_tracking_items = cursor.fetchone()[0]
        
        # 會員統計數據
        cursor.execute("SELECT COUNT(*) FROM members")
        total_members = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM members WHERE status = '活躍'")
        active_members = cursor.fetchone()[0]
        
        cursor.execute("SELECT SUM(total_amount), AVG(total_amount) FROM members")
        result = cursor.fetchone()
        member_total_amount = result[0] or 0
        member_avg_amount = result[1] or 0
        
        conn.close()
        
        stats = {
            'total_payments': total_payments,
            'total_invoices': total_invoices,
            'total_tracking_items': total_tracking_items,
            'last_updated': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        
        member_stats = {
            'total_members': total_members,
            'active_members': active_members,
            'total_amount': member_total_amount,
            'avg_amount': member_avg_amount
        }
        
        return render_template('index.html', stats=stats, member_stats=member_stats)
        
    except Exception as e:
        print(f"資料庫錯誤: {e}")
        # 如果資料庫出錯，返回空統計
        return render_template('index.html', stats={'total_payments': 0, 'total_invoices': 0, 'total_tracking_items': 0, 'last_updated': 'N/A'})

@app.route('/members')
@login_required
def members():
    """會員管理頁面"""
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'member', '訪問會員管理頁面')
    
    # 檢查用戶權限和商店過濾
    user_id = session.get('user_id')
    if not user_id:
        return redirect('/login')
    
    # 檢查是否為超級管理員
    is_admin = is_super_admin(user_id)
    user_store_id = None if is_admin else get_user_store_id(user_id)
    # 注意：允許所有用戶查看會員管理頁面，即使未配置分店
    # 只在具體操作（新增、編輯、刪除、匯入）時才檢查權限
    
    # 取得分頁參數
    page = request.args.get('page', 1, type=int)
    search = request.args.get('search', '')
    status_filter = request.args.get('status', '')
    per_page = 20
    
    # 為了隱私問題，默認不顯示會員信息，只有查詢時才顯示
    # 檢查是否有任何查詢條件（搜索、狀態過濾、或其他查詢參數）
    include_all = request.args.get('include_all', '').strip() in ('1', 'true', 'True')
    has_query = bool(search or status_filter or include_all or
                     request.args.get('member_id') or 
                     request.args.get('name_zh') or 
                     request.args.get('name_en') or 
                     request.args.get('phone') or 
                     request.args.get('id_number'))
    
    # 如果沒有任何查詢條件，返回空列表
    if not has_query:
        return render_template('members.html', 
                             members=[],
                             current_page=1,
                             total_pages=0,
                             total_records=0,
                             search='',
                             status_filter='',
                             stats={'total_members': 0, 'active_members': 0, 'total_amount': 0, 'avg_amount': 0})
    
    try:
        offset = (page - 1) * per_page
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 構建基礎查詢條件
        where_conditions = []
        params = []
        
        # 如果不是超級管理員，添加商店過濾
        if not is_admin and user_store_id:
            # 兼容舊資料：members.store_id 可能存放文字「分店名」而非數字ID
            try:
                cursor.execute('SELECT store_name FROM stores WHERE id=?', (user_store_id,))
                srow = cursor.fetchone()
                user_store_name = srow[0] if srow else ''
            except Exception:
                user_store_name = ''
            where_conditions.append('(CAST(store_id AS TEXT) = CAST(? AS TEXT) OR store_id = ?)')
            params.extend([user_store_id, user_store_name])
        
        # 如果有搜尋條件，添加搜尋過濾
        if search:
            where_conditions.append('(member_name LIKE ? OR member_id LIKE ?)')
            params.extend([f"%{search}%", f"%{search}%"])
        
        # 如果有狀態過濾，添加狀態過濾
        if status_filter:
            where_conditions.append('status = ?')
            params.append(status_filter)
        
        # 構建完整的查詢
        query = "SELECT * FROM members m"
        if where_conditions:
            # 將條件中的欄位名加上 m. 前綴
            prefixed = []
            for cond in where_conditions:
                prefixed.append(cond.replace('store_id', 'm.store_id').replace('member_name', 'm.member_name').replace('member_id', 'm.member_id').replace('id_number', 'm.id_number').replace('status =', 'm.status =').replace('follow_staff', 'm.follow_staff'))
            query += " WHERE " + " AND ".join(prefixed)
        # 若有 only-own，依 follow_staff 限制只看自己的會員（兼容 staff_id / staff_code / staff_name）
        only_own, staff_id, staff_code, staff_name = user_has_own_scope(user_id)
        if only_own:
            conds = []
            # 即使三者皆空，也不要阻擋；只在有值時加條件
            if staff_id is not None and staff_id != '':
                conds.append('CAST(m.follow_staff AS TEXT) = CAST(? AS TEXT)')
                params.append(staff_id)
            if staff_code:
                conds.append('CAST(m.follow_staff AS TEXT) = CAST(? AS TEXT)')
                params.append(staff_code)
                conds.append('m.follow_staff LIKE ?')
                params.append(f'%{staff_code}%')
            if staff_name:
                conds.append('m.follow_staff LIKE ?')
                params.append(f'%{staff_name}%')
            if conds:
                query += (" WHERE " if 'WHERE' not in query else " AND ") + '(' + ' OR '.join(conds) + ')'
        query += " ORDER BY m.total_amount DESC LIMIT ? OFFSET ?"
        params.extend([per_page, offset])
        
        try:
            print('[DEBUG][/members] SQL =', query)
            print('[DEBUG][/members] params =', params)
        except Exception:
            pass
        cursor.execute(query, params)
        results = cursor.fetchall()
        members_data = [dict(row) for row in results]
        # 補齊最後消費日期（若 members 表未填）
        for m in members_data:
            if not m.get('last_purchase_date') and m.get('last_purchase_date_from_billing'):
                m['last_purchase_date'] = m['last_purchase_date_from_billing']
        try:
            print('[DEBUG][/members] fetched =', len(members_data))
        except Exception:
            pass
        
        # 獲取總記錄數
        count_query = "SELECT COUNT(*) FROM members"
        count_params = []
        
        if where_conditions:
            count_query += " WHERE " + " AND ".join(where_conditions)
            count_params = params[:-2]  # 移除 LIMIT 和 OFFSET 參數
        
        cursor.execute(count_query, count_params)
        total_records = cursor.fetchone()[0]
        
        total_pages = (total_records + per_page - 1) // per_page
        
        # 獲取統計資料（只統計用戶有權限的分店）
        if not is_admin and user_store_id:
            cursor.execute("SELECT COUNT(*) FROM members WHERE store_id = ?", (user_store_id,))
            total_members = cursor.fetchone()[0]
            
            cursor.execute("SELECT COUNT(*) FROM members WHERE status = '活躍' AND store_id = ?", (user_store_id,))
            active_members = cursor.fetchone()[0]
            
            cursor.execute("SELECT SUM(total_amount), AVG(total_amount) FROM members WHERE store_id = ?", (user_store_id,))
            result = cursor.fetchone()
            total_amount = result[0] or 0
            avg_amount = result[1] or 0
        else:
            cursor.execute("SELECT COUNT(*) FROM members")
            total_members = cursor.fetchone()[0]
            
            cursor.execute("SELECT COUNT(*) FROM members WHERE status = '活躍'")
            active_members = cursor.fetchone()[0]
            
            cursor.execute("SELECT SUM(total_amount), AVG(total_amount) FROM members")
            result = cursor.fetchone()
            total_amount = result[0] or 0
            avg_amount = result[1] or 0
        
        conn.close()
        
        stats = {
            'total_members': total_members,
            'active_members': active_members,
            'total_amount': total_amount,
            'avg_amount': avg_amount
        }
        
    except Exception as e:
        print(f"資料庫錯誤: {e}")
        members_data = []
        total_pages = 0
        total_records = 0
        stats = {'total_members': 0, 'active_members': 0, 'total_amount': 0, 'avg_amount': 0}
    
    return render_template('members.html', 
                         members=members_data,
                         current_page=page,
                         total_pages=total_pages,
                         total_records=total_records,
                         search=search,
                         status_filter=status_filter,
                         stats=stats)

@app.route('/member_packages/<member_id>')
@login_required
def member_packages(member_id):
    """會員套票管理頁面"""
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'member_package', f'訪問會員套票頁面，會員ID: {member_id}')
    
    try:
        # 檢查用戶權限和商店過濾
        user_id = session.get('user_id')
        if not user_id:
            return redirect('/login')
        
        # 檢查是否為超級管理員
        is_admin = is_super_admin(user_id)
        user_store_id = None if is_admin else get_user_store_id(user_id)
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 查詢會員基本資料
        cursor.execute("SELECT * FROM members WHERE member_id = ?", (member_id,))
        member = cursor.fetchone()
        
        if not member:
            conn.close()
            return "會員不存在", 404
        
        # 檢查權限：非超級管理員只能查看自己分店的會員
        if not is_admin and user_store_id:
            # 兼容舊資料：members.store_id 可能存放文字「分店名」而非數字ID
            try:
                cursor.execute('SELECT store_name FROM stores WHERE id=?', (user_store_id,))
                srow = cursor.fetchone()
                user_store_name = srow[0] if srow else ''
            except Exception:
                user_store_name = ''
            
            if str(member['store_id']) not in [str(user_store_id), user_store_name]:
                conn.close()
                return "無權限查看此會員資料", 403
        
        # 查詢會員的套票記錄
        cursor.execute("""
            SELECT mp.*, pt.package_name, pt.total_times, pt.price
            FROM member_packages mp
            LEFT JOIN package_types pt ON mp.package_type_id = pt.id
            WHERE mp.member_id = ?
            ORDER BY mp.purchase_date DESC
        """, (member_id,))
        packages = cursor.fetchall()
        
        # 查詢可用的套票類型
        cursor.execute("SELECT * FROM package_types WHERE status = '啟用' ORDER BY package_name")
        package_types = cursor.fetchall()
        
        conn.close()
        
        return render_template('member_packages.html', 
                             member=dict(member),
                             packages=[dict(pkg) for pkg in packages],
                             package_types=[dict(pt) for pt in package_types])
        
    except Exception as e:
        print(f"會員套票頁面錯誤: {e}")
        return "系統錯誤", 500

@app.route('/api/members')
@login_required
def api_members():
    """API：獲取會員列表"""
    try:
        # 搜尋參數（全庫搜尋，無分店限制）
        search_id_type = request.args.get('search_id_type', '').strip()
        search_id_number = request.args.get('search_id_number', '').strip()
        member_id = request.args.get('member_id', '').strip()
        name_zh = request.args.get('name_zh', '').strip()
        name_en = request.args.get('name_en', '').strip()
        id_number = request.args.get('id_number', '').strip()
        phone = request.args.get('phone', '').strip()
        status = request.args.get('status', '').strip()

        # 忽略前端預設文字，避免誤加過濾導致 0 筆
        if search_id_type in ['全部', '請選擇', 'all', 'ALL', '']:  # 設為無過濾
            search_id_type = ''
        if status in ['全部', 'all', 'ALL', '全部狀態', '全部状态']:
            status = ''
        include_all = request.args.get('include_all', '').strip() in ('1', 'true', 'True')
        if 'user_id' in session:
            log_operation(session['user_id'], 'view', 'member', f'查詢會員列表')
        
        # 檢查用戶權限和商店過濾
        user_id = session.get('user_id')
        if not user_id:
            return jsonify({'members': [], 'total': 0, 'error': '未登入'}), 401
        
        # 檢查是否為超級管理員
        is_admin = is_super_admin(user_id)
        user_store_id = None if is_admin else get_user_store_id(user_id)
        # 非超管但未配置分店：直接禁止
        if not is_admin and not user_store_id:
            return jsonify({'members': [], 'total': 0, 'error': '帳號未分配分店，請先在用戶管理設定分店'}), 403
        
        # 使用統一的過濾邏輯
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # 帶出最近一次消費日期（以 member_id 或 id_number 關聯；TRIM 去空白）
        sql = (
            'SELECT m.*, '
            '(SELECT MAX(b.bill_date) FROM billing b '
            ' WHERE (TRIM(CAST(b.member_id AS TEXT)) = TRIM(CAST(m.member_id AS TEXT)) '
            "        OR (m.id_number IS NOT NULL AND m.id_number <> '' AND b.id_number = m.id_number))) "
            ' AS last_purchase_date_from_billing '
            'FROM members m'
        )
        params = []
        where_conditions = []

        # 永遠按使用者分店限制非超管的視圖（不再因搜尋條件放寬）
        if not is_admin and user_store_id:
            try:
                cursor.execute('SELECT store_name FROM stores WHERE id=?', (user_store_id,))
                srow = cursor.fetchone()
                user_store_name = srow[0] if srow else ''
            except Exception:
                user_store_name = ''
            where_conditions.append('(CAST(m.store_id AS TEXT) = CAST(? AS TEXT) OR m.store_id = ?)')
            params.extend([user_store_id, user_store_name])

        if search_id_type:
            where_conditions.append('m.id_type = ?')
            params.append(search_id_type)
        if search_id_number:
            where_conditions.append('m.id_number = ?')
            params.append(search_id_number)
        if member_id:
            where_conditions.append('m.member_id LIKE ?')
            params.append(f'%{member_id}%')
        if name_zh:
            where_conditions.append('m.member_name LIKE ?')
            params.append(f'%{name_zh}%')
        if name_en:
            where_conditions.append('m.name_en LIKE ?')
            params.append(f'%{name_en}%')
        if id_number:
            where_conditions.append('m.id_number LIKE ?')
            params.append(f'%{id_number}%')
        if phone:
            where_conditions.append('(m.phone LIKE ? OR m.other_phone LIKE ?)')
            params.extend([f'%{phone}%', f'%{phone}%'])
        if status:
            where_conditions.append('m.status = ?')
            params.append(status)

        # own 限制：跟進員工 = 用戶 staff_id
        only_own, staff_id, staff_code, staff_name = user_has_own_scope(user_id)
        if only_own and (staff_id or staff_code or staff_name):
            conds = []
            # 兼容 follow_staff 可能存 staff_id 或 staff_code 或 "EMP006 Sales1" 字樣
            if staff_id is not None and staff_id != '':
                conds.append('CAST(m.follow_staff AS TEXT) = CAST(? AS TEXT)')
                params.append(staff_id)
            if staff_code:
                conds.append('CAST(m.follow_staff AS TEXT) = CAST(? AS TEXT)')
                params.append(staff_code)
                conds.append('m.follow_staff LIKE ?')
                params.append(f'%{staff_code}%')
            if staff_name:
                conds.append('m.follow_staff LIKE ?')
                params.append(f'%{staff_name}%')
            # 若以上條件皆無，保底使用員工名稱或代號的前綴匹配
            if conds:
                where_conditions.append('(' + ' OR '.join(conds) + ')')
        if where_conditions:
            sql += ' WHERE ' + ' AND '.join(where_conditions)
        sql += ' ORDER BY m.total_amount DESC'

        try:
            print('[DEBUG][api_members] only_own, staff_id, staff_code, staff_name =', only_own, staff_id, staff_code, staff_name)
            print('[DEBUG][api_members] SQL =', sql)
            print('[DEBUG][api_members] params =', params)
        except Exception:
            pass

        cursor.execute(sql, params)
        results = cursor.fetchall()
        members_data = [dict(row) for row in results]
        # 補齊最後消費日期（若 members 表未填）
        for m in members_data:
            if (not m.get('last_purchase_date') or str(m.get('last_purchase_date')).strip() == '') and m.get('last_purchase_date_from_billing'):
                m['last_purchase_date'] = m['last_purchase_date_from_billing']
        conn.close()
        return jsonify({'members': members_data, 'total': len(members_data)})
    except Exception as e:
        print(f"資料庫錯誤: {e}")
        return jsonify({'members': [], 'total': 0})

@app.route('/billing')
@login_required
def billing():
    """開單管理頁面"""
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'billing', '訪問開單管理頁面')
    return render_template('billing.html')

@app.route('/sales_report')
@login_required
def sales_report():
    """銷售報表頁面（限超級管理員）"""
    user_id = session.get('user_id')
    if not user_id or not is_super_admin(user_id):
        return redirect(url_for('index'))
    log_operation(user_id, 'view', 'report', '訪問銷售報表頁面')
    return render_template('sales_report.html')

@app.route('/inventory')
@login_required
def inventory():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'inventory', '訪問庫存管理頁面')
    return render_template('inventory.html')

@app.route('/packages')
@login_required
def packages():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'package', '訪問套票管理頁面')
    return render_template('packages.html')

@app.route('/account_management')
@login_required
def account_management():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'account', '訪問帳戶管理頁面')
    return render_template('account_management.html')

@app.route('/service_management')
@login_required
def service_management():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'service', '訪問服務資料頁面')
    return render_template('service_management.html')

@app.route('/products')
@login_required
def products():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'product', '訪問產品資料頁面')
    return render_template('products.html')

@app.route('/sms_marketing')
@login_required
def sms_marketing():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'sms', '訪問簡訊行銷頁面')
    return render_template('sms_marketing.html')

@app.route('/accounting')
@login_required
def accounting():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'accounting', '訪問會計管理頁面')
    return render_template('accounting.html')

@app.route('/voucher_management')
@login_required
def voucher_management():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'voucher', '訪問憑證管理頁面')
    return render_template('voucher_management.html')

@app.route('/payments')
@login_required
def payments():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'payment', '訪問付款管理頁面')
    return render_template('payments.html')

@app.route('/invoices')
@login_required
def invoices():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'invoice', '訪問發票管理頁面')
    return render_template('invoices.html')

@app.route('/tracking')
@login_required
def tracking():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'tracking', '訪問追蹤管理頁面')
    return render_template('tracking.html')



@app.route('/store_management')
@login_required
def store_management():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'store', '訪問分店資料頁面')
    
    user_id = session.get('user_id')
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    # 查詢用戶 store_id
    cursor.execute('SELECT store_id FROM users WHERE id=?', (user_id,))
    row = cursor.fetchone()
    store_id = row['store_id'] if row else None

    if store_id:
        cursor.execute('SELECT * FROM stores WHERE id=? ORDER BY id DESC', (store_id,))
    else:
        cursor.execute('SELECT * FROM stores ORDER BY id DESC')
    stores = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return render_template('store_management.html', stores=stores)

@app.route('/rooms')
@login_required
def rooms():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'room', '訪問房間資料頁面')
    return render_template('rooms.html')

@app.route('/api/rooms', methods=['GET', 'POST'])
@login_required
def api_rooms():
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=20)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        if request.method == 'GET':
            if 'user_id' in session:
                log_operation(session['user_id'], 'view', 'rooms', '查詢房間列表')
            
            # 檢查用戶權限和商店過濾
            user_id = session.get('user_id')
            if not user_id:
                return jsonify({'success': False, 'data': [], 'error': '未登入'}), 401
            
            # 檢查是否為超級管理員
            is_admin = is_super_admin(user_id)
            user_store_id = None if is_admin else get_user_store_id(user_id)
            
            # 取得查詢參數
            store_id = request.args.get('store_id', '').strip()
            
            # 組裝 SQL 條件
            sql = '''
                SELECT r.*, s.store_name
                FROM rooms r 
                LEFT JOIN stores s ON r.store_id = s.id 
            '''
            where = []
            params = []
            
            # 如果不是超級管理員，添加商店過濾
            if not is_admin and user_store_id:
                where.append('r.store_id = ?')
                params.append(user_store_id)
            
            if store_id:
                where.append('r.store_id = ?')
                params.append(store_id)
            
            if where:
                sql += ' WHERE ' + ' AND '.join(where)
            sql += ' ORDER BY r.created_at DESC, r.id DESC'
            
            cursor.execute(sql, params)
            rows = cursor.fetchall()
            data = [dict(row) for row in rows]
            return jsonify({'success': True, 'data': data})
        
        elif request.method == 'POST':
            data = request.get_json()
            
            # 檢查用戶權限和自動設置商店ID
            user_id = session.get('user_id')
            if not user_id:
                return jsonify({'success': False, 'error': '未登入'}), 401
            
            # 檢查是否為超級管理員
            is_admin = is_super_admin(user_id)
            user_store_id = None if is_admin else get_user_store_id(user_id)
            
            # 如果用戶有對應的商店，自動設置store_id
            if user_store_id and not data.get('store_id'):
                data['store_id'] = user_store_id
            
            room_name = data.get('room_name', '').strip()
            status = data.get('status', '可用').strip()
            store_id = data.get('store_id')
            
            if not room_name or not store_id:
                return jsonify({'success': False, 'error': '房間名稱與分店為必填'}), 400
            
            try:
                cursor.execute('''
                    INSERT INTO rooms (room_name, status, store_id, created_at, updated_at)
                    VALUES (?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                ''', (room_name, status, store_id))
                conn.commit()
                
                if 'user_id' in session:
                    log_operation(session['user_id'], 'create', 'rooms', f'新增房間: {room_name}')
                return jsonify({'success': True})
            except Exception as e:
                conn.rollback()
                return jsonify({'success': False, 'error': str(e)}), 500
    
    except Exception as e:
        if conn:
            conn.rollback()
        print(f"Rooms API error: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    
    finally:
        if conn:
            conn.close()

@app.route('/api/billing/items_import', methods=['POST'])
@login_required
def api_import_billing_items():
    """API：匯入發票項目報表（含項目但無付款方式）

    行為：
    - 若發票編號已存在：將 CSV 行中的項目追加到該發票的 items_data（JSON）
      並以 items_data 的小計總和回填/更新 total_amount（不覆蓋既有付款資料）
    - 若發票編號不存在：建立新的發票記錄（僅含基本訊息與 items_data）
    """
    import csv
    import io
    import json
    import re
    from datetime import datetime

    try:
        if 'csvFile' not in request.files:
            return jsonify({'success': False, 'error': '未找到CSV檔案'}), 400

        file = request.files['csvFile']
        if file.filename == '':
            return jsonify({'success': False, 'error': '未選擇檔案'}), 400
        if not file.filename.lower().endswith('.csv'):
            return jsonify({'success': False, 'error': '請上傳CSV格式檔案'}), 400

        stream = io.StringIO(file.stream.read().decode('UTF8'), newline=None)
        csv_reader = csv.reader(stream)

        # 權限與分店
        user_id = session.get('user_id')
        is_admin = is_super_admin(user_id)
        user_store_id = None if is_admin else get_user_store_id(user_id)

        # ⚡ 增加超时时间到5分钟，避免大文件导入超时
        conn = sqlite3.connect(DATABASE_PATH, timeout=300)
        cursor = conn.cursor()
        
        # ⚡ 优化数据库性能
        cursor.execute('PRAGMA synchronous = OFF')  # 临时关闭同步，提高写入速度
        cursor.execute('PRAGMA journal_mode = MEMORY')  # 使用内存日志
        cursor.execute('PRAGMA cache_size = 10000')  # 增加缓存大小
        cursor.execute('PRAGMA temp_store = MEMORY')  # 临时表使用内存

        success_count = 0
        error_count = 0
        total_count = 0
        errors = []
        batch_size = 500  # 增加批量大小到500条
        batch_count = 0
        
        # ⚡ 記錄開始時間
        import time
        start_time = time.time()
        print(f"🚀 開始CSV匯入優化處理...")
        
        # ⚡ 預加載緩存數據，避免重複查詢
        print("🔄 預加載緩存數據...")
        
        # 預加載所有分店數據
        cursor.execute('SELECT id, store_name FROM stores')
        store_cache = {row[1]: row[0] for row in cursor.fetchall()}
        print(f"✅ 已緩存 {len(store_cache)} 個分店")
        
        # 預加載所有套票類型數據
        cursor.execute('SELECT id, package_name, package_price, original_price FROM package_types')
        package_cache = {}
        for row in cursor.fetchall():
            package_cache[row[1]] = {
                'id': row[0], 
                'package_price': row[2], 
                'original_price': row[3]
            }
        print(f"✅ 已緩存 {len(package_cache)} 個套票類型")
        
        # 預加載現有發票數據
        cursor.execute('SELECT bill_number, id, items_data, total_amount FROM billing')
        existing_bills = {row[0]: {'id': row[1], 'items_data': row[2], 'total_amount': row[3]} for row in cursor.fetchall()}
        print(f"✅ 已緩存 {len(existing_bills)} 個現有發票")
        
        # 預加載會員套票數據
        cursor.execute('SELECT member_id, package_type_id, id, remaining_services FROM member_packages WHERE status = "有效" AND remaining_services > 0')
        member_packages_cache = {}
        for row in cursor.fetchall():
            key = f"{row[0]}_{row[1]}"
            if key not in member_packages_cache:
                member_packages_cache[key] = []
            member_packages_cache[key].append({'id': row[2], 'remaining': row[3]})
        print(f"✅ 已緩存 {len(member_packages_cache)} 個會員套票")

        # 讀取首行，判斷是否標題
        header = None
        try:
            first_row = next(csv_reader)
            def norm(s):
                return re.sub(r'\s+', '', (s or '').strip().lower())
            header_map = {norm(col): idx for idx, col in enumerate(first_row)}
            if any(key in header_map for key in ['單據編號', '發票編號', 'billnumber']):
                header = header_map
            else:
                # 非標題，回到開頭重讀
                stream.seek(0)
                csv_reader = csv.reader(stream)
        except StopIteration:
            return jsonify({'success': False, 'error': 'CSV檔案為空'}), 400
        
        # 日期標準化：統一為 YYYY-MM-DD；解析失敗返回 None
        def normalize_date(value):
            try:
                s = str(value or '').strip()
                if not s:
                    return None
                # 清理全形空白與不可見字元
                for ch in ['\u3000', '\xa0', '\u200b', '\u200c', '\u200d']:
                    s = s.replace(ch, '')
                s = s.strip()
                # 純數字 8 碼：YYYYMMDD
                if re.fullmatch(r'\d{8}', s):
                    return f"{s[0:4]}-{s[4:6]}-{s[6:8]}"
                # 統一分隔符
                s2 = s.replace('.', '-').replace('/', '-')
                parts = s2.split('-')
                if len(parts) == 3:
                    # 年在前
                    if len(parts[0]) == 4:
                        y, m, d = parts[0], parts[1], parts[2]
                        return f"{y}-{m.zfill(2)}-{d.zfill(2)}"
                    # 月/日/年
                    if len(parts[2]) == 4:
                        m, d, y = parts[0], parts[1], parts[2]
                        return f"{y}-{m.zfill(2)}-{d.zfill(2)}"
                # 兜底嘗試
                for fmt in ['%Y-%m-%d', '%Y/%m/%d', '%Y.%m.%d', '%m/%d/%Y', '%m-%d-%Y']:
                    try:
                        return datetime.strptime(s, fmt).strftime('%Y-%m-%d')
                    except Exception:
                        pass
                return None
            except Exception:
                return None

        # 輔助取值
        def get_val(row, keys_or_idx, default=''):
            if header:
                for key in keys_or_idx if isinstance(keys_or_idx, (list, tuple)) else [keys_or_idx]:
                    k = re.sub(r'\s+', '', str(key).lower())
                    if k in header:
                        idx = header[k]
                        if idx < len(row):
                            return (row[idx] or '').strip()
                return default
            else:
                # 以預設索引推斷：
                # 0:單據日期 1:單據編號 2:分店 3:會員編號 4:會員名稱 5:類別 6:項目名稱 7:到期日 8:數量/值 9:金額 10:轉套票 11:小計
                idx_map = {
                    'bill_date': 0, 'bill_number': 1, 'store_name': 2, 'member_id': 3, 'member_name': 4,
                    'category': 5, 'item_name': 6, 'due_date': 7, 'quantity': 8, 'amount': 9, 'package_transfer': 10, 'subtotal': 11,
                }
                key = keys_or_idx if isinstance(keys_or_idx, str) else keys_or_idx[0]
                if key in idx_map and idx_map[key] < len(row):
                    return (row[idx_map[key]] or '').strip()
                return default

        # 姓名分離
        def split_name(member_name):
            if not member_name:
                return None, None, ''
            member_name = (member_name or '').replace('\u3000', ' ').replace('\xa0', ' ').replace('\u200b', '').replace('\u200c', '').replace('\u200d', '')
            member_name = re.sub(r'\s+', ' ', member_name).strip()
            customer_name_zh = None
            name_en = None
            chinese_start = -1
            for i, ch in enumerate(member_name):
                if '\u4e00' <= ch <= '\u9fff':
                    chinese_start = i
                    break
            if chinese_start > 0:
                en = member_name[:chinese_start].strip()
                zh_part = member_name[chinese_start:].strip()
                chinese_end = -1
                for i, ch in enumerate(zh_part):
                    if '\u4e00' <= ch <= '\u9fff':
                        chinese_end = i
                    else:
                        break
                if chinese_end >= 0:
                    pure_zh = zh_part[:chinese_end + 1].strip()
                    extra_en = zh_part[chinese_end + 1:].strip()
                    if en:
                        name_en = en
                    if extra_en:
                        name_en = (name_en + ' ' + extra_en).strip() if name_en else extra_en
                    if pure_zh:
                        customer_name_zh = pure_zh
                else:
                    if en:
                        name_en = en
                    if zh_part:
                        customer_name_zh = zh_part
            elif chinese_start == 0:
                zh_end = -1
                for i, ch in enumerate(member_name):
                    if '\u4e00' <= ch <= '\u9fff':
                        zh_end = i
                    else:
                        break
                if zh_end >= 0 and zh_end < len(member_name) - 1:
                    zh = member_name[:zh_end + 1].strip()
                    en = member_name[zh_end + 1:].strip()
                    if zh:
                        customer_name_zh = zh
                    if en:
                        name_en = en
                else:
                    customer_name_zh = member_name.strip()
            else:
                name_en = member_name.strip()
            final_name = customer_name_zh or name_en or member_name
            return name_en, customer_name_zh, final_name

        # 主循環
        for row_num, row in enumerate(csv_reader, start=2):
            if not row:
                continue
            total_count += 1
            try:
                bill_number = get_val(row, ['單據編號', '發票編號', 'billnumber']) or get_val(row, 'bill_number')
                if not bill_number:
                    error_count += 1
                    errors.append({'row': row_num, 'message': '單據編號不能為空'})
                    continue

                bill_date = get_val(row, ['單據日期', '發票日期', 'billdate']) or get_val(row, 'bill_date')
                store_name = get_val(row, ['購買分店', '付款分店', '分店', 'storename']) or get_val(row, 'store_name')
                member_id = get_val(row, ['會員編號', 'memberid']) or get_val(row, 'member_id')
                member_name = get_val(row, ['會員名稱', '客戶名稱', 'membername', 'customername']) or get_val(row, 'member_name')
                category = get_val(row, ['項目分類', '類別', 'category']) or get_val(row, 'category')
                item_name = get_val(row, ['項目名稱', 'itemname', '項目']) or get_val(row, 'item_name')
                due_date = get_val(row, ['到期日', 'duedate']) or get_val(row, 'due_date')
                quantity = get_val(row, ['數量', '數量／值', '數量/值', 'quantity', 'value']) or get_val(row, 'quantity')
                amount = get_val(row, ['單價', '金額', 'amount', 'price']) or get_val(row, 'amount')
                discount = get_val(row, ['折扣', 'discount']) or get_val(row, 'discount_amount')  # 项目折扣字段
                total_discount = get_val(row, ['總折扣', 'total_discount', 'totaldiscount']) or get_val(row, 'total_discount')  # 總折扣字段
                transfer = get_val(row, ['轉套票', 'transfer']) or get_val(row, 'package_transfer')
                subtotal = get_val(row, ['項目金額', '小計', 'subtotal']) or get_val(row, 'subtotal')
                sales_name = get_val(row, ['Sales Name', 'sales name', '銷售', 'sales', 'source']) or get_val(row, 'sales_name')  # ✅ CSV导入时Sales Name对应source（referrer字段）

                # 日期格式處理（必須成功解析，否則跳過該列）
                bill_date_norm = normalize_date(bill_date)
                if not bill_date_norm:
                    error_count += 1
                    errors.append({'row': row_num, 'bill_number': bill_number, 'message': '單據日期解析失敗'})
                    continue

                # 數值轉換
                def to_float(x):
                    try:
                        x = (x or '').strip()
                        x = x.replace('$', '').replace(',', '').replace('HKD', '').replace('HK$', '').replace('元', '')
                        negative = False
                        if x.startswith('(') and x.endswith(')'):
                            negative = True
                            x = x[1:-1]
                        x = x.strip()
                        val = float(x) if x else 0.0
                        return -val if negative else val
                    except Exception:
                        return 0.0
                qty_f = to_float(quantity)
                amount_f = to_float(amount)
                discount_f = to_float(discount)  # 处理项目折扣
                total_discount_f = to_float(total_discount)  # 处理總折扣
                
                # 修复：单价减去折扣等于小计（不乘以数量）
                # 计算逻辑：单价 - 项目折扣 = 小计
                subtotal_f = amount_f - discount_f
                print(f"💰 项目金额计算: 单价({amount_f}) - 折扣({discount_f}) = 小计({subtotal_f})")
                
                # 如果CSV中有小计字段，验证其正确性
                if subtotal:
                    csv_subtotal = to_float(subtotal)
                    if abs(csv_subtotal - subtotal_f) > 0.01:  # 如果CSV小计与计算不符，使用计算值
                        print(f"⚠️ CSV小计({csv_subtotal})与计算值({subtotal_f})不符，使用计算值")
                    else:
                        print(f"✅ CSV小计与计算值一致: ${subtotal_f}")
                
                # 确保小计不为负数
                if subtotal_f < 0:
                    print(f"⚠️ 小计为负数({subtotal_f})，调整为0")
                    subtotal_f = 0
                
                print(f"💰 總折扣: ${total_discount_f}")

                # 店鋪 - 使用緩存
                store_id = store_cache.get(store_name) if store_name else None
                if not store_id:
                    store_id = user_store_id

                # 姓名拆分與回退
                name_en, name_zh, name_final = split_name(member_name)

                # 轉套票金額處理
                transfer_f = to_float(transfer) if transfer else 0.0
                
                # 計算實際支付金額 (pay)：小計 - 轉套票
                # 如果轉套票 > 0，說明用套票支付了部分，pay = subtotal - transfer
                # 如果轉套票 = 0，說明全額支付，pay = subtotal
                pay_f = subtotal_f - transfer_f
                
                # 構造項目 - 修復字段混淆問題
                item = {
                    'category': category or '',
                    'name': item_name or '',
                    'price': amount_f,  # 單價
                    'amount': amount_f,  # 修復：amount字段現在是基礎金額（單價），不需要再乘以qty
                    'qty': qty_f,  # 數量
                    'discount': discount_f,  # 折扣
                    'pay': pay_f,  # 實際支付金額
                    'transfer': transfer_f,  # 轉套票金額
                    'subtotal': subtotal_f,  # 項目小計（重要：用於顯示）
                    'expiry': due_date or '',  # 到期日
                }
                
                # 如果是套票类型，智能判断是购买还是消费
                if category and '套票' in str(category):
                    print(f"🔍 检测到套票项目: 类别={category}, 名称={item_name}, 金额={subtotal_f}")
                    
                    # 查找匹配的套票类型 - 使用緩存
                    package_type_data = package_cache.get(item_name)
                    
                    if package_type_data:
                        package_type_id = package_type_data['id']
                        package_price = package_type_data['package_price']
                        original_price = package_type_data['original_price']
                        print(f"✅ 找到套票类型ID: {package_type_id}, 套票价格: {package_price}")
                        
                        # 智能判断：根据原始金额和折扣来判断
                        # 如果原始金额大于0且有折扣，说明是套票购买（折扣后可能为0）
                        # 如果原始金额为0或很小，说明是套票消费
                        original_amount = amount_f  # 修复：使用单价而不是单价×数量
                        has_original_price = original_amount > 0
                        has_discount = discount_f > 0
                        
                        is_consumption = (original_amount == 0 or original_amount < 10)  # 原始金额很小说明是消费
                        is_purchase = has_original_price or (has_original_price and has_discount)  # 有原始价格说明是购买
                        
                        print(f"🔍 套票判断: 原始金额={original_amount}, 折扣={discount_f}, 最终金额={subtotal_f}")
                        print(f"🔍 判断结果: 套票消费={is_consumption}, 套票购买={is_purchase}")
                        
                        if is_consumption and member_id:
                            # 套票消费：使用緩存查找会员的该套票
                            cache_key = f"{member_id}_{package_type_id}"
                            member_packages = member_packages_cache.get(cache_key, [])
                            
                            if member_packages:
                                # 取最新的套票
                                member_package = member_packages[0]
                                package_id = member_package['id']
                                remaining = member_package['remaining']
                                print(f"✅ 找到会员套票ID: {package_id}, 剩余次数: {remaining}")
                                
                                # 设置套票消费相关字段，但保持原始金额和折扣数据
                                item['is_package_consumption'] = True
                                item['package_id'] = package_id
                                item['package_name'] = item_name
                                # 套票消费时保持原始金额和折扣，不修改为0
                                print(f"🔧 套票消费保持原始数据: 金额={amount_f}, 折扣={discount_f}, 小计={subtotal_f}")
                                
                                print(f"🔧 已设置套票消费标识: package_id={package_id}")
                            else:
                                # 会员没有有效套票，但仍然标记为套票消费（可能是数据错误或需要先购买）
                                print(f"⚠️ 会员 {member_id} 没有有效的套票: {item_name}，但仍标记为套票类别")
                                item['category'] = '套票消費'  # 强制设置类别
                        elif is_purchase:
                            # 套票购买：标记为购买套票
                            print(f"✅ 识别为套票购买: {item_name}, 金额: {subtotal_f}")
                            item['category'] = '購買套票'
                            item['packageCode'] = str(package_type_id)
                            item['mode'] = '購買套票'
                        
                    else:
                        print(f"⚠️ 未找到套票类型: {item_name}，尝试模糊匹配...")
                        # 尝试模糊匹配套票名称
                        cursor.execute('SELECT id, package_name, package_price FROM package_types WHERE package_name LIKE ?', (f'%{item_name}%',))
                        fuzzy_packages = cursor.fetchall()
                        if fuzzy_packages:
                            print(f"🔍 找到 {len(fuzzy_packages)} 个类似套票:")
                            for pkg in fuzzy_packages:
                                print(f"  - ID: {pkg[0]}, 名称: {pkg[1]}, 价格: {pkg[2]}")
                        else:
                            print(f"❌ 完全找不到套票: {item_name}")

                # 查現有發票 - 使用緩存
                existing_data = existing_bills.get(bill_number)
                existing = None
                if existing_data:
                    existing = (existing_data['id'], existing_data['items_data'], existing_data['total_amount'])

                now = datetime.now()
                if existing:
                    bill_id, items_json, total_amount_existing = existing
                    items = []
                    if items_json:
                        try:
                            items = json.loads(items_json)
                        except Exception:
                            items = []
                    items.append(item)
                    new_total = sum(i.get('subtotal') or 0 for i in items)
                    
                    # 智能判断付款状态（更新现有发票时）
                    current_status = '待付款'  # 默认状态
                    
                    # 检查是否为套票或已付款情况
                    if category and '套票' in str(category):
                        # 套票类型：如果应付金额为0或等于单价，标记为已付款
                        if subtotal_f == 0 or subtotal_f == amount_f:
                            current_status = '已付款'
                    else:
                        # 非套票类型：如果应付金额等于单价，说明已付款
                        if subtotal_f > 0 and subtotal_f == amount_f:
                            current_status = '已付款'
                    
                    print(f"🔍 更新发票状态判断 - 编号: {bill_number}, 类别: {category}, 单价: {amount_f}, 应付: {subtotal_f}, 状态: {current_status}")
                    
                    # 为已付款发票创建付款记录
                    payments_data = None
                    if current_status == '已付款':
                        payments_data = [{
                            'date': bill_date_norm,
                            'method': '現金',
                            'amount': new_total if new_total else total_amount_existing,
                            'notes': '從項目報表匯入 - 已付款'
                        }]
                        print(f"💰 更新付款记录: {bill_number}, 金额: ${new_total}, 方式: 現金")
                    
                    # 修复：总金额应该是项目小计总和，不需要再减去總折扣
                    # 總折扣已经在每个项目的小计中体现了（单价-折扣=小计）
                    final_total = new_total if new_total else total_amount_existing
                    print(f"💰 更新最终金额计算: 项目小计总和 = {final_total}")
                    
                    # ✅ 如果CSV中有Sales Name，更新referrer字段（source，一张单只有一个）
                    referrer_update = ''
                    if sales_name:
                        referrer_update = ', referrer = ?'
                    
                    cursor.execute(f'''
                        UPDATE billing SET items_data = ?, total_amount = ?, status = ?, payment_method = ?, payments_data = ?, notes = ?, total_discount = ?, updated_at = ?{referrer_update}
                        WHERE id = ?
                    ''', (
                        json.dumps(items, ensure_ascii=False), 
                        final_total,  # 使用最终金额（扣除總折扣后）
                        current_status,
                        '現金' if current_status == '已付款' else None,
                        json.dumps(payments_data) if payments_data else None,
                        '從項目報表匯入 - 已付款' if current_status == '已付款' else '從項目報表匯入',
                        total_discount_f,  # 添加總折扣字段
                        now, 
                        *([sales_name] if sales_name else []),  # ✅ 如果有Sales Name，添加到referrer字段
                        bill_id
                    ))
                    # 確保以CSV提供的單據日期覆蓋（避免預設為今天）
                    try:
                        cursor.execute('UPDATE billing SET bill_date = ? WHERE id = ?', (bill_date_norm, bill_id))
                    except Exception:
                        pass
                    success_count += 1
                else:
                    # 智能判断付款状态：如果应付金额等于单价，说明已付款
                    invoice_status = '待付款'  # 默认状态
                    
                    # 检查是否为套票或已付款情况
                    if category and '套票' in str(category):
                        # 套票类型：如果应付金额为0或等于单价，标记为已付款
                        if subtotal_f == 0 or subtotal_f == amount_f:
                            invoice_status = '已付款'
                    else:
                        # 非套票类型：如果应付金额等于单价，说明已付款
                        if subtotal_f > 0 and subtotal_f == amount_f:
                            invoice_status = '已付款'
                    
                    print(f"🔍 发票状态判断 - 编号: {bill_number}, 类别: {category}, 单价: {amount_f}, 应付: {subtotal_f}, 状态: {invoice_status}")
                    
                    # 为已付款发票创建付款记录
                    payments_data = None
                    if invoice_status == '已付款':
                        payments_data = [{
                            'date': bill_date_norm,
                            'method': '現金',
                            'amount': subtotal_f,
                            'notes': '從項目報表匯入 - 已付款'
                        }]
                        print(f"💰 创建付款记录: {bill_number}, 金额: ${subtotal_f}, 方式: 現金")
                    
                    # 计算最终应付金额：项目金额 - 總折扣
                    final_amount = subtotal_f - total_discount_f
                    if total_discount_f > 0:
                        print(f"💰 最终金额计算: {subtotal_f} - {total_discount_f} = {final_amount}")
                    
                    # 新增發票
                    cursor.execute('''
                        INSERT INTO billing (
                            bill_number, member_id, customer_name, name_en,
                            bill_date, store_id, status, created_at, updated_at,
                            total_amount, service_price, payment_method, notes,
                            payments_data, items_data, total_discount, referrer
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        bill_number,
                        member_id if member_id else None,
                        name_zh or name_final,
                        name_en,
                        bill_date_norm,
                        store_id,
                        invoice_status,
                        now,
                        now,
                        final_amount,  # 使用最终金额（扣除總折扣后）
                        amount_f,
                        '現金' if invoice_status == '已付款' else None,
                        '從項目報表匯入 - 已付款' if invoice_status == '已付款' else '從項目報表匯入',
                        json.dumps(payments_data) if payments_data else None,
                        json.dumps([item], ensure_ascii=False),
                        total_discount_f,  # 添加總折扣字段
                        sales_name if sales_name else None  # ✅ CSV导入时Sales Name对应source（referrer字段，一张单只有一个）
                    ))
                    success_count += 1
                
                # ⚡ 批量提交优化：每100条提交一次
                batch_count += 1
                if batch_count >= batch_size:
                    conn.commit()
                    batch_count = 0
                    progress = (total_count / max(total_count, 1)) * 100
                    print(f"✅ 已处理 {total_count} 条记录，成功 {success_count} 条，失败 {error_count} 条 (进度: {progress:.1f}%)")

            except Exception as e:
                error_count += 1
                errors.append({'row': row_num, 'message': f'處理錯誤: {str(e)}'})
                continue

        # 最終提交
        conn.commit()
        print(f"🎉 匯入完成！總計處理 {total_count} 條記錄，成功 {success_count} 條，失敗 {error_count} 條")
        
        # ⚠️ 已屏蔽：处理套票购买和消费记录（只处理本次导入的发票）
        # print(f"\n🎫 开始处理本次导入的套票购买和消费记录...")
        
        # ⚠️ 已屏蔽：自动计算套票的逻辑已禁用
        # 以下代码已被注释，不再自动创建或扣除套票记录
        """
        # 收集本次导入的包含套票的发票编号 - 優化：使用集合去重
        imported_package_bills = set()
        for row_num, row in enumerate(csv_reader, start=2):
            try:
                bill_number = get_val(row, ['單據編號', '發票編號', 'billnumber']) or get_val(row, 'bill_number')
                category = get_val(row, ['項目分類', '類別', 'category']) or get_val(row, 'category')
                
                if bill_number and category and '套票' in str(category):
                    imported_package_bills.add(bill_number)
            except:
                continue
        
        print(f"本次导入包含 {len(imported_package_bills)} 个套票发票")
        
        if not imported_package_bills:
            print("没有套票需要处理")
        else:
            # 只查找本次导入的套票发票
            placeholders = ','.join(['?' for _ in imported_package_bills])
            cursor.execute(f'''
                SELECT id, bill_number, member_id, bill_date, items_data
                FROM billing 
                WHERE bill_number IN ({placeholders})
                ORDER BY created_at DESC
            ''', imported_package_bills)
            
            package_invoices = cursor.fetchall()
            print(f"找到 {len(package_invoices)} 条套票发票需要处理")
            
            for pkg_invoice in package_invoices:
                invoice_id, bill_number, member_id_pkg, bill_date, items_data = pkg_invoice
                
                if not items_data or not member_id_pkg:
                    continue
                
                try:
                    items = json.loads(items_data)
                    
                    # 处理套票购买
                    for item in items:
                        category_str = item.get('category', '')
                        item_name = item.get('name', '')
                        package_code = item.get('packageCode') or item.get('package_code')
                        mode_str = item.get('mode', '')
                        subtotal = float(item.get('subtotal', 0))
                        
                        # 判断是否为套票购买（金额 >= 10）
                        is_purchase = (subtotal >= 10 and '套票' in str(category_str))
                        
                        if is_purchase:
                            print(f"  📦 处理套票购买: 发票={bill_number}, 会员={member_id_pkg}, 套票名称={item_name}, 金额={subtotal}")
                            
                            # 查找套票类型 - 使用緩存
                            pt = None
                            if item_name in package_cache:
                                pt_data = package_cache[item_name]
                                # 需要額外查詢value和validity_days
                                cursor.execute('SELECT value, validity_days FROM package_types WHERE id = ?', (pt_data['id'],))
                                value_days = cursor.fetchone()
                                if value_days:
                                    pt = (pt_data['id'], item_name, value_days[0], value_days[1])
                            
                            # 如果精确匹配失败，尝试模糊匹配
                            if not pt and item_name:
                                print(f"    🔍 精确匹配失败，尝试模糊匹配...")
                                cursor.execute('''
                                    SELECT id, package_name, value, validity_days
                                    FROM package_types
                                    WHERE package_name LIKE ? OR invoice_item_name LIKE ?
                                    ORDER BY id DESC
                                    LIMIT 1
                                ''', (f'%{item_name}%', f'%{item_name}%'))
                                pt = cursor.fetchone()
                                if pt:
                                    print(f"    ✅ 模糊匹配成功: {pt[1]}")
                            
                            if pt:
                                pt_id, pt_name, pt_value, pt_valid_days = pt
                                print(f"    ✅ 找到套票类型: ID={pt_id}, 名称={pt_name}, 次数={pt_value}, 有效期={pt_valid_days}天")
                                
                                # 检查是否已存在该套票记录
                                cursor.execute('''
                                    SELECT id FROM member_packages 
                                    WHERE member_id = ? AND package_type_id = ? AND notes LIKE ?
                                ''', (member_id_pkg, pt_id, f'%{bill_number}%'))
                                
                                existing_pkg = cursor.fetchone()
                                if not existing_pkg:
                                    # 创建套票记录
                                    qty = int(item.get('qty') or item.get('quantity') or 1)
                                    total_services = int(pt_value or 1) * max(qty, 1)
                                    purchase_date = bill_date
                                    expiry_date = None
                                    
                                    # 计算套票购买金额：使用原始金额（折扣前）
                                    # 優先使用amount字段（總金額），如果沒有則使用price * qty計算
                                    if 'amount' in item and item.get('amount') is not None:
                                        original_amount = safe_float(item.get('amount', 0))
                                    else:
                                        # 兼容舊數據：使用price * qty計算
                                        original_amount = safe_float(item.get('price', 0)) * max(qty, 1)
                                    purchase_amount = original_amount if original_amount > 0 else subtotal
                                    
                                    try:
                                        if pt_valid_days:
                                            expiry_date = (datetime.strptime(purchase_date, '%Y-%m-%d') + timedelta(days=int(pt_valid_days))).strftime('%Y-%m-%d')
                                    except Exception:
                                        expiry_date = None
                                    
                                    cursor.execute('''
                                        INSERT INTO member_packages (
                                            member_id, package_type_id, purchase_date, expiry_date,
                                            total_services, used_services, remaining_services, status,
                                            purchase_amount, notes
                                        ) VALUES (?, ?, ?, ?, ?, 0, ?, '有效', ?, ?)
                                    ''', (
                                        member_id_pkg, pt_id, purchase_date, expiry_date,
                                        total_services, total_services, purchase_amount, f'来源发票: {bill_number} (导入) - 原始金额: {original_amount}, 折扣后: {subtotal}'
                                    ))
                                    
                                    new_pkg_id = cursor.lastrowid
                                    print(f"    ✅ 已创建套票记录: member_packages.id={new_pkg_id}, 会员={member_id_pkg}, 套票类型ID={pt_id}, 总次数={total_services}, 购买金额={purchase_amount}, 购买日期={purchase_date}, 到期日期={expiry_date}")
                                else:
                                    print(f"    ℹ️ 套票记录已存在: member_packages.id={existing_pkg[0]}")
                            else:
                                print(f"    ❌ 未找到套票类型: '{item_name}'")
                                # 列出所有可用的套票类型
                                cursor.execute('SELECT id, package_name FROM package_types WHERE status = "啟用" LIMIT 10')
                                available_packages = cursor.fetchall()
                                if available_packages:
                                    print(f"    📋 可用的套票类型 (前10个):")
                                    for pkg in available_packages:
                                        print(f"       - ID: {pkg[0]}, 名称: {pkg[1]}")
                                else:
                                    print(f"    ⚠️ 套票类型表中没有任何启用的套票！请先导入套票类型数据")
                        
                        # 处理套票消费
                        is_consumption = item.get('is_package_consumption') and item.get('package_id')
                        if is_consumption:
                            pkg_id = int(item.get('package_id'))
                            qty = int(item.get('qty') or item.get('quantity') or 1)
                            
                            print(f"  🎯 处理套票消费: package_id={pkg_id}, qty={qty}")
                            
                            for _ in range(max(qty, 1)):
                                # 检查套票状态
                                cursor.execute('''
                                    SELECT remaining_services, status
                                    FROM member_packages
                                    WHERE id = ?
                                ''', (pkg_id,))
                                
                                pkg_row = cursor.fetchone()
                                if pkg_row and pkg_row[1] == '有效' and pkg_row[0] > 0:
                                    # 扣除次数
                                    cursor.execute('''
                                        UPDATE member_packages
                                        SET remaining_services = remaining_services - 1,
                                            used_services = COALESCE(used_services,0) + 1,
                                            updated_at = CURRENT_TIMESTAMP
                                        WHERE id = ?
                                    ''', (pkg_id,))
                                    
                                    # 记录使用
                                    cursor.execute('''
                                        INSERT INTO package_usage (
                                            member_package_id, usage_date, service_description, staff_name, notes
                                        ) VALUES (?, ?, ?, ?, ?)
                                    ''', (
                                        pkg_id, bill_date, item_name, '系统导入', f'来源发票: {bill_number}'
                                    ))
                                    
                                    # 更新状态
                                    cursor.execute('''
                                        UPDATE member_packages
                                        SET status = CASE WHEN remaining_services <= 0 THEN '已用完' ELSE status END
                                        WHERE id = ?
                                    ''', (pkg_id,))
                                    
                                    print(f"    ✅ 已扣除套票次数")
                
                except Exception as e:
                    print(f"  ❌ 处理发票套票记录失败: {bill_number}, 错误: {e}")
                    import traceback
                    traceback.print_exc()
                    continue
            
            print(f"\n📊 套票记录处理总结:")
            print(f"  - 本次导入包含 {len(imported_package_bills)} 个套票发票")
            print(f"  - 成功处理 {len(package_invoices)} 条发票记录")
            print(f"✅ 套票记录处理完成")
            
            # 验证创建结果
            try:
                cursor.execute('''
                    SELECT COUNT(*) FROM member_packages 
                    WHERE notes LIKE '%导入%' 
                    AND created_at >= datetime('now', '-5 minutes')
                ''')
                recent_count = cursor.fetchone()[0]
                print(f"  - 最近5分钟内创建的套票记录: {recent_count} 条")
            except:
                pass
        """
        
        # ⚡ 最終性能統計
        import time
        end_time = time.time()
        processing_time = end_time - start_time if 'start_time' in locals() else 0
        
        print(f"\n🚀 匯入性能統計:")
        print(f"  - 總處理時間: {processing_time:.2f} 秒")
        print(f"  - 處理速度: {total_count/processing_time:.1f} 條/秒" if processing_time > 0 else "  - 處理速度: 計算中...")
        print(f"  - 成功率: {(success_count/total_count*100):.1f}%" if total_count > 0 else "  - 成功率: 0%")
        print(f"  - 批量大小: {batch_size} 條")
        print(f"  - 緩存命中: 分店 {len(store_cache)}, 套票 {len(package_cache)}, 發票 {len(existing_bills)}")
        
        try:
            pass  # 保持缩进
        except Exception as e:
            print(f"❌ 处理套票记录时出错: {e}")
            import traceback
            traceback.print_exc()

        # ⚡ 最终提交剩余的批次
        conn.commit()
        
        # ⚡ 恢复数据库设置
        cursor.execute('PRAGMA synchronous = NORMAL')
        cursor.execute('PRAGMA journal_mode = WAL')
        
        print(f"\n✅ 导入完成！总计: {total_count} 条，成功: {success_count} 条，失败: {error_count} 条")
        
        if 'user_id' in session:
            log_operation(user_id, 'import', 'billing', f'匯入發票項目報表: 成功{success_count}筆, 失敗{error_count}筆')
        
        # 确保响应能够正确发送
        response_data = {
            'success': True,
            'message': '匯入完成',
            'success_count': success_count,
            'error_count': error_count,
            'total_count': total_count,
            'errors': errors[:50]
        }
        
        print(f"📤 准备发送响应: {response_data}")
        return jsonify(response_data)

    except Exception as e:
        import traceback
        error_traceback = traceback.format_exc()
        print(f"❌ 匯入發票項目報表時發生錯誤: {e}")
        print(f"❌ 錯誤詳情: {error_traceback}")
        
        # 确保数据库连接关闭
        if conn:
            try:
                conn.rollback()
                conn.close()
            except:
                pass
        
        # 返回错误响应
        error_response = {
            'success': False, 
            'error': f'匯入失敗: {str(e)}',
            'success_count': success_count if 'success_count' in locals() else 0,
            'error_count': error_count if 'error_count' in locals() else 0,
            'total_count': total_count if 'total_count' in locals() else 0
        }
        print(f"📤 准备发送错误响应: {error_response}")
        return jsonify(error_response), 500
@app.route('/api/rooms/<int:room_id>', methods=['GET', 'PUT', 'DELETE'])
@login_required
def api_room_detail(room_id):
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=20)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        if request.method == 'GET':
            cursor.execute('''
                SELECT r.*, s.store_name
                FROM rooms r 
                LEFT JOIN stores s ON r.store_id = s.id 
                WHERE r.id = ?
            ''', (room_id,))
            row = cursor.fetchone()
            if row:
                data = dict(row)
                return jsonify({'success': True, 'data': data})
            else:
                return jsonify({'success': False, 'error': '找不到該房間記錄'}), 404
        
        elif request.method == 'PUT':
            data = request.get_json()
            room_name = data.get('room_name', '').strip()
            status = data.get('status', '可用').strip()
            store_id = data.get('store_id')
            
            if not room_name or not store_id:
                return jsonify({'success': False, 'error': '房間名稱與分店為必填'}), 400
            
            try:
                cursor.execute('''
                    UPDATE rooms SET room_name=?, status=?, store_id=?, updated_at=CURRENT_TIMESTAMP WHERE id=?
                ''', (room_name, status, store_id, room_id))
                conn.commit()
                
                if 'user_id' in session:
                    log_operation(session['user_id'], 'update', 'rooms', f'更新房間: {room_name}')
                return jsonify({'success': True})
            except Exception as e:
                conn.rollback()
                return jsonify({'success': False, 'error': str(e)}), 500
        
        elif request.method == 'DELETE':
            try:
                cursor.execute('DELETE FROM rooms WHERE id=?', (room_id,))
                conn.commit()
                
                if 'user_id' in session:
                    log_operation(session['user_id'], 'delete', 'rooms', f'刪除房間: {room_id}')
                return jsonify({'success': True})
            except Exception as e:
                conn.rollback()
                return jsonify({'success': False, 'error': str(e)}), 500
    
    except Exception as e:
        if conn:
            conn.rollback()
        print(f"Room detail API error: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    
    finally:
        if conn:
            conn.close()

@app.route('/api/stores', methods=['GET', 'POST'])
def api_stores():
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=20)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        if request.method == 'GET':
            cursor.execute('SELECT * FROM stores ORDER BY id DESC')
            stores = [dict(row) for row in cursor.fetchall()]
            return jsonify({'success': True, 'data': stores})
        
        elif request.method == 'POST':
            data = request.get_json()
            store_name = data.get('store_name', '').strip()
            store_type = data.get('store_type', '').strip()
            phone = data.get('phone', '').strip()
            address = data.get('address', '').strip()
            fax = data.get('fax', '').strip()
            email = data.get('email', '').strip()
            manager = data.get('manager', '').strip()
            
            if not store_name:
                return jsonify({'success': False, 'error': '分店名稱為必填'}), 400
            
            cursor.execute('''
                INSERT INTO stores (store_name, store_type, phone, address, fax, email, manager, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            ''', (store_name, store_type, phone, address, fax, email, manager))
            conn.commit()
            
            if 'user_id' in session:
                log_operation(session['user_id'], 'create', 'store', f'新增分店: {store_name}')
            return jsonify({'success': True, 'message': '分店已新增'})
    
    except Exception as e:
        if conn:
            conn.rollback()
        print(f"Stores API error: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    
    finally:
        if conn:
            conn.close()

@app.route('/api/stores/<int:store_id>', methods=['DELETE'])
def api_delete_store(store_id):
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=20)
        cursor = conn.cursor()
        cursor.execute('SELECT store_name FROM stores WHERE id=?', (store_id,))
        row = cursor.fetchone()
        store_name = row[0] if row else str(store_id)
        cursor.execute('DELETE FROM stores WHERE id=?', (store_id,))
        conn.commit()
        
        if 'user_id' in session:
            log_operation(session['user_id'], 'delete', 'store', f'刪除分店: {store_name}')
        return jsonify({'success': True, 'message': '分店已刪除'})
    
    except Exception as e:
        if conn:
            conn.rollback()
        print(f"Delete store API error: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    
    finally:
        if conn:
            conn.close()

@app.route('/api/stores/<int:store_id>', methods=['PUT'])
def api_update_store(store_id):
    conn = None
    try:
        data = request.get_json()
        store_name = data.get('store_name', '').strip()
        store_type = data.get('store_type', '').strip()
        phone = data.get('phone', '').strip()
        address = data.get('address', '').strip()
        fax = data.get('fax', '').strip()
        email = data.get('email', '').strip()
        manager = data.get('manager', '').strip()
        
        if not store_name:
            return jsonify({'success': False, 'error': '分店名稱為必填'}), 400
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=20)
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE stores SET store_name=?, store_type=?, phone=?, address=?, fax=?, email=?, manager=?, updated_at=CURRENT_TIMESTAMP WHERE id=?
        ''', (store_name, store_type, phone, address, fax, email, manager, store_id))
        conn.commit()
        
        if 'user_id' in session:
            log_operation(session['user_id'], 'edit', 'store', f'編輯分店: {store_name}')
        return jsonify({'success': True, 'message': '分店已更新'})
    
    except Exception as e:
        if conn:
            conn.rollback()
        print(f"Update store API error: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    
    finally:
        if conn:
            conn.close()

@app.route('/api/services', methods=['GET', 'POST'])
def api_services():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # 确保service_code列存在
    try:
        cursor.execute("PRAGMA table_info(services)")
        columns = [col[1] for col in cursor.fetchall()]
        if 'service_code' not in columns:
            cursor.execute('ALTER TABLE services ADD COLUMN service_code TEXT')
            conn.commit()
            print("[API] 已添加 services.service_code 列")
    except Exception as e:
        print(f"[API] 检查service_code列时出错: {e}")
    
    if request.method == 'GET':
        # Accept all possible filter parameters
        category = request.args.get('category', '').strip()
        subcategory = request.args.get('subcategory', '').strip()
        status = request.args.get('status', '').strip()
        service_id = request.args.get('service_id', '').strip()
        service_name = request.args.get('service_name', '').strip()
        keyword = request.args.get('keyword', '').strip() or request.args.get('search', '').strip()

        conditions = []
        params = []

        if keyword:
            conditions.append('(service_id LIKE ? OR service_name LIKE ? OR category LIKE ? OR subcategory LIKE ?)')
            params += [f'%{keyword}%'] * 4
        if category and category != '全部':
            conditions.append('category = ?')
            params.append(category)
        if subcategory and subcategory != '全部':
            conditions.append('subcategory = ?')
            params.append(subcategory)
        if status and status != '全部':
            conditions.append('status = ?')
            params.append(status)
        if service_id:
            conditions.append('service_id LIKE ?')
            params.append(f'%{service_id}%')
        if service_name:
            conditions.append('service_name LIKE ?')
            params.append(f'%{service_name}%')

        sql = 'SELECT * FROM services'
        if conditions:
            sql += ' WHERE ' + ' AND '.join(conditions)
        sql += ' ORDER BY id DESC'

        cursor.execute(sql, params)
        rows = cursor.fetchall()
        data = [dict(row) for row in rows]
        conn.close()
        # 同時回傳 data 和 services，確保前端兼容
        return jsonify({'success': True, 'data': data, 'services': data})
    elif request.method == 'POST':
        data = request.get_json()
        service_id = data.get('service_id', '').strip()
        service_name = data.get('service_name', '').strip()
        category = data.get('category', '').strip()
        subcategory = data.get('subcategory', '').strip()
        price = data.get('price', 0)
        duration_minutes = data.get('duration_minutes', 60)
        status = data.get('status', '啟用')
        description = data.get('description', '').strip() if 'description' in data else ''
        if not service_id or not service_name:
            conn.close()
            return jsonify({'success': False, 'error': '服務編號與名稱為必填'}), 400
        service_code = data.get('service_code', '').strip()
        cursor.execute('''
            INSERT INTO services (service_id, service_name, category, subcategory, price, duration_minutes, status, description, service_code)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (service_id, service_name, category, subcategory, price, duration_minutes, status, description, service_code))
        conn.commit()
        conn.close()
        if 'user_id' in session:
            log_operation(session['user_id'], 'create', 'service', f'新增服務: {service_id}')
        return jsonify({'success': True, 'message': '服務已新增'})

@app.route('/api/services/<int:service_id>', methods=['DELETE'])
def api_delete_service(service_id):
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    cursor.execute('DELETE FROM services WHERE id=?', (service_id,))
    conn.commit()
    conn.close()
    if 'user_id' in session:
        log_operation(session['user_id'], 'delete', 'service', f'刪除服務: {service_id}')
    return jsonify({'success': True, 'message': '服務已刪除'})

@app.route('/api/services/import', methods=['POST'])
@login_required
def api_import_services():
    """匯入服務資料CSV"""
    try:
        # 檢查是否有檔案上傳
        if 'csvFile' not in request.files:
            return jsonify({'success': False, 'error': '未找到CSV檔案'}), 400
        
        file = request.files['csvFile']
        if file.filename == '':
            return jsonify({'success': False, 'error': '未選擇檔案'}), 400
        
        if not file.filename.lower().endswith('.csv'):
            return jsonify({'success': False, 'error': '請上傳CSV格式檔案'}), 400
        
        # 讀取CSV檔案內容
        import io
        import csv
        import codecs
        
        stream = io.StringIO(file.stream.read().decode("UTF-8-sig"), newline=None)
        csv_input = csv.DictReader(stream)
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=30)
        cursor = conn.cursor()
        
        success_count = 0
        error_count = 0
        total_count = 0
        errors = []
        
        for row_num, row in enumerate(csv_input, start=2):  # 從第2行開始（第1行是標題）
            total_count += 1
            try:
                service_id = row.get('服務編號', '').strip()
                service_name = row.get('服務名稱', '').strip()
                category = row.get('主類別', '').strip()
                subcategory = row.get('次類別', '').strip()
                price_str = row.get('售價', '0').strip()
                duration_str = row.get('服務時間', '60').strip()
                status = row.get('狀態', '使用中').strip()
                
                # 驗證必填欄位
                if not service_id or not service_name or not category:
                    errors.append({
                        'row': row_num,
                        'error': '缺少必填欄位（服務編號、服務名稱、主類別）'
                    })
                    error_count += 1
                    continue
                
                # 處理數字欄位
                try:
                    price = float(price_str) if price_str else 0.0
                    duration_minutes = int(duration_str) if duration_str else 60
                except ValueError:
                    errors.append({
                        'row': row_num,
                        'error': '售價或服務時間格式錯誤'
                    })
                    error_count += 1
                    continue
                
                # 檢查服務編號是否已存在
                cursor.execute('SELECT id FROM services WHERE service_id = ?', (service_id,))
                existing = cursor.fetchone()
                
                if existing:
                    # 更新現有記錄
                    cursor.execute('''
                        UPDATE services 
                        SET service_name=?, category=?, subcategory=?, price=?, duration_minutes=?, status=?, updated_at=?
                        WHERE service_id=?
                    ''', (service_name, category, subcategory, price, duration_minutes, status, datetime.now(), service_id))
                else:
                    # 插入新記錄
                    cursor.execute('''
                        INSERT INTO services (service_id, service_name, category, subcategory, price, duration_minutes, status, service_code, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (service_id, service_name, category, subcategory, price, duration_minutes, status, '', datetime.now(), datetime.now()))
                
                success_count += 1
                
            except Exception as e:
                errors.append({
                    'row': row_num,
                    'error': str(e)
                })
                error_count += 1
        
        conn.commit()
        conn.close()
        
        # 記錄操作日誌
        if 'user_id' in session:
            log_operation(session['user_id'], 'create', 'service', f'匯入服務資料: 成功{success_count}筆, 失敗{error_count}筆')
        
        return jsonify({
            'success': True,
            'success_count': success_count,
            'error_count': error_count,
            'total_count': total_count,
            'errors': errors[:50]  # 只返回前50個錯誤
        })
        
    except Exception as e:
        print(f"匯入服務資料時發生錯誤: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/services/<int:service_id>', methods=['PUT'])
def api_update_service(service_id):
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    data = request.get_json()
    service_id_val = data.get('service_id', '').strip()
    service_name = data.get('service_name', '').strip()
    service_code = data.get('service_code', '').strip()
    category = data.get('category', '').strip()
    subcategory = data.get('subcategory', '').strip()
    price = data.get('price', 0)
    duration_minutes = data.get('duration_minutes', 60)
    status = data.get('status', '啟用')
    description = data.get('description', '').strip() if 'description' in data else ''
    if not service_id_val or not service_name:
        conn.close()
        return jsonify({'success': False, 'error': '服務編號與名稱為必填'}), 400
    cursor.execute('''
        UPDATE services SET service_id=?, service_name=?, category=?, subcategory=?, price=?, duration_minutes=?, status=?, description=?, service_code=? WHERE id=?
    ''', (service_id_val, service_name, category, subcategory, price, duration_minutes, status, description, service_code, service_id))
    conn.commit()
    conn.close()
    if 'user_id' in session:
        log_operation(session['user_id'], 'update', 'service', f'更新服務: {service_id}')
    return jsonify({'success': True, 'message': '服務已更新'})

@app.route('/api/staff', methods=['GET'])
def api_get_staff():
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'staff', '查詢員工列表')
    
    # 支持搜索参数
    search_keyword = request.args.get('search', '').strip()
    
    conn = sqlite3.connect(DATABASE_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    if search_keyword:
        # 模糊搜索：支持姓名（中文/英文）、员工编号
        cursor.execute('''
            SELECT * FROM staff 
            WHERE name_zh LIKE ? OR name_en LIKE ? OR staff_code LIKE ?
            ORDER BY name_zh, name_en
            LIMIT 20
        ''', (f'%{search_keyword}%', f'%{search_keyword}%', f'%{search_keyword}%'))
    else:
        # 没有搜索关键词，返回所有员工
        cursor.execute('SELECT * FROM staff ORDER BY name_zh, name_en')
    
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()
    
    # 兼容两种返回格式：data（旧格式）和 staff（搜索格式）
    if search_keyword:
        return jsonify({'success': True, 'staff': rows})
    else:
        return jsonify({'success': True, 'data': rows})

@app.route('/api/accounts', methods=['POST'])
def api_add_account():
    """新增帳號API"""
    conn = None
    try:
        data = request.json
        
        # 驗證必填欄位
        required_fields = ['staff_name', 'email', 'password', 'store_permission', 'position', 'email_display']
        for field in required_fields:
            if not data.get(field):
                return jsonify({'success': False, 'error': f'{field}為必填欄位'}), 400
        
        # 使用更長的timeout和更好的連接管理
        conn = sqlite3.connect(DATABASE_PATH, timeout=30)
        cursor = conn.cursor()
        
        # 生成員工編號（格式：S + 6位數字）
        cursor.execute('SELECT COUNT(*) FROM staff')
        count = cursor.fetchone()[0]
        staff_code = f'S{(count + 1):06d}'
        
        # 檢查員工編號是否已存在
        cursor.execute('SELECT COUNT(*) FROM staff WHERE staff_code = ?', (staff_code,))
        if cursor.fetchone()[0] > 0:
            # 如果存在，重新生成
            cursor.execute('SELECT MAX(CAST(SUBSTR(staff_code, 2) AS INTEGER)) FROM staff WHERE staff_code LIKE "S%"')
            max_num = cursor.fetchone()[0] or 0
            staff_code = f'S{(max_num + 1):06d}'
        
        # 插入到staff表（只使用staff表實際存在的欄位）
        cursor.execute('''INSERT INTO staff (staff_code, name_zh, position, email)
            VALUES (?, ?, ?, ?)''',
            (staff_code, data.get('staff_name'), data.get('position'), data.get('email_display')))
        
        conn.commit()
        
        return jsonify({'success': True, 'message': '帳號新增成功', 'staff_code': staff_code})
        
    except sqlite3.IntegrityError as e:
        if conn:
            conn.rollback()
        print(f"資料庫完整性錯誤: {e}")
        return jsonify({'success': False, 'error': '資料重複或格式錯誤'}), 400
    except sqlite3.OperationalError as e:
        if conn:
            conn.rollback()
        print(f"資料庫操作錯誤: {e}")
        return jsonify({'success': False, 'error': '資料庫操作失敗，請稍後再試'}), 500
    except Exception as e:
        if conn:
            conn.rollback()
        print(f"新增帳號時發生錯誤: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        if conn:
            conn.close()

@app.route('/api/staff', methods=['POST'])
def api_add_staff():
    data = request.json
    conn = sqlite3.connect(DATABASE_PATH, timeout=10)
    cursor = conn.cursor()
    cursor.execute('''INSERT INTO staff (staff_code, name_zh, name_en, id_number, birth, position, gender, phone, address, join_date, leave_date)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
        (data.get('staff_code'), data.get('name_zh'), data.get('name_en'), data.get('id_number'), data.get('birth'),
         data.get('position'), data.get('gender'), data.get('phone'), data.get('address'), data.get('join_date'), data.get('leave_date')))
    conn.commit()
    conn.close()
    if 'user_id' in session:
        log_operation(session['user_id'], 'create', 'staff', f'新增員工: {data.get("staff_code")}')
    return jsonify({'success': True})

@app.route('/api/staff/<int:staff_id>', methods=['DELETE'])
def api_delete_staff(staff_id):
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    cursor.execute('DELETE FROM staff WHERE id=?', (staff_id,))
    conn.commit()
    conn.close()
    if 'user_id' in session:
        log_operation(session['user_id'], 'delete', 'staff', f'刪除員工: {staff_id}')
    return jsonify({'success': True, 'message': '員工已刪除'})

@app.route('/api/staff/search')
def api_search_staff():
    """API：搜尋員工"""
    try:
        keyword = request.args.get('keyword', '').strip()
        
        if not keyword:
            return jsonify({'success': False, 'error': '請提供搜尋關鍵字'}), 400
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 根據你的 staff 表結構，使用 name_zh, name_en, staff_code
        cursor.execute('''
            SELECT * FROM staff 
            WHERE name_zh LIKE ? OR name_en LIKE ? OR staff_code LIKE ? 
            ORDER BY name_zh, name_en
            LIMIT 10
        ''', (f'%{keyword}%', f'%{keyword}%', f'%{keyword}%'))
        
        results = cursor.fetchall()
        staff = [dict(row) for row in results]
        conn.close()
        
        return jsonify({'success': True, 'staff': staff})
        
    except Exception as e:
        import traceback
        print(f"搜尋員工時發生錯誤: {e}")
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/members/global_search')
def api_global_member_search():
    """API：全域會員搜尋（不限分店），並返回相關的預約和消費記錄"""
    try:
        # 獲取搜尋參數
        member_id = request.args.get('member_id', '').strip()
        name_zh = request.args.get('name_zh', '').strip()
        name_en = request.args.get('name_en', '').strip()
        phone = request.args.get('phone', '').strip()
        id_number = request.args.get('id_number', '').strip()
        
        # print(f"🔍 全域搜尋輸入參數:")
        # print(f"  member_id: '{member_id}'")
        # print(f"  name_zh: '{name_zh}'")
        # print(f"  name_en: '{name_en}'")
        # print(f"  phone: '{phone}'")
        # print(f"  id_number: '{id_number}'")
        
        # 至少需要一個搜尋條件
        if not any([member_id, name_zh, name_en, phone, id_number]):
            return jsonify({'success': False, 'error': '請提供至少一個搜尋條件'}), 400
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 第一步：全域搜尋會員（不限分店）
        member_conditions = []
        member_params = []
        
        if member_id:
            member_conditions.append('m.member_id LIKE ?')
            member_params.append(f'%{member_id}%')
        if name_zh:
            member_conditions.append('(m.member_name LIKE ? OR m.name_zh LIKE ?)')
            member_params.extend([f'%{name_zh}%', f'%{name_zh}%'])
        if name_en:
            member_conditions.append('(m.name_en LIKE ? OR m.member_name LIKE ?)')
            member_params.extend([f'%{name_en}%', f'%{name_en}%'])
        if phone:
            member_conditions.append('(m.phone LIKE ? OR m.other_phone LIKE ?)')
            member_params.extend([f'%{phone}%', f'%{phone}%'])
        if id_number:
            member_conditions.append('m.id_number LIKE ?')
            member_params.append(f'%{id_number}%')
        
        # 搜尋會員
        member_sql = f'''
            SELECT m.*, 
                   (SELECT store_name FROM stores WHERE id = m.store_id) as store_name
            FROM members m 
            WHERE {' OR '.join(member_conditions)}
            ORDER BY m.member_id
            LIMIT 50
        '''
        
        print(f"🔍 會員搜尋SQL: {member_sql}")
        print(f"🔍 會員搜尋參數: {member_params}")
        
        cursor.execute(member_sql, member_params)
        members = [dict(row) for row in cursor.fetchall()]
        
        print(f"🔍 找到 {len(members)} 個會員")
        for i, member in enumerate(members):
            print(f"  會員 {i+1}: {member['member_name']} ({member['member_id']}) - phone: {member.get('phone', 'None')}, id_number: {member.get('id_number', 'None')}")
        
        # 第二步：為每個找到的會員搜尋相關記錄（增強版本）
        for member_index, member in enumerate(members):
            print(f"\n📋 處理會員 {member_index + 1}: {member['member_name']} ({member['member_id']})")
            # 準備多層次搜尋條件
            appointment_conditions = []
            appointment_params = []
            billing_conditions = []
            billing_params = []
            
            # 1. 精確匹配條件（會員編號、證件號碼）
            if member['member_id']:
                appointment_conditions.append('member_id = ?')
                appointment_params.append(member['member_id'])
                # ⚡ 修复：使用 TRIM 确保精确匹配
                billing_conditions.append('TRIM(CAST(member_id AS TEXT)) = TRIM(CAST(? AS TEXT))')
                billing_params.append(member['member_id'])
                print(f"  ✅ 添加 member_id 条件: '{member['member_id']}'")
                
                # 🔍 调试：直接查询该会员的账单数
                cursor.execute("""
                    SELECT COUNT(*) 
                    FROM billing 
                    WHERE TRIM(CAST(member_id AS TEXT)) = TRIM(CAST(? AS TEXT))
                """, (member['member_id'],))
                direct_count = cursor.fetchone()[0]
                print(f"  🔍 直接查询账单数: {direct_count} 个")
                
                # 添加调试信息到member对象
                member['_debug_billing_count'] = direct_count
                member['_debug_database_path'] = DATABASE_PATH
            
            if member['id_number']:
                appointment_conditions.append('id_number = ?')
                appointment_params.append(member['id_number'])
                # ⚡ 修复：使用 TRIM 和模糊匹配（证件号可能有括号等）
                billing_conditions.append('(id_number = ? OR id_number LIKE ?)')
                billing_params.extend([member['id_number'], f'%{member["id_number"]}%'])
                print(f"  ✅ 添加 id_number 条件: '{member['id_number']}'")
            
            # 2. 姓名模糊匹配（支持各種姓名變體）
            name_variants = []
            if member.get('member_name') and str(member['member_name']).strip() not in ['', 'None', 'null']:
                name_variants.append(member['member_name'])
            if member.get('name_zh') and str(member['name_zh']).strip() not in ['', 'None', 'null']:
                name_variants.append(member['name_zh'])
            if member.get('name_en') and str(member['name_en']).strip() not in ['', 'None', 'null']:
                name_variants.append(member['name_en'])
            
            # 為每個姓名變體創建模糊搜尋條件
            for name in name_variants:
                if name and name.strip():
                    # 預約記錄姓名匹配
                    appointment_conditions.append('customer_name LIKE ?')
                    appointment_params.append(f'%{name.strip()}%')
                    # 帳單記錄姓名匹配（多個可能的欄位）
                    billing_conditions.append('(customer_name LIKE ? OR name_en LIKE ?)')
                    billing_params.extend([f'%{name.strip()}%', f'%{name.strip()}%'])
            
            # 3. 電話匹配
            phone_numbers = []
            if member['phone']:
                phone_numbers.append(member['phone'])
            if member['other_phone']:
                phone_numbers.append(member['other_phone'])
            
            for phone in phone_numbers:
                if phone and phone.strip():
                    clean_phone = phone.strip().replace(' ', '').replace('-', '').replace('+852', '')
                    appointment_conditions.append('phone LIKE ?')
                    appointment_params.append(f'%{clean_phone}%')
                    billing_conditions.append('customer_phone LIKE ?')
                    billing_params.append(f'%{clean_phone}%')
            
            # 搜尋預約記錄
            if appointment_conditions:
                appointment_sql = f'''
                    SELECT * FROM appointments 
                    WHERE {' OR '.join(appointment_conditions)}
                    ORDER BY appointment_date DESC, appointment_time DESC
                    LIMIT 50
                '''
                cursor.execute(appointment_sql, appointment_params)
                member['appointments'] = [dict(row) for row in cursor.fetchall()]
            else:
                member['appointments'] = []
            
            # 搜尋消費記錄
            print(f"\n💰 ========== 开始查询账单 ==========")
            print(f"💰 會員: {member.get('member_name')} ({member.get('member_id')})")
            print(f"💰 帳單搜尋條件數量: {len(billing_conditions)}")
            if billing_conditions:
                print(f"💰 帳單搜尋條件: {billing_conditions}")
                print(f"💰 帳單搜尋參數: {billing_params}")
                
                billing_sql = f'''
                    SELECT * FROM billing 
                    WHERE {' OR '.join(billing_conditions)}
                    ORDER BY bill_date DESC, created_at DESC
                    LIMIT 50
                '''
                print(f"💰 帳單搜尋SQL: {billing_sql}")
                print(f"💰 正在执行查询...")
                
                try:
                    cursor.execute(billing_sql, billing_params)
                    billing_records = [dict(row) for row in cursor.fetchall()]
                    member['billing_records'] = billing_records
                    
                    print(f"💰 ✅ 查询成功！找到 {len(billing_records)} 筆帳單記錄")
                    for i, record in enumerate(billing_records[:3]):  # 只顯示前3筆
                        print(f"  記錄 {i+1}: {record.get('bill_number', 'N/A')} - {record.get('customer_name', 'N/A')} - 電話: {record.get('customer_phone', 'None')} - 證件: {record.get('id_number', 'None')}")
                except Exception as e:
                    print(f"💰 ❌ 查询失败: {e}")
                    import traceback
                    traceback.print_exc()
                    member['billing_records'] = []
            else:
                print("💰 ❌ 沒有帳單搜尋條件！")
                print(f"   member_id: {member.get('member_id')}")
                print(f"   id_number: {member.get('id_number')}")
                print(f"   member_name: {member.get('member_name')}")
                print(f"   name_zh: {member.get('name_zh')}")
                print(f"   name_en: {member.get('name_en')}")
                print(f"   phone: {member.get('phone')}")
                member['billing_records'] = []
            print(f"💰 ========== 账单查询完成 ==========\n")
        
        # 第三步：針對匯入記錄的額外姓名搜尋
        # 收集所有找到會員的姓名，進行純姓名匹配（適用於缺少電話/證件的匯入記錄）
        print(f"\n🌟 第三步：擴展姓名搜尋")
        if len(members) > 0:
            all_names_for_search = set()
            
            for member in members:
                if member.get('member_name') and str(member['member_name']).strip() not in ['', 'None', 'null']:
                    all_names_for_search.add(str(member['member_name']).strip())
                if member.get('name_zh') and str(member['name_zh']).strip() not in ['', 'None', 'null']:
                    all_names_for_search.add(str(member['name_zh']).strip())
                if member.get('name_en') and str(member['name_en']).strip() not in ['', 'None', 'null']:
                    all_names_for_search.add(str(member['name_en']).strip())
            
            print(f"🌟 收集到的姓名: {list(all_names_for_search)}")
            
            # 對每個會員，使用純姓名搜尋額外的帳單記錄
            for member in members:
                if all_names_for_search:
                    name_billing_conditions = []
                    name_billing_params = []
                    
                    for name in all_names_for_search:
                        if name and len(name.strip()) > 1:  # 避免太短的姓名
                            name_billing_conditions.append('(customer_name LIKE ? OR name_en LIKE ?)')
                            name_billing_params.extend([f'%{name}%', f'%{name}%'])
                    
                    if name_billing_conditions:
                        name_search_sql = f'''
                            SELECT * FROM billing 
                            WHERE {' OR '.join(name_billing_conditions)}
                            ORDER BY bill_date DESC, created_at DESC
                            LIMIT 30
                        '''
                        
                        try:
                            print(f"🌟 擴展搜尋SQL: {name_search_sql}")
                            print(f"🌟 擴展搜尋參數: {name_billing_params}")
                            
                            cursor.execute(name_search_sql, name_billing_params)
                            name_matched_records = [dict(row) for row in cursor.fetchall()]
                            
                            print(f"🌟 擴展搜尋找到 {len(name_matched_records)} 筆記錄")
                            
                            # 合併記錄，避免重複
                            existing_ids = {record['id'] for record in member.get('billing_records', [])}
                            added_count = 0
                            for record in name_matched_records:
                                if record['id'] not in existing_ids:
                                    member['billing_records'].append(record)
                                    added_count += 1
                            
                            print(f"🌟 新增了 {added_count} 筆記錄到會員 {member['member_name']}")
                            
                        except Exception as e:
                            print(f"🌟 姓名擴展搜尋失敗: {e}")
        
        conn.close()
        
        # 最終統計
        total_appointments = sum(len(m.get('appointments', [])) for m in members)
        total_billing = sum(len(m.get('billing_records', [])) for m in members)
        
        print(f"\n📊 搜尋完成統計:")
        print(f"  找到會員: {len(members)} 個")
        print(f"  找到預約記錄: {total_appointments} 筆")
        print(f"  找到消費記錄: {total_billing} 筆")
        
        return jsonify({
            'success': True, 
            'members': members,
            'total_found': len(members)
        })
        
    except Exception as e:
        import traceback
        print(f"全域會員搜尋錯誤: {e}")
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/staff/by_position')
def api_get_staff_by_position():
    """API：獲取按職位分組的員工數據"""
    try:
        keyword = request.args.get('keyword', '').strip()
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 獲取所有員工，按職位分組
        if keyword:
            cursor.execute('''
                SELECT * FROM staff 
                WHERE position LIKE ? OR name_zh LIKE ? OR name_en LIKE ? OR staff_code LIKE ?
                ORDER BY position, name_zh, name_en
            ''', (f'%{keyword}%', f'%{keyword}%', f'%{keyword}%', f'%{keyword}%'))
        else:
            cursor.execute('''
                SELECT * FROM staff 
                ORDER BY position, name_zh, name_en
            ''')
        
        results = cursor.fetchall()
        staff_list = [dict(row) for row in results]
        conn.close()
        
        # 按職位分組
        positions = {}
        for staff in staff_list:
            position = staff.get('position', '未分類')
            if position not in positions:
                positions[position] = []
            positions[position].append(staff)
        
        # 轉換為前端需要的格式
        position_groups = []
        for position, staff_members in positions.items():
            position_groups.append({
                'position': position,
                'staff': staff_members
            })
        
        return jsonify({'success': True, 'positions': position_groups})
        
    except Exception as e:
        import traceback
        print(f"獲取按職位分組的員工數據時發生錯誤: {e}")
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/staff/search_by_position', methods=['GET'])
@login_required
def api_search_staff_by_position():
    """API：按職位搜索員工（用於介紹人和導購顧問的模糊搜索）"""
    try:
        position = request.args.get('position', '').strip()
        keyword = request.args.get('keyword', '').strip()
        store_id = request.args.get('store_id', '').strip()
        
        if not position:
            return jsonify({'success': False, 'error': '缺少職位參數'}), 400
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 構建查詢條件
        # 使用TRIM去除可能的空格，确保精确匹配
        conditions = ['TRIM(position) = ?']
        params = [position.strip() if position else '']
        
        # 如果有關鍵詞，添加模糊搜索條件（支持中文、英文、員工編號）
        if keyword:
            conditions.append('(name_zh LIKE ? OR name_en LIKE ? OR staff_code LIKE ?)')
            params.extend([f'%{keyword}%', f'%{keyword}%', f'%{keyword}%'])
        # 如果没有关键词，返回该职位的所有员工
        
        # 如果有分店ID，添加分店過濾（如果staff表有store_id字段）
        # 注意：這裡假設staff表可能有store_id字段，如果沒有可以忽略
        try:
            cursor.execute("PRAGMA table_info(staff)")
            columns = [col[1] for col in cursor.fetchall()]
            if 'store_id' in columns and store_id:
                conditions.append('store_id = ?')
                params.append(store_id)
        except:
            pass
        
        sql = 'SELECT * FROM staff WHERE ' + ' AND '.join(conditions) + ' ORDER BY name_zh, name_en'
        cursor.execute(sql, params)
        results = cursor.fetchall()
        staff_list = [dict(row) for row in results]
        conn.close()
        
        return jsonify({'success': True, 'data': staff_list})
        
    except Exception as e:
        import traceback
        print(f"按職位搜索員工時發生錯誤: {e}")
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/staff/search_by_positions', methods=['GET'])
@login_required
def api_search_staff_by_positions():
    """API：按多個職位搜索員工（用於預約的source和consult搜索）"""
    try:
        positions = request.args.get('positions', '').strip()
        keyword = request.args.get('keyword', '').strip()
        store_id = request.args.get('store_id', '').strip()
        
        if not positions:
            return jsonify({'success': False, 'error': '缺少職位參數'}), 400
        
        # 解析多个职位（用逗号分隔）
        position_list = [p.strip() for p in positions.split(',') if p.strip()]
        if not position_list:
            return jsonify({'success': False, 'error': '職位參數無效'}), 400
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 構建查詢條件：支持多个职位（使用IN或OR）
        position_conditions = []
        position_params = []
        for pos in position_list:
            position_conditions.append('TRIM(position) = ?')
            position_params.append(pos)
        
        conditions = ['(' + ' OR '.join(position_conditions) + ')']
        params = position_params
        
        # 如果有關鍵詞，添加模糊搜索條件（支持中文、英文、員工編號）
        if keyword:
            conditions.append('(name_zh LIKE ? OR name_en LIKE ? OR staff_code LIKE ?)')
            params.extend([f'%{keyword}%', f'%{keyword}%', f'%{keyword}%'])
        
        # 如果有分店ID，添加分店過濾（如果staff表有store_id字段）
        try:
            cursor.execute("PRAGMA table_info(staff)")
            columns = [col[1] for col in cursor.fetchall()]
            if 'store_id' in columns and store_id:
                conditions.append('store_id = ?')
                params.append(store_id)
        except:
            pass
        
        sql = 'SELECT * FROM staff WHERE ' + ' AND '.join(conditions) + ' ORDER BY position, name_zh, name_en'
        print(f"[DEBUG] 搜索多个职位: {position_list}, SQL: {sql}, 参数: {params}")
        cursor.execute(sql, params)
        results = cursor.fetchall()
        staff_list = [dict(row) for row in results]
        conn.close()
        
        print(f"[DEBUG] 找到 {len(staff_list)} 个匹配的员工")
        return jsonify({'success': True, 'data': staff_list})
        
    except Exception as e:
        import traceback
        print(f"按多個職位搜索員工時發生錯誤: {e}")
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/leave_types', methods=['GET', 'POST'])
def api_leave_types():
    if request.method == 'GET':
        conn = sqlite3.connect(DATABASE_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        ensure_print_logs_table(cursor)
        conn.commit()
        ensure_print_logs_table(cursor)
        cursor.execute('SELECT * FROM leave_types ORDER BY id')
        data = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return jsonify({'success': True, 'data': data})
    elif request.method == 'POST':
        code = request.json.get('code', '').strip()
        name = request.json.get('name', '').strip()
        if not code or not name:
            return jsonify({'success': False, 'error': '缺少必要欄位'}), 400
        try:
            conn = sqlite3.connect(DATABASE_PATH)
            cursor = conn.cursor()
            cursor.execute('INSERT INTO leave_types (code, name) VALUES (?, ?)', (code, name))
            conn.commit()
            conn.close()
            return jsonify({'success': True})
        except sqlite3.IntegrityError:
            return jsonify({'success': False, 'error': '休假代號重複'}), 409
        except Exception as e:
            return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/leave_types/<int:leave_id>', methods=['PUT'])
def api_update_leave_type(leave_id):
    name = request.json.get('name', '').strip()
    if not name:
        return jsonify({'success': False, 'error': '缺少必要欄位'}), 400
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute('UPDATE leave_types SET name=?, updated_at=CURRENT_TIMESTAMP WHERE id=?', (name, leave_id))
        conn.commit()
        conn.close()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/leave_types/<int:leave_id>', methods=['DELETE'])
def api_delete_leave_type(leave_id):
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute('DELETE FROM leave_types WHERE id=?', (leave_id,))
        conn.commit()
        conn.close()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/package_types')
@login_required
def package_types():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'package_type', '訪問套票資料頁面')
    return render_template('package_types.html')

@app.route('/staff')
@login_required
def staff():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'staff', '訪問員工資料頁面')
    return render_template('staff.html')

@app.route('/api/package_types', methods=['GET', 'POST'])
def api_package_types():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    if request.method == 'POST':
        data = request.get_json()
        package_id = data.get('package_id', '').strip()
        package_name = data.get('package_name', '').strip()
        main_category = data.get('main_category', '').strip()
        sub_category = data.get('sub_category', '').strip()
        price = float(data.get('price', 0))
        value = float(data.get('value', 0))
        validity_days = int(data.get('validity_days', 0))
        status = data.get('status', '啟用').strip()
        if not package_id or not package_name or not main_category:
            conn.close()
            return {'success': False, 'error': '套票編號、名稱、主類別為必填'}, 400
        # 寫入 package_types
        cursor.execute('''
            INSERT INTO package_types (package_id, package_name, main_category, sub_category, original_price, package_price, price, value, validity_days, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (package_id, package_name, main_category, sub_category, price, price, price, value, validity_days, status))
        # 同步寫入 package_data
        cursor.execute('''
            INSERT INTO package_data (package_code, package_name, main_category, sub_category, price, value, validity_days, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'))
        ''', (package_id, package_name, main_category, sub_category, price, value, validity_days, status))
        conn.commit()
        conn.close()
        if 'user_id' in session:
            log_operation(session['user_id'], 'create', 'package_type', f'新增套票: {package_id}')
        return {'success': True, 'message': '套票已新增'}
    else:
        if 'user_id' in session:
            log_operation(session['user_id'], 'view', 'package_type', '查詢套票列表')
        filters = []
        params = []
        for key in ['package_id', 'package_name', 'main_category', 'sub_category', 'status']:
            v = request.args.get(key)
            if v:
                filters.append(f"{key} LIKE ?")
                params.append(f"%{v}%")
        sql = 'SELECT * FROM package_types'
        if filters:
            sql += ' WHERE ' + ' AND '.join(filters)
        sql += ' ORDER BY id DESC'
        cursor.execute(sql, params)
        packages = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return {'success': True, 'packages': packages}

@app.route('/api/package_types/import', methods=['POST'])
@login_required
def api_import_package_types():
    """匯入套票類型CSV"""
    try:
        # 檢查是否有檔案上傳
        if 'csvFile' not in request.files:
            return jsonify({'success': False, 'error': '未找到CSV檔案'}), 400
        
        file = request.files['csvFile']
        if file.filename == '':
            return jsonify({'success': False, 'error': '未選擇檔案'}), 400
        
        if not file.filename.lower().endswith('.csv'):
            return jsonify({'success': False, 'error': '請上傳CSV格式檔案'}), 400
        
        # 讀取CSV檔案內容
        import io
        import csv
        
        stream = io.StringIO(file.stream.read().decode("UTF-8-sig"), newline=None)
        csv_input = csv.DictReader(stream)
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=30)
        cursor = conn.cursor()
        
        success_count = 0
        error_count = 0
        total_count = 0
        errors = []
        
        for row_num, row in enumerate(csv_input, start=2):
            total_count += 1
            try:
                package_id = row.get('套票編號', '').strip()
                package_name = row.get('套票名稱', '').strip()
                main_category = row.get('主類別', '').strip()
                sub_category = row.get('次類別', '').strip()
                price_str = row.get('售價', '0').strip().replace('$', '').replace(',', '')
                value_str = row.get('套票值', '0').strip()
                validity_str = row.get('預設有效期', '12').strip()
                status = row.get('狀態', '啟用').strip()
                
                # 處理必填欄位 - 如果為空則填入預設值
                if not package_id:
                    package_id = f'AUTO_{row_num}'  # 自動生成編號
                if not package_name:
                    package_name = f'未命名套票_{row_num}'  # 預設名稱
                if not main_category:
                    main_category = '其他'  # 預設類別
                
                # 處理數字欄位
                try:
                    price = float(price_str) if price_str else 0.0
                    value = float(value_str) if value_str else 1.0
                    validity_days = int(validity_str) if validity_str else 12
                except ValueError:
                    errors.append({
                        'row': row_num,
                        'error': '數字格式錯誤'
                    })
                    error_count += 1
                    continue
                
                # 檢查套票編號是否已存在
                cursor.execute('SELECT id FROM package_types WHERE package_id = ?', (package_id,))
                existing = cursor.fetchone()
                
                if existing:
                    # 更新現有記錄
                    cursor.execute('''
                        UPDATE package_types 
                        SET package_name=?, main_category=?, sub_category=?, original_price=?, package_price=?, price=?, value=?, validity_days=?, status=?, updated_at=CURRENT_TIMESTAMP
                        WHERE package_id=?
                    ''', (package_name, main_category, sub_category, price, price, price, value, validity_days, status, package_id))
                    
                    # 同步更新 package_data
                    cursor.execute('''
                        UPDATE package_data 
                        SET package_name=?, main_category=?, sub_category=?, price=?, value=?, validity_days=?, status=?, updated_at=datetime('now')
                        WHERE package_code=?
                    ''', (package_name, main_category, sub_category, price, value, validity_days, status, package_id))
                else:
                    # 插入新記錄到 package_types
                    cursor.execute('''
                        INSERT INTO package_types (package_id, package_name, main_category, sub_category, original_price, package_price, price, value, validity_days, status, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                    ''', (package_id, package_name, main_category, sub_category, price, price, price, value, validity_days, status))
                    
                    # 同步插入 package_data
                    cursor.execute('''
                        INSERT INTO package_data (package_code, package_name, main_category, sub_category, price, value, validity_days, status, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'))
                    ''', (package_id, package_name, main_category, sub_category, price, value, validity_days, status))
                
                success_count += 1
                
            except Exception as e:
                errors.append({
                    'row': row_num,
                    'error': str(e)
                })
                error_count += 1
        
        conn.commit()
        conn.close()
        
        # 記錄操作日誌
        if 'user_id' in session:
            log_operation(session['user_id'], 'create', 'package_type', f'匯入套票: 成功{success_count}筆, 失敗{error_count}筆')
        
        return jsonify({
            'success': True,
            'success_count': success_count,
            'error_count': error_count,
            'total_count': total_count,
            'errors': errors[:50]
        })
        
    except Exception as e:
        print(f"匯入套票時發生錯誤: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/package_types/<int:pid>', methods=['PUT', 'DELETE'])
def api_package_type_detail(pid):
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    if request.method == 'PUT':
        data = request.get_json()
        package_id = data.get('package_id', '').strip()
        package_name = data.get('package_name', '').strip()
        main_category = data.get('main_category', '').strip()
        sub_category = data.get('sub_category', '').strip()
        price = float(data.get('price', 0))
        value = float(data.get('value', 0))
        validity_days = int(data.get('validity_days', 0))
        status = data.get('status', '啟用').strip()
        if not package_id or not package_name or not main_category:
            conn.close()
            return {'success': False, 'error': '套票編號、名稱、主類別為必填'}, 400
        cursor.execute('''
            UPDATE package_types SET package_id=?, package_name=?, main_category=?, sub_category=?, price=?, value=?, validity_days=?, status=?, updated_at=CURRENT_TIMESTAMP WHERE id=?
        ''', (package_id, package_name, main_category, sub_category, price, value, validity_days, status, pid))
        conn.commit()
        conn.close()
        if 'user_id' in session:
            log_operation(session['user_id'], 'update', 'package_type', f'更新套票: {package_id}')
        return {'success': True, 'message': '套票已更新'}
    elif request.method == 'DELETE':
        cursor.execute('DELETE FROM package_types WHERE id=?', (pid,))
        conn.commit()
        conn.close()
        if 'user_id' in session:
            log_operation(session['user_id'], 'delete', 'package_type', f'刪除套票: {pid}')
        return {'success': True, 'message': '套票已刪除'}

@app.route('/api/package_categories', methods=['GET', 'POST'])
def api_package_categories():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    if request.method == 'GET':
        cursor.execute('SELECT * FROM package_categories ORDER BY id ASC')
        rows = cursor.fetchall()
        data = [dict(row) for row in rows]
        conn.close()
        return jsonify({'success': True, 'data': data})
    elif request.method == 'POST':
        data = request.get_json()
        main = data.get('main_category', '').strip()
        sub = data.get('sub_category', '').strip()
        if not main or not sub:
            conn.close()
            return jsonify({'success': False, 'error': '主類別與次類別皆為必填'}), 400
        cursor.execute('''
            INSERT INTO package_categories (main_category, sub_category, created_at, updated_at)
            VALUES (?, ?, ?, ?)
        ''', (main, sub, datetime.now(), datetime.now()))
        conn.commit()
        last_id = cursor.lastrowid
        conn.close()
        return jsonify({'success': True, 'id': last_id})

@app.route('/api/package_categories/<int:cat_id>', methods=['PUT', 'DELETE'])
def api_package_category_detail(cat_id):
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    if request.method == 'PUT':
        data = request.get_json()
        main = data.get('main_category', '').strip()
        sub = data.get('sub_category', '').strip()
        if not main or not sub:
            conn.close()
            return jsonify({'success': False, 'error': '主類別與次類別皆為必填'}), 400
        cursor.execute('''
            UPDATE package_categories SET main_category=?, sub_category=?, updated_at=? WHERE id=?
        ''', (main, sub, datetime.now(), cat_id))
        conn.commit()
        conn.close()
        return jsonify({'success': True})
    elif request.method == 'DELETE':
        cursor.execute('DELETE FROM package_categories WHERE id=?', (cat_id,))
        conn.commit()
        conn.close()
        return jsonify({'success': True})

@app.route('/staff_management')
@login_required
def staff_management():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'staff_management', '訪問休假員工資料頁面')
    return render_template('staff_management.html')

@app.route('/api/positions', methods=['GET', 'POST'])
def api_positions():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    if request.method == 'GET':
        cursor.execute('SELECT * FROM positions ORDER BY id DESC')
        data = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return jsonify({'success': True, 'data': data})
    elif request.method == 'POST':
        data = request.get_json()
        name = data.get('name', '').strip()
        if not name:
            conn.close()
            return jsonify({'success': False, 'error': '職位名稱為必填'}), 400
        try:
            cursor.execute('INSERT INTO positions (name) VALUES (?)', (name,))
            conn.commit()
            new_id = cursor.lastrowid
            conn.close()
            return jsonify({'success': True, 'id': new_id})
        except sqlite3.IntegrityError:
            conn.close()
            return jsonify({'success': False, 'error': '職位名稱重複'}), 400

@app.route('/api/positions/<int:pid>', methods=['PUT', 'DELETE'])
def api_position_detail(pid):
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    if request.method == 'PUT':
        data = request.get_json()
        name = data.get('name', '').strip()
        if not name:
            conn.close()
            return jsonify({'success': False, 'error': '職位名稱為必填'}), 400
        try:
            cursor.execute('UPDATE positions SET name=?, updated_at=CURRENT_TIMESTAMP WHERE id=?', (name, pid))
            conn.commit()
            conn.close()
            return jsonify({'success': True})
        except sqlite3.IntegrityError:
            conn.close()
            return jsonify({'success': False, 'error': '職位名稱重複'}), 400
    elif request.method == 'DELETE':
        cursor.execute('DELETE FROM positions WHERE id=?', (pid,))
        conn.commit()
        conn.close()
        return jsonify({'success': True})

@app.route('/api/duty_staff_records', methods=['GET', 'POST'])
def api_duty_staff_records():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    if request.method == 'GET':
        if 'user_id' in session:
            log_operation(session['user_id'], 'view', 'duty_staff_record', '查詢休假員工列表')
        cursor.execute('SELECT * FROM duty_staff_records ORDER BY leave_start_date DESC, id DESC')
        data = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return jsonify({'success': True, 'data': data})
    elif request.method == 'POST':
        data = request.get_json()
        staff_code = data.get('staff_code', '').strip()
        name_zh = data.get('name_zh', '').strip()
        position = data.get('position', '').strip()
        leave_start_date = data.get('leave_start_date', '').strip()
        leave_end_date = data.get('leave_end_date', '').strip()
        leave_type = data.get('leave_type', '').strip()
        leave_start_period = data.get('leave_start_period', '').strip()
        leave_end_period = data.get('leave_end_period', '').strip()
        if not staff_code or not name_zh or not leave_start_date or not leave_type:
            conn.close()
            return jsonify({'success': False, 'error': '缺少必要欄位'}), 400
        cursor.execute('''
            INSERT INTO duty_staff_records (staff_code, name_zh, position, leave_start_date, leave_end_date, leave_type, leave_start_period, leave_end_period)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (staff_code, name_zh, position, leave_start_date, leave_end_date, leave_type, leave_start_period, leave_end_period))
        conn.commit()
        conn.close()
        if 'user_id' in session:
            log_operation(session['user_id'], 'create', 'duty_staff_record', f'新增休假員工: {staff_code}')
        return jsonify({'success': True})

@app.route('/api/duty_staff_records/<int:record_id>', methods=['DELETE'])
def api_delete_duty_staff_record(record_id):
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    cursor.execute('DELETE FROM duty_staff_records WHERE id=?', (record_id,))
    conn.commit()
    conn.close()
    return jsonify({'success': True})

@app.route('/api/duty_staff_records/<int:record_id>', methods=['PUT', 'DELETE'])
def api_update_delete_duty_staff_record(record_id):
    if request.method == 'PUT':
        data = request.get_json()
        staff_code = data.get('staff_code', '').strip()
        name_zh = data.get('name_zh', '').strip()
        position = data.get('position', '').strip()
        leave_start_date = data.get('leave_start_date', '').strip()
        leave_end_date = data.get('leave_end_date', '').strip()
        leave_type = data.get('leave_type', '').strip()
        leave_start_period = data.get('leave_start_period', '').strip()
        leave_end_period = data.get('leave_end_period', '').strip()
        if not staff_code or not name_zh or not leave_start_date or not leave_type:
            return jsonify({'success': False, 'error': '缺少必要欄位'}), 400
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE duty_staff_records SET staff_code=?, name_zh=?, position=?, leave_start_date=?, leave_end_date=?, leave_type=?, leave_start_period=?, leave_end_period=? WHERE id=?
        ''', (staff_code, name_zh, position, leave_start_date, leave_end_date, leave_type, leave_start_period, leave_end_period, record_id))
        conn.commit()
        conn.close()
        if 'user_id' in session:
            log_operation(session['user_id'], 'update', 'duty_staff_record', f'更新休假員工: {staff_code}')
        return jsonify({'success': True})
    elif request.method == 'DELETE':
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute('DELETE FROM duty_staff_records WHERE id=?', (record_id,))
        conn.commit()
        conn.close()
        if 'user_id' in session:
            log_operation(session['user_id'], 'delete', 'duty_staff_record', f'刪除休假員工: {record_id}')
        return jsonify({'success': True})

@app.route('/appointment_management')
@login_required
def appointment_management():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'appointment', '訪問預約管理頁面')
    return render_template('appointment_management.html')

@app.route('/appointment_records')
@login_required
def appointment_records():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'appointment_records', '訪問預約記錄頁面')
    return render_template('appointment_records.html')

@app.route('/waiting_area')
@login_required
def waiting_area():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'waiting_area', '訪問等候區頁面')
    return render_template('waiting_area.html')

@app.route('/quick_fix_waiting_area')
@login_required
def quick_fix_waiting_area():
    """快速修复等候区数据"""
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'tools', '訪問快速修復頁面')
    return render_template('quick_fix_waiting_area.html')

@app.route('/schedule_management')
@login_required
def schedule_management():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'schedule', '訪問排程管理頁面')
    return render_template('schedule_management.html')

@app.route('/api/appointments', methods=['POST'])
def api_appointments():
    import sqlite3
    data = request.get_json()
    # 必填欄位檢查
    required = ['customer_name', 'phone', 'store_id', 'appointment_date', 'appointment_time']
    for field in required:
        if not data.get(field):
            return jsonify({'success': False, 'error': f'缺少必要欄位：{field}'}), 400

    def parse_int(val):
        try:
            return int(val)
        except (TypeError, ValueError):
            return None
    room_id = parse_int(data.get('room_id'))
    staff_id = parse_int(data.get('staff_id'))

    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=30, check_same_thread=False)
        cursor = conn.cursor()
        ensure_print_logs_table(cursor)

        
        # 分店限制：非超管必須有 store_id，且只能在本分店新增
        if 'user_id' in session:
            is_admin = is_super_admin(session['user_id'])
            user_store_id = None if is_admin else get_user_store_id(session['user_id'])
            if not is_admin and not user_store_id:
                return jsonify({'success': False, 'error': '帳號未分配分店，請先在用戶管理設定分店'}), 403
            if not is_admin and user_store_id:
                if str(user_store_id) != str(data.get('store_id')):
                    print(f"用户分店ID: {user_store_id}, 请求分店ID: {data.get('store_id')}, 強制使用用户分店")
                    data['store_id'] = user_store_id
        
        # 檢查是否已有會員編號，如果沒有則嘗試查找現有會員（不再自動創建）
        member_id = data.get('member_id')
        phone = data.get('phone') or data.get('customer_phone') or ''  # 兼容phone和customer_phone字段
        customer_name = data.get('customer_name') or ''
        # 获取英文名字段（支持customer_name_en和name_en两个字段名，向后兼容）
        name_en = data.get('customer_name_en') or data.get('name_en') or ''
        
        print(f"🔍 預約創建檢查 - member_id: {member_id}, customer_name: {customer_name}, name_en: {name_en}, phone: {phone}")
        
        if not member_id:
            existing_member = None
            # 先用中文名字匹配
            if customer_name:
                # 查找所有同名會員
                cursor.execute('SELECT member_id, name_en, phone, other_phone FROM members WHERE member_name = ? OR name_zh = ?', 
                             (customer_name, customer_name))
                name_matched_members = cursor.fetchall()
                
                if len(name_matched_members) == 1:
                    # 只找到一個同名會員，直接匹配
                    existing_member = (name_matched_members[0][0],)
                    print(f"🔍 通過中文名字找到唯一會員: {existing_member[0]}")
                elif len(name_matched_members) > 1:
                    # 找到多個同名會員，需要用英文名字或電話進一步篩選
                    print(f"🔍 找到 {len(name_matched_members)} 個同名會員，進行進一步匹配")
                    
                    if name_en:
                        # 如果有英文名字，用中文+英文匹配
                        filtered_members = [m for m in name_matched_members if m[1] and m[1].strip().lower() == name_en.strip().lower()]
                        if len(filtered_members) == 1:
                            existing_member = (filtered_members[0][0],)
                            print(f"🔍 通過中文+英文名字匹配找到會員: {existing_member[0]}")
                        elif len(filtered_members) > 1:
                            # 如果中文+英文還是多個，再用電話篩選
                            if phone:
                                phone_filtered = [m for m in filtered_members if (m[2] and m[2] == phone) or (m[3] and m[3] == phone)]
                                if len(phone_filtered) == 1:
                                    existing_member = (phone_filtered[0][0],)
                                    print(f"🔍 通過中文+英文+電話匹配找到會員: {existing_member[0]}")
                        # 如果英文名字篩選後沒有結果或結果不唯一，回退到用電話篩選
                        if not existing_member and phone:
                            phone_filtered = [m for m in name_matched_members if (m[2] and m[2] == phone) or (m[3] and m[3] == phone)]
                            if len(phone_filtered) == 1:
                                existing_member = (phone_filtered[0][0],)
                                print(f"🔍 英文名字匹配無結果，回退到中文名字+電話匹配找到會員: {existing_member[0]}")
                    elif phone:
                        # 如果沒有英文名字，用電話匹配
                        phone_filtered = [m for m in name_matched_members if (m[2] and m[2] == phone) or (m[3] and m[3] == phone)]
                        if len(phone_filtered) == 1:
                            existing_member = (phone_filtered[0][0],)
                            print(f"🔍 通過中文名字+電話匹配找到會員: {existing_member[0]}")
                    
                    if not existing_member:
                        print(f"⚠️ 同名會員多個但無法唯一匹配（英文名: {name_en}, 電話: {phone}），視為未找到會員")
                else:
                    # 沒有找到同名會員
                    print(f"⚠️ 未找到同名會員")
            else:
                print(f"⚠️ 沒有客戶姓名，無法匹配會員")
            
            if existing_member:
                existing_member_id = existing_member[0]
                if existing_member_id:
                    # 找到了现有会员且会员编号不为空
                    member_id = existing_member_id
                    print(f"✅ 找到現有會員: {member_id}")
                else:
                    # 找到了现有会员但会员编号为空，不自动生成，保持member_id为None
                    print(f"⚠️ 找到現有會員記錄但會員編號為空，預約將不關聯會員")
            else:
                # 没有找到会员，不再自動創建，預約將不關聯會員
                print(f"⚠️ 未找到會員，預約將不關聯會員編號")
        
        # 插入预约记录
        print(f"💾 準備插入預約記錄 - member_id: {member_id}, customer_name: {data.get('customer_name')}, phone: {data.get('phone')}")
        
        # 获取出生日期字段
        birthday = data.get('birthday') or ''
        
        # 获取英文名字段（支持customer_name_en和name_en两个字段名，向后兼容）
        name_en = data.get('customer_name_en') or data.get('name_en') or ''
        print(f'🔍 [CREATE_APPOINTMENT] 接收到的英文姓名数据:')
        print(f'   - customer_name_en: {data.get("customer_name_en")}')
        print(f'   - name_en: {data.get("name_en")}')
        print(f'   - 最终使用的name_en: {name_en}')
        
        cursor.execute('''
            INSERT INTO appointments (
                customer_name, name_en, customer_phone, member_id, appointment_date, appointment_time,
                service_id, service_name, service_price, store_id, notes, room_id, staff_id,
                gender, id_type, id_number, deposit_date, deposit_amount, collection_amount, balance, referrer_name, register_date, appointment_category, birthday
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            data.get('customer_name'),
            name_en,
            data.get('phone'),
            member_id,  # 使用自動創建的member_id或現有會員的member_id
            data.get('appointment_date'),
            data.get('appointment_time'),
            data.get('service_id'),  # 保留第一个服务作为主要服务
            data.get('service_name'),  # 保留第一个服务名称作为主要服务
            data.get('service_price'),  # 保留第一个服务价格作为主要价格
            data.get('store_id'),
            data.get('notes') or data.get('remark'),
            room_id,
            staff_id,
            data.get('gender'),
            data.get('id_type'),
            data.get('id_number'),
            data.get('deposit_date'),
            data.get('deposit_amount'),
            data.get('collection_amount'),
            data.get('balance'),
            data.get('referrer_name'),
            data.get('register_date'),
            data.get('appointment_category', '報告'),  # 默认值为'報告'
            birthday  # 出生日期字段
        ))
        
        print(f"✅ 預約記錄已插入 - member_id: {member_id}")
        
        # 获取新插入的预约ID
        appointment_id = cursor.lastrowid
        
        # 处理多服务
        services = data.get('services', [])
        if not services and data.get('service_id'):
            # 如果没有services数组但有单个service_id，创建一个服务数组
            services = [{
                'service_id': data.get('service_id'),
                'service_name': data.get('service_name'),
                'service_price': data.get('service_price')
            }]
        
        # 插入所有服务到预约服务关联表
        for service in services:
            # ✅ 修改：只要有服務名稱就插入，支持套票（套票可能沒有 service_id）
            if service.get('service_name') and service.get('service_name').strip():
                cursor.execute('''
                    INSERT INTO appointment_services (appointment_id, service_id, service_name, service_price)
                    VALUES (?, ?, ?, ?)
                ''', (
                    appointment_id,
                    service.get('service_id'),  # 套票可能為 None
                    service.get('service_name'),
                    service.get('service_price', 0)
                ))
        
        # ✅ 预约时不再支持使用他人套票，用户需要在开单时手动选择
        
        # ✅ 保存多个负责员工
        staff_ids = data.get('staff_ids', [])
        staff_names = data.get('staff_names', [])
        
        # 兼容旧格式：如果只有一个staff_id（不是数组），转换为数组
        if not isinstance(staff_ids, list) and data.get('staff_id'):
            staff_ids = [data.get('staff_id')]
            if data.get('staff_name'):
                staff_names = [data.get('staff_name')]
        
        # ✅ 如果有员工信息，更新appointments表的staff_id字段（用于兼容和查询优化）
        if staff_ids and isinstance(staff_ids, list) and len(staff_ids) > 0:
            first_staff_id = parse_int(staff_ids[0])
            if first_staff_id:
                try:
                    cursor.execute('UPDATE appointments SET staff_id = ? WHERE id = ?', (first_staff_id, appointment_id))
                    print(f"[DEBUG] 已更新appointments表的staff_id为: {first_staff_id}")
                except Exception as update_error:
                    print(f"[WARN] 更新appointments表的staff_id失败: {update_error}")
        
        if staff_ids and isinstance(staff_ids, list):
            print(f"[DEBUG] 保存负责员工信息到appointment_staff表，数量: {len(staff_ids)}")
            for idx, staff_id_val in enumerate(staff_ids):
                if staff_id_val:  # 确保有值
                    try:
                        staff_id_int = parse_int(staff_id_val)
                        staff_name_val = staff_names[idx] if idx < len(staff_names) and staff_names[idx] else None
                        
                        # 如果staff_name为空，尝试从数据库查询
                        if not staff_name_val and staff_id_int:
                            cursor.execute('SELECT name_zh FROM staff WHERE id=?', (staff_id_int,))
                            staff_row = cursor.fetchone()
                            if staff_row:
                                staff_name_val = staff_row[0]
                        
                        cursor.execute('''
                            INSERT INTO appointment_staff (appointment_id, staff_id, staff_name)
                            VALUES (?, ?, ?)
                        ''', (appointment_id, staff_id_int, staff_name_val))
                        print(f"[DEBUG] 已保存负责员工到appointment_staff表: {staff_name_val} (ID: {staff_id_int})")
                    except Exception as staff_error:
                        print(f"[WARN] 保存负责员工信息失败: {staff_error}")
        
        # ✅ 如果手动输入了出生日期，更新会员的出生日期到数据库
        birthday = data.get('birthday') or ''
        if member_id and birthday:
            try:
                # 检查会员是否存在
                cursor.execute('SELECT birthday FROM members WHERE member_id = ?', (member_id,))
                member_row = cursor.fetchone()
                if member_row:
                    current_birthday = member_row[0] if member_row[0] else ''
                    # 如果会员的出生日期为空，或者手动输入了新的出生日期，则更新
                    if not current_birthday or (birthday and birthday != current_birthday):
                        cursor.execute('UPDATE members SET birthday = ? WHERE member_id = ?', (birthday, member_id))
                        print(f"✅ 已更新會員出生日期: {member_id} -> {birthday}")
            except Exception as birthday_update_error:
                print(f"⚠️ 更新會員出生日期失敗: {birthday_update_error}")
        
        conn.commit()
        if 'user_id' in session:
            log_operation(session['user_id'], 'create', 'appointment', f'新增預約: {member_id}')
        
        print(f"📋 預約創建完成 - appointment_id: {appointment_id}, member_id: {member_id}")
        
        return jsonify({
            'success': True, 
            'member_id': member_id, 
            'appointment_id': appointment_id
        })
    except Exception as e:
        if conn:
            conn.rollback()
        print(f"新增預約失敗: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        if conn:
            conn.close()

@app.route('/api/appointments/import', methods=['POST'])
@login_required
def api_import_appointments():
    """匯入預約資料（支援 CSV / Excel）"""
    # 取得上傳檔案
    upload_keys = ['importFile', 'file', 'excelFile', 'csvFile']
    uploaded_file = None
    for key in upload_keys:
        if key in request.files and request.files[key].filename:
            uploaded_file = request.files[key]
            break

    if not uploaded_file:
        return jsonify({'success': False, 'error': '未找到匯入檔案'}), 400

    filename = uploaded_file.filename
    ext = os.path.splitext(filename)[1].lower()

    try:
        file_bytes = uploaded_file.read()
    except Exception:
        file_bytes = None

    if not file_bytes:
        return jsonify({'success': False, 'error': '檔案內容為空'}), 400

    buffer = io.BytesIO(file_bytes)

    # 讀取 CSV / Excel
    try:
        if ext in ['.xlsx', '.xls']:
            df = pd.read_excel(buffer)
        elif ext in ['.csv', '.txt']:
            buffer.seek(0)
            df = pd.read_csv(buffer)
        else:
            return jsonify({'success': False, 'error': '請上傳 CSV 或 Excel 檔案'}), 400
    except Exception as e:
        print(f"[IMPORT_APPOINTMENTS] 讀取檔案失敗: {e}")
        return jsonify({'success': False, 'error': '檔案格式無法識別，請確認為 CSV 或 Excel'}), 400

    if df.empty:
        return jsonify({'success': False, 'error': '檔案沒有資料'}), 400

    # 正規化欄位名稱
    df.columns = [str(col).strip() for col in df.columns]
    columns_lower = {str(col).strip().lower(): str(col).strip() for col in df.columns}

    def value_by_alias(row_dict, aliases):
        for alias in aliases:
            key = alias.strip().lower()
            column = columns_lower.get(key)
            if not column:
                continue
            value = row_dict.get(column)
            if pd.isna(value):
                continue
            if isinstance(value, str):
                value = value.strip()
            return value
        return None

    def parse_date(value):
        if value is None or (isinstance(value, float) and pd.isna(value)):
            return None
        if isinstance(value, datetime):
            return value.strftime('%Y-%m-%d')

        if isinstance(value, (int, float)) and not pd.isna(value):
            try:
                parsed = datetime.fromordinal(datetime(1899, 12, 30).toordinal() + int(value))
                return parsed.strftime('%Y-%m-%d')
            except Exception:
                pass

        text = str(value).strip()
        if not text:
            return None

        text = text.replace('年', '-').replace('月', '-').replace('日', '').replace('/', '-')

        fallback_formats = [
            '%Y-%m-%d',
            '%d-%b-%y',
            '%d-%b-%Y',
            '%Y.%m.%d',
            '%Y%m%d',
            '%d/%m/%Y',
            '%d/%m/%y'
        ]

        try:
            parsed = pd.to_datetime(text, errors='coerce', dayfirst=False)
            if pd.isna(parsed):
                raise ValueError()
            return parsed.strftime('%Y-%m-%d')
        except Exception:
            if len(text) == 9 and text.count('-') == 2:
                parts = text.split('-')
                if len(parts[1]) == 3 and len(parts[2]) == 2:
                    try:
                        dt = datetime.strptime(text, '%d-%b-%y')
                        return dt.strftime('%Y-%m-%d')
                    except Exception:
                        pass

            for fmt in fallback_formats:
                try:
                    dt = datetime.strptime(text, fmt)
                    return dt.strftime('%Y-%m-%d')
                except Exception:
                    continue

            return None

    def parse_amount(value):
        if value is None or (isinstance(value, float) and pd.isna(value)):
            return None
        if isinstance(value, (int, float)):
            return float(value)
        text = str(value)
        if not text.strip():
            return None
        cleaned = re.sub(r'[^\d\-,\.]', '', text)
        match = re.search(r'-?\d+(?:\.\d+)?', cleaned)
        if not match:
            return None
        try:
            return float(match.group(0))
        except ValueError:
            return None

    def normalize_store_name(name):
        if not name:
            return ''
        return re.sub(r'\s+', '', str(name)).strip().lower()

    def row_has_data(row_dict):
        for val in row_dict.values():
            if isinstance(val, str) and val.strip():
                return True
            if not isinstance(val, str) and pd.notna(val):
                return True
        return False

    user_id = session.get('user_id')
    is_admin = is_super_admin(user_id)
    user_store_id = None if is_admin else get_user_store_id(user_id)

    if not is_admin and not user_store_id:
        return jsonify({'success': False, 'error': '帳號未分配分店，無法匯入預約'}), 403

    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=60, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # 取得分店映射
        store_map = {}
        try:
            cursor.execute('SELECT id, store_name FROM stores')
            for store_row in cursor.fetchall():
                if store_row['store_name']:
                    store_map[normalize_store_name(store_row['store_name'])] = store_row['id']
        except Exception as store_err:
            print(f"[IMPORT_APPOINTMENTS] 讀取分店資料失敗: {store_err}")
            # 若資料表不存在，保持 store_map 為空，之後會根據使用者分店處理

        records = df.to_dict(orient='records')
        success_count = 0
        errors = []
        total_count = 0

        imported_dates = set()

        for idx, row in enumerate(records, start=2):
            if not row_has_data(row):
                continue

            total_count += 1

            appointment_date = None
            appointment_time = None
            customer_name = None

            try:
                appointment_date = parse_date(value_by_alias(row, ['預約日期', '预约日期', 'appointment date']))
                appointment_time = normalize_time_string(value_by_alias(row, ['時間', 'time', '時段']))
                customer_name = value_by_alias(row, ['姓名', 'name', '客戶', '顧客'])
                phone = value_by_alias(row, ['電話', 'phone', '聯絡電話', '手機'])
                store_value = value_by_alias(row, ['地址', '地點', '分店', 'branch'])
                register_date = parse_date(value_by_alias(row, ['登記日期', '登记日期', 'register date']))
                deposit_date = parse_date(value_by_alias(row, ['deposit date', '訂金日期', '預付日期']))
                plan_description = value_by_alias(row, ['驗身計劃', '體檢計劃', '計劃', '方案', '體檢方案'])
                plan_amount = parse_amount(value_by_alias(row, ['plan', 'plan price', '方案價格']))
                collection_amount = parse_amount(value_by_alias(row, ['代收', 'collection', 'collection amount']))
                deposit_amount = parse_amount(value_by_alias(row, ['訂金/預付', '訂金', '預付', 'deposit amount']))
                sales_name = value_by_alias(row, ['sales name', '銷售', 'sales'])
                attendance_info = value_by_alias(row, ['出席', 'attendance'])
                complete_info = value_by_alias(row, ['complete', '完成狀態'])
                gender_raw = value_by_alias(row, ['sex', '性別', 'gender'])

                gender = None
                if gender_raw:
                    gender_text = str(gender_raw).strip().upper()
                    if gender_text in ['F', 'FEMALE', '女']:
                        gender = '女'
                    elif gender_text in ['M', 'MALE', '男']:
                        gender = '男'
                    else:
                        gender = str(gender_raw).strip()

                store_id = None
                if store_value:
                    store_id = store_map.get(normalize_store_name(store_value))
                if not store_id and user_store_id:
                    store_id = user_store_id

                if not appointment_date:
                    if register_date:
                        appointment_date = register_date
                    else:
                        try:
                            tz = pytz.timezone('Asia/Hong_Kong')
                            appointment_date = datetime.now(tz).strftime('%Y-%m-%d')
                        except Exception:
                            appointment_date = datetime.now().strftime('%Y-%m-%d')
                if not appointment_time:
                    raise ValueError('缺少預約時間')
                if not customer_name:
                    raise ValueError('缺少姓名')
                if not store_id:
                    raise ValueError('找不到對應的分店，請確認地址欄位內容或帳號分店設定')

                # 檢查重複
                cursor.execute('''
                    SELECT id FROM appointments
                    WHERE appointment_date = ? AND appointment_time = ? AND store_id = ? AND customer_name = ?
                ''', (appointment_date, appointment_time, store_id, customer_name))
                if cursor.fetchone():
                    errors.append({
                        'row': idx,
                        'customer_name': customer_name,
                        'appointment_date': appointment_date,
                        'error': '已存在相同預約，已跳過'
                    })
                    continue

                # ✅ 處理中英文名字
                # 首先檢查CSV中是否有獨立的中文名字和英文名字欄位
                csv_chinese_name = value_by_alias(row, ['中文名', '中文名字', 'name_zh', 'name zh', 'chinese name', '客戶姓名(中文)']) or ''
                csv_english_name = value_by_alias(row, ['英文名', '英文名字', 'name_en', 'name en', 'english name', '客戶姓名(英文)']) or ''
                
                name_en = ''
                
                # 如果CSV中已有獨立的中文名字和英文名字欄位，直接使用
                # 注意：只有当至少一个栏位有实际内容时才使用独立栏位
                if (csv_chinese_name and csv_chinese_name.strip()) or (csv_english_name and csv_english_name.strip()):
                    # 使用CSV中的獨立欄位
                    if csv_chinese_name and csv_chinese_name.strip():
                        customer_name = csv_chinese_name.strip()
                    # 如果有英文名字欄位，直接使用
                    if csv_english_name and csv_english_name.strip():
                        name_en = csv_english_name.strip()
                    # 如果只有英文名字栏位有值，中文名字栏位为空，则customer_name设为空，name_en存储英文名字
                    if not (csv_chinese_name and csv_chinese_name.strip()) and (csv_english_name and csv_english_name.strip()):
                        customer_name = ''  # 中文名字列为空
                        name_en = csv_english_name.strip()  # 英文名字存储到name_en
                else:
                    # 如果沒有獨立的中文名字和英文名字欄位，只有"姓名"欄位，則進行中英文分離
                    def split_customer_name(full_name):
                        """分離中英文名字"""
                        if not full_name:
                            return None, None
                        
                        full_name = str(full_name).strip()
                        if not full_name:
                            return None, None
                        
                        # 找到第一個中文字符的位置
                        chinese_start = -1
                        for i, char in enumerate(full_name):
                            if '\u4e00' <= char <= '\u9fff':
                                chinese_start = i
                                break
                        
                        chinese_name = None
                        english_name = None
                        
                        if chinese_start > 0:
                            # 有英文和中文部分
                            english_part = full_name[:chinese_start].strip()
                            chinese_part = full_name[chinese_start:].strip()
                            
                            # 進一步處理：如果中文部分後面還有英文
                            chinese_end = -1
                            for i, char in enumerate(chinese_part):
                                if '\u4e00' <= char <= '\u9fff':
                                    chinese_end = i
                                else:
                                    break
                            
                            if chinese_end >= 0:
                                pure_zh = chinese_part[:chinese_end + 1].strip()
                                extra_en = chinese_part[chinese_end + 1:].strip()
                                
                                if pure_zh:
                                    chinese_name = pure_zh
                                if english_part:
                                    english_name = english_part
                                if extra_en:
                                    english_name = (english_name + ' ' + extra_en).strip() if english_name else extra_en
                            else:
                                if chinese_part:
                                    chinese_name = chinese_part
                                if english_part:
                                    english_name = english_part
                        elif chinese_start == 0:
                            # 只有中文部分
                            chinese_name = full_name
                        else:
                            # 只有英文部分 - 这种情况下，英文应该存储到name_en，customer_name可以为空或也存储
                            # 但为了显示正确，我们将英文存储到name_en，customer_name设为空
                            chinese_name = None
                            english_name = full_name
                        
                        return chinese_name, english_name
                    
                    # 分離customer_name中的中英文
                    chinese_name, english_name_from_customer = split_customer_name(customer_name)
                    
                    # 使用分離後的結果
                    if chinese_name:
                        customer_name = chinese_name
                    else:
                        # 如果只有英文名字（没有中文），customer_name设为空，英文名字存储到name_en
                        customer_name = ''
                    
                    # 设置name_en
                    if english_name_from_customer:
                        name_en = english_name_from_customer
                
                # ✅ 查找或創建會員
                member_id = None
                id_number = value_by_alias(row, ['證件號碼', '证件号码', 'id number', 'id_number'])
                
                # 先準備 referrer_name（在創建會員之前需要用到）
                referrer_name = sales_name if sales_name else None
                
                # 先用中文名字匹配
                if customer_name:
                    # 查找所有同名會員
                    cursor.execute('SELECT member_id, name_en, phone, other_phone FROM members WHERE member_name = ? OR name_zh = ?', 
                                 (customer_name, customer_name))
                    name_matched_members = cursor.fetchall()
                    
                    if len(name_matched_members) == 1:
                        # 只找到一個同名會員，直接匹配
                        member_id = name_matched_members[0][0]
                        print(f"[IMPORT_APPOINTMENTS] 通過中文名字找到唯一會員: {member_id}")
                    elif len(name_matched_members) > 1:
                        # 找到多個同名會員，需要用英文名字或電話進一步篩選
                        print(f"[IMPORT_APPOINTMENTS] 找到 {len(name_matched_members)} 個同名會員，進行進一步匹配")
                        
                        if name_en:
                            # 如果有英文名字，用中文+英文匹配
                            filtered_members = [m for m in name_matched_members if m[1] and m[1].strip().lower() == name_en.strip().lower()]
                            if len(filtered_members) == 1:
                                member_id = filtered_members[0][0]
                                print(f"[IMPORT_APPOINTMENTS] 通過中文+英文名字匹配找到會員: {member_id}")
                            elif len(filtered_members) > 1:
                                # 如果中文+英文還是多個，再用電話篩選
                                if phone:
                                    phone_filtered = [m for m in filtered_members if (m[2] and m[2] == phone) or (m[3] and m[3] == phone)]
                                    if len(phone_filtered) == 1:
                                        member_id = phone_filtered[0][0]
                                        print(f"[IMPORT_APPOINTMENTS] 通過中文+英文+電話匹配找到會員: {member_id}")
                            # 如果英文名字篩選後沒有結果或結果不唯一，回退到用電話篩選
                            if not member_id and phone:
                                phone_filtered = [m for m in name_matched_members if (m[2] and m[2] == phone) or (m[3] and m[3] == phone)]
                                if len(phone_filtered) == 1:
                                    member_id = phone_filtered[0][0]
                                    print(f"[IMPORT_APPOINTMENTS] 英文名字匹配無結果，回退到中文名字+電話匹配找到會員: {member_id}")
                        elif phone:
                            # 如果沒有英文名字，用電話匹配
                            phone_filtered = [m for m in name_matched_members if (m[2] and m[2] == phone) or (m[3] and m[3] == phone)]
                            if len(phone_filtered) == 1:
                                member_id = phone_filtered[0][0]
                                print(f"[IMPORT_APPOINTMENTS] 通過中文名字+電話匹配找到會員: {member_id}")
                        
                        if not member_id:
                            print(f"[IMPORT_APPOINTMENTS] ⚠️ 同名會員多個但無法唯一匹配（英文名: {name_en}, 電話: {phone}），視為未找到會員")
                    else:
                        # 沒有找到同名會員
                        print(f"[IMPORT_APPOINTMENTS] ⚠️ 未找到同名會員")
                else:
                    print(f"[IMPORT_APPOINTMENTS] ⚠️ 沒有客戶姓名，無法匹配會員")
                
                # 如果CSV中沒有證件號碼，但找到了會員，自動從會員系統中查找並填充
                if not id_number and member_id:
                    try:
                        cursor.execute('SELECT id_number FROM members WHERE member_id = ?', (member_id,))
                        member_row = cursor.fetchone()
                        if member_row and member_row[0]:
                            id_number = member_row[0]
                            print(f"[IMPORT_APPOINTMENTS] ✅ CSV中沒有證件號碼，自動從會員系統({member_id})中查找並填充: {id_number}")
                    except Exception as id_lookup_err:
                        print(f"[IMPORT_APPOINTMENTS] ⚠️ 查找會員證件號碼時發生錯誤: {id_lookup_err}")
                
                # 不再自動創建會員，只匯入預約資料
                if not member_id:
                    print(f"[IMPORT_APPOINTMENTS] ⚠️ 未找到會員，將創建無會員編號的預約記錄")

                # 讀取備註列（如果存在）
                existing_notes = value_by_alias(row, ['備註', '备注', 'notes', 'note', '註釋'])
                
                # 如果備註列已有內容，使用原有內容；否則保持為空
                if existing_notes and str(existing_notes).strip():
                    notes = str(existing_notes).strip()
                else:
                    notes = None  # 備註為空時保持為空，不自動添加任何內容

                status_value = '已預約'
                def text_contains_any(text, keywords):
                    if not text:
                        return False
                    text_lower = str(text).strip().lower()
                    return any(kw in text_lower for kw in keywords)

                if complete_info and text_contains_any(complete_info, ['完成', 'complete', 'done', 'finish']):
                    status_value = '完成'
                elif attendance_info:
                    if text_contains_any(attendance_info, ['取消', 'cancel']):
                        status_value = '會員取消'
                    elif text_contains_any(attendance_info, ['缺席', 'noshow', 'no show', '未到']):
                        status_value = '缺席'

                cursor.execute('''
                    INSERT INTO appointments (
                        customer_name, name_en, customer_phone, member_id,
                        appointment_date, appointment_time, service_id,
                        service_name, service_price, store_id, notes,
                        room_id, staff_id, gender, id_type, id_number,
                    deposit_date, deposit_amount, collection_amount,
                    balance, referrer_name, register_date, appointment_category, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    customer_name,
                    name_en or '',
                    phone,
                    member_id,  # 使用找到或創建的會員ID
                    appointment_date,
                    appointment_time,
                    None,
                    plan_description,
                    plan_amount,
                    store_id,
                    notes,
                    None,
                    None,
                    gender,
                    None,
                    id_number,  # 使用證件號碼
                    deposit_date,
                    deposit_amount,
                    collection_amount,
                    None,
                    referrer_name,  # 使用referrer_name而不是sales_name
                    register_date,
                    '體檢',
                    status_value
                ))
                
                print(f"[IMPORT_APPOINTMENTS] 💾 插入預約記錄 - ID: {cursor.lastrowid}, 會員ID: {member_id or '無'}, 客戶: {customer_name}")

                appointment_id = cursor.lastrowid

                if appointment_date:
                    imported_dates.add(appointment_date)

                if plan_description:
                    try:
                        cursor.execute('''
                            INSERT INTO appointment_services (appointment_id, service_id, service_name, service_price)
                            VALUES (?, ?, ?, ?)
                        ''', (
                            appointment_id,
                            None,
                            plan_description,
                            plan_amount or 0
                        ))
                    except Exception as service_err:
                        print(f"[IMPORT_APPOINTMENTS] 寫入 appointment_services 失敗: {service_err}")

                success_count += 1

            except Exception as row_err:
                errors.append({
                    'row': idx,
                    'customer_name': customer_name,
                    'appointment_date': appointment_date,
                    'error': str(row_err)
                })

        conn.commit()

        log_operation(user_id, 'import', 'appointment', f'匯入預約 {success_count} 筆，失敗 {len(errors)} 筆')

        return jsonify({
            'success': True,
            'success_count': success_count,
            'error_count': len(errors),
            'total_count': total_count,
            'errors': errors,
            'imported_dates': sorted(imported_dates)
        })

    except Exception as e:
        if conn:
            conn.rollback()
        print(f"[IMPORT_APPOINTMENTS] 匯入預約發生錯誤: {e}")
        return jsonify({'success': False, 'error': f'匯入過程發生錯誤: {e}'}), 500
    finally:
        if conn:
            conn.close()

@app.route('/api/appointments', methods=['GET'])
@login_required
def get_appointments():
    try:
        # 根據請求來源判斷是預約管理還是預約記錄
        referer = request.headers.get('Referer', '')
        source = request.args.get('source', '')
        
        if 'waiting_area' in referer or source == 'waiting_area':
            module_name = 'waiting_area'
            log_message = '查詢等候區列表'
        elif 'appointment_records' in referer:
            module_name = 'appointment_records'
            log_message = '查詢預約記錄列表'
        else:
            module_name = 'appointment'
            log_message = '查詢預約管理列表'
        
        if 'user_id' in session:
            log_operation(session['user_id'], 'view', module_name, log_message)
        
        # 檢查用戶權限和商店過濾
        user_id = session.get('user_id')
        if not user_id:
            return jsonify({'success': False, 'appointments': [], 'error': '未登入'}), 401
        
        # 檢查是否為超級管理員
        is_admin = is_super_admin(user_id)
        user_store_id = None if is_admin else get_user_store_id(user_id)
        
        conn = sqlite3.connect(DATABASE_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 确保appointment_staff表存在（如果不存在则创建）
        try:
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='appointment_staff'")
            if not cursor.fetchone():
                print("[INFO] appointment_staff表不存在，正在创建...")
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS appointment_staff (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        appointment_id INTEGER NOT NULL,
                        staff_id INTEGER NOT NULL,
                        staff_name TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY (appointment_id) REFERENCES appointments(id) ON DELETE CASCADE,
                        FOREIGN KEY (staff_id) REFERENCES staff(id)
                    )
                ''')
                cursor.execute('CREATE INDEX IF NOT EXISTS idx_appointment_staff_appointment_id ON appointment_staff(appointment_id)')
                cursor.execute('CREATE INDEX IF NOT EXISTS idx_appointment_staff_staff_id ON appointment_staff(staff_id)')
                conn.commit()
                print("[INFO] ✅ appointment_staff表已创建")
        except Exception as e:
            print(f"[WARN] 检查/创建appointment_staff表时出错: {e}")
            try:
                conn.rollback()
            except:
                pass
        
        # 獲取查詢參數
        date = request.args.get('date')
        store_id = request.args.get('store_id')
        status = request.args.get('status')
        appointment_category = request.args.get('appointment_category')
        customer_name = request.args.get('customer_name')
        phone = request.args.get('phone')
        # 新增：支援以會員編號/證件號碼過濾
        member_id_filter = request.args.get('member_id')
        id_number_filter = request.args.get('id_number')
        # 新增：支援指定單筆ID
        id_exact = request.args.get('id')
        view = request.args.get('view')  # 可選: all | last_30 | day(默認)
        page = int(request.args.get('page', 1))
        page_size = int(request.args.get('page_size', 20))
        
        # 構建基礎 SQL 查詢
        sql = '''
        SELECT a.id, a.member_id, 
        -- ✅ 補全中文名字：優先使用預約記錄，如果為空則使用會員的name_zh或member_name
        COALESCE(NULLIF(TRIM(a.customer_name), ''), NULLIF(TRIM(m.name_zh), ''), NULLIF(TRIM(m.member_name), '')) as customer_name,
        -- ✅ 同時返回預約記錄本身的原始值，用於判斷是否需要更新數據庫
        a.customer_name AS appointment_customer_name,
        a.name_en, 
        -- ✅ 補全電話：優先使用預約記錄，如果為空則使用會員的phone
        COALESCE(NULLIF(TRIM(a.customer_phone), ''), NULLIF(TRIM(m.phone), '')) as customer_phone,
        -- ✅ 同時返回預約記錄本身的原始值
        a.customer_phone AS appointment_customer_phone,
        a.customer_email,
        a.appointment_date, a.appointment_time, a.service_id, a.service_name, a.service_price,
        a.staff_id, a.duration_minutes, a.status, a.notes, a.reminder_sent, a.store_id,
        a.appointment_category, a.created_at, a.updated_at,
        a.id_number AS appointment_id_number,
        -- ✅ 補全性別：優先使用預約記錄，如果為空則使用會員的gender
        COALESCE(NULLIF(TRIM(a.gender), ''), NULLIF(TRIM(m.gender), '')) as gender,
        -- ✅ 同時返回預約記錄本身的原始值
        a.gender AS appointment_gender,
        a.id_type, a.deposit_date, a.deposit_amount, a.collection_amount, 
        a.balance, a.referrer_name, a.register_date, a.room_id, 
        -- ✅ 補全出生日期：優先使用預約記錄，如果為空則使用會員的birthday
        COALESCE(NULLIF(TRIM(a.birthday), ''), NULLIF(TRIM(m.birthday), '')) as birthday,
        -- ✅ 同時返回預約記錄本身的原始值
        a.birthday AS appointment_birthday,
        r.room_name, 
        (CASE WHEN s.id IS NULL THEN '' ELSE IFNULL(s.name_zh,'') END) AS staff_name,
        m.id_number AS member_id_number, m.name_en AS member_name_en,
        st.store_name AS store_name,
        -- 如果通過會員編號找不到，嘗試通過證件號碼查找
        -- 優先使用預約記錄本身的name_en，如果沒有則使用會員的name_en，最後嘗試通過證件號碼查找
        -- ✅ 使用 NULLIF(TRIM(...), '') 處理空字符串，確保空字符串被視為 NULL，COALESCE 才能正確回退
        COALESCE(NULLIF(TRIM(a.name_en), ''), NULLIF(TRIM(m.name_en), ''), 
                 NULLIF(TRIM((SELECT name_en FROM members WHERE id_number = a.id_number LIMIT 1)), '')) as name_en_final,
        COALESCE(NULLIF(TRIM(m.id_number), ''), NULLIF(TRIM(a.id_number), ''),
                 NULLIF(TRIM((SELECT id_number FROM members WHERE id_number = a.id_number LIMIT 1)), '')) as id_number_final
        FROM appointments a
        LEFT JOIN rooms r ON a.room_id = r.id
        LEFT JOIN staff s ON CAST(a.staff_id AS TEXT) = CAST(s.id AS TEXT)
        LEFT JOIN members m ON a.member_id = m.member_id
        LEFT JOIN stores st ON CAST(a.store_id AS TEXT) = CAST(st.id AS TEXT)
        '''
    
        # 構建 WHERE 條件
        where_conditions = []
        params = []
        
        # 如果不是超級管理員，添加商店過濾；未配置分店則 403
        if not is_admin and not user_store_id:
            conn.close()
            return jsonify({'success': False, 'appointments': [], 'error': '帳號未分配分店，請先在用戶管理設定分店'}), 403
        if not is_admin and user_store_id:
            try:
                cursor.execute('SELECT store_name FROM stores WHERE id=?', (user_store_id,))
                srow = cursor.fetchone()
                user_store_name = srow[0] if srow else ''
            except Exception:
                user_store_name = ''
            where_conditions.append('(CAST(a.store_id AS TEXT) = CAST(? AS TEXT) OR a.store_id = ?)')
            params.extend([user_store_id, user_store_name])
    
        # appointment_records 頁面若未帶任何篩選，預設顯示最近30天
        no_user_filters = not date and not store_id and not status and not customer_name and not phone and not view
        if module_name == 'appointment_records' and no_user_filters:
            view = 'last_30'

        if id_exact:
            where_conditions.append('a.id = ?')
            params.append(id_exact)
            # 明確視為查看單筆，不再套用其他日期預設
            view = 'all'
        elif date:
            # 指定具體日期（支持多种日期格式）
            # 如果date是 YYYY-MM-DD 格式，直接使用
            # 如果是其他格式，尝试转换
            where_conditions.append('a.appointment_date = ?')
            params.append(date)
            # 等候区调试：记录日期条件
            if module_name == 'waiting_area':
                print(f"[WAITING_AREA] 添加日期条件: appointment_date = '{date}'")
        elif view == 'all':
            # 顯示所有記錄，不加日期條件
            # 但对于等候区且没有指定日期时，自动使用今天的日期（香港时区）
            if module_name == 'waiting_area' and status == '到達' and not date:
                try:
                    hk_tz = pytz.timezone('Asia/Hong_Kong')
                    today_hk = datetime.now(hk_tz).strftime('%Y-%m-%d')
                    where_conditions.append('a.appointment_date = ?')
                    params.append(today_hk)
                    print(f"[WAITING_AREA] 等候区自动使用今天日期（香港时区）: {today_hk}")
                except Exception as e:
                    print(f"[WAITING_AREA] 时区处理失败，使用SQLite date函数: {e}")
                    where_conditions.append('a.appointment_date = date("now")')
                    print(f"[WAITING_AREA] 等候区自动使用今天日期: date('now')")
            pass
        elif view == 'last_30':
            # 顯示最近30天
            where_conditions.append('a.appointment_date >= date("now", "-30 day")')
        # 等候区特殊处理：如果没有指定日期，只显示今天（00:00为界限）的"到達"状态预约
        # ✅ 使用香港时区来判断"今天"，确保0点之后预约的记录能正确显示
        if module_name == 'waiting_area' and status == '到達':
            if not date:
                # 使用香港时区获取今天的日期
                try:
                    hk_tz = pytz.timezone('Asia/Hong_Kong')
                    today_hk = datetime.now(hk_tz).strftime('%Y-%m-%d')
                    where_conditions.append('a.appointment_date = ?')
                    params.append(today_hk)
                    print(f"[WAITING_AREA] 等候区自动使用今天日期（香港时区）: {today_hk}")
                except Exception as e:
                    # 如果时区处理失败，回退到使用SQLite的date函数
                    print(f"[WAITING_AREA] 时区处理失败，使用SQLite date函数: {e}")
                    where_conditions.append('a.appointment_date = date("now")')
                    print(f"[WAITING_AREA] 等候区自动使用今天日期: date('now') (00:00为界限)")
            else:
                # 如果前端传递了日期，使用该日期（精确匹配）
                where_conditions.append('a.appointment_date = ?')
                params.append(date)
                print(f"[WAITING_AREA] 等候区使用前端传递的日期: {date}")
        # 如果無任何篩選且未指定view，為了兼容舊行為，預設顯示今天
        elif not date and not store_id and not status and not customer_name and not phone:
            where_conditions.append('a.appointment_date = date("now")')
    
        if store_id:
            where_conditions.append('a.store_id = ?')
            params.append(store_id)
    
        if status:
            where_conditions.append('a.status = ?')
            params.append(status)
            # ✅ 等候区调试日志
            if module_name == 'waiting_area':
                print(f"[WAITING_AREA] 筛选状态: {status}, 日期: {date}, SQL条件数量: {len(where_conditions)}")
        else:
            # 預約記錄頁預設排除「到達」
            if module_name == 'appointment_records':
                where_conditions.append("(a.status IS NULL OR a.status <> '到達')")
        
        if appointment_category:
            where_conditions.append('a.appointment_category = ?')
            params.append(appointment_category)
    
        if customer_name:
            where_conditions.append('a.customer_name LIKE ?')
            params.append(f'%{customer_name}%')
    
        if phone:
            where_conditions.append('(a.customer_phone LIKE ? OR a.phone LIKE ?)')
            params.extend([f'%{phone}%', f'%{phone}%'])

        # 會員編號過濾：同時兼容缺少 member_id 但有 id_number 的紀錄
        if member_id_filter:
            # 以會員編號匹配；若預約缺少 member_id，則用該會員的證件號或姓名作備援
            where_conditions.append('(' 
                                    'TRIM(CAST(a.member_id AS TEXT)) = TRIM(CAST(? AS TEXT)) '
                                    'OR a.id_number = (SELECT id_number FROM members WHERE member_id = ? LIMIT 1) '
                                    'OR a.customer_name = (SELECT member_name FROM members WHERE member_id = ? LIMIT 1)'
                                    ')')
            params.extend([member_id_filter, member_id_filter, member_id_filter])

        # 證件號碼過濾
        if id_number_filter:
            where_conditions.append('(a.id_number LIKE ? OR m.id_number LIKE ?)')
            params.extend([f'%{id_number_filter}%', f'%{id_number_filter}%'])
    
        # own 限制：等候區/預約頁面若為 only-own，僅顯示自己負責或自己跟進會員的記錄
        # 兼容：a.staff_id 可能為數字ID/員工編號/含空格文本；同時比對 members.m.follow_staff
        only_own, staff_id, staff_code, staff_name = user_has_own_scope(user_id)
        if only_own and (staff_id or staff_code or staff_name):
            staff_conds = []
            # 1) 直接負責員工 = 自己
            if staff_id is not None and staff_id != '':
                staff_conds.append('CAST(a.staff_id AS TEXT) = CAST(? AS TEXT)')
                params.append(staff_id)
                # 會員跟進員工 = 自己
                staff_conds.append('CAST(m.follow_staff AS TEXT) = CAST(? AS TEXT)')
                params.append(staff_id)
            if staff_code:
                staff_conds.append('CAST(a.staff_id AS TEXT) = CAST(? AS TEXT)')
                params.append(staff_code)
                staff_conds.append('a.staff_id LIKE ?')
                params.append(f'%{staff_code}%')
                # 會員跟進員工 = 自己（員工編號或包含編號的文本）
                staff_conds.append('CAST(m.follow_staff AS TEXT) = CAST(? AS TEXT)')
                params.append(staff_code)
                staff_conds.append('m.follow_staff LIKE ?')
                params.append(f'%{staff_code}%')
            if staff_name:
                # 直接比對負責員工姓名（若有）
                staff_conds.append('a.staff_name LIKE ?')
                params.append(f'%{staff_name}%')
                # 會員跟進員工姓名包含自己
                staff_conds.append('m.follow_staff LIKE ?')
                params.append(f'%{staff_name}%')
            if staff_conds:
                where_conditions.append('(' + ' OR '.join(staff_conds) + ')')
        # 添加 WHERE 子句
        if where_conditions:
            sql += ' WHERE ' + ' AND '.join(where_conditions)
        else:
            # 無任何條件時，避免撈全庫；統一預設為最近30天
            sql += ' WHERE a.appointment_date >= date("now", "-30 day")'
    
        # 添加排序
        sql += ' ORDER BY a.appointment_date DESC, a.appointment_time ASC'
    
        # 執行查詢
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        data = [dict(row) for row in rows]
        
        # ✅ 等候区调试日志
        if module_name == 'waiting_area':
            print(f"[WAITING_AREA] 查询参数: date={date}, status={status}, store_id={store_id}")
            print(f"[WAITING_AREA] 查询条件: {where_conditions}")
            print(f"[WAITING_AREA] 查询结果数量: {len(data)}")
            if len(data) == 0:
                print(f"[WAITING_AREA] ⚠️ 没有找到符合条件的预约")
                print(f"[WAITING_AREA] 提示: 请检查是否有状态为'到達'且日期为'{date}'的预约")
                # 检查数据库中实际存在的数据
                try:
                    cursor.execute('SELECT id, customer_name, appointment_date, status FROM appointments WHERE status = ? LIMIT 5', (status,))
                    check_rows = cursor.fetchall()
                    print(f"[WAITING_AREA] 数据库中状态为'{status}'的预约数量（前5条）:")
                    for check_row in check_rows:
                        print(f"[WAITING_AREA]   - ID={check_row[0]}, 客户={check_row[1]}, 日期={check_row[2]}, 状态={check_row[3]}")
                    # 检查今天的预约
                    cursor.execute("SELECT id, customer_name, appointment_date, status FROM appointments WHERE appointment_date = date('now') LIMIT 5")
                    today_rows = cursor.fetchall()
                    print(f"[WAITING_AREA] 今天的所有预约（前5条）:")
                    for today_row in today_rows:
                        print(f"[WAITING_AREA]   - ID={today_row[0]}, 客户={today_row[1]}, 日期={today_row[2]}, 状态={today_row[3]}")
                except Exception as e:
                    print(f"[WAITING_AREA] 检查数据库时出错: {e}")
            else:
                print(f"[WAITING_AREA] ✅ 找到 {len(data)} 条记录")
                for i, row in enumerate(data[:3], 1):  # 只显示前3条
                    print(f"[WAITING_AREA]   {i}. ID={row.get('id')}, 客户={row.get('customer_name')}, "
                          f"日期={row.get('appointment_date')}, 状态={row.get('status')}")
    
        # 防呆：staff_name 為 None 時強制設為空字串，並初始化staff_names_display
        for row in data:
            if row.get('staff_name') is None:
                row['staff_name'] = ''
            
            # 如果staff_names_display还没有设置，使用staff_name作为初始值
            if 'staff_names_display' not in row or not row.get('staff_names_display'):
                if row.get('staff_name') and row.get('staff_name').strip():
                    row['staff_names_display'] = row.get('staff_name')
        
        # ✅ 自动关联会员编号并补全字段（必须在处理name_en之前执行）：
        # 1. 如果预约记录的member_id为空，尝试通过电话或证件号码查找会员
        # 2. 如果预约记录有member_id但字段为空，从会员表补全字段
        for row in data:
            member_id = row.get('member_id')
            has_member_id = member_id and str(member_id).strip() != ''
            
            # 调试：记录当前行的状态
            print(f"[DEBUG] 预约ID: {row.get('id')}, member_id: '{member_id}', has_member_id: {has_member_id}, customer_name: '{row.get('customer_name')}', name_en: '{row.get('name_en')}', customer_phone: '{row.get('customer_phone')}'")
            
            # 如果预约记录有member_id但字段为空，尝试从会员表补全
            if has_member_id:
                # ✅ 检查是否需要补全字段：检查预约记录本身的原始值，而不是SQL补全后的值
                # 这样即使SQL已经补全了显示值，如果预约记录本身为空，也会更新数据库
                appointment_customer_name = row.get('appointment_customer_name')
                appointment_name_en = row.get('name_en')  # name_en没有COALESCE，所以直接使用
                appointment_customer_phone = row.get('appointment_customer_phone')
                appointment_id_number = row.get('appointment_id_number')
                appointment_gender = row.get('appointment_gender')
                appointment_birthday = row.get('appointment_birthday')
                
                customer_name_empty = not appointment_customer_name or str(appointment_customer_name).strip() == ''
                name_en_empty = not appointment_name_en or str(appointment_name_en).strip() == ''
                customer_phone_empty = not appointment_customer_phone or str(appointment_customer_phone).strip() == ''
                id_number_empty = not appointment_id_number or str(appointment_id_number).strip() == ''
                gender_empty = not appointment_gender or str(appointment_gender).strip() == ''
                birthday_empty = not appointment_birthday or str(appointment_birthday).strip() == ''
                
                needs_fill = customer_name_empty or name_en_empty or customer_phone_empty or id_number_empty or gender_empty or birthday_empty
                
                print(f"[DEBUG] 预约ID: {row.get('id')}, member_id: '{member_id}', needs_fill: {needs_fill}")
                print(f"[DEBUG]   原始值 - customer_name: '{appointment_customer_name}', name_en: '{appointment_name_en}', customer_phone: '{appointment_customer_phone}'")
                print(f"[DEBUG]   空值检查 - customer_name_empty: {customer_name_empty}, name_en_empty: {name_en_empty}, customer_phone_empty: {customer_phone_empty}")
                
                if needs_fill:
                    print(f"[DEBUG] 需要补全字段 - 预约ID: {row.get('id')}, 原始值 - customer_name: '{appointment_customer_name}', name_en: '{appointment_name_en}', customer_phone: '{appointment_customer_phone}'")
                    try:
                        cursor.execute('''
                            SELECT member_name, name_zh, name_en, phone, id_number, gender, birthday
                            FROM members 
                            WHERE member_id = ?
                        ''', (member_id,))
                        member_info = cursor.fetchone()
                        
                        if member_info:
                            member_name, name_zh, name_en, member_phone, member_id_number, member_gender, member_birthday = member_info
                            
                            # 构建更新SQL语句
                            update_sets = []
                            update_values = []
                            
                            # 补全中文名字（优先使用name_zh，其次member_name）
                            # 检查预约记录本身的原始值
                            if customer_name_empty:
                                if name_zh:
                                    row['customer_name'] = name_zh
                                    row['appointment_customer_name'] = name_zh  # 同时更新原始值引用
                                    update_sets.append('customer_name=?')
                                    update_values.append(name_zh)
                                    print(f"[DEBUG] 补全中文名字: '{name_zh}'")
                                elif member_name:
                                    row['customer_name'] = member_name
                                    row['appointment_customer_name'] = member_name
                                    update_sets.append('customer_name=?')
                                    update_values.append(member_name)
                                    print(f"[DEBUG] 补全中文名字: '{member_name}'")
                            
                            # 补全英文名字
                            if name_en_empty:
                                if name_en:
                                    row['name_en'] = name_en
                                    row['customer_name_en'] = name_en
                                    # ✅ 同时更新name_en_final，确保前端能正确显示
                                    row['name_en_final'] = name_en
                                    update_sets.append('name_en=?')
                                    update_values.append(name_en)
                                    print(f"[DEBUG] 补全英文名字: '{name_en}'")
                            
                            # 补全电话
                            if customer_phone_empty:
                                if member_phone:
                                    row['customer_phone'] = member_phone
                                    row['appointment_customer_phone'] = member_phone
                                    update_sets.append('customer_phone=?')
                                    update_values.append(member_phone)
                                    print(f"[DEBUG] 补全电话: '{member_phone}'")
                            
                            # 补全证件号码
                            if id_number_empty:
                                if member_id_number:
                                    row['id_number'] = member_id_number
                                    row['appointment_id_number'] = member_id_number
                                    update_sets.append('id_number=?')
                                    update_values.append(member_id_number)
                                    print(f"[DEBUG] 补全证件号码: '{member_id_number}'")
                            
                            # 补全性别
                            if gender_empty:
                                if member_gender:
                                    row['gender'] = member_gender
                                    row['appointment_gender'] = member_gender
                                    update_sets.append('gender=?')
                                    update_values.append(member_gender)
                                    print(f"[DEBUG] 补全性别: '{member_gender}'")
                            
                            # 补全出生日期
                            if birthday_empty:
                                if member_birthday:
                                    row['birthday'] = member_birthday
                                    row['appointment_birthday'] = member_birthday
                                    update_sets.append('birthday=?')
                                    update_values.append(member_birthday)
                                    print(f"[DEBUG] 补全出生日期: '{member_birthday}'")
                            
                            # ✅ 如果有需要更新的字段，更新数据库
                            if update_sets:
                                appointment_id = row.get('id')
                                update_values.append(appointment_id)
                                update_sql = f"UPDATE appointments SET {', '.join(update_sets)} WHERE id=?"
                                cursor.execute(update_sql, update_values)
                                print(f"✅ 已更新数据库 - 预约ID: {appointment_id}, 更新字段: {', '.join([s.replace('=?', '') for s in update_sets])}")
                            
                            print(f"✅ 从会员表补全字段 - 预约ID: {row.get('id')}, 会员编号: {member_id}, customer_name: '{row.get('customer_name')}', name_en: '{row.get('name_en')}', customer_phone: '{row.get('customer_phone')}', member_id: '{row.get('member_id')}'")
                        else:
                            print(f"[DEBUG] 找不到会员信息 - 预约ID: {row.get('id')}, 会员编号: {member_id}")
                    except Exception as e:
                        print(f"⚠️ 从会员表补全字段失败: {e}")
                        import traceback
                        traceback.print_exc()
            
            # 如果预约记录的member_id为空，尝试通过电话或证件号码查找会员
            if not has_member_id:
                phone = row.get('customer_phone') or ''
                id_number = row.get('appointment_id_number') or row.get('id_number') or ''
                
                # 尝试通过电话查找会员
                found_member = None
                if phone:
                    cursor.execute('SELECT member_id, phone, id_number FROM members WHERE phone = ? LIMIT 1', (phone,))
                    found_member = cursor.fetchone()
                
                # 如果通过电话没找到，尝试通过证件号码查找
                if not found_member and id_number:
                    cursor.execute('SELECT member_id, phone, id_number FROM members WHERE id_number = ? LIMIT 1', (id_number,))
                    found_member = cursor.fetchone()
                
                if found_member:
                    found_member_id = found_member[0]
                    
                    if found_member_id and str(found_member_id).strip():
                        # 找到了会员且有编号，更新预约记录的member_id
                        appointment_id = row.get('id')
                        if appointment_id:
                            try:
                                cursor.execute('UPDATE appointments SET member_id = ? WHERE id = ?', (found_member_id, appointment_id))
                                row['member_id'] = found_member_id
                                
                                # ✅ 从会员表补全其他字段到返回数据和数据库
                                cursor.execute('''
                                    SELECT member_name, name_zh, name_en, phone, id_number, gender, birthday
                                    FROM members 
                                    WHERE member_id = ?
                                ''', (found_member_id,))
                                member_info = cursor.fetchone()
                                
                                if member_info:
                                    member_name, name_zh, name_en, member_phone, member_id_number, member_gender, member_birthday = member_info
                                    
                                    # 构建更新SQL语句
                                    update_sets = []
                                    update_values = []
                                    
                                    # 补全中文名字（优先使用name_zh，其次member_name）
                                    if not row.get('customer_name') or str(row.get('customer_name', '')).strip() == '':
                                        if name_zh:
                                            row['customer_name'] = name_zh
                                            update_sets.append('customer_name=?')
                                            update_values.append(name_zh)
                                        elif member_name:
                                            row['customer_name'] = member_name
                                            update_sets.append('customer_name=?')
                                            update_values.append(member_name)
                                    
                                    # 补全英文名字
                                    if not row.get('name_en') or str(row.get('name_en', '')).strip() == '':
                                        if name_en:
                                            row['name_en'] = name_en
                                            row['customer_name_en'] = name_en
                                            # ✅ 同时更新name_en_final，确保前端能正确显示
                                            row['name_en_final'] = name_en
                                            update_sets.append('name_en=?')
                                            update_values.append(name_en)
                                    
                                    # 补全电话
                                    if not row.get('customer_phone') or str(row.get('customer_phone', '')).strip() == '':
                                        if member_phone:
                                            row['customer_phone'] = member_phone
                                            update_sets.append('customer_phone=?')
                                            update_values.append(member_phone)
                                    
                                    # 补全证件号码
                                    if not row.get('id_number') or str(row.get('id_number', '')).strip() == '':
                                        if member_id_number:
                                            row['id_number'] = member_id_number
                                            update_sets.append('id_number=?')
                                            update_values.append(member_id_number)
                                    
                                    # 补全性别
                                    if not row.get('gender') or str(row.get('gender', '')).strip() == '':
                                        if member_gender:
                                            row['gender'] = member_gender
                                            update_sets.append('gender=?')
                                            update_values.append(member_gender)
                                    
                                    # 补全出生日期
                                    if not row.get('birthday') or str(row.get('birthday', '')).strip() == '':
                                        if member_birthday:
                                            row['birthday'] = member_birthday
                                            update_sets.append('birthday=?')
                                            update_values.append(member_birthday)
                                    
                                    # ✅ 如果有需要更新的字段，更新数据库
                                    if update_sets:
                                        update_values.append(appointment_id)
                                        update_sql = f"UPDATE appointments SET {', '.join(update_sets)} WHERE id=?"
                                        cursor.execute(update_sql, update_values)
                                        print(f"✅ 已更新数据库 - 预约ID: {appointment_id}, 更新字段: {', '.join([s.replace('=?', '') for s in update_sets])}")
                                    
                                    print(f"✅ 自动关联会员并补全信息 - 预约ID: {appointment_id}, 会员编号: {found_member_id}, customer_name: {row.get('customer_name')}, name_en: {row.get('name_en')}, customer_phone: {row.get('customer_phone')}, member_id: {row.get('member_id')}")
                                else:
                                    print(f"✅ 自动关联会员编号 - 预约ID: {appointment_id}, 会员编号: {found_member_id}, 电话: {phone}")
                            except Exception as e:
                                print(f"⚠️ 更新预约会员编号失败: {e}")
                    else:
                        # 找到了会员但没有编号，生成编号并更新
                        appointment_id = row.get('id')
                        if appointment_id and phone:
                            try:
                                # 生成会员编号（按数字排序）
                                cursor.execute("SELECT MAX(CAST(SUBSTR(member_id, 2) AS INTEGER)) FROM members WHERE member_id LIKE 'D%' AND LENGTH(member_id) = 7")
                                row_member = cursor.fetchone()
                                if row_member and row_member[0] is not None:
                                    num = row_member[0]
                                else:
                                    num = 0
                                next_num = num + 1
                                new_member_id = f"D{next_num:06d}"
                                
                                # 更新会员表的member_id
                                cursor.execute('UPDATE members SET member_id = ? WHERE phone = ?', (new_member_id, phone))
                                
                                # 更新预约记录的member_id
                                cursor.execute('UPDATE appointments SET member_id = ? WHERE id = ?', (new_member_id, appointment_id))
                                
                                row['member_id'] = new_member_id
                                print(f"✅ 自动生成并关联会员编号 - 预约ID: {appointment_id}, 会员编号: {new_member_id}, 电话: {phone}")
                                
                                # 记录操作日志
                                if 'user_id' in session:
                                    log_operation(session['user_id'], 'update', 'member', f'自動生成會員編號: {new_member_id} (從預約關聯)')
                            except Exception as e:
                                print(f"⚠️ 生成会员编号失败: {e}")
                                import traceback
                                traceback.print_exc()
        
        # 提交自动关联的更改
        try:
            conn.commit()
        except Exception as e:
            print(f"⚠️ 提交自动关联会员编号失败: {e}")
            conn.rollback()
        
        # ✅ 现在处理name_en和customer_name_en（在补全逻辑之后）
        for row in data:
            # 確保customer_name正確（優先使用appointments表中的值）
            # 注意：如果customer_name為空，不應該從name_en獲取，因為這會導致英文名字顯示在中文名字列
            # 如果customer_name為空，保持為空，英文名字應該顯示在name_en列
            
            # ✅ 使用SQL查询中已经补全的customer_name（如果预约记录为空，已从会员表补全）
            # SQL查询中已经使用COALESCE补全了customer_name，这里直接使用即可
            
            # 使用最终计算出的英文姓名和证件号码
            # 优先使用name_en_final，如果没有则使用预约记录本身的name_en，最后使用会员的name_en
            # ✅ 注意：如果name_en已经在补全逻辑中被设置，优先使用它
            name_en_final = row.get('name_en_final') or ''
            name_en_appointment = (row.get('name_en') or '').strip()
            name_en_member = (row.get('member_name_en') or '').strip()
            
            # ✅ 如果name_en已经被补全逻辑设置过（有值且不是空字符串），优先使用它
            if name_en_appointment and name_en_appointment != '':
                # name_en已经被补全，直接使用
                row['name_en'] = name_en_appointment
                row['customer_name_en'] = name_en_appointment
            elif name_en_final:
                row['name_en'] = name_en_final
                row['customer_name_en'] = name_en_final
            elif name_en_member:
                row['name_en'] = name_en_member
                row['customer_name_en'] = name_en_member
            else:
                row['name_en'] = ''
                row['customer_name_en'] = ''
            
            # 证件号码：优先使用id_number_final，如果没有则使用预约记录本身的id_number，最后使用会员的id_number
            id_number_final = (row.get('id_number_final') or '').strip()
            id_number_appointment = (row.get('appointment_id_number') or '').strip()
            id_number_member = (row.get('member_id_number') or '').strip()
            
            if id_number_final:
                row['id_number'] = id_number_final
            elif id_number_appointment:
                row['id_number'] = id_number_appointment
            elif id_number_member:
                row['id_number'] = id_number_member
            else:
                row['id_number'] = row.get('id_number') or ''
            
            # 確保customer_phone正確
            if 'customer_phone' not in row:
                row['customer_phone'] = row.get('customer_phone', '')
        
        # 获取每个预约的多服务信息
        for row in data:
            appointment_id = row['id']
            cursor.execute('''
                SELECT service_id, service_name, service_price 
                FROM appointment_services 
                WHERE appointment_id = ? 
                ORDER BY id
            ''', (appointment_id,))
            services = cursor.fetchall()
            
            if services:
                # 构建服务数组
                services_list = []
                service_names = []
                service_prices = []
                service_ids = []
                
                for service in services:
                    service_id_val = service[0]
                    service_name_val = service[1]
                    service_price_val = service[2] or 0
                    
                    services_list.append({
                        'service_id': service_id_val,
                        'service_name': service_name_val,
                        'service_price': service_price_val
                    })
                    
                    if service_name_val and service_name_val.strip():
                        service_names.append(service_name_val)
                    if service_price_val:
                        service_prices.append(service_price_val)
                    if service_id_val:
                        service_ids.append(service_id_val)
                
                # 保存服务数组
                row['services'] = services_list
                
                if service_names:
                    # 如果服务名称太长，截断并添加...
                    all_service_names = ', '.join(service_names)
                    if len(all_service_names) > 50:  # 限制长度
                        row['service_names_display'] = all_service_names[:47] + '...'
                    else:
                        row['service_names_display'] = all_service_names
                    
                    # 保存第一个服务的ID（用于编辑表单）
                    if service_ids:
                        row['service_id'] = service_ids[0]
                    
                    # 计算总价格
                    total_price = sum(service_prices) if service_prices else 0
                    row['total_service_price'] = total_price
                    row['service_count'] = len(service_names)
                else:
                    # 如果appointment_services表中的服務名稱為空，使用appointments表中的service_name
                    row['service_names_display'] = row.get('service_name', '') or '未指定服務'
                    row['total_service_price'] = row.get('service_price', 0)
                    row['service_count'] = 1 if row.get('service_name') else 0
            else:
                # 如果没有关联服务，使用原有的service_name
                row['services'] = []
                if row.get('service_name'):
                    # 如果有单个服务，也添加到services数组中
                    row['services'] = [{
                        'service_id': row.get('service_id'),
                        'service_name': row.get('service_name'),
                        'service_price': row.get('service_price', 0)
                    }]
                row['service_names_display'] = row.get('service_name', '') or '未指定服務'
                row['total_service_price'] = row.get('service_price', 0)
                row['service_count'] = 1 if row.get('service_name') else 0
            
            # ✅ 获取多个负责员工信息
            try:
                # 检查表是否存在
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='appointment_staff'")
                table_exists = cursor.fetchone()
                
                if table_exists:
                    cursor.execute('''
                        SELECT ast.staff_id, ast.staff_name, s.staff_code, s.name_zh, s.name_en
                        FROM appointment_staff ast
                        LEFT JOIN staff s ON ast.staff_id = s.id
                        WHERE ast.appointment_id = ? 
                        ORDER BY ast.id
                    ''', (appointment_id,))
                    staff_list = cursor.fetchall()
                    
                    # 调试日志：检查顾问数据（所有模块都打印，方便排查）
                    print(f"[DEBUG] 预约ID={appointment_id}, appointment_staff查询结果: {len(staff_list)}条记录")
                    for staff_item in staff_list:
                        print(f"[DEBUG]   - staff_id={staff_item[0]}, staff_name={staff_item[1]}, staff_code={staff_item[2] if len(staff_item) > 2 else 'N/A'}, name_zh={staff_item[3] if len(staff_item) > 3 else 'N/A'}")
                    
                    if staff_list:
                        # 从JOIN查询结果中直接获取员工信息（已经JOIN了staff表）
                        staff_ids_list = [staff[0] for staff in staff_list if staff[0]]  # 获取员工ID列表
                        if staff_ids_list and len(staff_ids_list) > 0:
                            row['staff_ids'] = staff_ids_list  # 添加员工ID数组
                            
                            # 直接从JOIN结果中获取员工信息（编号和名称分离）
                            staff_display_list = []
                            for staff_item in staff_list:
                                staff_id_val = staff_item[0]
                                if staff_id_val:
                                    # 优先使用JOIN查询到的staff表数据
                                    if len(staff_item) > 3:  # 有staff数据
                                        name_zh = staff_item[3] or ''
                                        name_en = staff_item[4] if len(staff_item) > 4 else ''
                                        # 格式：只显示名字（不显示编号）
                                        display_name = name_zh.strip()
                                        if name_en and name_en != name_zh:
                                            display_name += f" ({name_en})"
                                        if display_name:
                                            staff_display_list.append(display_name)
                                    else:
                                        # 如果没有JOIN到staff表数据，使用appointment_staff表中的名称（兼容旧数据）
                                        old_name = staff_item[1] if len(staff_item) > 1 else ''
                                        if old_name:
                                            staff_display_list.append(old_name)
                            
                            if staff_display_list:
                                # 如果员工名称太长，截断并添加...
                                all_staff_names = ', '.join(staff_display_list)
                                if len(all_staff_names) > 50:  # 限制长度
                                    row['staff_names_display'] = all_staff_names[:47] + '...'
                                else:
                                    row['staff_names_display'] = all_staff_names
                                row['staff_count'] = len(staff_display_list)
                                # 调试日志
                                print(f"[DEBUG] 预约ID={appointment_id}, 最终顾问显示: {row['staff_names_display']}")
                            else:
                                # 如果查询失败，使用appointment_staff表中的名称（兼容旧数据）
                                staff_names = [staff[1] for staff in staff_list if staff[1] and staff[1].strip()]
                                if staff_names:
                                    all_staff_names = ', '.join(staff_names)
                                    row['staff_names_display'] = all_staff_names
                                    row['staff_count'] = len(staff_names)
                                    # 调试日志
                                    print(f"[DEBUG] 预约ID={appointment_id}, 使用旧数据顾问名称: {row['staff_names_display']}")
                                else:
                                    row['staff_names_display'] = row.get('staff_name', '') or ''
                                    row['staff_count'] = 1 if row.get('staff_name') else 0
                                    # 调试日志：如果没有顾问
                                    print(f"[DEBUG] 预约ID={appointment_id}, 没有找到顾问信息（staff_list为空或staff_ids为空）")
                        else:
                            # 如果没有员工ID，使用appointment_staff表中的名称（兼容旧数据）
                            staff_names = [staff[1] for staff in staff_list if staff[1] and staff[1].strip()]
                            if staff_names:
                                all_staff_names = ', '.join(staff_names)
                                row['staff_names_display'] = all_staff_names
                                row['staff_count'] = len(staff_names)
                            else:
                                row['staff_names_display'] = row.get('staff_name', '') or ''
                                row['staff_count'] = 1 if row.get('staff_name') else 0
                    else:
                        # 如果没有关联员工，使用原有的staff_name（兼容旧数据）
                        # 如果staff_name为空，尝试从appointments表的staff_id关联staff表获取
                        if not row.get('staff_name') or not row.get('staff_name').strip():
                            staff_id_from_appt = row.get('staff_id')
                            if staff_id_from_appt:
                                try:
                                    cursor.execute('''
                                        SELECT name_zh, name_en 
                                        FROM staff 
                                        WHERE id = ?
                                    ''', (staff_id_from_appt,))
                                    staff_row = cursor.fetchone()
                                    if staff_row:
                                        name_zh = staff_row[0] or ''
                                        name_en = staff_row[1] if len(staff_row) > 1 else ''
                                        # 只显示名字（不显示编号）
                                        display_name = name_zh.strip()
                                        if name_en and name_en != name_zh:
                                            display_name += f" ({name_en})"
                                        if display_name:
                                            row['staff_names_display'] = display_name
                                            row['staff_count'] = 1
                                            print(f"[DEBUG] 预约ID={appointment_id}, 从appointments.staff_id获取顾问: {display_name}")
                                    else:
                                        row['staff_names_display'] = row.get('staff_name', '') or ''
                                        row['staff_count'] = 1 if row.get('staff_name') else 0
                                except Exception as e:
                                    print(f"[WARN] 从staff表获取顾问信息时出错: {e}")
                                    row['staff_names_display'] = row.get('staff_name', '') or ''
                                    row['staff_count'] = 1 if row.get('staff_name') else 0
                            else:
                                row['staff_names_display'] = row.get('staff_name', '') or ''
                                row['staff_count'] = 1 if row.get('staff_name') else 0
                        else:
                            row['staff_names_display'] = row.get('staff_name', '') or ''
                            row['staff_count'] = 1 if row.get('staff_name') else 0
                else:
                    # 表不存在，使用原有的staff_name
                    # 如果staff_name为空，尝试从appointments表的staff_id关联staff表获取
                    if not row.get('staff_name') or not row.get('staff_name').strip():
                        staff_id_from_appt = row.get('staff_id')
                        if staff_id_from_appt:
                            try:
                                cursor.execute('''
                                    SELECT name_zh, name_en 
                                    FROM staff 
                                    WHERE id = ?
                                ''', (staff_id_from_appt,))
                                staff_row = cursor.fetchone()
                                if staff_row:
                                    name_zh = staff_row[0] or ''
                                    name_en = staff_row[1] if len(staff_row) > 1 else ''
                                    # 只显示名字（不显示编号）
                                    display_name = name_zh.strip()
                                    if name_en and name_en != name_zh:
                                        display_name += f" ({name_en})"
                                    if display_name:
                                        row['staff_names_display'] = display_name
                                        row['staff_count'] = 1
                                        print(f"[DEBUG] 预约ID={appointment_id}, appointment_staff表不存在，从appointments.staff_id获取顾问: {display_name}")
                                else:
                                    row['staff_names_display'] = row.get('staff_name', '') or ''
                                    row['staff_count'] = 1 if row.get('staff_name') else 0
                            except Exception as e:
                                print(f"[WARN] 从staff表获取顾问信息时出错: {e}")
                                row['staff_names_display'] = row.get('staff_name', '') or ''
                                row['staff_count'] = 1 if row.get('staff_name') else 0
                        else:
                            row['staff_names_display'] = row.get('staff_name', '') or ''
                            row['staff_count'] = 1 if row.get('staff_name') else 0
                    else:
                        row['staff_names_display'] = row.get('staff_name', '') or ''
                        row['staff_count'] = 1 if row.get('staff_name') else 0
            except Exception as e:
                # 如果查询出错，使用原有的staff_name作为后备
                print(f"[WARN] 查询appointment_staff表时出错: {e}")
                # 尝试从appointments表的staff_id关联staff表获取
                if not row.get('staff_name') or not row.get('staff_name').strip():
                    staff_id_from_appt = row.get('staff_id')
                    if staff_id_from_appt:
                        try:
                            cursor.execute('''
                                SELECT name_zh, name_en 
                                FROM staff 
                                WHERE id = ?
                            ''', (staff_id_from_appt,))
                            staff_row = cursor.fetchone()
                            if staff_row:
                                name_zh = staff_row[0] or ''
                                name_en = staff_row[1] if len(staff_row) > 1 else ''
                                # 只显示名字（不显示编号）
                                display_name = name_zh.strip()
                                if name_en and name_en != name_zh:
                                    display_name += f" ({name_en})"
                                if display_name:
                                    row['staff_names_display'] = display_name
                                    row['staff_count'] = 1
                                    print(f"[DEBUG] 预约ID={appointment_id}, 查询出错后从appointments.staff_id获取顾问: {display_name}")
                            else:
                                row['staff_names_display'] = row.get('staff_name', '') or ''
                                row['staff_count'] = 1 if row.get('staff_name') else 0
                        except Exception as e2:
                            print(f"[WARN] 从staff表获取顾问信息时出错: {e2}")
                            row['staff_names_display'] = row.get('staff_name', '') or ''
                            row['staff_count'] = 1 if row.get('staff_name') else 0
                    else:
                        row['staff_names_display'] = row.get('staff_name', '') or ''
                        row['staff_count'] = 1 if row.get('staff_name') else 0
                else:
                    row['staff_names_display'] = row.get('staff_name', '') or ''
                    row['staff_count'] = 1 if row.get('staff_name') else 0
    
        # 計算總數
        total = len(data)
    
        # 分頁處理
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        paginated_data = data[start_idx:end_idx]

        print(f'查詢結果: 總共 {total} 筆，第 {page} 頁顯示 {len(paginated_data)} 筆')
        print(f'查詢條件: date={date}, store_id={store_id}, status={status}, customer_name={customer_name}, phone={phone}, member_id={member_id_filter}, id_number={id_number_filter}')

        appointment_ids = [row['id'] for row in paginated_data if row.get('id') is not None]
        if appointment_ids:
            try:
                placeholders = ','.join(['?'] * len(appointment_ids))
                cursor.execute(f'''
                    SELECT appointment_id, COUNT(*) AS printed_count, MAX(printed_at) AS last_printed_at
                    FROM appointment_print_logs
                    WHERE appointment_id IN ({placeholders})
                    GROUP BY appointment_id
                ''', appointment_ids)
                print_rows = cursor.fetchall()
                print_map = {(row[0]): {'printed_count': row[1] or 0, 'last_printed_at': row[2]} for row in print_rows}
                for row in paginated_data:
                    info = print_map.get(row.get('id'))
                    if info:
                        row['printed_count'] = info['printed_count']
                        row['last_printed_at'] = info['last_printed_at']
                    else:
                        row['printed_count'] = 0
                        row['last_printed_at'] = None
            except sqlite3.OperationalError as e:
                if 'no such table' in str(e):
                    ensure_print_logs_table(cursor)
                    conn.commit()
                    for row in paginated_data:
                        row['printed_count'] = 0
                        row['last_printed_at'] = None
                else:
                    raise
        else:
            for row in paginated_data:
                row['printed_count'] = 0
                row['last_printed_at'] = None

        conn.close()
        return jsonify({
        'success': True, 
        'data': paginated_data,
        'total': total,
        'page': page,
        'page_size': page_size
        })
    except Exception as e:
        print(f"API錯誤: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': f'服務器錯誤: {str(e)}'}), 500

# 取得可用的預約類別清單
@app.route('/api/appointment_categories', methods=['GET'])
def api_appointment_categories():
    import sqlite3
    try:
        default_categories = ['報告', '第一次', '診所套票', '診所換領信', '體檢']
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT DISTINCT appointment_category 
            FROM appointments 
            WHERE appointment_category IS NOT NULL AND TRIM(appointment_category) <> ''
        ''')
        rows = [r[0] for r in cursor.fetchall()]
        conn.close()
        # 合併預設與資料庫中的類別，去重，保留預設順序在前
        seen = set()
        categories = []
        for c in default_categories + rows:
            if c and c not in seen:
                seen.add(c)
                categories.append(c)
        return jsonify({'success': True, 'data': categories})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/appointments/<int:id>', methods=['GET'])
def get_appointment_by_id(id):
    import sqlite3
    print(f"[DEBUG] API called: GET /api/appointments/{id}")
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=30, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        print(f"[DEBUG] 查询预约记录，ID={id}")
        
        # 修改查询以包含分店名称、房间名称、员工名称、会员信息（包括生日和性别）
        cursor.execute('''
            SELECT a.*, 
                   s.store_name,
                   r.room_name,
                   (CASE WHEN st.id IS NULL THEN '' ELSE IFNULL(st.name_zh,'') END) AS staff_name,
                   m.birthday as member_birthday,
                   m.name_en as member_name_en,
                   m.id_number as member_id_number,
                   m.gender as member_gender
            FROM appointments a
            LEFT JOIN stores s ON a.store_id = s.id 
            LEFT JOIN rooms r ON a.room_id = r.id
            LEFT JOIN staff st ON CAST(a.staff_id AS TEXT) = CAST(st.id AS TEXT)
            LEFT JOIN members m ON a.member_id = m.member_id
            WHERE a.id=?
        ''', (id,))
        
        row = cursor.fetchone()
        
        if not row:
            print(f"[WARN] 未找到预约记录，ID={id}")
            if conn:
                conn.close()
            return jsonify({'success': False, 'error': '查無資料'}), 404
        
        print(f"[DEBUG] 找到预约记录，customer_name={row['customer_name']}")
        
        # 分店限制：非超管且未配置分店 403；非超管且不同分店禁止
        if 'user_id' in session:
            is_admin = is_super_admin(session['user_id'])
            user_store_id = None if is_admin else get_user_store_id(session['user_id'])
            if not is_admin and not user_store_id:
                if conn:
                    conn.close()
                return jsonify({'success': False, 'error': '帳號未分配分店，請先在用戶管理設定分店'}), 403
            if not is_admin and row and str(row['store_id']) != str(user_store_id):
                if conn:
                    conn.close()
                return jsonify({'success': False, 'error': '沒有權限查看此預約（不同分店）'}), 403
        
        # 转换为字典
        data = dict(row)
        
        # 兼容欄位命名（如 customer_phone/phone/notes/remark 等）
        data['phone'] = data.get('customer_phone') or data.get('phone') or ''
        data['notes'] = data.get('notes') or data.get('remark') or ''
        
        # 如果没有gender，从会员信息获取
        if not data.get('gender') and data.get('member_gender'):
            data['gender'] = data['member_gender']
            print(f"[DEBUG] 从会员信息获取性别: {data['member_gender']}")
        
        # 如果没有age但有member_birthday，计算年龄
        if not data.get('age') and data.get('member_birthday'):
            try:
                from datetime import datetime
                birthday = datetime.strptime(data['member_birthday'], '%Y-%m-%d')
                today = datetime.now()
                age = today.year - birthday.year
                if today.month < birthday.month or (today.month == birthday.month and today.day < birthday.day):
                    age -= 1
                data['age'] = age
                print(f"[DEBUG] 根据会员生日计算年龄: {data['member_birthday']} -> {age}")
            except Exception as e:
                print(f"[WARN] 计算年龄失败: {e}")
        
        print(f"[DEBUG] 查询关联服务，appointment_id={id}")
        
        # 获取多服务信息（包含服务码）
        try:
            # 首先确保 service_code 列存在
            cursor.execute("PRAGMA table_info(services)")
            columns = [col[1] for col in cursor.fetchall()]
            if 'service_code' not in columns:
                print(f"[WARN] services 表缺少 service_code 列，尝试添加...")
                try:
                    cursor.execute('ALTER TABLE services ADD COLUMN service_code TEXT')
                    conn.commit()
                    print(f"[INFO] 已成功添加 service_code 列")
                except Exception as alter_error:
                    print(f"[WARN] 添加 service_code 列失败: {alter_error}")
            
            cursor.execute('''
                SELECT asv.service_id, asv.service_name, asv.service_price
                FROM appointment_services asv
                WHERE asv.appointment_id = ? 
                ORDER BY asv.id
            ''', (id,))
            services = cursor.fetchall()
            print(f"[DEBUG] 找到 {len(services)} 个关联服务")
            
            # 为每个服务查询服务码
            services_with_code = []
            for service in services:
                service_id_val = service[0]
                service_name_val = service[1]
                service_price_val = service[2] or 0
                
                # 查询服务码：尝试通过id和service_id匹配，如果找不到再从products表查找
                service_code = ''
                try:
                    # 先尝试通过id匹配（如果service_id是数字）
                    if service_id_val:
                        cursor.execute('SELECT service_code FROM services WHERE id = ?', (service_id_val,))
                        result = cursor.fetchone()
                        if result and result[0]:
                            service_code = result[0]
                            print(f"[DEBUG] 从services表通过id找到服务码: {service_code}")
                        else:
                            # 如果通过id没找到，尝试通过service_id匹配
                            cursor.execute('SELECT service_code FROM services WHERE service_id = ?', (str(service_id_val),))
                            result = cursor.fetchone()
                            if result and result[0]:
                                service_code = result[0]
                                print(f"[DEBUG] 从services表通过service_id找到服务码: {service_code}")
                            else:
                                # 尝试通过服务名称在services表中匹配
                                cursor.execute('SELECT service_code FROM services WHERE service_name = ?', (service_name_val,))
                                result = cursor.fetchone()
                                if result and result[0]:
                                    service_code = result[0]
                                    print(f"[DEBUG] 从services表通过service_name找到服务码: {service_code}")
                    
                    # 如果从services表中没找到，尝试从products表中查找
                    if not service_code:
                        print(f"[DEBUG] services表中未找到服务码，尝试从products表查找: service_name={service_name_val}")
                        # 尝试通过产品名称匹配
                        cursor.execute('SELECT service_code FROM products WHERE product_name = ?', (service_name_val,))
                        result = cursor.fetchone()
                        if result and result[0]:
                            service_code = result[0]
                            print(f"[DEBUG] 从products表通过product_name找到服务码: {service_code}")
                        else:
                            # 尝试通过产品编号匹配
                            cursor.execute('SELECT service_code FROM products WHERE product_id = ?', (service_name_val,))
                            result = cursor.fetchone()
                            if result and result[0]:
                                service_code = result[0]
                                print(f"[DEBUG] 从products表通过product_id找到服务码: {service_code}")
                except Exception as code_error:
                    print(f"[WARN] 查询服务码失败: {code_error}")
                    import traceback
                    traceback.print_exc()
                
                print(f"[DEBUG] 服务码查询结果: service_name={service_name_val}, service_code={service_code}")
                services_with_code.append({
                    'service_id': service_id_val,
                    'service_name': service_name_val,
                    'service_price': service_price_val,
                    'service_code': service_code
                })
            
            if services_with_code:
                data['services'] = services_with_code
                print(f"[DEBUG] 返回的服务数组，包含 {len(services_with_code)} 个服务:")
                for idx, svc in enumerate(services_with_code):
                    print(f"  [{idx}] service_name={svc.get('service_name')}, service_code={svc.get('service_code')}")
        except Exception as service_error:
            print(f"[WARN] 查询服务记录失败: {service_error}")
            import traceback
            traceback.print_exc()
            services_with_code = []
        
        if services_with_code:
            data['services'] = services_with_code
            # 计算总价格
            total_price = sum(s.get('service_price', 0) or 0 for s in services_with_code)
            data['total_service_price'] = total_price
            data['service_count'] = len(services_with_code)
        else:
            # 如果没有关联服务，使用原有的service信息（并查询服务码）
            data['services'] = []
            if data.get('service_id') and data.get('service_name'):
                # 查询服务码
                service_code = ''
                try:
                    # 确保 service_code 列存在
                    cursor.execute("PRAGMA table_info(services)")
                    columns = [col[1] for col in cursor.fetchall()]
                    if 'service_code' not in columns:
                        try:
                            cursor.execute('ALTER TABLE services ADD COLUMN service_code TEXT')
                            conn.commit()
                            print(f"[INFO] 已成功添加 service_code 列")
                        except Exception as alter_error:
                            print(f"[WARN] 添加 service_code 列失败: {alter_error}")
                    
                    cursor.execute('SELECT service_code FROM services WHERE id = ? OR service_id = ?', 
                                 (data.get('service_id'), data.get('service_id')))
                    result = cursor.fetchone()
                    if result and result[0]:
                        service_code = result[0]
                except Exception as code_error:
                    print(f"[WARN] 查询服务码失败: {code_error}")
                
                data['services'] = [{
                    'service_id': data.get('service_id'),
                    'service_name': data.get('service_name'),
                    'service_price': data.get('service_price', 0) or 0,
                    'service_code': service_code
                }]
            data['total_service_price'] = data.get('service_price', 0) or 0
            data['service_count'] = len(data['services'])
        
        # ✅ 获取多个负责员工信息
        try:
            # 检查表是否存在
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='appointment_staff'")
            table_exists = cursor.fetchone()
            
            if table_exists:
                cursor.execute('''
                    SELECT staff_id, staff_name 
                    FROM appointment_staff 
                    WHERE appointment_id = ? 
                    ORDER BY id
                ''', (id,))
                staff_list = cursor.fetchall()
                
                if staff_list:
                    # 从staff表查询正确的员工信息（编号+名称格式）
                    staff_ids_list = [staff[0] for staff in staff_list if staff[0]]  # 获取员工ID列表
                    if staff_ids_list and len(staff_ids_list) > 0:
                        data['staff_ids'] = staff_ids_list  # 添加员工ID数组
                        
                        # 从staff表查询每个员工的正确信息（编号和名称分离）
                        staff_display_list = []
                        for staff_id_val in staff_ids_list:
                            try:
                                cursor.execute('''
                                    SELECT name_zh, name_en 
                                    FROM staff 
                                    WHERE id = ?
                                ''', (staff_id_val,))
                                staff_info = cursor.fetchone()
                                if staff_info:
                                    name_zh = staff_info[0] or ''
                                    name_en = staff_info[1] if len(staff_info) > 1 else ''
                                    # 只显示名字（不显示编号）
                                    display_name = name_zh.strip()
                                    if name_en and name_en != name_zh:
                                        display_name += f" ({name_en})"
                                    if display_name:
                                        staff_display_list.append(display_name)
                                else:
                                    # 如果查不到，使用appointment_staff表中的名称（兼容旧数据）
                                    old_name = next((s[1] for s in staff_list if s[0] == staff_id_val), '')
                                    if old_name:
                                        staff_display_list.append(old_name)
                            except Exception as e:
                                print(f"[WARN] 查询员工信息失败 (ID: {staff_id_val}): {e}")
                                # 回退到使用appointment_staff表中的名称
                                old_name = next((s[1] for s in staff_list if s[0] == staff_id_val), '')
                                if old_name:
                                    staff_display_list.append(old_name)
                        
                        if staff_display_list:
                            # 如果员工名称太长，截断并添加...
                            all_staff_names = ', '.join(staff_display_list)
                            if len(all_staff_names) > 50:  # 限制长度
                                data['staff_names_display'] = all_staff_names[:47] + '...'
                            else:
                                data['staff_names_display'] = all_staff_names
                            data['staff_count'] = len(staff_display_list)
                        else:
                            # 如果查询失败，使用appointment_staff表中的名称（兼容旧数据）
                            staff_names = [staff[1] for staff in staff_list if staff[1] and staff[1].strip()]
                            if staff_names:
                                all_staff_names = ', '.join(staff_names)
                                data['staff_names_display'] = all_staff_names
                                data['staff_count'] = len(staff_names)
                            else:
                                data['staff_names_display'] = data.get('staff_name', '') or ''
                                data['staff_count'] = 1 if data.get('staff_name') else 0
                    else:
                        # 如果没有员工ID，使用appointment_staff表中的名称（兼容旧数据）
                        staff_names = [staff[1] for staff in staff_list if staff[1] and staff[1].strip()]
                        if staff_names:
                            all_staff_names = ', '.join(staff_names)
                            data['staff_names_display'] = all_staff_names
                            data['staff_count'] = len(staff_names)
                        else:
                            data['staff_names_display'] = data.get('staff_name', '') or ''
                            data['staff_count'] = 1 if data.get('staff_name') else 0
                else:
                    # 如果没有关联员工，使用原有的staff_name（兼容旧数据）
                    data['staff_names_display'] = data.get('staff_name', '') or ''
                    data['staff_count'] = 1 if data.get('staff_name') else 0
            else:
                # 表不存在，使用原有的staff_name
                data['staff_names_display'] = data.get('staff_name', '') or ''
                data['staff_count'] = 1 if data.get('staff_name') else 0
        except Exception as e:
            # 如果查询出错，使用原有的staff_name作为后备
            print(f"[WARN] 查询appointment_staff表时出错: {e}")
            data['staff_names_display'] = data.get('staff_name', '') or ''
            data['staff_count'] = 1 if data.get('staff_name') else 0
        
        # ✅ 确保 id_number 和 name_en 字段正确映射
        # 优先使用预约记录本身的字段，如果没有则使用会员的字段
        if not data.get('id_number') or data.get('id_number') == '':
            data['id_number'] = data.get('member_id_number') or data.get('appointment_id_number') or ''
        
        if not data.get('name_en') or data.get('name_en') == '':
            data['name_en'] = data.get('member_name_en') or ''
        
        # 同时设置 customer_name_en 供前端使用
        if not data.get('customer_name_en') or data.get('customer_name_en') == '':
            data['customer_name_en'] = data.get('name_en') or ''
        
        print(f"[SUCCESS] 返回预约数据，ID={id}, services_count={data['service_count']}, staff_count={data.get('staff_count', 0)}, id_number={data.get('id_number')}, name_en={data.get('name_en')}")
        
        if conn:
            conn.close()
        return jsonify({'success': True, 'data': data})
        
    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        print(f"[ERROR] GET /api/appointments/{id} 失败: {e}")
        print(f"[ERROR] Stack trace:\n{error_details}")
        if conn:
            try:
                conn.close()
            except:
                pass
        return jsonify({'success': False, 'error': f'获取预约失败: {str(e)}'}), 500

@app.route('/api/appointments/<int:id>', methods=['PUT'])
def update_appointment_status(id):
    data = request.get_json()
    status = data.get('status')
    room_id = data.get('room_id')
    staff_id = data.get('staff_id')
    staff_ids = data.get('staff_ids', [])  # 支持多个员工
    
    print(f"更新預約狀態: id={id}, status={status}, room_id={room_id}, staff_id={staff_id}, staff_ids={staff_ids}")
    
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    # 分店限制：非超管僅能更新自己分店的預約
    if 'user_id' in session:
        is_admin = is_super_admin(session['user_id'])
        user_store_id = None if is_admin else get_user_store_id(session['user_id'])
        if not is_admin and not user_store_id:
            conn.close()
            return jsonify({'success': False, 'error': '帳號未分配分店，請先在用戶管理設定分店'}), 403
        cursor.execute('SELECT store_id FROM appointments WHERE id=?', (id,))
        arow = cursor.fetchone()
        if not arow:
            conn.close()
            return jsonify({'success': False, 'error': '找不到預約記錄'}), 404
        if not is_admin and str(arow[0]) != str(user_store_id):
            conn.close()
            return jsonify({'success': False, 'error': '沒有權限更新此預約（不同分店）'}), 403
    
    # 如果沒有提供status，保持原有狀態不變
    if not status:
        # 查詢當前狀態
        cursor.execute('SELECT status FROM appointments WHERE id=?', (id,))
        current_status = cursor.fetchone()
        if current_status:
            status = current_status[0]
        else:
            conn.close()
            return jsonify({'success': False, 'error': '找不到預約記錄'}), 404
    
    sets = ['status=?']
    values = [status]
    
    # 處理基本預約字段
    if room_id is not None and room_id != '':
        sets.append('room_id=?')
        values.append(room_id)
    
    # ✅ 處理分店字段
    store_id = data.get('store_id')
    if store_id is not None and store_id != '':
        sets.append('store_id=?')
        values.append(store_id)
        print(f"[DEBUG] 更新分店: {store_id}")
    
    # 處理員工：優先使用 staff_ids 數組（多員工），否則使用 staff_id（單員工兼容）
    if staff_ids and isinstance(staff_ids, list) and len(staff_ids) > 0:
        # 多員工模式：使用第一個員工作為主員工（兼容舊邏輯）
        main_staff_id = staff_ids[0]
        sets.append('staff_id=?')
        values.append(main_staff_id)
        cursor.execute('SELECT name_zh FROM staff WHERE id=?', (main_staff_id,))
        staff_row = cursor.fetchone()
        staff_name = staff_row[0] if staff_row else ''
        sets.append('staff_name=?')
        values.append(staff_name)
    elif staff_id is not None and staff_id != '':
        sets.append('staff_id=?')
        values.append(staff_id)
        cursor.execute('SELECT name_zh FROM staff WHERE id=?', (staff_id,))
        staff_row = cursor.fetchone()
        staff_name = staff_row[0] if staff_row else ''
        sets.append('staff_name=?')
        values.append(staff_name)
    
    # 處理基本預約字段：notes
    if 'notes' in data:
        sets.append('notes=?')
        values.append(data['notes'])
    
    # ✅ 處理會員ID更新：首次關聯會員時自動補全，或者如果字段為空也補全
    if 'member_id' in data and data['member_id']:
        new_member_id = data['member_id']
        
        # 檢查預約記錄原本是否已有會員ID和字段值
        cursor.execute('SELECT member_id, customer_name, name_en, customer_phone, id_number, gender FROM appointments WHERE id = ?', (id,))
        old_appointment = cursor.fetchone()
        old_member_id = old_appointment[0] if old_appointment else None
        old_customer_name = old_appointment[1] if old_appointment else None
        old_name_en = old_appointment[2] if old_appointment else None
        old_customer_phone = old_appointment[3] if old_appointment else None
        old_id_number = old_appointment[4] if old_appointment else None
        old_gender = old_appointment[5] if old_appointment else None
        
        # 檢查是否需要補全：首次關聯會員，或者會員ID變化，或者字段為空
        is_first_association = not old_member_id or str(old_member_id).strip() == '' or str(old_member_id) != str(new_member_id)
        has_empty_fields = (
            (not old_customer_name or str(old_customer_name).strip() == '') or
            (not old_name_en or str(old_name_en).strip() == '') or
            (not old_customer_phone or str(old_customer_phone).strip() == '') or
            (not old_id_number or str(old_id_number).strip() == '') or
            (not old_gender or str(old_gender).strip() == '')
        )
        
        if is_first_association or has_empty_fields:
            try:
                cursor.execute('''
                    SELECT member_name, name_zh, name_en, phone, id_number, gender
                    FROM members 
                    WHERE member_id = ?
                ''', (new_member_id,))
                member_row = cursor.fetchone()
                
                if member_row:
                    member_name, name_zh, name_en, phone, id_number, gender = member_row
                    
                    # 補全中文名字（優先使用name_zh，其次member_name）
                    # 只在字段為空時補全，避免覆蓋用戶手動編輯的內容
                    if (not old_customer_name or str(old_customer_name).strip() == ''):
                        if name_zh:
                            sets.append('customer_name=?')
                            values.append(name_zh)
                            print(f"[UPDATE_APPOINTMENT] 從會員補全中文名字: {name_zh}")
                        elif member_name:
                            sets.append('customer_name=?')
                            values.append(member_name)
                            print(f"[UPDATE_APPOINTMENT] 從會員補全中文名字: {member_name}")
                    
                    # 補全英文名字（只在字段為空時補全）
                    if (not old_name_en or str(old_name_en).strip() == '') and name_en:
                        sets.append('name_en=?')
                        values.append(name_en)
                        print(f"[UPDATE_APPOINTMENT] 從會員補全英文名字: {name_en}")
                    
                    # 補全電話（只在字段為空時補全）
                    if (not old_customer_phone or str(old_customer_phone).strip() == '') and phone:
                        sets.append('customer_phone=?')
                        values.append(phone)
                        print(f"[UPDATE_APPOINTMENT] 從會員補全電話: {phone}")
                    
                    # 補全證件號碼（只在字段為空時補全）
                    if (not old_id_number or str(old_id_number).strip() == '') and id_number:
                        sets.append('id_number=?')
                        values.append(id_number)
                        print(f"[UPDATE_APPOINTMENT] 從會員補全證件號碼: {id_number}")
                    
                    # 補全性別（只在字段為空時補全）
                    if (not old_gender or str(old_gender).strip() == '') and gender:
                        sets.append('gender=?')
                        values.append(gender)
                        print(f"[UPDATE_APPOINTMENT] 從會員補全性別: {gender}")
                    
                    if is_first_association:
                        print(f"[UPDATE_APPOINTMENT] ✅ 首次關聯會員 {new_member_id}，已補全預約信息")
                    else:
                        print(f"[UPDATE_APPOINTMENT] ✅ 會員ID未變化但字段為空，已補全預約信息")
                else:
                    print(f"[UPDATE_APPOINTMENT] ⚠️ 找不到會員 {new_member_id}")
            except Exception as e:
                print(f"[UPDATE_APPOINTMENT] ⚠️ 查詢會員信息失敗: {e}")
                import traceback
                traceback.print_exc()
        else:
            print(f"[UPDATE_APPOINTMENT] 會員ID未變化且字段已有值，不自動補全（允許用戶手動編輯）")
    
    # 處理會員詳細信息字段（只包含appointments表中存在的字段）
    # 注意：前端可能发送customer_name_en，需要映射到name_en
    if 'customer_name_en' in data and data['customer_name_en'] is not None:
        sets.append('name_en=?')
        values.append(data['customer_name_en'])
    elif 'name_en' in data and data['name_en'] is not None:
        sets.append('name_en=?')
        values.append(data['name_en'])
    
    member_fields = [
        'member_id', 'customer_name', 'customer_phone', 
        'gender', 'id_number', 'birthday', 'id_type', 'other_phone', 
        'district', 'occupation', 'source', 'source_note', 
        'join_date', 'last_purchase_date', 'follow_staff', 'receive_promo', 'referrer'
    ]
    
    for field in member_fields:
        if field in data and data[field] is not None:
            sets.append(f'{field}=?')
            values.append(data[field])
    
    values.append(id)
    sql = f"UPDATE appointments SET {', '.join(sets)} WHERE id=?"
    print(f"執行SQL: {sql}")
    print(f"參數: {values}")
    
    try:
        cursor.execute(sql, values)
        
        # ✅ 更新 appointment_staff 表（多員工支持）
        if staff_ids and isinstance(staff_ids, list) and len(staff_ids) > 0:
            # 先刪除舊的員工關聯
            cursor.execute('DELETE FROM appointment_staff WHERE appointment_id=?', (id,))
            # 插入新的員工關聯
            for staff_id_val in staff_ids:
                if staff_id_val:  # 確保有值
                    try:
                        cursor.execute('SELECT name_zh FROM staff WHERE id=?', (staff_id_val,))
                        staff_row = cursor.fetchone()
                        staff_name_val = staff_row[0] if staff_row else None
                        cursor.execute('''
                            INSERT INTO appointment_staff (appointment_id, staff_id, staff_name)
                            VALUES (?, ?, ?)
                        ''', (id, staff_id_val, staff_name_val))
                        print(f"[DEBUG] 已更新負責員工: {staff_name_val} (ID: {staff_id_val})")
                    except Exception as staff_error:
                        print(f"[WARN] 更新負責員工信息失敗: {staff_error}")
        elif staff_id is not None and staff_id != '':
            # 單員工模式：也要更新 appointment_staff 表
            cursor.execute('DELETE FROM appointment_staff WHERE appointment_id=?', (id,))
            try:
                cursor.execute('SELECT name_zh FROM staff WHERE id=?', (staff_id,))
                staff_row = cursor.fetchone()
                staff_name_val = staff_row[0] if staff_row else None
                cursor.execute('''
                    INSERT INTO appointment_staff (appointment_id, staff_id, staff_name)
                    VALUES (?, ?, ?)
                ''', (id, staff_id, staff_name_val))
                print(f"[DEBUG] 已更新負責員工: {staff_name_val} (ID: {staff_id})")
            except Exception as staff_error:
                print(f"[WARN] 更新負責員工信息失敗: {staff_error}")
        
        # ✅ 更新 appointment_services 表（多服務支持）
        if 'services' in data and isinstance(data['services'], list):
            # 先刪除舊的服務關聯
            cursor.execute('DELETE FROM appointment_services WHERE appointment_id=?', (id,))
            # 插入新的服務關聯
            for service in data['services']:
                if service.get('service_id') and service.get('service_name'):
                    try:
                        cursor.execute('''
                            INSERT INTO appointment_services (appointment_id, service_id, service_name, service_price)
                            VALUES (?, ?, ?, ?)
                        ''', (
                            id,
                            service.get('service_id'),
                            service.get('service_name'),
                            service.get('service_price', 0)
                        ))
                        print(f"[DEBUG] 已更新服務: {service.get('service_name')} (ID: {service.get('service_id')})")
                    except Exception as service_error:
                        print(f"[WARN] 更新服務信息失敗: {service_error}")
        
        # ✅ 同步更新會員表中的出生日期（如果提供了birthday且有member_id）
        if 'birthday' in data and data['birthday']:
            try:
                # 先獲取預約的member_id
                cursor.execute('SELECT member_id FROM appointments WHERE id=?', (id,))
                member_row = cursor.fetchone()
                if member_row and member_row[0]:
                    member_id = member_row[0]
                    birthday = data['birthday']
                    
                    # 查詢會員當前的出生日期
                    cursor.execute('SELECT birthday FROM members WHERE member_id = ?', (member_id,))
                    member_birthday_row = cursor.fetchone()
                    if member_birthday_row:
                        current_birthday = member_birthday_row[0] if member_birthday_row[0] else ''
                        # 如果會員的出生日期為空，或者手動輸入了新的出生日期，則更新
                        if not current_birthday or (birthday and birthday != current_birthday):
                            cursor.execute('UPDATE members SET birthday = ?, updated_at = CURRENT_TIMESTAMP WHERE member_id = ?', (birthday, member_id))
                            print(f"✅ 已同步更新會員出生日期: {member_id} -> {birthday}")
                            if 'user_id' in session:
                                log_operation(session['user_id'], 'update', 'member', f'更新會員出生日期: {member_id} (從等候區編輯)')
            except Exception as birthday_update_error:
                print(f"⚠️ 同步更新會員出生日期失敗: {birthday_update_error}")
        
        conn.commit()
        conn.close()
        
        if 'user_id' in session:
            log_operation(session['user_id'], 'update', 'appointment', f'更新預約: {id}')
        
        return jsonify({'success': True})
    except Exception as e:
        conn.close()
        print(f"更新預約失敗: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': f'更新預約失敗: {str(e)}'}), 500

@app.route('/api/appointments/<int:id>', methods=['DELETE'])
def delete_appointment(id):
    import sqlite3
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=30, check_same_thread=False)
        cursor = conn.cursor()
        # 分店限制：非超管僅能刪除自己分店的預約
        if 'user_id' in session:
            is_admin = is_super_admin(session['user_id'])
            user_store_id = None if is_admin else get_user_store_id(session['user_id'])
            if not is_admin and not user_store_id:
                conn.close()
                return jsonify({'success': False, 'error': '帳號未分配分店，請先在用戶管理設定分店'}), 403
            cursor.execute('SELECT store_id FROM appointments WHERE id=?', (id,))
            arow = cursor.fetchone()
            if not arow:
                conn.close()
                return jsonify({'success': False, 'error': '找不到預約記錄'}), 404
            if not is_admin and str(arow[0]) != str(user_store_id):
                conn.close()
                return jsonify({'success': False, 'error': '沒有權限刪除此預約（不同分店）'}), 403
        cursor.execute('DELETE FROM appointments WHERE id=?', (id,))
        conn.commit()
        conn.close()
        if 'user_id' in session:
            log_operation(session['user_id'], 'delete', 'appointment', f'刪除預約: {id}')
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/appointments/<int:id>', methods=['PATCH'])
def patch_appointment(id):
    import sqlite3
    data = request.get_json()
    editable_fields = [
        'customer_name', 'customer_phone', 'member_id', 'appointment_date', 'appointment_time',
        'service_id', 'service_name', 'service_price', 'store_id', 'notes', 'remark',
        'room_id', 'staff_id', 'status', 'deposit_date', 'deposit_amount', 'collection_amount', 'balance', 'referrer_name', 'register_date', 'gender', 'id_type', 'id_number', 'appointment_category', 'name_en'
    ]
    # 分店限制：非超管僅能更新自己分店的預約
    if 'user_id' in session:
        is_admin = is_super_admin(session['user_id'])
        user_store_id = None if is_admin else get_user_store_id(session['user_id'])
        if not is_admin and not user_store_id:
            return jsonify({'success': False, 'error': '帳號未分配分店，請先在用戶管理設定分店'}), 403
        conn_chk = sqlite3.connect(DATABASE_PATH, timeout=30, check_same_thread=False)
        cur_chk = conn_chk.cursor()
        cur_chk.execute('SELECT store_id FROM appointments WHERE id=?', (id,))
        arow = cur_chk.fetchone()
        conn_chk.close()
        if not arow:
            return jsonify({'success': False, 'error': '找不到預約記錄'}), 404
        if not is_admin and str(arow[0]) != str(user_store_id):
            return jsonify({'success': False, 'error': '沒有權限更新此預約（不同分店）'}), 403
    sets = []
    values = []
    staff_id = None
    status = data.get('status')
    
    # ✅ 處理英文名字：支持 customer_name_en 和 name_en 兩種字段名
    # 注意：即使為空字符串也要更新（允許用戶刪除英文名字）
    if 'customer_name_en' in data:
        # 如果前端发送了 customer_name_en，映射到 name_en
        sets.append('name_en=?')
        # 空字符串轉為 NULL，否則保留原值（包括空字符串）
        name_en_value = data['customer_name_en'].strip() if data['customer_name_en'] else None
        values.append(name_en_value if name_en_value else None)
        print(f"[PATCH_APPOINTMENT] 更新英文名字 (customer_name_en): '{data['customer_name_en']}' -> '{name_en_value}'")
    elif 'name_en' in data:
        # 如果前端发送了 name_en，直接使用
        sets.append('name_en=?')
        name_en_value = data['name_en'].strip() if data['name_en'] else None
        values.append(name_en_value if name_en_value else None)
        print(f"[PATCH_APPOINTMENT] 更新英文名字 (name_en): '{data['name_en']}' -> '{name_en_value}'")
    
    for field in editable_fields:
        if field in data:
            # 跳過 name_en，因為已經在上面處理了
            if field == 'name_en':
                continue
            sets.append(f"{field}=?")
            values.append(data[field])
            if field == 'staff_id':
                staff_id = data[field]
    # 狀態不是到達/完成/進行中時，room_id、staff_id、staff_name 設為 NULL
    if status and status not in ['到達', '完成', '進行中']:
        sets += ['room_id=NULL', 'staff_id=NULL', 'staff_name=NULL']
    # 如果有 staff_id，查詢 name_zh 並一併更新 staff_name
    elif staff_id is not None:
        sets.append('staff_name=?')
        conn = sqlite3.connect(DATABASE_PATH, timeout=30, check_same_thread=False)
        cursor = conn.cursor()
        cursor.execute('SELECT name_zh FROM staff WHERE id=?', (staff_id,))
        staff_row = cursor.fetchone()
        staff_name = staff_row[0] if staff_row else ''
        values.append(staff_name)
        conn.close()
    
    # 如果有 room_id，只更新 room_id（不更新 room_name，因為表中沒有此列）
    room_id = data.get('room_id')
    # 注意：appointments 表中沒有 room_name 列，所以不更新
    if not sets:
        return jsonify({'success': False, 'error': '沒有可更新欄位'}), 400
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=30, check_same_thread=False)
        cursor = conn.cursor()
        sql = f"UPDATE appointments SET {', '.join(sets)}, updated_at=CURRENT_TIMESTAMP WHERE id=?"
        values.append(id)
        cursor.execute(sql, values)
        
        # ✅ 如果状态设置为"完成"，检查并扣减预约使用的套票次数
        if status == '完成':
            print(f"[DEBUG] ========== 预约记录设置为完成：检查并扣减套票 ==========")
            print(f"[DEBUG] 预约ID: {id}")
            
            try:
                # 查询预约使用的套票
                cursor.execute('''
                    SELECT member_package_id, package_owner_member_id, package_owner_name, package_name
                    FROM appointment_packages
                    WHERE appointment_id = ?
                ''', (id,))
                appointment_packages = cursor.fetchall()
                
                if appointment_packages:
                    print(f"[DEBUG] ✅ 找到 {len(appointment_packages)} 个预约使用的套票，开始扣减次数")
                    
                    from datetime import datetime
                    now = datetime.now()
                    
                    # 获取负责员工信息
                    cursor.execute('''
                        SELECT staff_name FROM appointment_staff 
                        WHERE appointment_id = ? 
                        ORDER BY id ASC 
                        LIMIT 1
                    ''', (id,))
                    staff_row = cursor.fetchone()
                    staff_name = staff_row[0] if staff_row else '系统'
                    
                    for pkg in appointment_packages:
                        pkg_id, owner_member_id, owner_name, pkg_name = pkg
                        print(f"[DEBUG] ========== 处理套票: {pkg_name} (ID: {pkg_id}) ==========")
                        
                        try:
                            # 检查套票状态和剩余次数
                            cursor.execute('''
                                SELECT remaining_services, status
                                FROM member_packages 
                                WHERE id = ?
                            ''', (pkg_id,))
                            pkg_info = cursor.fetchone()
                            
                            if pkg_info:
                                remaining, pkg_status = pkg_info
                                print(f"[DEBUG] 套票状态: {pkg_status}, 剩余次数: {remaining}")
                                
                                if pkg_status == '有效' and remaining > 0:
                                    # 扣减次数
                                    cursor.execute('''
                                        UPDATE member_packages
                                        SET remaining_services = remaining_services - 1,
                                            used_services = COALESCE(used_services, 0) + 1,
                                            updated_at = CURRENT_TIMESTAMP
                                        WHERE id = ?
                                    ''', (pkg_id,))
                                    
                                    # 验证扣减是否成功
                                    cursor.execute('SELECT remaining_services FROM member_packages WHERE id = ?', (pkg_id,))
                                    updated_row = cursor.fetchone()
                                    new_remaining = updated_row[0] if updated_row else None
                                    print(f"[DEBUG] 套票ID {pkg_id} 扣减后剩余次数: {new_remaining} (原: {remaining})")
                                    
                                    # 记录使用
                                    cursor.execute('''
                                        INSERT INTO package_usage (
                                            member_package_id, usage_date, service_description, 
                                            staff_name, notes
                                        ) VALUES (?, ?, ?, ?, ?)
                                    ''', (
                                        pkg_id,
                                        now.strftime('%Y-%m-%d'),
                                        pkg_name or '套票使用',
                                        staff_name,
                                        f'预约记录设置为完成: appointment_id={id}'
                                    ))
                                    
                                    # 如果已用完，更新状态
                                    if new_remaining is not None and new_remaining <= 0:
                                        cursor.execute('''
                                            UPDATE member_packages
                                            SET status = '已用完'
                                            WHERE id = ?
                                        ''', (pkg_id,))
                                        print(f"[DEBUG] 套票ID {pkg_id} 已用完，状态已更新为'已用完'")
                                    
                                    print(f"[DEBUG] ✅ 套票已扣减: {pkg_name}, 剩余次数: {new_remaining}")
                                else:
                                    print(f"[WARN] 套票不可用: {pkg_name}, 状态: {pkg_status}, 剩余次数: {remaining}")
                            else:
                                print(f"[WARN] 套票不存在: {pkg_id}")
                                
                        except Exception as pkg_error:
                            print(f"[ERROR] 处理套票失败: {pkg_error}")
                            import traceback
                            traceback.print_exc()
                            # 继续处理其他套票，不中断整个流程
                else:
                    print(f"[DEBUG] ⚠️ 预约未使用任何套票")
                    
            except Exception as pkg_check_error:
                print(f"[WARN] 检查套票时出错: {pkg_check_error}")
                import traceback
                traceback.print_exc()
                # 即使套票处理失败，也不影响状态更新
        
        # ✅ 更新 appointment_services 表（多服務支持）
        if 'services' in data and isinstance(data['services'], list):
            # 先刪除舊的服務關聯
            cursor.execute('DELETE FROM appointment_services WHERE appointment_id=?', (id,))
            # 插入新的服務關聯
            for service in data['services']:
                if service.get('service_id') and service.get('service_name'):
                    try:
                        cursor.execute('''
                            INSERT INTO appointment_services (appointment_id, service_id, service_name, service_price)
                            VALUES (?, ?, ?, ?)
                        ''', (
                            id,
                            service.get('service_id'),
                            service.get('service_name'),
                            service.get('service_price', 0)
                        ))
                        print(f"[DEBUG] 已更新服務: {service.get('service_name')} (ID: {service.get('service_id')})")
                    except Exception as service_error:
                        print(f"[WARN] 更新服務信息失敗: {service_error}")
                        import traceback
                        traceback.print_exc()
        
        conn.commit()
        conn.close()
        if 'user_id' in session:
            log_operation(session['user_id'], 'update', 'appointment', f'更新預約: {id}')
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/appointments/<int:appointment_id>/print_logs', methods=['POST'])
@login_required
def create_appointment_print_log(appointment_id):
    import sqlite3
    import json

    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'success': False, 'error': '未登入'}), 401

    body = request.get_json(silent=True) or {}
    print_type = body.get('print_type') or 'waiting_area'
    notes = body.get('notes')
    printed_at = body.get('printed_at')
    payload = body.get('payload')

    payload_str = None
    if payload is not None:
        try:
            payload_str = json.dumps(payload, ensure_ascii=False)
        except Exception:
            payload_str = str(payload)

    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=30, check_same_thread=False)
        cursor = conn.cursor()

        cursor.execute('SELECT id FROM appointments WHERE id=?', (appointment_id,))
        if not cursor.fetchone():
            return jsonify({'success': False, 'error': '預約不存在'}), 404

        if printed_at:
            cursor.execute('''
                INSERT INTO appointment_print_logs (appointment_id, printed_by, print_type, payload, notes, printed_at)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (appointment_id, user_id, print_type, payload_str, notes, printed_at))
        else:
            cursor.execute('''
                INSERT INTO appointment_print_logs (appointment_id, printed_by, print_type, payload, notes)
                VALUES (?, ?, ?, ?, ?)
            ''', (appointment_id, user_id, print_type, payload_str, notes))

        log_id = cursor.lastrowid
        conn.commit()

        cursor.execute('''
            SELECT COUNT(*), MAX(printed_at)
            FROM appointment_print_logs
            WHERE appointment_id=?
        ''', (appointment_id,))
        printed_count, last_printed_at = cursor.fetchone()

        return jsonify({
            'success': True,
            'log_id': log_id,
            'printed_count': printed_count or 0,
            'last_printed_at': last_printed_at
        })
    except Exception as e:
        if conn:
            conn.rollback()
        return jsonify({'success': False, 'error': f'新增打印紀錄失敗: {e}'}), 500
    finally:
        if conn:
            conn.close()

@app.route('/api/appointments/<int:appointment_id>/print_logs', methods=['GET'])
@login_required
def get_appointment_print_logs(appointment_id):
    import sqlite3
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=30, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        ensure_print_logs_table(cursor)
        conn.commit()

        cursor.execute('SELECT store_id FROM appointments WHERE id=?', (appointment_id,))
        appt_row = cursor.fetchone()
        if not appt_row:
            return jsonify({'success': False, 'error': '預約不存在'}), 404

        if 'user_id' in session:
            is_admin = is_super_admin(session['user_id'])
            user_store_id = None if is_admin else get_user_store_id(session['user_id'])
            if not is_admin and not user_store_id:
                return jsonify({'success': False, 'error': '帳號未分配分店，請先在用戶管理設定分店'}), 403
            if not is_admin and str(appt_row['store_id']) != str(user_store_id):
                return jsonify({'success': False, 'error': '沒有權限查看此預約的打印紀錄'}), 403

        cursor.execute('''
            SELECT l.id, l.appointment_id, l.printed_at, l.printed_by, l.print_type, l.payload, l.notes,
                   u.username AS printed_by_username, u.full_name AS printed_by_full_name
            FROM appointment_print_logs l
            LEFT JOIN users u ON l.printed_by = u.id
            WHERE l.appointment_id=?
            ORDER BY l.printed_at DESC, l.id DESC
        ''', (appointment_id,))
        logs = [dict(row) for row in cursor.fetchall()]
        return jsonify({'success': True, 'data': logs})
    except Exception as e:
        return jsonify({'success': False, 'error': f'載入打印紀錄失敗: {e}'}), 500
    finally:
        if conn:
            conn.close()

@app.route('/api/print_logs/by_member', methods=['GET'])
@login_required
def get_print_logs_by_member():
    """通過會員信息查找打印記錄"""
    import sqlite3
    conn = None
    try:
        member_id = request.args.get('member_id', '').strip()
        id_number = request.args.get('id_number', '').strip()
        customer_name = request.args.get('customer_name', '').strip()
        customer_phone = request.args.get('customer_phone', '').strip()
        
        if not member_id and not id_number and not customer_name and not customer_phone:
            return jsonify({'success': False, 'error': '請提供至少一個查詢條件（member_id、id_number、customer_name或customer_phone）'}), 400
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=30, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        ensure_print_logs_table(cursor)
        conn.commit()
        
        # 檢查用戶權限
        if 'user_id' in session:
            is_admin = is_super_admin(session['user_id'])
            user_store_id = None if is_admin else get_user_store_id(session['user_id'])
            if not is_admin and not user_store_id:
                return jsonify({'success': False, 'error': '帳號未分配分店，請先在用戶管理設定分店'}), 403
        
        # 構建查詢條件查找相關預約
        appointment_conditions = []
        appointment_params = []
        
        if member_id:
            appointment_conditions.append('a.member_id = ?')
            appointment_params.append(member_id)
        
        if id_number:
            appointment_conditions.append('(a.id_number = ? OR a.member_id IN (SELECT member_id FROM members WHERE id_number = ?))')
            appointment_params.extend([id_number, id_number])
        
        if customer_name:
            appointment_conditions.append('a.customer_name LIKE ?')
            appointment_params.append(f'%{customer_name}%')
        
        if customer_phone:
            appointment_conditions.append('a.customer_phone = ?')
            appointment_params.append(customer_phone)
        
        if not appointment_conditions:
            return jsonify({'success': True, 'data': []})
        
        # 查詢相關預約ID
        sql = f'''
            SELECT DISTINCT a.id
            FROM appointments a
            WHERE {' OR '.join(appointment_conditions)}
        '''
        
        # 如果不是超級管理員，添加分店過濾
        if 'user_id' in session and not is_admin and user_store_id:
            sql += ' AND a.store_id = ?'
            appointment_params.append(user_store_id)
        
        cursor.execute(sql, appointment_params)
        appointment_ids = [row[0] for row in cursor.fetchall()]
        
        if not appointment_ids:
            return jsonify({'success': True, 'data': []})
        
        # 查詢這些預約的打印記錄
        placeholders = ','.join(['?'] * len(appointment_ids))
        cursor.execute(f'''
            SELECT l.id, l.appointment_id, l.printed_at, l.printed_by, l.print_type, l.payload, l.notes,
                   u.username AS printed_by_username, u.full_name AS printed_by_full_name,
                   a.customer_name, a.appointment_date, a.appointment_time
            FROM appointment_print_logs l
            LEFT JOIN users u ON l.printed_by = u.id
            LEFT JOIN appointments a ON l.appointment_id = a.id
            WHERE l.appointment_id IN ({placeholders})
            ORDER BY l.printed_at DESC, l.id DESC
        ''', appointment_ids)
        
        logs = [dict(row) for row in cursor.fetchall()]
        return jsonify({'success': True, 'data': logs})
    except Exception as e:
        import traceback
        print(f"查詢打印記錄失敗: {e}")
        print(traceback.format_exc())
        return jsonify({'success': False, 'error': f'載入打印紀錄失敗: {e}'}), 500
    finally:
        if conn:
            conn.close()

@app.route('/api/appointments/<int:appointment_id>/print_logs', methods=['POST'])
@login_required
def api_create_print_log(appointment_id):
    import sqlite3
    import json

    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'success': False, 'error': '未登入'}), 401

    payload = request.get_json(silent=True) or {}
    print_type = payload.get('print_type') or 'waiting_area'
    notes = payload.get('notes')
    printed_at_override = payload.get('printed_at')
    payload_content = payload.get('payload')

    if 'payload' in payload:
        try:
            payload_content = json.dumps(payload_content, ensure_ascii=False)
        except Exception:
            payload_content = str(payload_content)
    else:
        payload_content = None

    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=30, check_same_thread=False)
        cursor = conn.cursor()

        cursor.execute('SELECT id FROM appointments WHERE id=?', (appointment_id,))
        if not cursor.fetchone():
            return jsonify({'success': False, 'error': '預約不存在'}), 404

        if printed_at_override:
            cursor.execute('''
                INSERT INTO appointment_print_logs (appointment_id, printed_by, print_type, payload, notes, printed_at)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (appointment_id, user_id, print_type, payload_content, notes, printed_at_override))
        else:
            cursor.execute('''
                INSERT INTO appointment_print_logs (appointment_id, printed_by, print_type, payload, notes)
                VALUES (?, ?, ?, ?, ?)
            ''', (appointment_id, user_id, print_type, payload_content, notes))

        log_id = cursor.lastrowid
        conn.commit()

        cursor.execute('''
            SELECT COUNT(*), MAX(printed_at)
            FROM appointment_print_logs
            WHERE appointment_id=?
        ''', (appointment_id,))
        printed_count, last_printed_at = cursor.fetchone()

        return jsonify({
            'success': True,
            'log_id': log_id,
            'printed_count': printed_count or 0,
            'last_printed_at': last_printed_at
        })
    except Exception as e:
        if conn:
            conn.rollback()
        return jsonify({'success': False, 'error': f'新增打印紀錄失敗: {e}'}), 500
    finally:
        if conn:
            conn.close()

@app.route('/api/time_slots', methods=['GET', 'POST'])
def api_time_slots():
    import sqlite3
    conn = sqlite3.connect(DATABASE_PATH, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    if request.method == 'GET':
        date = request.args.get('date')
        
        # 获取当前用户的分店权限
        user_store_id = None
        if 'user_id' in session:
            try:
                cursor.execute('SELECT store_id FROM users WHERE id=?', (session['user_id'],))
                user_row = cursor.fetchone()
                if user_row:
                    user_store_id = user_row['store_id']
            except Exception as e:
                print(f"获取用户分店权限失败: {e}")
        
        # 根据用户权限过滤时段
        if user_store_id:
            cursor.execute('SELECT * FROM time_slots WHERE store_id=? ORDER BY slot_time', (user_store_id,))
        else:
            cursor.execute('SELECT * FROM time_slots ORDER BY slot_time')
        
        rows = cursor.fetchall()
        data = [dict(row) for row in rows]
        
        counts_map = {}
        if date:
            booking_params = [date]
            bookings_sql = '''
                SELECT appointment_time, store_id, status
                FROM appointments
                WHERE appointment_date = ?
            '''
            if user_store_id:
                bookings_sql += ' AND (CAST(store_id AS TEXT) = CAST(? AS TEXT) OR store_id = ?)'
                booking_params.extend([user_store_id, user_store_id])
            cursor.execute(bookings_sql, booking_params)
            cancel_statuses = {'已取消', '取消', '會員取消', '顾客取消', '顧客取消', 'cancelled', 'canceled'}
            prefetched = cursor.fetchall()
            time_cache = {}
            def normalize_and_cache(val):
                key = str(val)
                if key in time_cache:
                    return time_cache[key]
                normalized = normalize_time_string(val)
                time_cache[key] = normalized
                return normalized

            for booking in prefetched:
                status_val = booking['status']
                if status_val:
                    status_text = str(status_val).strip()
                    if status_text in cancel_statuses or status_text.lower() in cancel_statuses:
                        continue
                norm_time = normalize_and_cache(booking['appointment_time'])
                if not norm_time:
                    continue
                store_val = booking['store_id']
                if store_val is None or str(store_val).strip() == '':
                    continue
                store_key = str(store_val).strip()
                current_count = counts_map.get((store_key, norm_time), 0)
                max_allowed = 9999
                counts_map[(store_key, norm_time)] = min(current_count + 1, max_allowed)

        for row in data:
            slot_time = row.get('slot_time') or ''
            store_id = row.get('store_id')
            slot_start_time = slot_time.split('-')[0].strip() if '-' in slot_time else slot_time.strip()
            slot_norm = normalize_time_string(slot_start_time)

            store_key = str(store_id) if store_id is not None else ''

            if slot_norm and counts_map:
                row['booked_count'] = counts_map.get((store_key, slot_norm), 0)
            else:
                row['booked_count'] = 0
            row['slot_start_time'] = slot_norm
        
        conn.close()
        return jsonify({'success': True, 'data': data})
    elif request.method == 'POST':
        data = request.get_json()
        slot_time = data.get('slot_time', '').strip()
        store_id = data.get('store_id')
        room_count = data.get('room_count')
        max_appointments = data.get('max_appointments')
        if not slot_time or not store_id or not room_count or not max_appointments:
            conn.close()
            return jsonify({'success': False, 'error': '所有欄位皆為必填'}), 400
        
        # 检查用户是否有权限操作该分店
        if 'user_id' in session:
            try:
                cursor.execute('SELECT store_id FROM users WHERE id=?', (session['user_id'],))
                user_row = cursor.fetchone()
                if user_row and user_row['store_id'] and user_row['store_id'] != store_id:
                    conn.close()
                    return jsonify({'success': False, 'error': '沒有權限操作該分店'}), 403
            except Exception as e:
                print(f"检查用户权限失败: {e}")
        
        try:
            cursor.execute('''
                INSERT INTO time_slots (slot_time, store_id, room_count, max_appointments)
                VALUES (?, ?, ?, ?)
            ''', (slot_time, store_id, room_count, max_appointments))
            conn.commit()
            conn.close()
            return jsonify({'success': True})
        except Exception as e:
            conn.rollback()
            conn.close()
            return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/time_slots/<int:slot_id>', methods=['GET', 'PUT'])
def update_time_slot(slot_id):
    import sqlite3
    if request.method == 'GET':
        # 獲取單一時段資料
        try:
            conn = sqlite3.connect(DATABASE_PATH, timeout=30, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM time_slots WHERE id=?', (slot_id,))
            row = cursor.fetchone()
            if row:
                data = dict(row)
                return jsonify({'success': True, 'data': data})
            else:
                return jsonify({'success': False, 'error': '找不到該時段'}), 404
        except Exception as e:
            return jsonify({'success': False, 'error': str(e)}), 500
        finally:
            try:
                conn.close()
            except Exception:
                pass
    
    elif request.method == 'PUT':
        # 更新時段資料
        try:
            conn = sqlite3.connect(DATABASE_PATH, timeout=30, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            data = request.get_json() or {}
            # 日誌：收到的原始資料（避免打印過多，此處只打印關鍵字段）
            try:
                print('[time_slots PUT] recv:', {
                    'id': slot_id,
                    'slot_time': data.get('slot_time'),
                    'store_id': data.get('store_id'),
                    'room_count': data.get('room_count'),
                    'max_appointments': data.get('max_appointments'),
                })
            except Exception:
                pass

            # 讀取並清洗字段
            slot_time = (data.get('slot_time') or '').strip()
            store_id = data.get('store_id')
            room_count = data.get('room_count')
            max_appointments = data.get('max_appointments')

            # 將可能的字串數字轉型
            try:
                if isinstance(store_id, str) and store_id.strip() != '':
                    store_id = int(store_id)
            except Exception:
                pass
            try:
                if isinstance(room_count, str) and room_count.strip() != '':
                    room_count = int(room_count)
            except Exception:
                pass
            try:
                if isinstance(max_appointments, str) and max_appointments.strip() != '':
                    max_appointments = int(max_appointments)
            except Exception:
                pass

            # 詳細校驗，返回具體缺失欄位
            missing_fields = []
            if not slot_time:
                missing_fields.append('slot_time')
            if store_id in (None, ''):
                missing_fields.append('store_id')
            if room_count in (None, ''):
                missing_fields.append('room_count')
            if max_appointments in (None, ''):
                missing_fields.append('max_appointments')
            if missing_fields:
                return jsonify({'success': False, 'error': '所有欄位皆為必填', 'missing': missing_fields}), 400

            # 合理性檢查（避免 0 或負數）
            invalid_fields = []
            if isinstance(room_count, int) and room_count <= 0:
                invalid_fields.append('room_count')
            if isinstance(max_appointments, int) and max_appointments <= 0:
                invalid_fields.append('max_appointments')
            if invalid_fields:
                return jsonify({'success': False, 'error': '欄位值不合法，必須為正整數', 'invalid': invalid_fields}), 400
            
            # 检查用户是否有权限操作该分店
            if 'user_id' in session:
                try:
                    cursor.execute('SELECT store_id FROM users WHERE id=?', (session['user_id'],))
                    user_row = cursor.fetchone()
                    if user_row and user_row['store_id'] and user_row['store_id'] != store_id:
                        return jsonify({'success': False, 'error': '沒有權限操作該分店'}), 403
                except Exception as e:
                    print(f"检查用户权限失败: {e}")
            
            cursor.execute('''
                UPDATE time_slots
                SET slot_time=?, store_id=?, room_count=?, max_appointments=?, updated_at=CURRENT_TIMESTAMP
                WHERE id=?
            ''', (slot_time, store_id, room_count, max_appointments, slot_id))
            conn.commit()
            return jsonify({'success': True})
        except Exception as e:
            try:
                conn.rollback()
            except Exception:
                pass
            return jsonify({'success': False, 'error': str(e)}), 500
        finally:
            try:
                conn.close()
            except Exception:
                pass

@app.route('/api/time_slots/<int:slot_id>', methods=['DELETE'])
def delete_time_slot(slot_id):
    import sqlite3
    conn = sqlite3.connect(DATABASE_PATH, timeout=30, check_same_thread=False)
    cursor = conn.cursor()
    
    # 检查用户是否有权限操作该分店
    if 'user_id' in session:
        try:
            cursor.execute('SELECT store_id FROM time_slots WHERE id=?', (slot_id,))
            slot_row = cursor.fetchone()
            if slot_row and slot_row['store_id']:
                cursor.execute('SELECT store_id FROM users WHERE id=?', (session['user_id'],))
                user_row = cursor.fetchone()
                if user_row and user_row['store_id'] and user_row['store_id'] != slot_row['store_id']:
                    conn.close()
                    return jsonify({'success': False, 'error': '沒有權限操作該分店'}), 403
        except Exception as e:
            print(f"检查用户权限失败: {e}")
    
    try:
        cursor.execute('DELETE FROM time_slots WHERE id=?', (slot_id,))
        conn.commit()
        conn.close()
        return jsonify({'success': True})
    except Exception as e:
        conn.rollback()
        conn.close()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/service_categories', methods=['GET', 'POST'])
def api_service_categories():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    if request.method == 'GET':
        cursor.execute('SELECT * FROM service_categories ORDER BY id DESC')
        rows = cursor.fetchall()
        data = [dict(row) for row in rows]
        conn.close()
        return jsonify({'success': True, 'data': data})
    elif request.method == 'POST':
        data = request.get_json()
        main = data.get('main_category', '').strip()
        sub = data.get('sub_category', '').strip()
        if not main or not sub:
            conn.close()
            return jsonify({'success': False, 'error': '主類別與次類別皆為必填'}), 400
        try:
            cursor.execute('''
                INSERT INTO service_categories (main_category, sub_category, created_at, updated_at)
                VALUES (?, ?, ?, ?)
            ''', (main, sub, datetime.now(), datetime.now()))
            conn.commit()
            conn.close()
            return jsonify({'success': True})
        except Exception as e:
            conn.close()
            return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/service_categories/<int:cat_id>', methods=['PUT', 'DELETE'])
def api_service_category_detail(cat_id):
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    if request.method == 'PUT':
        data = request.get_json()
        main = data.get('main_category', '').strip()
        sub = data.get('sub_category', '').strip()
        if not main or not sub:
            conn.close()
            return jsonify({'success': False, 'error': '主類別與次類別皆為必填'}), 400
        try:
            cursor.execute('''
                UPDATE service_categories SET main_category=?, sub_category=?, updated_at=? WHERE id=?
            ''', (main, sub, datetime.now(), cat_id))
            conn.commit()
            conn.close()
            return jsonify({'success': True})
        except Exception as e:
            conn.close()
            return jsonify({'success': False, 'error': str(e)}), 500
    elif request.method == 'DELETE':
        try:
            cursor.execute('DELETE FROM service_categories WHERE id=?', (cat_id,))
            conn.commit()
            conn.close()
            return jsonify({'success': True})
        except Exception as e:
            conn.close()
            return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/products', methods=['GET', 'POST'])
def api_products():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # 确保service_code列存在
    try:
        cursor.execute("PRAGMA table_info(products)")
        columns = [col[1] for col in cursor.fetchall()]
        if 'service_code' not in columns:
            cursor.execute('ALTER TABLE products ADD COLUMN service_code TEXT')
            conn.commit()
            print("[API] 已添加 products.service_code 列")
    except Exception as e:
        print(f"[API] 检查products.service_code列时出错: {e}")
    
    if request.method == 'GET':
        # 获取所有搜索参数
        product_id = request.args.get('product_id', '').strip()
        product_name = request.args.get('product_name', '').strip()
        main_category = request.args.get('main_category', '').strip()
        sub_category = request.args.get('sub_category', '').strip()
        status = request.args.get('status', '').strip()
        keyword = request.args.get('keyword', '').strip()
        
        # 构建查询条件
        conditions = []
        params = []
        
        if product_id:
            conditions.append('product_id LIKE ?')
            params.append(f'%{product_id}%')
        if product_name:
            conditions.append('product_name LIKE ?')
            params.append(f'%{product_name}%')
        if main_category:
            conditions.append('main_category = ?')
            params.append(main_category)
        if sub_category:
            conditions.append('sub_category = ?')
            params.append(sub_category)
        if status:
            conditions.append('status = ?')
            params.append(status)
        
        # 如果有关键字搜索（向后兼容）
        if keyword and not (product_id or product_name or main_category or sub_category or status):
            conditions.append('(product_id LIKE ? OR product_name LIKE ? OR main_category LIKE ? OR sub_category LIKE ?)')
            params.extend([f'%{keyword}%', f'%{keyword}%', f'%{keyword}%', f'%{keyword}%'])
        
        # 构建SQL查询
        sql = 'SELECT * FROM products'
        if conditions:
            sql += ' WHERE ' + ' AND '.join(conditions)
        sql += ' ORDER BY id DESC'
        
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        data = [dict(row) for row in rows]
        conn.close()
        return jsonify({'success': True, 'products': data})
    elif request.method == 'POST':
        data = request.get_json()
        product_id = data.get('product_id', '').strip()
        product_name = data.get('product_name', '').strip()
        main_category = data.get('main_category', '').strip()
        sub_category = data.get('sub_category', '').strip()
        price = float(data.get('price', 0))
        status = data.get('status', '發售中').strip()
        cost = float(data.get('cost', 0))
        unit = data.get('unit', '').strip()
        stock_quantity = int(data.get('stock_quantity', 0))
        safety_stock = int(data.get('safety_stock', 0))
        if not product_id or not product_name or not main_category:
            conn.close()
            return jsonify({'success': False, 'error': '產品編號、名稱、主類別為必填'}), 400
        try:
            now = datetime.now()
            service_code = data.get('service_code', '').strip()
            cursor.execute('''
                INSERT INTO products (product_id, product_name, main_category, sub_category, price, status, cost, unit, stock_quantity, safety_stock, service_code, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (product_id, product_name, main_category, sub_category, price, status, cost, unit, stock_quantity, safety_stock, service_code, now, now))
            conn.commit()
            conn.close()
            if 'user_id' in session:
                log_operation(session['user_id'], 'create', 'product', f'新增產品: {product_id}')
            return jsonify({'success': True, 'message': '產品已新增'})
        except Exception as e:
            conn.close()
            return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/product_categories', methods=['GET', 'POST'])
def api_product_categories():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    if request.method == 'GET':
        cursor.execute('SELECT * FROM product_categories ORDER BY id DESC')
        rows = cursor.fetchall()
        data = [dict(row) for row in rows]
        conn.close()
        return jsonify({'success': True, 'data': data})
    elif request.method == 'POST':
        data = request.get_json()
        main_category = data.get('main_category', '').strip()
        sub_category = data.get('sub_category', '').strip()
        if not main_category or not sub_category:
            conn.close()
            return jsonify({'success': False, 'error': '主類別與次類別皆為必填'}), 400
        try:
            now = datetime.now()
            cursor.execute('''
                INSERT INTO product_categories (main_category, sub_category, created_at, updated_at)
                VALUES (?, ?, ?, ?)
            ''', (main_category, sub_category, now, now))
            conn.commit()
            conn.close()
            if 'user_id' in session:
                log_operation(session['user_id'], 'create', 'product_category', f'新增產品類別: {main_category} - {sub_category}')
            return jsonify({'success': True, 'message': '產品類別已新增'})
        except Exception as e:
            conn.close()
            return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/product_categories/<int:cat_id>', methods=['PUT', 'DELETE'])
def api_product_category_detail(cat_id):
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    if request.method == 'PUT':
        data = request.get_json()
        main_category = data.get('main_category', '').strip()
        sub_category = data.get('sub_category', '').strip()
        if not main_category or not sub_category:
            conn.close()
            return jsonify({'success': False, 'error': '主類別與次類別皆為必填'}), 400
        try:
            now = datetime.now()
            cursor.execute('''
                UPDATE product_categories SET main_category=?, sub_category=?, updated_at=? WHERE id=?
            ''', (main_category, sub_category, now, cat_id))
            conn.commit()
            conn.close()
            if 'user_id' in session:
                log_operation(session['user_id'], 'update', 'product_category', f'更新產品類別: {main_category} - {sub_category}')
            return jsonify({'success': True, 'message': '產品類別已更新'})
        except Exception as e:
            conn.close()
            return jsonify({'success': False, 'error': str(e)}), 500
    elif request.method == 'DELETE':
        try:
            cursor.execute('DELETE FROM product_categories WHERE id=?', (cat_id,))
            conn.commit()
            conn.close()
            if 'user_id' in session:
                log_operation(session['user_id'], 'delete', 'product_category', f'刪除產品類別: {cat_id}')
            return jsonify({'success': True, 'message': '產品類別已刪除'})
        except Exception as e:
            conn.close()
            return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/products/import', methods=['POST'])
@login_required
def api_import_products():
    """匯入產品資料CSV"""
    try:
        # 檢查是否有檔案上傳
        if 'csvFile' not in request.files:
            return jsonify({'success': False, 'error': '未找到CSV檔案'}), 400
        
        file = request.files['csvFile']
        if file.filename == '':
            return jsonify({'success': False, 'error': '未選擇檔案'}), 400
        
        if not file.filename.lower().endswith('.csv'):
            return jsonify({'success': False, 'error': '請上傳CSV格式檔案'}), 400
        
        # 讀取CSV檔案內容
        import io
        import csv
        
        stream = io.StringIO(file.stream.read().decode("UTF-8-sig"), newline=None)
        csv_input = csv.DictReader(stream)
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=30)
        cursor = conn.cursor()
        
        success_count = 0
        error_count = 0
        total_count = 0
        errors = []
        
        for row_num, row in enumerate(csv_input, start=2):
            total_count += 1
            try:
                product_id = row.get('產品編號', '').strip()
                product_name = row.get('產品名稱', '').strip()
                main_category = row.get('主類別', '').strip()
                sub_category = row.get('次類別', '').strip()
                price_str = row.get('售價', '0').strip()
                status = row.get('狀態', '發售中').strip()
                
                # 驗證必填欄位
                if not product_id or not product_name or not main_category:
                    errors.append({
                        'row': row_num,
                        'error': '缺少必填欄位（產品編號、產品名稱、主類別）'
                    })
                    error_count += 1
                    continue
                
                # 處理價格
                try:
                    price = float(price_str) if price_str else 0.0
                except ValueError:
                    errors.append({
                        'row': row_num,
                        'error': '售價格式錯誤'
                    })
                    error_count += 1
                    continue
                
                # 檢查產品編號是否已存在
                cursor.execute('SELECT id FROM products WHERE product_id = ?', (product_id,))
                existing = cursor.fetchone()
                
                if existing:
                    # 更新現有記錄
                    cursor.execute('''
                        UPDATE products 
                        SET product_name=?, main_category=?, sub_category=?, price=?, status=?, updated_at=?
                        WHERE product_id=?
                    ''', (product_name, main_category, sub_category, price, status, datetime.now(), product_id))
                else:
                    # 插入新記錄
                    cursor.execute('''
                        INSERT INTO products (product_id, product_name, main_category, sub_category, price, status, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (product_id, product_name, main_category, sub_category, price, status, datetime.now(), datetime.now()))
                
                success_count += 1
                
            except Exception as e:
                errors.append({
                    'row': row_num,
                    'error': str(e)
                })
                error_count += 1
        
        conn.commit()
        conn.close()
        
        # 記錄操作日誌
        if 'user_id' in session:
            log_operation(session['user_id'], 'create', 'product', f'匯入產品資料: 成功{success_count}筆, 失敗{error_count}筆')
        
        return jsonify({
            'success': True,
            'success_count': success_count,
            'error_count': error_count,
            'total_count': total_count,
            'errors': errors[:50]
        })
        
    except Exception as e:
        print(f"匯入產品資料時發生錯誤: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/products/<int:product_id>', methods=['PUT', 'DELETE'])
def api_product_detail(product_id):
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    if request.method == 'PUT':
        data = request.get_json()
        product_id_val = data.get('product_id', '').strip()
        product_name = data.get('product_name', '').strip()
        main_category = data.get('main_category', '').strip()
        sub_category = data.get('sub_category', '').strip()
        price = float(data.get('price', 0))
        status = data.get('status', '發售中').strip()
        cost = float(data.get('cost', 0))
        unit = data.get('unit', '').strip()
        stock_quantity = int(data.get('stock_quantity', 0))
        safety_stock = int(data.get('safety_stock', 0))
        if not product_id_val or not product_name or not main_category:
            conn.close()
            return jsonify({'success': False, 'error': '產品編號、名稱、主類別為必填'}), 400
        try:
            now = datetime.now()
            cursor.execute('''
                UPDATE products SET product_id=?, product_name=?, main_category=?, sub_category=?, price=?, status=?, cost=?, unit=?, stock_quantity=?, safety_stock=?, service_code=?, updated_at=? WHERE id=?
            ''', (product_id_val, product_name, main_category, sub_category, price, status, cost, unit, stock_quantity, safety_stock, data.get('service_code', '').strip(), now, product_id))
            conn.commit()
            conn.close()
            if 'user_id' in session:
                log_operation(session['user_id'], 'update', 'product', f'更新產品: {product_id_val}')
            return jsonify({'success': True, 'message': '產品已更新'})
        except Exception as e:
            conn.close()
            return jsonify({'success': False, 'error': str(e)}), 500
    elif request.method == 'DELETE':
        try:
            cursor.execute('DELETE FROM products WHERE id=?', (product_id,))
            conn.commit()
            conn.close()
            if 'user_id' in session:
                log_operation(session['user_id'], 'delete', 'product', f'刪除產品: {product_id}')
            return jsonify({'success': True, 'message': '產品已刪除'})
        except Exception as e:
            conn.close()
            return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/print_labels')
@login_required
def print_labels():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'print_label', '訪問打印標籤頁面')
    appointment_id = request.args.get('appointment_id')
    member_id = request.args.get('member_id')
    return render_template('print_labels.html', appointment_id=appointment_id, member_id=member_id)

@app.route('/ocr_test')
def ocr_test():
    """OCR測試頁面 - 用於測試OCR功能改進"""
    return render_template('ocr_test.html')

@app.route('/api/members', methods=['POST'])
@login_required
def api_add_member():
    try:
        data = request.get_json()
        print(f"🔍 接收到的数据: {data}")
        
        # 檢查用戶權限和商店過濾
        user_id = session.get('user_id')
        if not user_id:
            return jsonify({'success': False, 'error': '未登入'}), 401
        
        # 檢查是否為超級管理員
        is_admin = is_super_admin(user_id)
        user_store_id = None if is_admin else get_user_store_id(user_id)
        
        # 新增會員需要權限：非超管必須已分配分店
        if not is_admin and not user_store_id:
            return jsonify({'success': False, 'error': '帳號未分配分店，無法新增會員'}), 403
        
        # 依據 members 資料表欄位取得資料
        member_id = (data.get('member_id') or '').strip()
        member_name = (data.get('name_zh') or '').strip()
        name_en = (data.get('name_en') or '').strip()
        gender = (data.get('gender') or '').strip()
        birthday = (data.get('birthday') or '').strip()
        id_type = (data.get('id_type') or '').strip()
        id_number = (data.get('id_number') or '').strip()
        phone = (data.get('phone') or '').strip()
        other_phone = (data.get('other_phone') or '').strip()
        email = (data.get('email') or '').strip()
        address = (data.get('address') or '').strip()
        district = (data.get('district') or '').strip()
        store_id = (data.get('store_id') or '').strip()
        occupation = (data.get('occupation') or '').strip()
        last_purchase_date = (data.get('last_purchase_date') or '').strip()
        source = (data.get('source') or '').strip()
        source_note = (data.get('source_note') or '').strip()
        join_date = (data.get('join_date') or '').strip()
        follow_staff = (data.get('follow_staff') or '').strip()
        # 正規化：若輸入為「EMP006 Sales1」這種，把空格前的員工編號取出保存
        if ' ' in follow_staff:
            follow_staff = follow_staff.split(' ')[0].strip()
        receive_promo = (data.get('receive_promo') or '').strip()
        referrer = (data.get('referrer') or '').strip()
        notes = (data.get('notes') or '').strip()
        status = (data.get('status') or '有效').strip()
        
        # 如果不是超級管理員，強制設置為用戶的分店（確保新增的會員歸屬當前用戶的分店）
        if not is_admin and user_store_id:
            store_id = user_store_id
            print(f"🔍 非管理員用戶，強制設置分店為: {store_id}")
        
        # 如果是超級管理員但沒有指定分店，使用用戶的分店
        elif is_admin and not store_id and user_store_id:
            store_id = user_store_id
            print(f"🔍 管理員用戶未指定分店，使用用戶分店: {store_id}")
        # 必填欄位檢查
        if not member_name or not gender:
            return jsonify({'success': False, 'error': '姓名、性別為必填'}), 400
        
        # 如果用戶輸入了會員編號，檢查是否重複
        if member_id:
            temp_conn = sqlite3.connect(DATABASE_PATH)
            temp_cursor = temp_conn.cursor()
            try:
                temp_cursor.execute("SELECT member_id FROM members WHERE member_id = ?", (member_id,))
                if temp_cursor.fetchone():
                    return jsonify({'success': False, 'error': f'會員編號 {member_id} 已存在'}), 400
            finally:
                temp_conn.close()
        
        # 若未帶會員編號，自動產生（在插入时处理，确保并发安全）
        auto_generate_id = not member_id
        
        print(f"🔍 准备插入的数据:")
        print(f"  member_id: {member_id if member_id else '(自动生成)'}")
        print(f"  member_name: {member_name}")
        print(f"  gender: {gender}")
        print(f"  store_id: {store_id}")
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # 如果自动生成ID，使用重试机制处理并发冲突
        max_retries = 10  # 最多重试10次
        retry_count = 0
        inserted = False
        
        while not inserted and retry_count < max_retries:
            try:
                # 如果自动生成ID，在每次重试时生成新的ID（按数字排序）
                if auto_generate_id or not member_id:
                    cursor.execute("SELECT MAX(CAST(SUBSTR(member_id, 2) AS INTEGER)) FROM members WHERE member_id LIKE 'D%' AND LENGTH(member_id) = 7")
                    row = cursor.fetchone()
                    if row and row[0] is not None:
                        num = row[0]
                    else:
                        num = 0
                    next_num = num + 1
                    member_id = f"D{next_num:06d}"
                    print(f"🔍 自动生成的会员ID (尝试 {retry_count + 1}): {member_id}")
                
                # 尝试插入
                cursor.execute('''
                    INSERT INTO members (
                        member_id, member_name, name_en, gender, birthday, id_type, id_number, phone, other_phone, email, address, district, store_id, occupation, last_purchase_date, source, source_note, join_date, follow_staff, receive_promo, referrer, notes, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (member_id, member_name, name_en, gender, birthday, id_type, id_number, phone, other_phone, email, address, district, store_id, occupation, last_purchase_date, source, source_note, join_date, follow_staff, receive_promo, referrer, notes, status))
                conn.commit()
                print(f"✅ 成功插入会员: {member_id}")
                inserted = True
            except sqlite3.IntegrityError as e:
                # 如果是UNIQUE约束错误（会员ID重复）
                if "UNIQUE constraint failed" in str(e) or "member_id" in str(e):
                    if auto_generate_id:
                        # 自动生成ID的情况，重试生成新ID
                        retry_count += 1
                        conn.rollback()
                        print(f"⚠️ 会员ID {member_id} 已存在，重试生成新ID (尝试 {retry_count}/{max_retries})")
                        # 重置member_id，让下次循环重新生成
                        member_id = None
                    else:
                        # 用户手动输入的ID重复（并发冲突），返回友好错误
                        conn.rollback()
                        conn.close()
                        return jsonify({'success': False, 'error': f'會員編號 {member_id} 已存在，請使用其他編號'}), 400
                else:
                    # 其他完整性错误
                    conn.rollback()
                    raise e
            except Exception as db_error:
                print(f"❌ 数据库插入错误: {db_error}")
                conn.rollback()
                raise db_error
        
        if not inserted:
            conn.close()
            return jsonify({'success': False, 'error': '無法生成唯一的會員編號，請稍後再試'}), 500
        
        conn.close()
        if 'user_id' in session:
            log_operation(session['user_id'], 'create', 'member', f'新增會員: {member_id}')
        return jsonify({'success': True, 'member_id': member_id})
    except Exception as e:
        print(f"❌ API错误: {e}")
        import traceback
        print(f"❌ 错误详情: {traceback.format_exc()}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/member/<member_id>', methods=['GET'])
@login_required
def api_get_member(member_id):
    import sqlite3
    
    # 檢查用戶權限和商店過濾
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'success': False, 'error': '未登入'}), 401
    
    # 檢查是否為超級管理員
    is_admin = is_super_admin(user_id)
    user_store_id = None if is_admin else get_user_store_id(user_id)
    # 非超管但未配置分店：直接禁止
    if not is_admin and not user_store_id:
        return jsonify({'success': False, 'error': '帳號未分配分店，請先在用戶管理設定分店'}), 403
    
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'member', f'查詢會員: {member_id}')
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # 構建查詢條件
    sql = 'SELECT * FROM members WHERE member_id=?'
    params = [member_id]
    
    # 如果不是超級管理員，添加商店過濾
    if not is_admin and user_store_id:
        sql += ' AND store_id=?'
        params.append(user_store_id)
    
    cursor.execute(sql, params)
    row = cursor.fetchone()
    if row:
        member = dict(row)
        # 兼容舊資料表，補齊 occupation、last_purchase_date、store_id、district 欄位
        for k in ['occupation', 'last_purchase_date', 'store_id', 'district']:
            if k not in member:
                member[k] = ''
        # 查分店名稱
        store_name = ''
        if member.get('store_id'):
            try:
                cursor.execute('SELECT store_name FROM stores WHERE id=?', (member['store_id'],))
                s = cursor.fetchone()
                if s:
                    store_name = s['store_name']
            except Exception:
                store_name = ''
        member['store_name'] = store_name
        # 查跟進員工名稱
        follow_staff_name = ''
        if member.get('follow_staff'):
            try:
                cursor.execute('SELECT name_zh FROM staff WHERE id=?', (member['follow_staff'],))
                s = cursor.fetchone()
                if s:
                    follow_staff_name = s['name_zh']
            except Exception:
                follow_staff_name = ''
        member['follow_staff_name'] = follow_staff_name
        conn.close()
        return jsonify({'success': True, 'member': member})
    else:
        conn.close()
        return jsonify({'success': False, 'error': '查無會員資料'})

@app.route('/api/member/<member_id>/last_exam', methods=['GET'])
@login_required
def api_get_member_last_exam(member_id):
    """API：獲取會員上次體檢信息"""
    import sqlite3
    
    try:
        # 檢查用戶權限和商店過濾
        user_id = session.get('user_id')
        if not user_id:
            return jsonify({'success': False, 'error': '未登入'}), 401
        
        # 檢查是否為超級管理員
        is_admin = is_super_admin(user_id)
        user_store_id = None if is_admin else get_user_store_id(user_id)
        
        conn = sqlite3.connect(DATABASE_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 查詢會員的上次體檢記錄（狀態為"完成"的預約記錄）
        sql = '''
        SELECT a.appointment_date, a.service_name, a.appointment_category
        FROM appointments a
        WHERE (a.member_id = ? OR a.id_number = (SELECT id_number FROM members WHERE member_id = ? LIMIT 1))
        AND a.status = '完成'
        AND a.appointment_category IN ('報告', '體檢', '檢查')
        ORDER BY a.appointment_date DESC, a.id DESC
        LIMIT 1
        '''
        
        cursor.execute(sql, (member_id, member_id))
        last_exam = cursor.fetchone()
        
        conn.close()
        
        if last_exam:
            return jsonify({
                'success': True, 
                'last_exam': {
                    'date': last_exam['appointment_date'],
                    'service': last_exam['service_name'] or '未指定服務',
                    'category': last_exam['appointment_category']
                }
            })
        else:
            return jsonify({'success': True, 'last_exam': None})
            
    except Exception as e:
        print(f"獲取會員上次體檢信息失敗: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/members/<member_id>', methods=['PUT'])
@login_required
def api_update_member(member_id):
    import sqlite3
    data = request.get_json()
    
    # 檢查用戶權限和商店過濾
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'success': False, 'error': '未登入'}), 401
    
    # 檢查是否為超級管理員
    is_admin = is_super_admin(user_id)
    user_store_id = None if is_admin else get_user_store_id(user_id)
    # 非超管但未配置分店：直接禁止
    if not is_admin and not user_store_id:
        return jsonify({'success': False, 'error': '帳號未分配分店，請先在用戶管理設定分店'}), 403
    
    # 分店限制：非超管必須與會員同分店
    if not is_admin and user_store_id:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        try:
            cursor.execute('SELECT store_id FROM members WHERE member_id = ?', (member_id,))
            row = cursor.fetchone()
            if not row:
                conn.close()
                return jsonify({'success': False, 'error': '會員不存在'}), 404
            if str(row[0]) != str(user_store_id):
                conn.close()
                return jsonify({'success': False, 'error': '沒有權限操作該會員（不同分店）'}), 403
        except Exception as e:
            conn.close()
            return jsonify({'success': False, 'error': str(e)}), 500
        finally:
            conn.close()

    # 記錄範圍控制：
    # - 超級管理員：不受限制
    # - 角色為 only-own：只能更新自己跟進的會員（或把跟進員工設為自己）
    # - 角色為 all：允許跨分店更新
    if not is_admin:
        only_own, staff_id, staff_code, staff_name = user_has_own_scope(user_id)
        # 僅在 only-own 時限制
        if only_own:
            conn = sqlite3.connect(DATABASE_PATH)
            cursor = conn.cursor()
            try:
                cursor.execute('SELECT store_id, follow_staff FROM members WHERE member_id = ?', (member_id,))
                row = cursor.fetchone()
                if not row:
                    conn.close()
                    return jsonify({'success': False, 'error': '會員不存在'}), 404
                existing_follow = str(row[1]) if row[1] is not None else ''
                # 目標要更新成的跟進員工（若有傳入）
                target_follow = data.get('follow_staff')
                if isinstance(target_follow, str) and ' ' in target_follow:
                    target_follow = target_follow.split(' ')[0].strip()
                target_follow = str(target_follow) if target_follow is not None else None
                # 允許的條件：
                # 1) 目前跟進員工屬於自己
                # 2) 或這次更新要把跟進員工設為自己
                allow = False
                if staff_id is not None and staff_id != '':
                    if existing_follow == str(staff_id):
                        allow = True
                    if target_follow is not None and target_follow == str(staff_id):
                        allow = True
                if not allow and staff_code:
                    if existing_follow == staff_code or staff_code in existing_follow:
                        allow = True
                    if target_follow is not None and (target_follow == staff_code or staff_code in target_follow):
                        allow = True
                if not allow and staff_name:
                    if staff_name and staff_name in existing_follow:
                        allow = True
                    if target_follow is not None and staff_name and staff_name in target_follow:
                        allow = True
                if not allow:
                    conn.close()
                    return jsonify({'success': False, 'error': '沒有權限操作該會員（僅限跟進自己的會員）'}), 403
            except Exception as e:
                conn.close()
                return jsonify({'success': False, 'error': str(e)}), 500
            finally:
                conn.close()
    
    if 'user_id' in session:
        log_operation(session['user_id'], 'update', 'member', f'更新會員: {member_id}')
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    fields = [
        'member_name', 'name_en', 'gender', 'birthday', 'id_type', 'id_number', 'phone', 'other_phone',
        'email', 'address', 'district', 'store_id', 'occupation', 'source', 'source_note', 'join_date',
        'last_purchase_date', 'follow_staff', 'receive_promo', 'referrer', 'notes', 'status'
    ]
    sets = []
    values = []
    # 处理 name_zh 字段映射到 member_name
    if 'name_zh' in data and 'member_name' not in data:
        data['member_name'] = data['name_zh']
    
    for field in fields:
        if field in data:
            val = data[field]
            if field == 'follow_staff' and isinstance(val, str) and ' ' in val:
                # 正規化：若為 "EMP006 Sales1" 僅保存員工編號
                val = val.split(' ')[0].strip()
            sets.append(f"{field}=?")
            values.append(val)
    if not sets:
        return jsonify({'success': False, 'error': '沒有可更新欄位'}), 400
    values.append(member_id)
    try:
        cursor.execute(f"UPDATE members SET {', '.join(sets)}, updated_at=CURRENT_TIMESTAMP WHERE member_id=?", values)
        conn.commit()
        conn.close()
        return jsonify({'success': True, 'msg': '會員資料已更新'})
    except Exception as e:
        conn.close()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/members/<member_id>', methods=['DELETE'])
@login_required
def api_delete_member(member_id):
    import sqlite3
    
    # 檢查用戶權限和商店過濾
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'success': False, 'error': '未登入'}), 401
    
    # 檢查是否為超級管理員
    is_admin = is_super_admin(user_id)
    user_store_id = None if is_admin else get_user_store_id(user_id)
    # 非超管但未配置分店：直接禁止
    if not is_admin and not user_store_id:
        return jsonify({'success': False, 'error': '帳號未分配分店，請先在用戶管理設定分店'}), 403
    
    # 添加調試信息
    print(f"DEBUG: 用戶ID: {user_id}, 是否管理員: {is_admin}, 用戶分店ID: {user_store_id}")
    
    # 分店限制：非超管必須與會員同分店
    if not is_admin and user_store_id:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        try:
            cursor.execute('SELECT store_id FROM members WHERE member_id = ?', (member_id,))
            row = cursor.fetchone()
            if not row:
                conn.close()
                return jsonify({'success': False, 'error': '會員不存在'}), 404
            if str(row[0]) != str(user_store_id):
                conn.close()
                return jsonify({'success': False, 'error': '沒有權限操作該會員（不同分店）'}), 403
        except Exception as e:
            conn.close()
            return jsonify({'success': False, 'error': str(e)}), 500
        finally:
            conn.close()
    
    if 'user_id' in session:
        log_operation(session['user_id'], 'delete', 'member', f'刪除會員: {member_id}')
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    try:
        cursor.execute('DELETE FROM members WHERE member_id=?', (member_id,))
        conn.commit()
        conn.close()
        return jsonify({'success': True, 'msg': '會員已刪除'})
    except Exception as e:
        conn.close()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/members/next_id', methods=['GET'])
@login_required
def api_next_member_id():
    """API：獲取下一個會員編號"""
    try:
        # 檢查用戶權限和商店過濾
        user_id = session.get('user_id')
        if not user_id:
            return jsonify({'success': False, 'error': '未登入'}), 401
        
        # 檢查是否為超級管理員
        is_admin = is_super_admin(user_id)
        user_store_id = None if is_admin else get_user_store_id(user_id)
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # 構建查詢條件
        sql = 'SELECT MAX(CAST(SUBSTR(member_id, 2) AS INTEGER)) FROM members WHERE member_id LIKE "D%"'
        params = []
        
        # 如果不是超級管理員，添加商店過濾
        if not is_admin and user_store_id:
            sql += ' AND store_id=?'
            params.append(user_store_id)
        
        cursor.execute(sql, params)
        result = cursor.fetchone()
        next_id = 1 if result[0] is None else result[0] + 1
        conn.close()
        # 與前端對齊：返回 success 標記
        return jsonify({'success': True, 'next_id': f'D{next_id:06d}'})
    except Exception as e:
        print(f"獲取下一個會員編號時發生錯誤: {e}")
        return jsonify({'error': '獲取會員編號失敗'}), 500

@app.route('/api/members/search')
@login_required
def api_search_members():
    """API：搜尋會員"""
    try:
        field = request.args.get('field', '').strip()
        keyword = request.args.get('keyword', '').strip()
        id_type = request.args.get('id_type', '').strip()
        id_number = request.args.get('id_number', '').strip()
        
        print(f"API Search Parameters: field={field}, keyword={keyword}, id_type={id_type}, id_number={id_number}")
        
        # 檢查用戶權限和商店過濾
        user_id = session.get('user_id')
        if not user_id:
            return jsonify({'success': False, 'members': [], 'error': '未登入'}), 401
        
        # 檢查是否為超級管理員
        is_admin = is_super_admin(user_id)
        user_store_id = None if is_admin else get_user_store_id(user_id)
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 如果提供了id_type和id_number，優先使用精確匹配
        if id_type and id_number:
            print(f"Searching by id_type='{id_type}' and id_number='{id_number}'")
            
            # 構建查詢條件
            sql = '''
                SELECT * FROM members 
                WHERE id_type = ? AND id_number = ?
            '''
            params = [id_type, id_number]
            
            # 如果不是超級管理員，添加商店過濾
            if not is_admin and user_store_id:
                sql += ' AND store_id = ?'
                params.append(user_store_id)
            
            sql += ' ORDER BY member_id LIMIT 10'
            cursor.execute(sql, params)
            
            # 調試：檢查所有會員的id_type和id_number
            cursor.execute('SELECT id_type, id_number, member_id FROM members WHERE id_type IS NOT NULL AND id_number IS NOT NULL LIMIT 20')
            all_members = cursor.fetchall()
            print(f"All members with id_type and id_number: {[dict(row) for row in all_members]}")
            
            # 重新執行原始查詢
            cursor.execute('''
                SELECT * FROM members 
                WHERE id_type = ? AND id_number = ? 
                ORDER BY member_id
                LIMIT 10
            ''', (id_type, id_number))
        # 否則使用原有的欄位搜尋邏輯
        elif field and keyword:
            print(f"Searching by field='{field}' and keyword='{keyword}'")
            # 根據欄位建立搜尋查詢
            if field == 'member_id':
                sql = '''
                    SELECT * FROM members 
                    WHERE member_id LIKE ?
                '''
                params = [f'%{keyword}%']
            elif field == 'phone':
                sql = '''
                    SELECT * FROM members 
                    WHERE phone LIKE ?
                '''
                params = [f'%{keyword}%']
            elif field == 'name_zh':
                sql = '''
                    SELECT * FROM members 
                    WHERE member_name LIKE ?
                '''
                params = [f'%{keyword}%']
            elif field == 'name_en':
                sql = '''
                    SELECT * FROM members 
                    WHERE name_en LIKE ?
                '''
                params = [f'%{keyword}%']
            elif field == 'id_number':
                sql = '''
                    SELECT * FROM members 
                    WHERE id_number LIKE ?
                '''
                params = [f'%{keyword}%']
            else:
                conn.close()
                return jsonify({'success': False, 'error': '不支援的搜尋欄位'}), 400
            
            # 如果不是超級管理員，添加商店過濾
            if not is_admin and user_store_id:
                sql += ' AND store_id = ?'
                params.append(user_store_id)
            
            sql += ' ORDER BY member_id LIMIT 10'
            cursor.execute(sql, params)
        else:
            conn.close()
            return jsonify({'success': False, 'error': '請提供搜尋參數'}), 400
        
        results = cursor.fetchall()
        print(f"Query results count: {len(results)}")
        members = []
        for row in results:
            member = dict(row)
            member['name_zh'] = member.get('member_name', '')  # Map member_name to name_zh
            member['name_en'] = member.get('name_en', '')      # 保證有 name_en key，若無則空字串
            # 確保gender字段存在並統一處理（嘗試多個可能的字段名）
            gender_value = member.get('gender') or member.get('Gender') or member.get('sex') or ''
            # 如果gender值存在，確保設置為標準格式
            if gender_value:
                # 標準化性別值（M/F -> 保持原樣，但確保前端能處理）
                gender_value = str(gender_value).strip()
            member['gender'] = gender_value
            
            # ✅ 明確處理birthday字段，確保被包含在返回數據中
            birthday_value = member.get('birthday') or ''
            # 如果birthday是date對象，轉換為字符串
            if birthday_value and hasattr(birthday_value, 'strftime'):
                birthday_value = birthday_value.strftime('%Y-%m-%d')
            elif birthday_value:
                # 確保是字符串格式
                birthday_value = str(birthday_value).strip()
            else:
                birthday_value = ''
            member['birthday'] = birthday_value
            
            # 調試：打印完整會員信息（包括birthday）
            print(f"🔍 Member API返回數據: member_id={member.get('member_id')}, name_zh={member.get('name_zh')}, gender={member.get('gender')}, birthday={member.get('birthday')}, birthday_raw={repr(member.get('birthday'))}, birthday_type={type(member.get('birthday'))}")
            if member.get('gender'):
                print(f"Member {member.get('member_id')} gender: '{member.get('gender')}' (原始值: {repr(member.get('gender'))})")
            members.append(member)
            print(f"Found member: member_id={member.get('member_id')}, name_zh={member.get('name_zh')}, gender={member.get('gender')}, birthday={member.get('birthday')}")
        
        conn.close()
        
        response_data = {'success': True, 'members': members}
        print(f"API Response: {response_data}")
        return jsonify(response_data)
        
    except Exception as e:
        print(f"搜尋會員時發生錯誤: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': '搜尋時發生錯誤'}), 500

@app.route('/api/members/import', methods=['POST'])
@login_required
def api_import_members():
    """API：匯入會員資料"""
    import csv
    import io
    from datetime import datetime
    import re
    
    try:
        # 檢查是否有檔案上傳
        if 'csvFile' not in request.files:
            return jsonify({'success': False, 'error': '未找到CSV檔案'}), 400
        
        file = request.files['csvFile']
        if file.filename == '':
            return jsonify({'success': False, 'error': '未選擇檔案'}), 400
        
        if not file.filename.lower().endswith('.csv'):
            return jsonify({'success': False, 'error': '請上傳CSV格式檔案'}), 400
        
        # 讀取CSV檔案內容
        stream = io.StringIO(file.stream.read().decode("UTF8"), newline=None)
        csv_input = csv.reader(stream)
        
        # 檢查用戶權限
        user_id = session.get('user_id')
        is_admin = is_super_admin(user_id)
        user_store_id = None if is_admin else get_user_store_id(user_id)
        
        # 匯入會員需要權限：非超管必須已分配分店
        if not is_admin and not user_store_id:
            return jsonify({'success': False, 'error': '帳號未分配分店，無法匯入會員'}), 403
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=30)
        cursor = conn.cursor()
        
        success_count = 0
        error_count = 0
        total_count = 0
        errors = []
        
        # 用於檢測CSV文件內部的重複會員編號
        csv_member_ids = set()
        
        # 跳過標題行（如果有）
        try:
            first_row = next(csv_input)
            # 檢查第一行是否為標題行
            if any(keyword in str(first_row[0]).lower() for keyword in ['加入日期', '日期', 'date']):
                pass  # 跳過標題行
            else:
                # 第一行是資料，重新處理
                stream.seek(0)
                csv_input = csv.reader(stream)
        except StopIteration:
            return jsonify({'success': False, 'error': 'CSV檔案為空'}), 400
        
        for row_num, row in enumerate(csv_input, start=2):  # 從第2行開始計數
            if len(row) < 4:  # 至少需要基本欄位
                continue
            
            total_count += 1
            
            try:
                # 根據您提供的格式解析CSV欄位
                # 格式：加入日期,加入分店,會員名稱,會員編號,證件號碼,會員類別,性別,出生日期,手提,其他電話,電郵,地址,居住地區,來源,職業,介紹人編號,介紹人名字,學歷,收入
                
                join_date = row[0].strip() if len(row) > 0 else ''
                store_name = row[1].strip() if len(row) > 1 else ''
                member_name = row[2].strip() if len(row) > 2 else ''
                member_id = row[3].strip() if len(row) > 3 else ''
                
                # 姓名標準化與智能分離（與開單匯入一致邏輯）
                name_zh = None
                name_en = None

                if member_name:
                    # 先清洗不可見字符與全角空白
                    member_name = member_name.replace('\u3000', ' ').replace('\xa0', ' ').replace('\u200b', '').replace('\u200c', '').replace('\u200d', '')
                    member_name = re.sub(r'\s+', ' ', member_name).strip()

                    # 尋找第一個中文字符位置
                    chinese_start = -1
                    for i, char in enumerate(member_name):
                        if '\u4e00' <= char <= '\u9fff':
                            chinese_start = i
                            break

                    if chinese_start > 0:
                        # 英文在前，中文在後，或混合
                        english_part = member_name[:chinese_start].strip()
                        chinese_part = member_name[chinese_start:].strip()

                        # 檢查中文段是否後面跟著英文
                        chinese_end = -1
                        for i, char in enumerate(chinese_part):
                            if '\u4e00' <= char <= '\u9fff':
                                chinese_end = i
                            else:
                                break

                        if chinese_end >= 0:
                            pure_chinese = chinese_part[:chinese_end + 1].strip()
                            extra_english = chinese_part[chinese_end + 1:].strip()
                            if english_part:
                                name_en = english_part
                            if extra_english:
                                name_en = (name_en + ' ' + extra_english).strip() if name_en else extra_english
                            if pure_chinese:
                                name_zh = pure_chinese
                        else:
                            if english_part:
                                name_en = english_part
                            if chinese_part:
                                name_zh = chinese_part
                    elif chinese_start == 0:
                        # 中文在前，可能後面有英文
                        chinese_end = -1
                        for i, char in enumerate(member_name):
                            if '\u4e00' <= char <= '\u9fff':
                                chinese_end = i
                            else:
                                break
                        if chinese_end >= 0 and chinese_end < len(member_name) - 1:
                            chinese_part = member_name[:chinese_end + 1].strip()
                            english_part = member_name[chinese_end + 1:].strip()
                            if chinese_part:
                                name_zh = chinese_part
                            if english_part:
                                name_en = english_part
                        else:
                            name_zh = member_name.strip()
                    else:
                        # 僅英文
                        name_en = member_name.strip()

                # 若最終沒有中文名，回退以英文或原字串補上，避免下游顯示為空
                if not name_zh:
                    name_zh = name_en if name_en else (member_name if member_name else None)
                id_number = row[4].strip() if len(row) > 4 else ''
                member_category = row[5].strip() if len(row) > 5 else ''
                gender = row[6].strip() if len(row) > 6 else ''
                birth_date = row[7].strip() if len(row) > 7 else ''
                phone = row[8].strip() if len(row) > 8 else ''
                other_phone = row[9].strip() if len(row) > 9 else ''
                email = row[10].strip() if len(row) > 10 else ''
                address = row[11].strip() if len(row) > 11 else ''
                area = row[12].strip() if len(row) > 12 else ''
                source = row[13].strip() if len(row) > 13 else ''
                occupation = row[14].strip() if len(row) > 14 else ''
                referrer_id = row[15].strip() if len(row) > 15 else ''
                referrer_name = row[16].strip() if len(row) > 16 else ''
                education = row[17].strip() if len(row) > 17 else ''
                income = row[18].strip() if len(row) > 18 else ''
                
                # 驗證必填欄位
                if not member_name:
                    errors.append({
                        'row': row_num,
                        'member_id': member_id,
                        'message': '會員名稱不能為空'
                    })
                    error_count += 1
                    continue
                
                if not member_id:
                    errors.append({
                        'row': row_num,
                        'member_id': member_id,
                        'message': '會員編號不能為空'
                    })
                    error_count += 1
                    continue
                
                # 檢查CSV文件內部是否有重複的會員編號
                if member_id in csv_member_ids:
                    errors.append({
                        'row': row_num,
                        'member_id': member_id,
                        'message': f'CSV文件內部重複的會員編號: {member_id}'
                    })
                    error_count += 1
                    continue
                
                # 將當前會員編號加入檢測集合
                csv_member_ids.add(member_id)
                
                # 檢查會員編號是否已存在
                cursor.execute('SELECT COUNT(*) FROM members WHERE member_id = ?', (member_id,))
                if cursor.fetchone()[0] > 0:
                    errors.append({
                        'row': row_num,
                        'member_id': member_id,
                        'message': f'會員編號 {member_id} 已存在'
                    })
                    error_count += 1
                    continue
                
                # 獲取分店ID
                store_id = None
                if store_name:
                    cursor.execute('SELECT id FROM stores WHERE store_name LIKE ?', (f'%{store_name}%',))
                    store_result = cursor.fetchone()
                    if store_result:
                        store_id = store_result[0]
                
                # 檢查分店權限
                if not is_admin:
                    # 非管理員用戶只能導入到自己分店的記錄
                    if not user_store_id:
                        errors.append({
                            'row': row_num,
                            'member_id': member_id,
                            'message': f'用戶沒有分店權限，無法導入會員'
                        })
                        error_count += 1
                        continue
                    
                    # 檢查CSV中的分店是否與用戶分店匹配
                    if store_name:
                        # 獲取用戶分店名稱
                        cursor.execute('SELECT store_name FROM stores WHERE id = ?', (user_store_id,))
                        user_store_result = cursor.fetchone()
                        if user_store_result:
                            user_store_name = user_store_result[0]
                            if store_name not in user_store_name and user_store_name not in store_name:
                                errors.append({
                                    'row': row_num,
                                    'member_id': member_id,
                                    'message': f'分店權限不足：CSV中分店為"{store_name}"，用戶分店為"{user_store_name}"'
                                })
                                error_count += 1
                                continue
                    
                    # 使用用戶分店ID
                        store_id = user_store_id
                    print(f"非管理員用戶，使用用戶分店ID: {store_id}")
                else:
                    # 管理員可以導入到任何分店
                    if not store_id:
                        errors.append({
                            'row': row_num,
                            'member_id': member_id,
                            'message': f'找不到分店: {store_name}'
                        })
                        error_count += 1
                        continue
                
                # 處理日期格式
                formatted_join_date = None
                if join_date:
                    try:
                        # 嘗試多種日期格式
                        for date_format in ['%d/%m/%Y', '%Y-%m-%d', '%m/%d/%Y', '%d-%m-%Y']:
                            try:
                                parsed_date = datetime.strptime(join_date, date_format)
                                formatted_join_date = parsed_date.strftime('%Y-%m-%d')
                                break
                            except ValueError:
                                continue
                    except:
                        pass
                
                formatted_birth_date = None
                if birth_date:
                    try:
                        for date_format in ['%d/%m/%Y', '%Y-%m-%d', '%m/%d/%Y', '%d-%m-%Y']:
                            try:
                                parsed_date = datetime.strptime(birth_date, date_format)
                                formatted_birth_date = parsed_date.strftime('%Y-%m-%d')
                                break
                            except ValueError:
                                continue
                    except:
                        pass
                
                # 構建備註信息，包含額外信息
                notes_parts = []
                if education or income:
                    notes_parts.append(f"教育程度: {education}, 收入: {income}")
                if member_category:
                    notes_parts.append(f"會員類別: {member_category}")
                
                notes = "; ".join(notes_parts) if notes_parts else None
                
                # 決定主顯示姓名：優先用分離後的中文名
                member_name_display = name_zh if name_zh else (name_en if name_en else member_name)

                # 插入會員資料（使用完整的字段）
                cursor.execute('''
                    INSERT INTO members (
                        member_id, member_name, phone, email, gender, 
                        id_number, address, birthday, notes, status,
                        area, occupation, source, source_notes, join_date, 
                        store_id, referrer, other_phone, name_zh, name_en
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    member_id,
                    member_name_display,  # 以中文名（若無則英文/原字串）作為主顯示
                    phone,
                    email,
                    gender,
                    id_number,
                    address,
                    formatted_birth_date,  # 使用 birthday 字段
                    notes,
                    '活躍',  # 使用實際的狀態值
                    area,
                    occupation,
                    source,
                    member_category,  # 會員類別作為來源備註
                    formatted_join_date or datetime.now().strftime('%Y-%m-%d'),
                    store_id,
                    referrer_name,
                    other_phone,
                    name_zh,      # 中文姓名
                    name_en       # 英文姓名
                ))
                
                success_count += 1
                
            except Exception as e:
                error_count += 1
                errors.append({
                    'row': row_num,
                    'member_id': member_id if 'member_id' in locals() else 'N/A',
                    'message': f'處理錯誤: {str(e)}'
                })
                continue
        
        conn.commit()
        conn.close()
        
        # 記錄操作日誌
        if 'user_id' in session:
            log_operation(session['user_id'], 'create', 'members', f'批量匯入會員: 成功{success_count}筆, 失敗{error_count}筆')
        
        return jsonify({
            'success': True,
            'total_count': total_count,
            'success_count': success_count,
            'error_count': error_count,
            'errors': errors[:20]  # 最多返回20個錯誤
        })
        
    except Exception as e:
        print(f"匯入會員時發生錯誤: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': f'匯入失敗: {str(e)}'}), 500

@app.route('/api/members/delete_all', methods=['DELETE'])
@login_required
def api_delete_all_members():
    """API：刪除所有會員記錄"""
    try:
        # 檢查用戶權限
        user_id = session.get('user_id')
        if not is_super_admin(user_id):
            return jsonify({'success': False, 'error': '權限不足，需要超級管理員權限'}), 403
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=30)
        cursor = conn.cursor()
        
        # 獲取刪除前的記錄數量
        cursor.execute('SELECT COUNT(*) FROM members')
        total_count = cursor.fetchone()[0]
        
        if total_count == 0:
            return jsonify({'success': False, 'error': '沒有會員記錄可刪除'}), 400
        
        # 刪除所有會員記錄
        cursor.execute('DELETE FROM members')
        deleted_count = cursor.rowcount
        
        # 提交事務
        conn.commit()
        conn.close()
        
        # 記錄操作日誌
        log_operation(user_id, 'delete_all', 'member', f'刪除所有會員記錄，共 {deleted_count} 條')
        
        return jsonify({
            'success': True,
            'message': f'成功刪除所有會員記錄，共 {deleted_count} 條',
            'deleted_count': deleted_count
        })
        
    except Exception as e:
        print(f"刪除所有會員時發生錯誤: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': f'刪除失敗: {str(e)}'}), 500

def preprocess_image_for_ocr(img, method='standard'):
    """優化圖片以提高OCR準確度 - 多種預處理方法"""
    if cv2 is None or np is None:
        return img  # 如果沒有OpenCV，返回原圖
    
    try:
        # 轉換為numpy array
        img_array = np.array(img)
        
        # 轉換為灰度
        if len(img_array.shape) == 3:
            gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
        else:
            gray = img_array
        
        if method == 'minimal':
            # 最小化預處理 - 只做基本放大和輕微清理
            
            # 適度放大
            scale_factor = 2.0
            height, width = gray.shape
            new_width = int(width * scale_factor)
            new_height = int(height * scale_factor)
            resized = cv2.resize(gray, (new_width, new_height), interpolation=cv2.INTER_CUBIC)
            
            # 非常輕微的對比度增強
            clahe = cv2.createCLAHE(clipLimit=1.2, tileGridSize=(16,16))
            enhanced = clahe.apply(resized)
            
            # 不做二值化，保持灰度圖
            binary = enhanced
            
        elif method == 'very_light':
            # 極輕度處理 - 幾乎不改變原圖
            
            # 小幅放大
            scale_factor = 1.8
            height, width = gray.shape
            new_width = int(width * scale_factor)
            new_height = int(height * scale_factor)
            resized = cv2.resize(gray, (new_width, new_height), interpolation=cv2.INTER_CUBIC)
            
            # 極輕微的對比度調整
            alpha = 1.1  # 對比度係數
            beta = 5     # 亮度增量
            enhanced = cv2.convertScaleAbs(resized, alpha=alpha, beta=beta)
            
            # 不做二值化，保持原始灰度
            binary = enhanced
            
        elif method == 'gentle':
            # 溫和預處理 - 保護細節，適合英文姓名和日期
            
            # 適度放大
            scale_factor = 2.0
            height, width = gray.shape
            new_width = int(width * scale_factor)
            new_height = int(height * scale_factor)
            resized = cv2.resize(gray, (new_width, new_height), interpolation=cv2.INTER_CUBIC)
            
            # 溫和對比度增強
            clahe = cv2.createCLAHE(clipLimit=1.5, tileGridSize=(8,8))
            enhanced = clahe.apply(resized)
            
            # 簡單銳化
            kernel = np.array([[0,-1,0], [-1,5,-1], [0,-1,0]])
            sharpened = cv2.filter2D(enhanced, -1, kernel)
            
            # 溫和二值化
            _, binary = cv2.threshold(sharpened, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            
        elif method == 'light':
            # 輕度處理 - 最小化處理，保留原始細節
            
            # 小幅放大
            scale_factor = 1.5
            height, width = gray.shape
            new_width = int(width * scale_factor)
            new_height = int(height * scale_factor)
            resized = cv2.resize(gray, (new_width, new_height), interpolation=cv2.INTER_CUBIC)
            
            # 輕微對比度增強
            clahe = cv2.createCLAHE(clipLimit=1.0, tileGridSize=(16,16))
            enhanced = clahe.apply(resized)
            
            # 不進行二值化，保持灰度
            binary = enhanced
            
        elif method == 'id_card_enhanced':
            # 身份證專用強化預處理
            
            # 1. 自動旋轉校正
            gray = auto_rotate_image(gray)
            
            # 2. 大幅放大以提高OCR精度
            scale_factor = 3.0
            height, width = gray.shape
            new_width = int(width * scale_factor)
            new_height = int(height * scale_factor)
            resized = cv2.resize(gray, (new_width, new_height), interpolation=cv2.INTER_CUBIC)
            
            # 3. 去除陰影和不均勻光照
            resized = remove_shadows(resized)
            
            # 4. 高級降噪
            denoised = cv2.fastNlMeansDenoising(resized)
            
            # 5. 自適應增強對比度
            clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8,8))
            enhanced = clahe.apply(denoised)
            
            # 6. 邊緣保護銳化
            kernel = np.array([[0,-1,0], [-1,5,-1], [0,-1,0]])
            sharpened = cv2.filter2D(enhanced, -1, kernel)
            
            # 7. 形態學清理
            kernel_morph = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
            cleaned = cv2.morphologyEx(sharpened, cv2.MORPH_CLOSE, kernel_morph)
            
            # 8. 多層二值化
            binary = adaptive_threshold(cleaned)
            
        elif method == 'text_focused':
            # 專注於文字清晰度的預處理
            
            # 放大
            scale_factor = 2.5
            height, width = gray.shape
            new_width = int(width * scale_factor)
            new_height = int(height * scale_factor)
            resized = cv2.resize(gray, (new_width, new_height), interpolation=cv2.INTER_CUBIC)
            
            # 溫和去噪
            blurred = cv2.bilateralFilter(resized, 9, 75, 75)
            
            # 增強對比度
            clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8,8))
            enhanced = clahe.apply(blurred)
            
            # 二值化
            _, binary = cv2.threshold(enhanced, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            
        else:
            # 標準預處理方法
            scale_factor = 2.5
            height, width = gray.shape
            new_width = int(width * scale_factor)
            new_height = int(height * scale_factor)
            resized = cv2.resize(gray, (new_width, new_height), interpolation=cv2.INTER_CUBIC)
            
            blurred = cv2.GaussianBlur(resized, (1, 1), 0)
            clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8,8))
            enhanced = clahe.apply(blurred)
            
            kernel = np.array([[-1,-1,-1], [-1,9,-1], [-1,-1,-1]])
            sharpened = cv2.filter2D(enhanced, -1, kernel)
            
            kernel_morph = cv2.getStructuringElement(cv2.MORPH_RECT, (1, 1))
            cleaned = cv2.morphologyEx(sharpened, cv2.MORPH_CLOSE, kernel_morph)
            
            _, binary = cv2.threshold(cleaned, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        
        # 轉換回PIL格式
        return Image.fromarray(binary)
    except Exception as e:
        print(f"Image preprocessing failed: {e}")
        return img  # 如果預處理失敗，返回原圖

def auto_rotate_image(image):
    """自動檢測並校正圖片旋轉"""
    try:
        # 使用霍夫線變換檢測主要線條
        edges = cv2.Canny(image, 50, 150, apertureSize=3)
        lines = cv2.HoughLines(edges, 1, np.pi/180, threshold=100)
        
        if lines is not None:
            angles = []
            for rho, theta in lines[:5]:  # 只取前5條線
                angle = theta * 180 / np.pi
                angles.append(angle)
            
            # 計算平均角度
            avg_angle = np.mean(angles)
            
            # 如果需要校正 (角度偏差超過2度)
            if abs(avg_angle - 90) > 2:
                rotation_angle = avg_angle - 90
                height, width = image.shape
                center = (width // 2, height // 2)
                rotation_matrix = cv2.getRotationMatrix2D(center, rotation_angle, 1.0)
                rotated = cv2.warpAffine(image, rotation_matrix, (width, height), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
                return rotated
    except:
        pass
    
    return image

def remove_shadows(image):
    """去除陰影和不均勻光照"""
    try:
        # 使用開運算去除陰影
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (50, 50))
        background = cv2.morphologyEx(image, cv2.MORPH_OPEN, kernel)
        
        # 減去背景
        result = cv2.subtract(image, background)
        result = cv2.add(result, 100)  # 增加亮度
        
        return result
    except:
        return image

def adaptive_threshold(image):
    """自適應多層二值化"""
    try:
        # 方法1: OTSU
        _, binary1 = cv2.threshold(image, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        
        # 方法2: 自適應閾值
        binary2 = cv2.adaptiveThreshold(image, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2)
        
        # 方法3: 結合兩種方法
        combined = cv2.bitwise_and(binary1, binary2)
        
        return combined
    except:
        _, binary = cv2.threshold(image, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        return binary

def clean_ocr_text(text):
    """清理OCR結果，移除明顯錯誤"""
    import re
    
    # 移除非常短的行 (可能是噪點)
    lines = text.split('\n')
    cleaned_lines = []
    
    for line in lines:
        line = line.strip()
        if len(line) >= 2:  # 保留長度>=2的行
            # 移除明顯的OCR錯誤字符
            line = re.sub(r'[|\\/_=+\[\]{}~`]', '', line)
            # 清理多餘空格
            line = re.sub(r'\s+', ' ', line)
            if line:
                cleaned_lines.append(line)
    
    return '\n'.join(cleaned_lines)

def extract_id_card_fields(text):
    """提取身份證關鍵字段 - 增強版，更好處理OCR錯誤"""
    import re
    
    fields = {
        'english_name': '',
        'birth_date': '',
        'gender': '',
        'id_number': '',
        'chinese_name': ''
    }
    
    lines = text.split('\n')
    text_single_line = ' '.join(lines).strip()
    
    print(f"\n=== OCR字段提取調試 ===")
    print(f"OCR原始文字 ({len(text)} 字符): {repr(text)}")
    print(f"分行顯示:")
    for i, line in enumerate(lines):
        print(f"  行 {i+1}: {repr(line)}")
    print(f"合併文字: {repr(text_single_line)}")
    print(f"========================")
    
    # 提取英文姓名 (超寬鬆模式，處理OCR碎片化)
    english_name_patterns = [
        # 處理混合符號的情況，如 "$2E, Sheung Hong"
        r'[^a-zA-Z]*([A-Z][a-z]{2,15})\s+([A-Z][a-z]{2,15})',  # 去除前面的符號
        r'[A-Z][A-Za-z]{1,15}\s+[A-Z][A-Za-z]{1,15}(?:\s+[A-Z][A-Za-z]{1,15})?',  # 標準格式
        r'[A-Z][a-z]+ [A-Z][a-z]+',  # 標準格式: John Smith
        r'[A-Z][A-Z]+ [A-Z][A-Z]+',  # 大寫格式: JOHN SMITH  
        r'[A-Z][a-z]+ [A-Z]+ [A-Z][a-z]+',  # 三個名字: John M Smith
        r'[A-Z][a-zA-Z]+ [A-Z][a-zA-Z]+',  # 混合格式
        r'[A-Z]{2,20}\s+[A-Z]{2,20}',  # 全大寫
        r'[A-Za-z]{2,}\s+[A-Za-z]{2,}(?:\s+[A-Za-z]+)?',  # 非常寬鬆的格式
        # 新增：處理逗號分隔的名字
        r'[A-Z][a-z]+,\s*([A-Z][a-z]+\s+[A-Z][a-z]+)',  # "Last, First Name"
        r'([A-Z][a-z]+\s+[A-Z][a-z]+)',  # 簡單的兩個詞
    ]
    
    for i, pattern in enumerate(english_name_patterns):
        matches = re.findall(pattern, text_single_line)
        print(f"英文姓名模式 {i+1}: {pattern}")
        print(f"匹配結果: {matches}")
        if matches:
            # 過濾掉明顯不是姓名的匹配
            valid_matches = []
            for match in matches:
                # 處理元組匹配（來自分組的regex）
                if isinstance(match, tuple):
                    if len(match) >= 2:
                        # 組合分組結果
                        match = ' '.join([m for m in match if m]).strip()
                    else:
                        match = match[0].strip() if match[0] else ""
                else:
                    match = match.strip()
                    
                if not match:
                    continue
                    
                # 排除常見的非姓名詞匯和OCR噪點
                excluded_words = ['IDENTITY', 'CARD', 'HONG', 'KONG', 'SEX', 'DATE', 'BIRTH', 'ISSUE', 'EXPIRE', 'VALID', 'RAL', 'WRAD', 'DAW']
                excluded_patterns = [
                    r'^[A-Z]{2,4}\s+[A-Z]{2,4}$',  # 如 "RAL WRAD" - 都是大寫短詞
                    r'^[A-Z]{3}\s+[A-Z]{4}$',      # 特定模式
                ]
                
                is_excluded = (any(word in match.upper() for word in excluded_words) or 
                              any(re.match(pattern, match.upper()) for pattern in excluded_patterns))
                
                if not is_excluded:
                    # 更嚴格的姓名驗證，排除OCR噪點
                    words = match.split()
                    is_valid_name = (
                        len(match) >= 4 and len(match) <= 25 and  # 合理的長度
                        not match.startswith('FF') and  # 排除FF開頭
                        len(words) >= 1 and  # 至少一個單詞
                        all(len(word) >= 2 for word in words) and  # 每個單詞至少2個字符
                        not re.search(r'[0-9$@#%]', match) and  # 不包含數字或特殊符號
                        # 新增：檢查是否看起來像真實姓名
                        not all(word.isupper() and len(word) <= 4 for word in words) and  # 不全是短的大寫詞
                        any(c.islower() for c in match)  # 至少包含一些小寫字母
                    )
                    
                    if is_valid_name:
                        valid_matches.append(match)
                        print(f"有效英文姓名候選: {match}")
                    else:
                        print(f"拒絕英文姓名候選 (疑似OCR噪點): {match}")
            
            if valid_matches:
                # 選擇最長的匹配作為姓名
                fields['english_name'] = max(valid_matches, key=len)
                print(f"找到英文姓名: {fields['english_name']}")
                break
    
    # 提取出生日期 (多種格式)
    date_patterns = [
        r'(\d{4})[年/-](\d{1,2})[月/-](\d{1,2})[日]?',  # 1990年1月1日 或 1990-01-01
        r'(\d{1,2})[/-](\d{1,2})[/-](\d{4})',  # 01/01/1990
        r'(\d{2})[/-](\d{2})[/-](\d{2})',  # 90/01/01
    ]
    
    for pattern in date_patterns:
        matches = re.findall(pattern, text_single_line)
        if matches:
            fields['birth_date'] = '/'.join(matches[0])
            break
    
    # 提取性別 (超寬鬆模式，處理OCR碎片化)
    gender_patterns = [
        r'[性別][:：\s]*([男女MF])',  # 性別：M 或 性別：女
        r'Sex[:：\s]*([MF])',  # Sex: M
        r'(\d{2}[-/]\d{2}[-/]\d{2,4})\s*([MF])(?=\s|$)',  # 日期後面緊跟的性別
        r'([MF])/([MF])',  # M/F 格式，取第一個
        r'\b(Male|Female)\b',  # 完整的Male/Female詞
        r'\b([MF])(?=\s*(?:\d|$))',  # M或F後面跟數字或行末（常見於身份證）
        # 新增：處理OCR碎片化的性別
        r'[a-z]*\s*([MF])(?=\s|$)',  # 如 "am F" 中的F
        r'([MF])\s*[a-z]*',  # 如 "F ale" 中的F
        r'([MF])(?=\s*[A-Z])',  # F後面跟大寫字母
        r'([男女])(?=\s|$)',  # 中文性別
    ]
    
    gender_found = False
    for pattern in gender_patterns:
        matches = re.findall(pattern, text_single_line, re.IGNORECASE)
        if matches and not gender_found:
            print(f"性別模式匹配: {pattern} -> {matches}")
            
            for match in matches:
                if isinstance(match, tuple):
                    # 對於日期+性別的模式，取性別部分
                    if len(match) == 2 and re.match(r'\d{2}[-/]\d{2}[-/]\d{2,4}', match[0]):
                        gender = match[1].upper()
                    else:
                        gender = match[-1].upper()  # 取最後一個匹配組
                else:
                    gender = match.upper()
                
                if gender in ['男', 'M', 'MALE']:
                    fields['gender'] = 'M'
                    print(f"確認找到性別: M (來源: {match})")
                    gender_found = True
                    break
                elif gender in ['女', 'F', 'FEMALE']:
                    fields['gender'] = 'F'
                    print(f"確認找到性別: F (來源: {match})")
                    gender_found = True
                    break
            
            if gender_found:
                break
    
    # 提取身份證號碼 (超寬鬆模式，處理各種格式和分行)
    id_patterns = [
        r'[A-Z]\d{6}\([0-9A]\)',  # 香港完整格式: A123456(7)
        r'[A-Z]\d{6}\(\d\)',  # 香港格式: A123456(7) 
        r'[A-Z]\d{9}',  # 香港身份證格式無括號: A123456789
        r'[A-Z]\d{8}',  # 香港身份證格式: A12345678
        r'\d{15}|\d{18}',  # 大陸身份證格式: 15或18位數字
        r'[A-Z]\d{7}\([0-9A]\)',  # 香港格式變體
        r'[A-Z]\d+\([^)]+\)',  # 一般格式：字母+數字+(內容)
        # 新增：處理帶空格的ID格式
        r'\d{4}\s+\d{4}\s+\d{4}',  # 如 "2457 1424 0077"
        r'\d{3,4}\s+\d{3,4}\s+\d{3,4}',  # 類似格式的變體
        r'\d{10,}',  # 10位以上的數字（去掉空格後）
    ]
    
    # 先檢查分行文字中的ID
    print(f"檢查各行是否包含ID格式...")
    for line_num, line in enumerate(lines):
        line = line.strip()
        print(f"行 {line_num + 1}: '{line}'")
        if re.match(r'^\d{4}\s+\d{4}\s+\d{4}$', line.strip()):
            fields['id_number'] = line.strip()
            print(f"✅ 在行 {line_num + 1} 找到證件號碼: {fields['id_number']}")
            break
    
    # 如果分行檢查沒找到，再用合併文字檢查
    if not fields['id_number']:
        print(f"分行檢查未找到ID，使用合併文字檢查...")
        for i, pattern in enumerate(id_patterns):
            matches = re.findall(pattern, text_single_line)
            print(f"證件號碼模式 {i+1}: {pattern}")
            print(f"匹配結果: {matches}")
            if matches:
                fields['id_number'] = matches[0]
                print(f"✅ 找到證件號碼: {fields['id_number']}")
                break
    
    # 提取中文姓名 (更寬鬆的模式)
    print(f"正在搜索中文字符...")
    # 檢查是否有中文字符
    chinese_chars_in_text = re.findall(r'[\u4e00-\u9fff]', text_single_line)
    print(f"找到的中文字符: {chinese_chars_in_text}")
    
    chinese_name_patterns = [
        r'[\u4e00-\u9fff]{2,4}(?=\s|$|[a-zA-Z])',  # 標準中文姓名
        r'[\u4e00-\u9fff]{2,6}',  # 更寬鬆的中文字符匹配
        r'[\u4e00-\u9fff]+',  # 任何中文字符組合
    ]
    
    for i, pattern in enumerate(chinese_name_patterns):
        matches = re.findall(pattern, text_single_line)
        print(f"中文姓名模式 {i+1}: {pattern}")
        print(f"匹配結果: {matches}")
        if matches:
            # 過濾掉常見的非姓名詞匯
            non_name_words = ['身份證', '香港', '中華', '人民', '共和國', '姓名', '性別', '出生', '住址', '證件', '中國', '特別', '行政區']
            valid_chinese_names = []
            
            for match in matches:
                if match not in non_name_words and len(match) >= 2:
                    valid_chinese_names.append(match)
            
            if valid_chinese_names:
                # 選擇最可能是姓名的（通常是2-4個字）
                best_name = None
                for name in valid_chinese_names:
                    if 2 <= len(name) <= 4:
                        best_name = name
                        break
                
                if not best_name and valid_chinese_names:
                    best_name = valid_chinese_names[0]
                
                if best_name:
                    fields['chinese_name'] = best_name
                    print(f"找到中文姓名: {fields['chinese_name']}")
                    break
    
    # 最終驗證和調試
    print(f"最終提取的字段: {fields}")
    
    # 額外調試：檢查為什麼某些字段可能為空
    if not fields['chinese_name']:
        print("中文姓名為空 - 可能原因：OCR文字中沒有中文字符")
    if not fields['english_name']:
        print("英文姓名為空 - 可能原因：沒有找到符合條件的英文姓名模式")
    if not fields['gender']:
        print("性別為空 - 可能原因：沒有找到M/F字符")
    if not fields['id_number']:
        print("證件號碼為空 - 可能原因：沒有找到符合ID格式的數字")
    if not fields['birth_date']:
        print("出生日期為空 - 可能原因：沒有找到日期格式")
    
    return fields

def calculate_text_quality(text):
    """計算文字質量評分 (0-100) - 加強字段檢測"""
    import re
    
    if not text or not text.strip():
        return 0
    
    score = 40  # 降低基礎分數，更依賴實際內容
    
    # 提取字段並評分
    fields = extract_id_card_fields(text)
    
    # 檢查是否成功提取關鍵字段
    if fields['english_name']:
        score += 20  # 英文姓名很重要
    if fields['birth_date']:
        score += 15  # 出生日期重要
    if fields['gender']:
        score += 10  # 性別重要
    if fields['id_number']:
        score += 15  # 身份證號重要
    if fields['chinese_name']:
        score += 10  # 中文姓名重要
    
    # 檢查是否有合理的文字內容
    chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', text))
    english_chars = len(re.findall(r'[a-zA-Z]', text))
    numbers = len(re.findall(r'[0-9]', text))
    total_chars = len(text.replace(' ', '').replace('\n', ''))
    
    if total_chars == 0:
        return 0
    
    # 字符類型評分
    if chinese_chars > 0:
        score += min(chinese_chars * 1, 10)
    if english_chars > 0:
        score += min(english_chars * 1, 10)
    if numbers > 0:
        score += min(numbers * 0.5, 8)
    
    # 合理長度評分
    if 10 <= total_chars <= 150:
        score += 8
    elif total_chars > 150:
        score -= 10  # 太長可能是噪點
    
    # 檢查是否有身份證相關關鍵詞
    id_keywords = ['身份證', '姓名', '性別', '出生', '住址', 'Name', 'Sex', 'Date', 'Birth', 'ID']
    keyword_count = sum(1 for keyword in id_keywords if keyword in text)
    score += keyword_count * 3
    
    # 檢查是否有明顯的OCR錯誤模式
    error_patterns = [r'[|]{3,}', r'[_]{5,}', r'[.]{5,}', r'[\\]{3,}']
    for pattern in error_patterns:
        if re.search(pattern, text):
            score -= 15
    
    return max(0, min(100, score))



def fast_hk_id_extract(all_texts):
    """快速從文字列表中提取香港身份證的6個字段"""
    extracted_fields = {}
    import re
    
    # 合併所有文字進行匹配
    combined_text = ' '.join(all_texts)
    print(f"🔍 分析文字: {combined_text}")
    print(f"📊 原始文字列表: {all_texts}")
    
    # 1. 中文電碼 (12個數字，各種格式)
    ccc_patterns = [
        r'(\d{4}\s+\d{4}\s+\d{4})',     # 標準格式: 2457 1484 0077
        r'(\d{8}\s+\d{4})',             # 8+4格式: 24571424 0077
        r'(\d{4}-\d{4}-\d{4})',         # 連字符: 2457-1484-0077
        r'(\d{4}\d{4}\d{4})',           # 無分隔: 245714840077
        r'(\d{4}\s*\d{8})',             # 部分分隔: 2457 14840077
        r'(\d{12})',                    # 純數字: 245714840077
    ]
    for pattern in ccc_patterns:
        ccc_matches = re.findall(pattern, combined_text)
        if ccc_matches:
            raw_ccc = ccc_matches[0]
            # 清理並檢查是否為12位數字
            digits_only = re.sub(r'[^\d]', '', raw_ccc)
            if len(digits_only) == 12:
                # 格式化為標準格式: XXXX XXXX XXXX
                formatted_ccc = f"{digits_only[:4]} {digits_only[4:8]} {digits_only[8:12]}"
                extracted_fields['chinese_commercial_code'] = formatted_ccc
                print(f"✅ 找到中文電碼: {formatted_ccc}")
                break
    
    # 2. 出生日期 (dd-mm-yyyy格式，在性別左邊)
    date_patterns = [
        r'(\d{1,2}-\d{1,2}-\d{4})',   # DD-MM-YYYY
        r'(\d{2}-\d{2}-\d{4})',       # DD-MM-YYYY 嚴格2位
    ]
    for pattern in date_patterns:
        date_matches = re.findall(pattern, combined_text)
        if date_matches:
            extracted_fields['birth_date'] = date_matches[0]
            print(f"✅ 找到出生日期: {date_matches[0]}")
            break
    
    # 3. 證件號碼 (大寫字母 + 6個數字 + (數字/字母))
    # 先打印調試信息
    print(f"🔍 查找證件號碼，文字內容: {combined_text}")
    
    id_patterns = [
        r'([A-Z]\d{6}\([A-Z0-9]\))',     # A123456(7) 標準格式  
        r'([A-Z]\d{6}\（[A-Z0-9]\）)',    # A123456（7） 全角括號
        r'([A-Z]\d{6}\([0-9]\))',        # A123456(7) 只數字
        r'([A-Z]\d{6}\（[0-9]\）)',       # A923864（4） 全角+數字 - 重要！
        r'([A-Z]\d{6}\([A-Z0-9]\）)',     # 混合括號 A123456(7）
        r'([A-Z]\d{6}\（[A-Z0-9]\))',     # 混合括號 A123456（7)
    ]
    
    found_id = False
    for i, pattern in enumerate(id_patterns):
        print(f"  嘗試模式 {i+1}: {pattern}")
        id_matches = re.findall(pattern, combined_text)
        if id_matches:
            id_number = id_matches[0]
            # 標準化括號為半角
            id_number = id_number.replace('（', '(').replace('）', ')')
            extracted_fields['id_number'] = id_number
            print(f"✅ 找到證件號碼: {id_number} (使用模式 {i+1})")
            found_id = True
            break
    
    if not found_id:
        print("❌ 未找到證件號碼，檢查所有大寫字母+數字組合:")
        # 更寬鬆的模式，用於調試
        loose_pattern = r'([A-Z]+\d+[^\s]*)'
        loose_matches = re.findall(loose_pattern, combined_text)
        for match in loose_matches:
            print(f"    發現: {match}")
    
    print("---")
    
    # 4. 性別 (男/M 或 女/F) - 使用更精確的檢測
    gender_found = False
    
    # 先檢查明確的性別標記
    if re.search(r'男', combined_text):
        extracted_fields['gender'] = 'M'
        print("✅ 找到性別: M (男)")
        gender_found = True
    elif re.search(r'女', combined_text):
        extracted_fields['gender'] = 'F'
        print("✅ 找到性別: F (女)")
        gender_found = True
    elif re.search(r'\bM\b', combined_text.upper()):
        extracted_fields['gender'] = 'M'
        print("✅ 找到性別: M (英文)")
        gender_found = True
    elif re.search(r'\bF\b', combined_text.upper()):
        extracted_fields['gender'] = 'F'
        print("✅ 找到性別: F (英文)")
        gender_found = True
    
    if not gender_found:
        print("❌ 未找到明確的性別標記")
    
    # 5. 中文姓名 (智能識別真實姓名)
    # 分別處理每行文字，找出最可能是姓名的詞
    chinese_candidates = []
    
    for text in all_texts:
        # 在每行中尋找中文字符
        chinese_words = re.findall(r'([\u4e00-\u9fff]{2,4})', text)
        for word in chinese_words:
            # 判斷是否為卡片標題關鍵詞
            header_keywords = ['香港', '永久', '居民', '身份', '証件', '証', '港', '牌', '青港', '水久', '优身', '时牌']
            is_likely_header = any(keyword in word for keyword in header_keywords)
            
            # 判斷是否為其他非姓名文字
            non_name_keywords = ['出生', '性別', '日期', '地址']
            is_non_name = any(keyword in word for keyword in non_name_keywords)
            
            if not is_likely_header and not is_non_name and len(word) in [2, 3]:  # 中文姓名通常2-3個字
                confidence_score = 0
                
                # 如果這行文字較短且純中文，可能是姓名
                if len(text.strip()) <= 10 and re.match(r'^[\u4e00-\u9fff]+$', text.strip()):
                    confidence_score += 10
                
                # 如果是2-3個字的常見姓名格式
                if len(word) in [2, 3]:
                    confidence_score += 5
                    
                chinese_candidates.append((word, confidence_score))
    
    # 選擇信心度最高的作為姓名
    if chinese_candidates:
        chinese_candidates.sort(key=lambda x: x[1], reverse=True)
        extracted_fields['name_zh'] = chinese_candidates[0][0]
        print(f"✅ 找到中文姓名: {extracted_fields['name_zh']} (信心度: {chinese_candidates[0][1]})")
    
    # 6. 英文姓名 (智能識別真實姓名)
    english_candidates = []
    
    # 優先查找包含逗號的格式 (標準香港身份證格式)
    print(f"🔍 查找英文姓名，所有文字行: {all_texts}")
    
    for text in all_texts:
        print(f"  檢查行: '{text}'")
        # 更靈活的逗號格式匹配 (包含小寫字母)
        comma_patterns = [
            r'([A-Za-z]+,\s*[A-Za-z\s]+)',      # 標準格式
            r'([a-z][A-Za-z]*,\s*[A-Za-z\s]+)', # 小寫開頭格式 szE,Sheung Hang
            r'([A-Za-z]+,[A-Za-z\s]+)',         # 無空格格式
        ]
        
        for pattern in comma_patterns:
            comma_matches = re.findall(pattern, text, re.IGNORECASE)
            for match in comma_matches:
                print(f"    找到逗號格式: '{match}'")
                # 排除明顯的卡片標題
                header_keywords = ['HONGKONG', 'PERMANENT', 'IDENTITY', 'CARD', 'RESIDENT']
                is_header = any(keyword in match.upper() for keyword in header_keywords)
                
                if not is_header and 3 <= len(match.replace(',', '').replace(' ', '')) <= 25:
                    confidence_score = 30  # 逗號格式得高分
                    if len(text.strip()) <= 30:  # 如果整行較短，更可能是姓名
                        confidence_score += 10
                    english_candidates.append((match.strip(), confidence_score))
                    print(f"    添加候選: '{match.strip()}' (信心度: {confidence_score})")
    
    # 如果沒找到逗號格式，查找其他英文名格式
    if not english_candidates:
        for text in all_texts:
            # 查找純英文字母的詞
            if re.match(r'^[A-Z\s]+$', text.strip()) and 3 <= len(text.strip()) <= 20:
                header_keywords = ['HONGKONG', 'PERMANENT', 'IDENTITY', 'CARD', 'RESIDENT', 'HONORON']
                is_header = any(keyword in text.upper() for keyword in header_keywords)
                
                if not is_header:
                    confidence_score = 5
                    if len(text.strip()) <= 15:  # 較短的更可能是姓名
                        confidence_score += 5
                    english_candidates.append((text.strip(), confidence_score))
    
    # 選擇信心度最高的英文名
    if english_candidates:
        english_candidates.sort(key=lambda x: x[1], reverse=True)
        extracted_fields['name_en'] = english_candidates[0][0]
        print(f"✅ 找到英文姓名: {extracted_fields['name_en']} (信心度: {english_candidates[0][1]})")
    
    print(f"📊 共提取到 {len(extracted_fields)} 個字段: {list(extracted_fields.keys())}")
    return extracted_fields

@app.route('/api/ocr', methods=['POST'])
def api_ocr():
    """快速香港身份證OCR - 專注於6個字段"""
    global paddle_ocr  # 移到函數開頭
    
    if Image is None:
        return jsonify({
            'success': False, 
            'error': 'OCR識別失敗: 缺少必要模組'
        }), 500
    
    # 按需初始化PaddleOCR
    paddle_ocr = init_paddle_ocr()
    if paddle_ocr is None:
        return jsonify({
            'success': False, 
            'error': 'OCR識別失敗: PaddleOCR初始化失敗'
        }), 500
    
    data = request.get_json()
    img_b64 = data.get('image_base64')
    if not img_b64:
        return jsonify({'success': False, 'error': '缺少圖片資料'}), 400
    
    try:
        start_time = datetime.now()
        print("🚀 開始快速香港身份證OCR...")
        
        # 極簡圖片處理
        img_data = base64.b64decode(img_b64.split(',')[-1])
        img = Image.open(io.BytesIO(img_data))
        
        # 最小化預處理，只做必要轉換
        if img.mode != 'RGB':
            img = img.convert('RGB')
        
        # 激進縮放提高速度（犧牲一些精度換取速度）
        max_size = 800  # 更小的尺寸
        if img.width > max_size or img.height > max_size:
            img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
        
        img_array = np.array(img)
        preprocessing_time = (datetime.now() - start_time).total_seconds()
        print(f"⏱️ 圖片預處理完成: {preprocessing_time:.2f}秒")
        
        # 使用最簡單的OCR調用，加強錯誤處理
        ocr_start = datetime.now()
        ocr_result = None
        
        try:
            # 確保圖片格式正確
            if img_array.dtype != 'uint8':
                img_array = img_array.astype('uint8')
            
            print("🔧 調用 PaddleOCR...")
            ocr_call_start = datetime.now()
            
            # 直接使用ocr方法，不加任何參數
            ocr_result = paddle_ocr.ocr(img_array)
            
            ocr_call_time = (datetime.now() - ocr_call_start).total_seconds()
            print(f"🔧 PaddleOCR調用耗時: {ocr_call_time:.2f}秒")
            print(f"🔧 OCR結果類型: {type(ocr_result)}")
            
        except Exception as ocr_error:
            print(f"❌ PaddleOCR OCR錯誤: {str(ocr_error)}")
            print(f"❌ 錯誤類型: {type(ocr_error)}")
            
            # 嘗試重新初始化PaddleOCR（清除可能的狀態問題）
            try:
                print("🔧 嘗試重新初始化PaddleOCR...")
                # 清除舊實例
                paddle_ocr = None
                # 重新初始化
                paddle_ocr = init_paddle_ocr()
                if paddle_ocr is None:
                    raise Exception("重新初始化失敗")
                
                ocr_result = paddle_ocr.ocr(img_array)
                print("✅ 重新初始化後OCR成功")
            except Exception as reinit_error:
                print(f"❌ 重新初始化也失敗: {str(reinit_error)}")
                # 提供更有用的錯誤信息
                return jsonify({
                    'success': False,
                    'error': f'OCR服務暫時不可用，請刷新頁面後重試',
                    'extracted_fields': {},
                    'debug_info': {
                        'original_error': str(ocr_error),
                        'reinit_error': str(reinit_error)
                    }
                }), 500
        
        ocr_time = (datetime.now() - ocr_start).total_seconds()
        print(f"⏱️ OCR識別完成: {ocr_time:.2f}秒")
        
        if not ocr_result or len(ocr_result) == 0:
            return jsonify({
                'success': False,
                'error': 'OCR無法識別任何文字',
                'extracted_fields': {}
            })
        
        # 智能解析OCR結果（支持新舊兩種格式）
        try:
            # 檢查結果格式並相應解析
            if hasattr(ocr_result[0], 'json'):
                # 新的predict()方法格式
                result_obj = ocr_result[0]
                json_data = result_obj.json
                rec_texts = json_data['res']['rec_texts']
                rec_scores = json_data['res']['rec_scores']
                print("✅ 使用新版API結構")
            else:
                # 舊的ocr()方法格式: [[[box], (text, confidence)], ...]
                rec_texts = []
                rec_scores = []
                for line in ocr_result[0]:  # ocr_result[0]是第一頁
                    if line is not None and len(line) > 1:
                        text, confidence = line[1]
                        rec_texts.append(text)
                        rec_scores.append(confidence)
                print("✅ 使用舊版API結構")
        except Exception as parse_error:
            print(f"❌ 解析OCR結果錯誤: {str(parse_error)}")
            print(f"OCR結果類型: {type(ocr_result)}")
            print(f"OCR結果長度: {len(ocr_result) if ocr_result else 0}")
            if ocr_result and len(ocr_result) > 0:
                print(f"第一個元素類型: {type(ocr_result[0])}")
            return jsonify({
                'success': False,
                'error': f'無法解析OCR結果: {str(parse_error)}',
                'extracted_fields': {}
            }), 500
        
        all_texts = []
        for i, text in enumerate(rec_texts):
            confidence = rec_scores[i] if i < len(rec_scores) else 0
            print(f"🔍 識別文字: '{text}' (信心度: {confidence:.2f})")
            if confidence > 0.3:  # 只保留信心度較高的文字
                all_texts.append(text)
        
        print(f"📝 識別到 {len(all_texts)} 行文字")
        
        # 快速提取6個字段
        extract_start = datetime.now()
        extracted_fields = fast_hk_id_extract(all_texts)
        extract_time = (datetime.now() - extract_start).total_seconds()
        
        # 計算成功率
        field_count = len(extracted_fields)
        success_rate = (field_count / 6) * 100
        
        # 計算總處理時間
        total_time = (datetime.now() - start_time).total_seconds()
        
        print(f"⏱️ 字段提取完成: {extract_time:.2f}秒")
        print(f"⏱️ 總處理時間: {total_time:.2f}秒")
        print(f"✅ 提取到 {field_count}/6 個字段 ({success_rate:.1f}%)")
        
        # 優化信心度計算
        base_confidence = 70 if field_count >= 4 else 50
        confidence = min(95, base_confidence + field_count * 6)
        
        return jsonify({
            'success': True,
            'text': '\n'.join(all_texts),
            'confidence': confidence,
            'extracted_fields': extracted_fields,
            'field_success_rate': success_rate,
            'methods_tried': 1,
            'processing_time': {
                'total': round(total_time, 2),
                'preprocessing': round(preprocessing_time, 2),
                'ocr': round(ocr_time, 2),
                'extraction': round(extract_time, 2)
            },
            'debug_results': [{
                'method': '快速香港身份證OCR',
                'confidence': success_rate,
                'text_lines': len(all_texts),
                'fields_found': field_count,
                'processing_time': round(total_time, 2)
            }],
            'ocr_info': {
                'engine': 'PaddleOCR (Optimized)',
                'optimized_for': 'Hong Kong ID Card - Speed',
                'fields_supported': ['中文電碼', '姓名(中文)', '姓名(英文)', '出生日期', '性別', '證件號碼'],
                'target_time': '< 5 seconds'
            }
        })
        
    except Exception as e:
        print(f"❌ OCR錯誤: {str(e)}")
        return jsonify({
            'success': False, 
            'error': f'OCR識別失敗: {str(e)}',
            'extracted_fields': {}
        }), 500


@app.route('/api/ocr_debug', methods=['POST'])
def api_ocr_debug():
    """OCR調試模式 - 返回更詳細的處理信息"""
    if Image is None or paddle_ocr is None:
        return jsonify({'success': False, 'error': '缺少必要模組 (PaddleOCR)'}), 500
    
    data = request.get_json()
    img_b64 = data.get('image_base64')
    if not img_b64:
        return jsonify({'success': False, 'error': '缺少圖片資料'}), 400
    
    try:
        # 處理圖片
        img_data = base64.b64decode(img_b64.split(',')[-1])
        img = Image.open(io.BytesIO(img_data))
        
        print(f"原始圖片尺寸: {img.size}")
        
        # 嘗試3種PaddleOCR方法
        debug_methods = [
            {
                'name': '原圖-中英文OCR',
                'preprocess': False,
                'ocr_engine': paddle_ocr
            },
            {
                'name': '原圖-純英文OCR', 
                'preprocess': False,
                'ocr_engine': paddle_ocr
            },
            {
                'name': '2倍放大-中英文OCR',
                'preprocess': True,
                'ocr_engine': paddle_ocr
            }
        ]
        
        results = []
        img_array = np.array(img)
        
        for method in debug_methods:
            try:
                # 預處理
                if method['preprocess']:
                    # 簡單2倍放大
                    processed_img = img.resize((img.width * 2, img.height * 2), Image.LANCZOS)
                    processed_array = np.array(processed_img)
                else:
                    processed_img = img
                    processed_array = img_array
                
                print(f"處理後圖片尺寸 ({method['name']}): {processed_img.size}")
                
                # PaddleOCR
                ocr_result = method['ocr_engine'].predict(processed_array)
                
                # 解析結果 - 使用新的API結構
                text_lines = []
                confidences = []
                
                if ocr_result and len(ocr_result) > 0:
                    result_obj = ocr_result[0]
                    json_data = result_obj.json
                    text_lines = json_data['res']['rec_texts']
                    confidences = json_data['res']['rec_scores']
                
                combined_text = '\n'.join(text_lines)
                avg_confidence = (sum(confidences) / len(confidences) * 100) if confidences else 0
                
                # 字段提取
                fields = extract_id_card_fields(combined_text)
                
                results.append({
                    'method': method['name'],
                    'raw_text': combined_text,
                    'text_length': len(combined_text),
                    'line_count': len(text_lines),
                    'extracted_fields': fields,
                    'confidence': round(avg_confidence, 1),
                    'detected_lines': len(ocr_result)
                })
                
            except Exception as e:
                results.append({
                    'method': method['name'],
                    'error': str(e),
                    'confidence': 0
                })
        
        return jsonify({
            'success': True,
            'original_size': f"{img.width}x{img.height}",
            'results': results,
            'paddle_version': 'PaddleOCR 2.7.0+',
            'engine_info': {
                'chinese_support': True,
                'angle_detection': True,
                'engines_available': 2
            }
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': f'調試失敗: {str(e)}'}), 500

@app.route('/api/package_data', methods=['GET', 'POST'])
def api_package_data():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    if request.method == 'GET':
        keyword = request.args.get('keyword', '').strip()
        if keyword:
            # 讓搜尋更寬鬆，忽略空格、大小寫
            cursor.execute('''
                SELECT * FROM package_data WHERE 
                    (REPLACE(LOWER(package_code), ' ', '') LIKE REPLACE(LOWER(?), ' ', '') OR
                     REPLACE(LOWER(package_name), ' ', '') LIKE REPLACE(LOWER(?), ' ', '') OR
                     REPLACE(LOWER(main_category), ' ', '') LIKE REPLACE(LOWER(?), ' ', '') OR
                     REPLACE(LOWER(sub_category), ' ', '') LIKE REPLACE(LOWER(?), ' ', ''))
                ORDER BY id DESC
            ''', (f'%{keyword.lower()}%', f'%{keyword.lower()}%', f'%{keyword.lower()}%', f'%{keyword.lower()}%'))
        else:
            cursor.execute('SELECT * FROM package_data ORDER BY id DESC')
        rows = cursor.fetchall()
        # 統一欄位格式，保證 price、value、validity_days 為數字且不為 null
        data = []
        for row in rows:
            d = dict(row)
            d['price'] = float(d.get('price') or 0)
            d['value'] = float(d.get('value') or 0)
            d['validity_days'] = int(d.get('validity_days') or 0)
            data.append({
                'id': d.get('id'),
                'package_code': d.get('package_code', ''),
                'package_name': d.get('package_name', ''),
                'main_category': d.get('main_category', ''),
                'sub_category': d.get('sub_category', ''),
                'price': d['price'],
                'value': d['value'],
                'validity_days': d['validity_days'],
                'status': d.get('status', ''),
            })
        conn.close()
        return jsonify({'success': True, 'packages': data, 'data': data})
    elif request.method == 'POST':
        data = request.get_json()
        package_code = data.get('package_code', '').strip()
        package_name = data.get('package_name', '').strip()
        main_category = data.get('main_category', '').strip()
        sub_category = data.get('sub_category', '').strip()
        price = float(data.get('price', 0))
        value = float(data.get('value', 0))
        validity_days = int(data.get('validity_days', 0))
        status = data.get('status', '啟用').strip()
        
        if not package_code or not package_name or not main_category or not sub_category:
            conn.close()
            return jsonify({'success': False, 'error': '套票編號、名稱、主類別、次類別皆為必填'}), 400
        
        cursor.execute('''
            INSERT INTO package_data (package_code, package_name, main_category, sub_category, price, value, validity_days, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (package_code, package_name, main_category, sub_category, price, value, validity_days, status, datetime.now(), datetime.now()))
        conn.commit()
        last_id = cursor.lastrowid
        conn.close()
        return jsonify({'success': True, 'id': last_id})

@app.route('/api/package_data/import', methods=['POST'])
@login_required
def api_import_package_data():
    """匯入套票資料CSV"""
    try:
        # 檢查是否有檔案上傳
        if 'csvFile' not in request.files:
            return jsonify({'success': False, 'error': '未找到CSV檔案'}), 400
        
        file = request.files['csvFile']
        if file.filename == '':
            return jsonify({'success': False, 'error': '未選擇檔案'}), 400
        
        if not file.filename.lower().endswith('.csv'):
            return jsonify({'success': False, 'error': '請上傳CSV格式檔案'}), 400
        
        # 讀取CSV檔案內容
        import io
        import csv
        
        stream = io.StringIO(file.stream.read().decode("UTF-8-sig"), newline=None)
        csv_input = csv.DictReader(stream)
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=30)
        cursor = conn.cursor()
        
        success_count = 0
        error_count = 0
        total_count = 0
        errors = []
        
        for row_num, row in enumerate(csv_input, start=2):
            total_count += 1
            try:
                package_code = row.get('套票編號', '').strip()
                package_name = row.get('套票名稱', '').strip()
                main_category = row.get('主類別', '').strip()
                sub_category = row.get('次類別', '').strip()
                price_str = row.get('售價', '0').strip()
                value_str = row.get('套票值', '0').strip()
                validity_str = row.get('預設有效期', '12').strip()
                status = row.get('狀態', '啟用').strip()
                
                # 處理必填欄位 - 如果為空則填入預設值
                if not package_code:
                    package_code = f'AUTO_{row_num}'  # 自動生成編號
                if not package_name:
                    package_name = f'未命名套票_{row_num}'  # 預設名稱
                if not main_category:
                    main_category = '其他'  # 預設類別
                
                # 處理數字欄位
                try:
                    price = float(price_str) if price_str else 0.0
                    value = float(value_str) if value_str else price
                    validity_days = int(validity_str) if validity_str else 12
                except ValueError:
                    errors.append({
                        'row': row_num,
                        'error': '售價、套票值或預設有效期格式錯誤'
                    })
                    error_count += 1
                    continue
                
                # 檢查套票編號是否已存在
                cursor.execute('SELECT id FROM package_data WHERE package_code = ?', (package_code,))
                existing = cursor.fetchone()
                
                if existing:
                    # 更新現有記錄
                    cursor.execute('''
                        UPDATE package_data 
                        SET package_name=?, main_category=?, sub_category=?, price=?, value=?, validity_days=?, status=?, updated_at=?
                        WHERE package_code=?
                    ''', (package_name, main_category, sub_category, price, value, validity_days, status, datetime.now(), package_code))
                else:
                    # 插入新記錄
                    cursor.execute('''
                        INSERT INTO package_data (package_code, package_name, main_category, sub_category, price, value, validity_days, status, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (package_code, package_name, main_category, sub_category, price, value, validity_days, status, datetime.now(), datetime.now()))
                
                success_count += 1
                
            except Exception as e:
                errors.append({
                    'row': row_num,
                    'error': str(e)
                })
                error_count += 1
        
        conn.commit()
        conn.close()
        
        # 記錄操作日誌
        if 'user_id' in session:
            log_operation(session['user_id'], 'create', 'package', f'匯入套票資料: 成功{success_count}筆, 失敗{error_count}筆')
        
        return jsonify({
            'success': True,
            'success_count': success_count,
            'error_count': error_count,
            'total_count': total_count,
            'errors': errors[:50]
        })
        
    except Exception as e:
        print(f"匯入套票資料時發生錯誤: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/package_data/<int:data_id>', methods=['PUT', 'DELETE'])
def api_package_data_detail(data_id):
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    if request.method == 'PUT':
        data = request.get_json()
        package_code = data.get('package_code', '').strip()
        package_name = data.get('package_name', '').strip()
        main_category = data.get('main_category', '').strip()
        sub_category = data.get('sub_category', '').strip()
        price = float(data.get('price', 0))
        value = float(data.get('value', 0))
        validity_days = int(data.get('validity_days', 365))
        status = data.get('status', '啟用').strip()
        
        if not package_code or not package_name or not main_category or not sub_category:
            conn.close()
            return jsonify({'success': False, 'error': '套票編號、名稱、主類別、次類別皆為必填'}), 400
        
        cursor.execute('''
            UPDATE package_data SET package_code=?, package_name=?, main_category=?, sub_category=?, price=?, value=?, validity_days=?, status=?, updated_at=? WHERE id=?
        ''', (package_code, package_name, main_category, sub_category, price, value, validity_days, status, datetime.now(), data_id))
        conn.commit()
        conn.close()
        return jsonify({'success': True})
    elif request.method == 'DELETE':
        cursor.execute('DELETE FROM package_data WHERE id=?', (data_id,))
        conn.commit()
        conn.close()
        return jsonify({'success': True})

@app.route('/api/payment_methods', methods=['GET', 'POST'])
def api_payment_methods():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    if request.method == 'GET':
        cursor.execute('SELECT * FROM payment_methods ORDER BY id DESC')
        rows = cursor.fetchall()
        data = [dict(row) for row in rows]
        conn.close()
        return jsonify({'success': True, 'data': data})
    
    elif request.method == 'POST':
        data = request.get_json()
        payment_method_name = data.get('payment_method_name', '').strip()
        processing_fee = float(data.get('processing_fee', 0))
        status = data.get('status', '啟用').strip()
        
        if not payment_method_name:
            conn.close()
            return jsonify({'success': False, 'error': '付款方式名稱為必填'}), 400
        
        cursor.execute('''
            INSERT INTO payment_methods (payment_method_name, processing_fee, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
        ''', (payment_method_name, processing_fee, status, datetime.now(), datetime.now()))
        conn.commit()
        last_id = cursor.lastrowid
        conn.close()
        return jsonify({'success': True, 'id': last_id})

@app.route('/api/payment_methods/<int:method_id>', methods=['PUT', 'DELETE'])
def api_payment_method_detail(method_id):
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    if request.method == 'PUT':
        data = request.get_json()
        payment_method_name = data.get('payment_method_name', '').strip()
        processing_fee = float(data.get('processing_fee', 0))
        status = data.get('status', '啟用').strip()
        
        if not payment_method_name:
            conn.close()
            return jsonify({'success': False, 'error': '付款方式名稱為必填'}), 400
        
        cursor.execute('''
            UPDATE payment_methods SET payment_method_name=?, processing_fee=?, status=?, updated_at=? WHERE id=?
        ''', (payment_method_name, processing_fee, status, datetime.now(), method_id))
        conn.commit()
        conn.close()
        return jsonify({'success': True})
    
    elif request.method == 'DELETE':
        cursor.execute('DELETE FROM payment_methods WHERE id=?', (method_id,))
        conn.commit()
        conn.close()
        return jsonify({'success': True})

@app.route('/api/billing', methods=['GET', 'POST'])
@login_required
def api_billing():
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=20)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        if request.method == 'GET':
            if 'user_id' in session:
                log_operation(session['user_id'], 'view', 'billing', '查詢開單列表')
            
            # 檢查用戶權限和商店過濾
            user_id = session.get('user_id')
            if not user_id:
                return jsonify({'success': False, 'data': [], 'error': '未登入'}), 401
            
            # 檢查是否為超級管理員
            is_admin = is_super_admin(user_id)
            user_store_id = None if is_admin else get_user_store_id(user_id)
            # 非超管但未配置分店：禁止访问（确保数据安全）
            if not is_admin and not user_store_id:
                conn.close()
                return jsonify({'success': False, 'data': [], 'error': '帳號未分配分店，請先在用戶管理設定分店'}), 403

            # 判斷此用戶是否屬於「只有自己紀錄」角色
            only_own, user_staff_id, _user_staff_code, _user_staff_name = user_has_own_scope(user_id)
            
            # 取得查詢參數
            store = request.args.get('store', '').strip()
            status = request.args.get('status', '').strip()
            name = request.args.get('name', '').strip()
            phone_param = request.args.get('phone', '').strip()
            id_number = request.args.get('id_number', '').strip()
            date = request.args.get('date', '').strip()
            # 新增：允許以會員編號過濾，並以該會員證件號碼作為備援
            member_id_filter = request.args.get('member_id', '').strip()
            source_page = request.args.get('source', '').strip()
            
            # 🔍 调试日志：来自会员页面的查询
            if source_page == 'members':
                print(f"[DEBUG] 🔍 会员页面查询账单:")
                print(f"  member_id={member_id_filter}")
                print(f"  id_number={id_number}")
                print(f"  name={name}")
                print(f"  phone={phone_param}")
            
            # 組裝 SQL 條件
            # ✅ 使用子查询确保每个bill_number只返回一条记录（选择id最大的，即最新的记录）
            # 注意：WHERE条件会在外层查询应用，所以需要在子查询中也考虑过滤条件
            base_sql = '''
                SELECT b1.*
                FROM billing b1
                INNER JOIN (
                    SELECT bill_number, MAX(id) as max_id
                    FROM billing
                    GROUP BY bill_number
                ) b2 ON b1.bill_number = b2.bill_number AND b1.id = b2.max_id
            '''
            
            sql = f'''
                SELECT b.id, b.bill_number, b.bill_date, b.store_id, b.staff_id, b.staff_name,
                       b.service_name, b.service_price, b.total_amount, b.status, b.payment_method,
                       b.notes, b.items_data, b.payments_data, b.created_at, b.updated_at,
                       b.total_discount, b.referrer, b.customer_phone, b.customer_email,
                       b.member_id,
                       -- 注意：b.name_en和b.customer_name_en不在这里选择，使用下面的COALESCE结果
                       COALESCE(s.store_name, '未分配') as store_name, 
                       st.name_zh as staff_name_zh,
                       b.salesperson_id, b.salesperson_name, b.consultant_id, b.consultant_name, b.id_number,
                       -- 中文名：优先使用billing表的customer_name，如果没有则使用会员表的member_name
                       CASE 
                           WHEN b.customer_name IS NOT NULL AND TRIM(COALESCE(b.customer_name, '')) != '' THEN TRIM(b.customer_name)
                           WHEN m.member_name IS NOT NULL AND TRIM(COALESCE(m.member_name, '')) != '' THEN TRIM(m.member_name)
                           ELSE NULL
                       END as customer_name,
                       -- 英文名：优先使用billing表的name_en，其次使用customer_name_en，最后使用会员表的name_en
                       -- 使用NULLIF将空字符串转换为NULL，然后COALESCE自动回退到下一个非空值
                       COALESCE(NULLIF(TRIM(b.name_en), ''), NULLIF(TRIM(b.customer_name_en), ''), NULLIF(TRIM(m.name_en), ''), NULL) as name_en,
                       COALESCE(NULLIF(TRIM(b.name_en), ''), NULLIF(TRIM(b.customer_name_en), ''), NULLIF(TRIM(m.name_en), ''), NULL) as customer_name_en,
                       CASE 
                           WHEN b.status = '已付款' THEN 0
                           ELSE b.total_amount
                       END as outstanding_amount
                FROM ({base_sql}) b
                LEFT JOIN stores s ON CAST(b.store_id AS TEXT) = CAST(s.id AS TEXT) 
                LEFT JOIN staff st ON b.staff_id = st.id 
                LEFT JOIN members m ON b.member_id = m.member_id
            '''
            where = []
            params = []
            
            # 如果不是超級管理員，添加商店過濾（兼容 store_id 存分店名的舊數據）
            if not is_admin and user_store_id:
                cursor.execute('SELECT store_name FROM stores WHERE id=?', (user_store_id,))
                srow = cursor.fetchone()
                user_store_name = srow[0] if srow else ''
                # 只允许查看本店的数据（不允许查看NULL分店ID的记录，确保数据安全）
                where.append('(CAST(b.store_id AS TEXT) = CAST(? AS TEXT) OR b.store_id = ?)')
                params.extend([user_store_id, user_store_name])
            
            if store:
                where.append('s.store_name = ?')
                params.append(store)
            if status:
                where.append('b.status = ?')
                params.append(status)
            # 智能級聯搜尋邏輯：參考會員頁面的搜尋模式
            search_conditions = []
            
            # 檢查是否有會員相關的搜尋條件（需要級聯搜尋）
            has_member_search = any([member_id_filter, name, phone_param, id_number])
            
            if has_member_search:
                print(f"🔍 開單頁面智能搜尋 - 輸入條件: member_id={member_id_filter}, name={name}, phone={phone_param}, id_number={id_number}")
                
                # 第一步：在members表中找到符合條件的會員
                member_search_conditions = []
                member_search_params = []
                
                if member_id_filter:
                    member_search_conditions.append('m.member_id LIKE ?')
                    member_search_params.append(f'%{member_id_filter}%')
                
                if name:
                    member_search_conditions.append('(m.member_name LIKE ? OR m.name_zh LIKE ? OR m.name_en LIKE ?)')
                    member_search_params.extend([f'%{name}%', f'%{name}%', f'%{name}%'])
                
                if phone_param:
                    clean_phone = phone_param.replace(' ', '').replace('-', '').replace('+852', '')
                    member_search_conditions.append('(m.phone LIKE ? OR m.other_phone LIKE ?)')
                    member_search_params.extend([f'%{clean_phone}%', f'%{clean_phone}%'])
                
                if id_number:
                    member_search_conditions.append('m.id_number LIKE ?')
                    member_search_params.append(f'%{id_number}%')
                
                if member_search_conditions:
                    # 查找符合條件的會員
                    member_search_sql = f'''
                        SELECT DISTINCT m.member_id, m.member_name, m.name_zh, m.name_en, 
                               m.phone, m.other_phone, m.id_number
                        FROM members m 
                        WHERE {' OR '.join(member_search_conditions)}
                        LIMIT 100
                    '''
                    print(f"🔍 會員查找SQL: {member_search_sql}")
                    print(f"🔍 會員查找參數: {member_search_params}")
                    
                    cursor.execute(member_search_sql, member_search_params)
                    found_members = cursor.fetchall()
                    print(f"🔍 找到 {len(found_members)} 個會員")
                    
                    if found_members:
                        # 第二步：使用找到的會員資訊構建帳單搜尋條件
                        billing_or_conditions = []
                        
                        for member in found_members:
                            # 轉換為字典以便使用 .get() 方法
                            member_dict = dict(member)
                            print(f"  會員: {member_dict['member_name']} ({member_dict['member_id']}) - {member_dict.get('phone', 'None')}")
                            
                            # 會員編號匹配
                            if member_dict.get('member_id'):
                                billing_or_conditions.append('TRIM(CAST(b.member_id AS TEXT)) = TRIM(CAST(? AS TEXT))')
                                params.append(member_dict['member_id'])
                            
                            # 證件號碼匹配
                            if member_dict.get('id_number'):
                                billing_or_conditions.append('b.id_number = ?')
                                params.append(member_dict['id_number'])
                            
                            # 姓名匹配（精確 + 模糊）
                            for name_field in ['member_name', 'name_zh', 'name_en']:
                                if member_dict.get(name_field):
                                    billing_or_conditions.append('(b.customer_name LIKE ? OR b.name_en LIKE ?)')
                                    params.extend([f'%{member_dict[name_field]}%', f'%{member_dict[name_field]}%'])
                            
                            # 電話匹配
                            for phone_field in ['phone', 'other_phone']:
                                if member_dict.get(phone_field):
                                    clean_phone = member_dict[phone_field].replace(' ', '').replace('-', '').replace('+852', '')
                                    billing_or_conditions.append('b.customer_phone LIKE ?')
                                    params.append(f'%{clean_phone}%')
                        
                        if billing_or_conditions:
                            search_conditions.append('(' + ' OR '.join(billing_or_conditions) + ')')
                            print(f"🔍 生成 {len(billing_or_conditions)} 個帳單搜尋條件")
                    else:
                        print("🔍 未找到符合條件的會員，將進行直接搜尋")
                        # 如果沒找到會員，回退到直接搜尋
                        if name:
                            search_conditions.append('(b.customer_name LIKE ? OR b.name_en LIKE ?)')
                            params.extend([f'%{name}%', f'%{name}%'])
                        if phone_param:
                            search_conditions.append('b.customer_phone LIKE ?')
                            params.append(f'%{phone_param}%')
                        if id_number:
                            search_conditions.append('b.id_number LIKE ?')
                            params.append(f'%{id_number}%')
                        if member_id_filter:
                            search_conditions.append('TRIM(CAST(b.member_id AS TEXT)) = TRIM(CAST(? AS TEXT))')
                            params.append(member_id_filter)
            
            # 如果有搜尋條件，添加到WHERE子句
            if search_conditions:
                where.append('(' + ' OR '.join(search_conditions) + ')')
                print(f"🔍 最終搜尋條件數量: {len(search_conditions)}")
            if date:
                where.append('b.bill_date = ?')
                params.append(date)
            # 如果没有指定日期，显示所有数据（移除默认的本月限制）
            # elif not date and not store and not status and not name and not id_number:
            #     where.append('b.bill_date >= date("now", "start of month")')
            # 僅當來源非 members 且沒有會員搜尋條件時，才套用 only-own 限制
            if (
                source_page != 'members'
                and not has_member_search
                and only_own and user_staff_id
            ):
                where.append('(b.staff_id = ? OR b.salesperson_id = ? OR b.consultant_id = ?)')
                params.extend([user_staff_id, user_staff_id, user_staff_id])
            if where:
                sql += ' WHERE ' + ' AND '.join(where)
            sql += ' ORDER BY b.bill_date DESC, b.created_at DESC, b.id DESC'
            
            # 实现后端分页
            page = int(request.args.get('page', 1))
            per_page = int(request.args.get('per_page', 15))
            offset = (page - 1) * per_page
            
            # 先获取总数
            count_sql = f"SELECT COUNT(*) FROM ({sql})"
            cursor.execute(count_sql, params)
            total_count = cursor.fetchone()[0]
            
            # 添加分页限制
            sql += f" LIMIT {per_page} OFFSET {offset}"
            try:
                cursor.execute(sql, params)
                rows = cursor.fetchall()
                data = [dict(row) for row in rows]
            except Exception as e:
                print(f"[ERROR] SQL查询失败: {e}")
                print(f"[ERROR] SQL: {sql}")
                print(f"[ERROR] Params: {params}")
                import traceback
                traceback.print_exc()
                conn.close()
                return jsonify({'success': False, 'data': [], 'error': f'查询失败: {str(e)}'}), 500
            
            # 🔍 调试日志：检查name_en是否正确获取
            for row in data:
                customer_name = str(row.get('customer_name', '')).lower()
                if 'zjh' in customer_name or (row.get('customer_name_en') and 'zjh' in str(row.get('customer_name_en', '')).lower()):
                    member_id = row.get('member_id')
                    # 检查会员表中是否有对应的name_en
                    if member_id:
                        try:
                            cursor.execute('SELECT name_en, member_name FROM members WHERE member_id = ?', (member_id,))
                            member_row = cursor.fetchone()
                            member_name_en = member_row[0] if member_row and member_row[0] else None
                            member_name_zh = member_row[1] if member_row and len(member_row) > 1 and member_row[1] else None
                            print(f"[DEBUG] zjh账单: bill_number={row.get('bill_number')}, member_id={member_id}")
                            print(f"  SQL返回的name_en={repr(row.get('name_en'))}, customer_name_en={repr(row.get('customer_name_en'))}")
                            print(f"  member表中查询到的name_en={repr(member_name_en)}, member_name={repr(member_name_zh)}")
                            print(f"  customer_name={row.get('customer_name')}")
                            # 检查LEFT JOIN是否正确关联
                            check_sql = "SELECT m.name_en FROM members m WHERE m.member_id = ?"
                            cursor.execute(check_sql, (member_id,))
                            check_result = cursor.fetchone()
                            print(f"  🔍 直接查询member表: member_id={repr(member_id)}, 结果={repr(check_result[0] if check_result else None)}")
                            # 测试SQL逻辑
                            test_sql = "SELECT COALESCE(NULLIF(TRIM(?), ''), NULLIF(TRIM(?), ''), NULLIF(TRIM(?), ''), NULL) as result"
                            cursor.execute(test_sql, ('', None, member_name_en))
                            test_result = cursor.fetchone()[0]
                            print(f"  🔍 SQL逻辑测试: COALESCE(NULLIF(TRIM(''), ''), NULLIF(TRIM(NULL), ''), NULLIF(TRIM('{member_name_en}'), '')) = {repr(test_result)}")
                            # 测试实际SQL查询（模拟）
                            test_actual_sql = f"""
                                SELECT COALESCE(NULLIF(TRIM(b.name_en), ''), NULLIF(TRIM(b.customer_name_en), ''), NULLIF(TRIM(m.name_en), ''), NULL) as name_en
                                FROM billing b
                                LEFT JOIN members m ON b.member_id = m.member_id
                                WHERE b.bill_number = ?
                            """
                            cursor.execute(test_actual_sql, (row.get('bill_number'),))
                            test_actual_result = cursor.fetchone()
                            print(f"  🔍 实际SQL查询测试: bill_number={row.get('bill_number')}, 结果={repr(test_actual_result[0] if test_actual_result else None)}")
                        except Exception as e:
                            print(f"[DEBUG] 查询会员name_en失败: {e}")
                    else:
                        print(f"[DEBUG] zjh账单: bill_number={row.get('bill_number')}, member_id为空, name_en={repr(row.get('name_en'))}, customer_name_en={repr(row.get('customer_name_en'))}")
            
            # 🔍 调试日志：查询结果
            if source_page == 'members':
                print(f"[DEBUG] 🔍 查询到 {len(data)} 条账单记录")
                if len(data) > 0:
                    print(f"  示例账单: bill_number={data[0].get('bill_number')}, member_id={data[0].get('member_id')}, customer_name={data[0].get('customer_name')}")
                else:
                    print(f"  ⚠️  没有找到任何账单！")
                    print(f"  SQL条件: {where}")
                    print(f"  参数: {params}")
            
            # 计算分页信息
            total_pages = (total_count + per_page - 1) // per_page
            
            return jsonify({
                'success': True, 
                'data': data,
                'pagination': {
                    'current_page': page,
                    'per_page': per_page,
                    'total_count': total_count,
                    'total_pages': total_pages,
                    'has_next': page < total_pages,
                    'has_prev': page > 1
                }
            })
        
        elif request.method == 'POST':
            data = request.get_json()
            
            # 確保 billing 表有 name_en 字段
            try:
                cursor.execute("PRAGMA table_info(billing)")
                columns = [col[1] for col in cursor.fetchall()]
                if 'name_en' not in columns:
                    cursor.execute('ALTER TABLE billing ADD COLUMN name_en TEXT')
                    conn.commit()
                    print("✅ 已添加 billing.name_en 欄位")
            except Exception as e:
                print(f"⚠️ 檢查/添加 name_en 欄位時出錯: {e}")
            
            # 檢查用戶權限和自動設置商店ID
            user_id = session.get('user_id')
            if not user_id:
                return jsonify({'success': False, 'error': '未登入'}), 401
            
            # 檢查是否為超級管理員
            is_admin = is_super_admin(user_id)
            user_store_id = None if is_admin else get_user_store_id(user_id)
            if not is_admin and not user_store_id:
                return jsonify({'success': False, 'error': '帳號未分配分店，請先在用戶管理設定分店'}), 403
            
            # 如果用戶有對應的商店，自動設置store_id
            if user_store_id and not data.get('store_id'):
                data['store_id'] = user_store_id
            
            # 處理會員自動創建邏輯（類似預約時的處理）
            member_id_for_billing = None
            member_id = data.get('member_id', '').strip()
            customer_name = data.get('customer_name', '').strip()
            customer_phone = data.get('customer_phone', '').strip()
            id_number = data.get('id_number', '').strip()
            
            # 如果有會員編號，檢查會員是否存在
            if member_id:
                cursor.execute('SELECT id FROM members WHERE member_id = ?', (member_id,))
                existing_member = cursor.fetchone()
                if existing_member:
                    member_id_for_billing = member_id
                    print(f"✅ 找到現有會員: {member_id}")
                else:
                    # 會員編號不存在，嘗試通過電話或證件號碼查找
                    if customer_phone:
                        cursor.execute('SELECT member_id FROM members WHERE phone = ? OR other_phone = ? LIMIT 1', 
                                     (customer_phone, customer_phone))
                        phone_match = cursor.fetchone()
                        if phone_match:
                            member_id_for_billing = phone_match[0]
                            print(f"✅ 通過電話找到會員: {member_id_for_billing}")
                    elif id_number:
                        cursor.execute('SELECT member_id FROM members WHERE id_number = ? LIMIT 1', (id_number,))
                        id_match = cursor.fetchone()
                        if id_match:
                            member_id_for_billing = id_match[0]
                            print(f"✅ 通過證件號碼找到會員: {member_id_for_billing}")
                    
                    # 如果還是找不到，且提供了必要信息，自動創建會員
                    if not member_id_for_billing and customer_phone and customer_name:
                        try:
                            # 生成新的會員編號
                            cursor.execute("SELECT MAX(CAST(SUBSTR(member_id, 2) AS INTEGER)) FROM members WHERE member_id LIKE 'D%'")
                            max_num = cursor.fetchone()[0]
                            next_num = (max_num or 0) + 1
                            new_member_id = f'D{next_num:02d}'
                            
                            # 創建會員記錄
                            cursor.execute('''
                                INSERT INTO members (member_id, member_name, name_zh, phone, id_number, id_type, store_id, created_at, updated_at)
                                VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                            ''', (new_member_id, customer_name, customer_name, customer_phone, id_number or '', 
                                 data.get('id_type', ''), data.get('store_id')))
                            
                            member_id_for_billing = new_member_id
                            print(f"✅ 自動創建會員成功: {new_member_id} - {customer_name}")
                            
                            if 'user_id' in session:
                                log_operation(session['user_id'], 'create', 'member', f'自動創建會員: {new_member_id} (從開單)')
                        except Exception as member_error:
                            print(f"❌ 自動創建會員失敗: {member_error}")
                            # 即使創建失敗，也繼續開單流程，使用原始member_id
                            member_id_for_billing = member_id
            else:
                # 沒有提供會員編號，嘗試通過電話或證件號碼查找
                if customer_phone:
                    cursor.execute('SELECT member_id FROM members WHERE phone = ? OR other_phone = ? LIMIT 1', 
                                 (customer_phone, customer_phone))
                    phone_match = cursor.fetchone()
                    if phone_match:
                        member_id_for_billing = phone_match[0]
                        print(f"✅ 通過電話找到會員: {member_id_for_billing}")
                elif id_number:
                    cursor.execute('SELECT member_id FROM members WHERE id_number = ? LIMIT 1', (id_number,))
                    id_match = cursor.fetchone()
                    if id_match:
                        member_id_for_billing = id_match[0]
                        print(f"✅ 通過證件號碼找到會員: {member_id_for_billing}")
            
            # 如果最終還是沒有member_id，使用原始值
            if not member_id_for_billing:
                member_id_for_billing = member_id
            
            # Use provided bill number or generate new one with correct format
            bill_number = data.get('bill_number')
            max_retries = 5
            retry_count = 0
            
            while retry_count < max_retries:
                try:
                    if not bill_number or retry_count > 0:
                        # Generate bill number (format: INV-YYYYMM-XXXX)
                        now = datetime.now()
                        year = now.year
                        month = now.month
                        month_pattern = f'INV-{year:04d}{month:02d}%'
                        
                        # 获取当月最大编号，而不是计数
                        cursor.execute("""
                            SELECT bill_number 
                            FROM billing 
                            WHERE bill_number LIKE ? 
                            ORDER BY bill_number DESC 
                            LIMIT 1
                        """, (month_pattern,))
                        result = cursor.fetchone()
                        
                        if result:
                            try:
                                # 从现有编号中提取序号并加1
                                current_number = result[0]
                                sequence_part = current_number.split('-')[-1]
                                next_sequence = int(sequence_part) + 1
                            except (ValueError, IndexError):
                                # 如果解析失败，使用计数方法
                                cursor.execute("SELECT COUNT(*) FROM billing WHERE bill_number LIKE ?", (month_pattern,))
                                count = cursor.fetchone()[0]
                                next_sequence = count + 1
                        else:
                            next_sequence = 1
                        
                        bill_number = f'INV-{year:04d}{month:02d}-{next_sequence:04d}'
                    
                    break  # 成功生成编号，跳出循环
                    
                except Exception as e:
                    retry_count += 1
                    if retry_count >= max_retries:
                        return jsonify({'success': False, 'error': f'生成发票编号失败: {str(e)}'}), 500
                    time.sleep(0.1 * retry_count)  # 递增延迟
                    continue
            
            # Set due date to 7 days from bill date
            bill_date = data.get('bill_date', datetime.now().strftime('%Y-%m-%d'))
            due_date = (datetime.strptime(bill_date, '%Y-%m-%d') + timedelta(days=7)).strftime('%Y-%m-%d')
            
            # 确保total_amount是数值类型
            total_amount = float(data.get('total_amount', 0))
            
            # 使用重试机制插入数据，处理UNIQUE约束冲突
            insert_success = False
            insert_retry_count = 0
            max_insert_retries = 3
            
            while not insert_success and insert_retry_count < max_insert_retries:
                try:
                    cursor.execute('''
                        INSERT INTO billing (
                            bill_number, customer_name, name_en, customer_phone, customer_email, 
                            member_id, service_name, service_price, appointment_id, store_id, staff_id, 
                            staff_name, salesperson_id, salesperson_name, consultant_id, consultant_name, id_number,
                            bill_date, due_date, total_amount, status, payment_method, notes,
                            items_data, payments_data, referrer, category, total_discount, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        bill_number, data.get('customer_name'), data.get('name_en'), 
                        data.get('customer_phone'), data.get('customer_email'), 
                        member_id_for_billing if member_id_for_billing else data.get('member_id'),  # 使用自動創建的member_id或原始的member_id
                        data.get('service_name'), data.get('service_price', 0), data.get('appointment_id'),
                        data.get('store_id'), data.get('staff_id'), data.get('staff_name'),
                        data.get('salesperson_id'), data.get('salesperson_name'),
                        data.get('consultant_id'), data.get('consultant_name'), data.get('id_number'),
                        bill_date, due_date, total_amount,
                        data.get('status', '待付款'), data.get('payment_method'), data.get('notes'),
                        data.get('items_data'), data.get('payments_data'),
                        data.get('referrer'), data.get('category'), data.get('total_discount', 0),
                        datetime.now(), datetime.now()
                    ))

                    # 在同一事務中處理套票購買與套票消耗
                    try:
                        items_data_json = data.get('items_data')
                        items = []
                        if items_data_json:
                            try:
                                items = json.loads(items_data_json)
                            except Exception:
                                items = []

                        # 使用之前確定的member_id_for_billing（如果已創建）
                        member_id_for_pkg = member_id_for_billing if 'member_id_for_billing' in locals() and member_id_for_billing else data.get('member_id')
                        
                        print(f"📦 套票處理 - member_id_for_pkg: {member_id_for_pkg}, 開單數據中的member_id: {data.get('member_id')}")
                        
                        # 套票購買：根據 item 的 package_code、mode 或 category 判斷，寫入 member_packages
                        for item in items or []:
                            package_code = item.get('package_code') or item.get('packageCode')
                            mode_str = item.get('mode') or ''
                            category_str = item.get('category') or ''
                            # 判断是否为套票购买：有package_code、mode为購買套票、或category包含"第二次"/"購買套票"/"购买套票"
                            is_purchase_like = (package_code is not None or 
                                              mode_str == '購買套票' or 
                                              category_str in ['第二次', '購買套票', '购买套票'])
                            if is_purchase_like and member_id_for_pkg:
                                # 查找 package_types
                                cursor.execute('''
                                    SELECT id, package_name, value, validity_days
                                    FROM package_types
                                    WHERE package_id = ? OR package_name = ?
                                    ORDER BY id DESC
                                    LIMIT 1
                                ''', (package_code or '', item.get('name') or ''))
                                pt = cursor.fetchone()
                                if pt:
                                    pt_id, pt_name, pt_value, pt_valid_days = pt
                                    qty = int(item.get('qty') or 1)
                                    total_services = int(pt_value or 1) * max(qty, 1)
                                    # 優先使用amount字段（總金額），如果沒有則使用price * qty計算
                                    if 'amount' in item and item.get('amount') is not None:
                                        purchase_amount = float(item.get('amount', 0))
                                    else:
                                        # 兼容舊數據：使用price * qty計算
                                        purchase_amount = float(item.get('price') or 0) * max(qty, 1)
                                    purchase_date = bill_date
                                    expiry_date = None
                                    try:
                                        if pt_valid_days:
                                            expiry_date = (datetime.strptime(purchase_date, '%Y-%m-%d') + timedelta(days=int(pt_valid_days))).strftime('%Y-%m-%d')
                                    except Exception:
                                        expiry_date = None

                                    cursor.execute('''
                                        INSERT INTO member_packages (
                                            member_id, package_type_id, purchase_date, expiry_date,
                                            total_services, used_services, remaining_services, status,
                                            purchase_amount, notes
                                        ) VALUES (?, ?, ?, ?, ?, 0, ?, '有效', ?, ?)
                                    ''', (
                                        member_id_for_pkg, pt_id, purchase_date, expiry_date,
                                        total_services, total_services, purchase_amount, f'來源發票: {bill_number}'
                                    ))

                        # 套票消耗：根據 is_package_consumption 與 package_id 扣次
                        for item in items or []:
                            is_consumption = item.get('is_package_consumption')
                            # 支持布尔值True或字符串'true'
                            is_consumption_flag = (is_consumption is True or 
                                                 str(is_consumption).lower() == 'true')
                            if is_consumption_flag and item.get('package_id'):
                                pkg_id = int(item.get('package_id'))
                                qty = int(item.get('qty') or 1)
                                for _ in range(max(qty, 1)):
                                    # 讀取剩餘次數
                                    cursor.execute('''
                                        SELECT remaining_services, status, member_id
                                        FROM member_packages
                                        WHERE id = ?
                                    ''', (pkg_id,))
                                    pkg_row = cursor.fetchone()
                                    if not pkg_row:
                                        continue
                                    remaining_services, status_text, mem_id = pkg_row
                                    if status_text != '有效' or remaining_services <= 0:
                                        continue
                                    # 扣次
                                    cursor.execute('''
                                        UPDATE member_packages
                                        SET remaining_services = remaining_services - 1,
                                            used_services = COALESCE(used_services,0) + 1,
                                            updated_at = CURRENT_TIMESTAMP
                                        WHERE id = ?
                                    ''', (pkg_id,))
                                    # 使用記錄
                                    cursor.execute('''
                                        INSERT INTO package_usage (
                                            member_package_id, usage_date, service_description, staff_name, notes
                                        ) VALUES (?, ?, ?, ?, ?)
                                    ''', (
                                        pkg_id, bill_date, item.get('name') or '套票使用', data.get('staff_name') or '系統', f'來源發票: {bill_number}'
                                    ))
                                    # 若已用完，更新狀態
                                    cursor.execute('''
                                        UPDATE member_packages
                                        SET status = CASE WHEN remaining_services <= 0 THEN '已用完' ELSE status END
                                        WHERE id = ?
                                    ''', (pkg_id,))
                    except Exception as _e:
                        # 不影響開單主流程，打印日誌即可
                        print(f"後台處理套票購買/消耗時出錯: {_e}")

                    # ✅ 處理使用他人套票的信息並扣減次數（避免與items_data中的套票重複扣減）
                    print(f"[DEBUG] ========== 開單系統：開始處理使用他人套票 ==========")
                    print(f"[DEBUG] 開單系統：檢查others_packages數據 - data keys: {list(data.keys())}")
                    
                    # 先收集items_data中已經扣減的套票ID，避免重複扣減
                    already_deducted_package_ids = set()
                    for item in items or []:
                        if item.get('is_package_consumption') and item.get('package_id'):
                            already_deducted_package_ids.add(int(item.get('package_id')))
                            print(f"[DEBUG] 項目列表中已包含套票消費，套票ID: {item.get('package_id')}，將跳過others_packages中的重複扣減")
                    
                    others_packages = data.get('others_packages', [])
                    print(f"[DEBUG] 開單系統：others_packages類型: {type(others_packages)}, 值: {others_packages}")
                    
                    # 如果others_packages是字符串，尝试解析JSON
                    if isinstance(others_packages, str):
                        try:
                            others_packages = json.loads(others_packages)
                            print(f"[DEBUG] 開單系統：成功解析JSON字符串，others_packages: {others_packages}")
                        except Exception as json_err:
                            print(f"[WARN] 開單系統：無法解析others_packages JSON字符串: {json_err}")
                            others_packages = []
                    
                    # 記錄是否使用了套票
                    has_used_package = len(already_deducted_package_ids) > 0
                    
                    if not others_packages or len(others_packages) == 0:
                        print(f"[DEBUG] ⚠️ 開單系統：未找到使用他人套票信息，others_packages為空或不存在")
                    else:
                        print(f"[DEBUG] ✅ 開單系統：找到使用他人套票信息，數量: {len(others_packages)}, 客戶member_id: {member_id_for_billing}")
                        for idx, pkg in enumerate(others_packages):
                            print(f"[DEBUG] ========== 開始處理第 {idx+1}/{len(others_packages)} 個套票 ==========")
                            print(f"[DEBUG] 套票完整信息: {json.dumps(pkg, ensure_ascii=False, default=str)}")
                            try:
                                pkg_id = pkg.get('id')
                                if not pkg_id:
                                    print(f"[WARN] 套票信息缺少ID，跳過: {pkg}")
                                    continue
                                
                                # 確保pkg_id是整數類型
                                try:
                                    pkg_id = int(pkg_id)
                                except (ValueError, TypeError):
                                    print(f"[WARN] 套票ID格式錯誤，跳過: {pkg_id}")
                                    continue
                                
                                # ✅ 檢查是否已經在items_data中扣減過，避免重複扣減
                                if pkg_id in already_deducted_package_ids:
                                    print(f"[DEBUG] ⚠️ 套票ID {pkg_id} 已在項目列表中扣減，跳過others_packages中的重複扣減")
                                    has_used_package = True
                                    continue
                                
                                # 先檢查套票狀態和剩餘次數
                                cursor.execute('''
                                    SELECT remaining_services, status, member_id
                                    FROM member_packages
                                    WHERE id = ?
                                ''', (pkg_id,))
                                pkg_row = cursor.fetchone()
                                
                                if not pkg_row:
                                    print(f"[WARN] 找不到套票記錄，ID: {pkg_id}")
                                    continue
                                
                                remaining_services, status_text, pkg_owner_id = pkg_row
                                if status_text != '有效' or remaining_services <= 0:
                                    print(f"[WARN] 套票無效或已用完，ID: {pkg_id}, 狀態: {status_text}, 剩餘次數: {remaining_services}")
                                    continue
                                
                                # 扣減套票次數
                                cursor.execute('''
                                    UPDATE member_packages
                                    SET remaining_services = remaining_services - 1,
                                        used_services = COALESCE(used_services, 0) + 1,
                                        updated_at = CURRENT_TIMESTAMP
                                    WHERE id = ?
                                ''', (pkg_id,))
                                
                                # 驗證扣減是否成功
                                cursor.execute('SELECT remaining_services FROM member_packages WHERE id = ?', (pkg_id,))
                                updated_row = cursor.fetchone()
                                new_remaining = updated_row[0] if updated_row else None
                                print(f"[DEBUG] 套票ID {pkg_id} 扣減後剩餘次數: {new_remaining} (原: {remaining_services})")
                                
                                # 記錄使用記錄
                                service_name = pkg.get('package_name') or '套票使用'
                                staff_name = data.get('staff_name') or data.get('salesperson_name') or '系統'
                                cursor.execute('''
                                    INSERT INTO package_usage (
                                        member_package_id, usage_date, service_description, staff_name, notes
                                    ) VALUES (?, ?, ?, ?, ?)
                                ''', (
                                    pkg_id, 
                                    bill_date, 
                                    service_name, 
                                    staff_name, 
                                    f'來源開單: bill_number={bill_number}, 使用者member_id={member_id_for_billing}'
                                ))
                                
                                # 如果已用完，更新狀態
                                cursor.execute('''
                                    UPDATE member_packages
                                    SET status = CASE WHEN remaining_services <= 0 THEN '已用完' ELSE status END
                                    WHERE id = ?
                                ''', (pkg_id,))
                                
                                has_used_package = True
                                print(f"[DEBUG] ✅ 已扣減套票次數並保存記錄 - bill_number: {bill_number}, 套票ID: {pkg_id}, 套票擁有者: {pkg.get('member_name')} ({pkg.get('member_id')}), 剩餘次數: {new_remaining}")
                            except Exception as pkg_error:
                                print(f"[ERROR] 處理套票信息失敗: {pkg_error}")
                                import traceback
                                traceback.print_exc()
                                # 如果套票扣減失敗，應該回滾整個事務
                                raise Exception(f"扣減套票次數失敗: {str(pkg_error)}")
                    
                    # 获取插入的记录ID（在提交前获取）
                    last_id = cursor.lastrowid
                    
                    # ✅ 如果总金额为0，自动设置为已付款
                    if total_amount <= 0.01:
                        print(f"[DEBUG] ========== 总金额为0，自動設置為已付款 ==========")
                        payment_method = data.get('payment_method') or '免費'
                        cursor.execute('''
                            UPDATE billing 
                            SET status = '已付款',
                                payment_method = ?,
                                payment_date = ?
                            WHERE id = ?
                        ''', (payment_method, bill_date, last_id))
                        print(f"[DEBUG] ✅ 已設置為已付款，付款方式: {payment_method}")
                    
                    # ✅ 如果使用套票，自动设置为已付款
                    elif has_used_package:
                        print(f"[DEBUG] ========== 使用套票，自動設置為已付款 ==========")
                        # 檢查是否有付款方式，如果沒有則設置為"套票"
                        payment_method = data.get('payment_method')
                        if not payment_method or payment_method == '待付款':
                            payment_method = '套票'
                        
                        # 更新billing記錄
                        cursor.execute('''
                            UPDATE billing 
                            SET status = '已付款',
                                payment_method = ?,
                                payment_date = ?
                            WHERE id = ?
                        ''', (payment_method, bill_date, last_id))
                        print(f"[DEBUG] ✅ 已設置為已付款，付款方式: {payment_method}")

                    conn.commit()
                    insert_success = True
                    last_id = cursor.lastrowid
                    
                    # ✅ 如果訂單狀態為"已付款"或总金额为0，自動生成報告報表記錄
                    if data.get('status') == '已付款' or total_amount <= 0.01:
                        try:
                            # 從items_data中提取檢驗項目代碼
                            inspection_codes = []
                            if items_data_json:
                                try:
                                    items = json.loads(items_data_json)
                                    for item in items:
                                        # 從項目名稱中提取代碼（例如"dxt"）
                                        item_name = item.get('name', '')
                                        if item_name:
                                            inspection_codes.append(item_name)
                                except Exception:
                                    pass
                            
                            # 為每個檢驗項目創建報告記錄
                            if inspection_codes:
                                for code in inspection_codes:
                                    cursor.execute('''
                                        INSERT INTO report_reports (
                                            bill_id, bill_number, member_id, inspection_item_code,
                                            report_status, collection_status, remarks
                                        ) VALUES (?, ?, ?, ?, '等待報告', 0, '')
                                    ''', (last_id, bill_number, member_id_for_billing, code))
                            else:
                                # 如果沒有找到檢驗項目代碼，至少創建一條記錄
                                cursor.execute('''
                                    INSERT INTO report_reports (
                                        bill_id, bill_number, member_id, inspection_item_code,
                                        report_status, collection_status, remarks
                                    ) VALUES (?, ?, ?, ?, '等待報告', 0, '')
                                ''', (last_id, bill_number, member_id_for_billing, ''))
                            conn.commit()
                            print(f"✅ 已自動生成報告報表記錄: bill_number={bill_number}, 檢驗項目數量={len(inspection_codes) if inspection_codes else 1}")
                        except Exception as report_error:
                            print(f"⚠️ 生成報告報表記錄時出錯（不影響開單）: {report_error}")
                    
                    if 'user_id' in session:
                        log_operation(session['user_id'], 'create', 'billing', f'新增開單: {bill_number}')
                    return jsonify({'success': True, 'id': last_id, 'bill_number': bill_number})
                    
                except sqlite3.IntegrityError as e:
                    if 'UNIQUE constraint failed' in str(e):
                        print(f"发票编号冲突，尝试生成新编号: {bill_number}")
                        insert_retry_count += 1
                        if insert_retry_count >= max_insert_retries:
                            return jsonify({'success': False, 'error': '发票编号冲突，请刷新页面重试'}), 409
                        
                        # 重新生成编号
                        now = datetime.now()
                        year = now.year
                        month = now.month
                        month_pattern = f'INV-{year:04d}{month:02d}%'
                        
                        cursor.execute("""
                            SELECT bill_number 
                            FROM billing 
                            WHERE bill_number LIKE ? 
                            ORDER BY bill_number DESC 
                            LIMIT 1
                        """, (month_pattern,))
                        result = cursor.fetchone()
                        
                        if result:
                            current_number = result[0]
                            sequence_part = current_number.split('-')[-1]
                            next_sequence = int(sequence_part) + 1
                        else:
                            next_sequence = 1
                        
                        bill_number = f'INV-{year:04d}{month:02d}-{next_sequence:04d}'
                        time.sleep(0.05 * insert_retry_count)  # 短暂延迟
                        continue
                    else:
                        raise  # 其他IntegrityError，直接抛出
    
    except Exception as e:
        if conn:
            conn.rollback()
        print(f"Billing API error: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    
    finally:
        if conn:
            conn.close()

@app.route('/api/billing/<int:bill_id>', methods=['GET', 'PUT', 'DELETE'])
def api_billing_detail(bill_id):
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=20)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        if request.method == 'GET':
            cursor.execute('''
                SELECT b.*, 
                       s.store_name, 
                       st.name_zh as staff_name_zh, 
                       b.salesperson_id, b.salesperson_name, b.consultant_id, b.consultant_name, b.id_number,
                       -- 中文名：优先使用billing表的customer_name，如果没有则使用会员表的member_name
                       CASE 
                           WHEN b.customer_name IS NOT NULL AND TRIM(COALESCE(b.customer_name, '')) != '' THEN TRIM(b.customer_name)
                           WHEN m.member_name IS NOT NULL AND TRIM(COALESCE(m.member_name, '')) != '' THEN TRIM(m.member_name)
                           ELSE NULL
                       END as customer_name,
                       -- 英文名：优先使用billing表的name_en，其次使用customer_name_en，最后使用会员表的name_en
                       -- 使用NULLIF将空字符串转换为NULL，然后COALESCE自动回退到下一个非空值
                       COALESCE(NULLIF(TRIM(b.name_en), ''), NULLIF(TRIM(b.customer_name_en), ''), NULLIF(TRIM(m.name_en), ''), NULL) as name_en,
                       COALESCE(NULLIF(TRIM(b.name_en), ''), NULLIF(TRIM(b.customer_name_en), ''), NULLIF(TRIM(m.name_en), ''), NULL) as customer_name_en
                FROM billing b 
                LEFT JOIN stores s ON b.store_id = s.id 
                LEFT JOIN staff st ON b.staff_id = st.id 
                LEFT JOIN members m ON b.member_id = m.member_id
                WHERE b.id = ?
            ''', (bill_id,))
            row = cursor.fetchone()
            # 分店限制：非超管只能看自己分店的單據
            if 'user_id' in session:
                is_admin = is_super_admin(session['user_id'])
                user_store_id = None if is_admin else get_user_store_id(session['user_id'])
                if not is_admin and not user_store_id:
                    return jsonify({'success': False, 'error': '帳號未分配分店，請先在用戶管理設定分店'}), 403
                if not is_admin and row and str(row['store_id']) != str(user_store_id):
                    return jsonify({'success': False, 'error': '沒有權限查看此單據（不同分店）'}), 403
            if row:
                data = dict(row)
                return jsonify({'success': True, 'data': data})
            else:
                return jsonify({'success': False, 'error': '找不到該發票記錄'}), 404
        
        elif request.method == 'PUT':
            data = request.get_json()
            # 分店限制：非超管只能更新自己分店的單據
            if 'user_id' in session:
                is_admin = is_super_admin(session['user_id'])
                user_store_id = None if is_admin else get_user_store_id(session['user_id'])
                if not is_admin and not user_store_id:
                    return jsonify({'success': False, 'error': '帳號未分配分店，請先在用戶管理設定分店'}), 403
                cursor.execute('SELECT store_id FROM billing WHERE id=?', (bill_id,))
                brow = cursor.fetchone()
                if not brow:
                    return jsonify({'success': False, 'error': '找不到該發票記錄'}), 404
                if not is_admin and str(brow[0]) != str(user_store_id):
                    return jsonify({'success': False, 'error': '沒有權限更新此單據（不同分店）'}), 403
            # 确保total_amount是数值类型
            total_amount = float(data.get('total_amount', 0))
            
            cursor.execute('''
                UPDATE billing SET 
                    bill_number=?, customer_name=?, name_en=?, customer_phone=?, customer_email=?, 
                    member_id=?, service_name=?, service_price=?, total_amount=?, 
                    status=?, payment_method=?, notes=?, items_data=?, payments_data=?, 
                    store_id=?, staff_id=?, staff_name=?, salesperson_id=?, salesperson_name=?,
                    consultant_id=?, consultant_name=?, id_number=?, total_discount=?, updated_at=?
                WHERE id=?
            ''', (
                data.get('bill_number'), data.get('customer_name'), data.get('name_en'), data.get('customer_phone'), 
                data.get('customer_email'), data.get('member_id'), data.get('service_name'), 
                data.get('service_price', 0), total_amount, data.get('status'), 
                data.get('payment_method'), data.get('notes'), data.get('items_data'), data.get('payments_data'),
                data.get('store_id'), data.get('staff_id'), data.get('staff_name'),
                data.get('salesperson_id'), data.get('salesperson_name'),
                data.get('consultant_id'), data.get('consultant_name'), data.get('id_number'),
                data.get('total_discount', 0),
                datetime.now(), bill_id
            ))
            conn.commit()
            if 'user_id' in session:
                log_operation(session['user_id'], 'update', 'billing', f'更新開單: {data.get("bill_number")}')
            return jsonify({'success': True, 'bill_id': bill_id})
        
        elif request.method == 'DELETE':
            # 分店限制：非超管只能刪除自己分店的單據
            if 'user_id' in session:
                is_admin = is_super_admin(session['user_id'])
                user_store_id = None if is_admin else get_user_store_id(session['user_id'])
                if not is_admin and not user_store_id:
                    return jsonify({'success': False, 'error': '帳號未分配分店，請先在用戶管理設定分店'}), 403
                cursor.execute('SELECT store_id FROM billing WHERE id=?', (bill_id,))
                brow = cursor.fetchone()
                if not brow:
                    return jsonify({'success': False, 'error': '找不到該發票記錄'}), 404
                if not is_admin and str(brow[0]) != str(user_store_id):
                    return jsonify({'success': False, 'error': '沒有權限刪除此單據（不同分店）'}), 403
            cursor.execute('DELETE FROM billing WHERE id=?', (bill_id,))
            conn.commit()
            if 'user_id' in session:
                log_operation(session['user_id'], 'delete', 'billing', f'刪除開單: {bill_id}')
            return jsonify({'success': True})
    
    except Exception as e:
        if conn:
            conn.rollback()
        print(f"Billing detail API error: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    
    finally:
        if conn:
            conn.close()

@app.route('/api/billing/next_number', methods=['GET'])
def api_next_bill_number():
    """Get the next auto-incrementing bill number"""
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=20)
        cursor = conn.cursor()
        now = datetime.now()
        year = now.year
        month = now.month
        month_pattern = f'INV-{year:04d}{month:02d}%'
        cursor.execute("""
            SELECT bill_number 
            FROM billing 
            WHERE bill_number LIKE ? 
            ORDER BY bill_number DESC 
            LIMIT 1
        """, (month_pattern,))
        result = cursor.fetchone()
        if result:
            current_number = result[0]
            try:
                sequence_part = current_number.split('-')[-1]
                next_sequence = int(sequence_part) + 1
            except (ValueError, IndexError):
                cursor.execute("SELECT COUNT(*) FROM billing WHERE bill_number LIKE ?", (month_pattern,))
                count = cursor.fetchone()[0]
                next_sequence = count + 1
        else:
            next_sequence = 1
        bill_number = f'INV-{year:04d}{month:02d}-{next_sequence:04d}'
        # 關鍵：回傳 next_number 給前端
        return jsonify({'success': True, 'next_number': bill_number})
    except Exception as e:
        print(f"Next bill number API error: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        if conn:
            conn.close()

@app.route('/api/billing/auto_create', methods=['POST'])
def api_auto_create_billing():
    """從預約自動創建發票 - 高性能優化版本"""
    import sys
    import traceback
    
    # 记录请求开始
    start_time = time.time()
    print(f"[INFO] ===== 收到开单请求 ===== 来源IP: {request.remote_addr}")
    
    try:
        if 'user_id' not in session:
            print(f"[ERROR] 用户未登录")
            return jsonify({'success': False, 'error': '未登入'}), 401
        
        data = request.get_json()
        if not data:
            print(f"[ERROR] 请求数据为空")
            return jsonify({'success': False, 'error': '請求數據為空'}), 400
        
        appointment_id = data.get('appointment_id')
        billing_date = data.get('billing_date')
        user_id = session['user_id']
        
        print(f"[INFO] 用户ID: {user_id}, 预约ID: {appointment_id}")
        
        if not appointment_id:
            print(f"[ERROR] 缺少预约ID")
            return jsonify({'success': False, 'error': '缺少預約ID'}), 400
        
        conn = None
        max_retries = 3
        retry_count = 0
        
        # 数据库连接重试机制
        while retry_count < max_retries:
            try:
                print(f"[INFO] 连接数据库 (尝试 {retry_count + 1}/{max_retries})...")
                # 使用更长的超时时间，避免连接关闭
                conn = sqlite3.connect(DATABASE_PATH, timeout=300, isolation_level='DEFERRED', check_same_thread=False)
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                
                # 设置数据库优化参数（关键性能优化）
                try:
                    cursor.execute('PRAGMA journal_mode=WAL')
                    cursor.execute('PRAGMA synchronous=NORMAL')
                    cursor.execute('PRAGMA busy_timeout=300000')  # 300秒
                    cursor.execute('PRAGMA cache_size=100000')
                    cursor.execute('PRAGMA temp_store=MEMORY')
                    cursor.execute('PRAGMA locking_mode=NORMAL')
                except Exception as pragma_error:
                    print(f"[WARN] PRAGMA设置警告: {pragma_error}")
                
                print(f"[SUCCESS] 数据库连接成功")
                break
                
            except sqlite3.OperationalError as e:
                retry_count += 1
                error_msg = str(e)
                print(f"[ERROR] 数据库连接失败: {error_msg}")
                if 'locked' in error_msg.lower() and retry_count < max_retries:
                    print(f"[WARN] 数据库锁定，等待后重试...")
                    time.sleep(2)
                    if conn:
                        try:
                            conn.close()
                        except:
                            pass
                    conn = None
                    continue
                else:
                    print(f"[ERROR] 数据库连接最终失败")
                    return jsonify({'success': False, 'error': f'數據庫連接失敗，請稍後重試'}), 503
            except Exception as e:
                print(f"[ERROR] 连接异常: {e}")
                traceback.print_exc()
                return jsonify({'success': False, 'error': f'連接錯誤: {str(e)}'}), 500
        
        if not conn:
            print(f"[ERROR] 无法建立数据库连接")
            return jsonify({'success': False, 'error': '無法建立數據庫連接'}), 500
        
        try:
            # 开始事务（使用IMMEDIATE避免升级锁）
            cursor.execute('BEGIN IMMEDIATE')
            
            print(f"[DEBUG] 开始创建账单，预约ID: {appointment_id}")
            
            # ⚡ 性能优化：一次性获取所有需要的数据
            cursor.execute('''
                SELECT a.*, s.store_name, m.member_id, m.member_name, m.name_en, m.phone, m.id_number
                FROM appointments a
                LEFT JOIN stores s ON a.store_id = s.id
                LEFT JOIN members m ON a.member_id = m.member_id
                WHERE a.id = ?
            ''', (appointment_id,))
            appointment = cursor.fetchone()
            
            if not appointment:
                cursor.execute('ROLLBACK')
                print(f"[ERROR] 找不到预约记录，ID: {appointment_id}")
                return jsonify({'success': False, 'error': '找不到預約記錄'}), 404
            
            print(f"[DEBUG] 找到预约: 客户={appointment['customer_name']}")
            
            # ⚡ 生成發票編號 - 优化查询
            now = datetime.now()
            year = now.year
            month = now.month
            
            cursor.execute("""
                SELECT COALESCE(MAX(CAST(SUBSTR(bill_number, -4) AS INTEGER)), 0) + 1
                FROM billing 
                WHERE bill_number LIKE ?
                LIMIT 1
            """, (f'INV-{year:04d}{month:02d}%',))
            next_sequence = cursor.fetchone()[0]
            bill_number = f'INV-{year:04d}{month:02d}-{next_sequence:04d}'
            print(f"[DEBUG] 生成发票号: {bill_number}")
            
            # ⚡ 获取用户分店ID（优化：减少查询）
            user_store_id = None
            cursor.execute('SELECT store_id FROM users WHERE id = ? LIMIT 1', (user_id,))
            user_result = cursor.fetchone()
            if user_result and user_result[0]:
                user_store_id = user_result[0]
            
            final_store_id = user_store_id if user_store_id else appointment['store_id']
            
            # ⚡ 创建发票记录（优化：快速插入，确保会员关联）
            try:
                appt_dict = dict(appointment)
                member_id_val = appt_dict.get('member_id') or ''
                customer_name_raw = appt_dict.get('customer_name') or appt_dict.get('member_name') or ''
                customer_phone_val = appt_dict.get('customer_phone') or appt_dict.get('phone') or ''
                name_en_val = appt_dict.get('name_en') or ''
                id_number_val = appt_dict.get('id_number') or ''
                
                # 🔧 修复：如果customer_name包含中文和英文，需要拆分
                customer_name_val = customer_name_raw
                if customer_name_raw and customer_name_raw.strip():
                    # 检查是否包含中文字符
                    has_chinese = any('\u4e00' <= ch <= '\u9fff' for ch in customer_name_raw)
                    # 检查是否包含英文字符
                    has_english = any(ch.isalpha() and ord(ch) < 128 for ch in customer_name_raw)
                    
                    # 如果同时包含中文和英文，尝试拆分
                    if has_chinese and has_english:
                        # 查找第一个中文字符的位置
                        chinese_start = -1
                        for i, ch in enumerate(customer_name_raw):
                            if '\u4e00' <= ch <= '\u9fff':
                                chinese_start = i
                                break
                        
                        if chinese_start > 0:
                            # 中文前是英文
                            english_part = customer_name_raw[:chinese_start].strip()
                            chinese_part = customer_name_raw[chinese_start:].strip()
                            
                            # 如果name_en_val为空，使用英文部分
                            if not name_en_val and english_part:
                                name_en_val = english_part
                            
                            # customer_name只保留中文部分
                            customer_name_val = chinese_part
                            print(f"[DEBUG] 拆分客户姓名: 原始='{customer_name_raw}' -> 中文='{customer_name_val}', 英文='{name_en_val}'")
                        elif chinese_start == 0:
                            # 中文在前，英文在后
                            # 查找第一个非中文字符的位置
                            english_start = -1
                            for i, ch in enumerate(customer_name_raw):
                                if not ('\u4e00' <= ch <= '\u9fff') and ch.isalpha():
                                    english_start = i
                                    break
                            
                            if english_start > 0:
                                chinese_part = customer_name_raw[:english_start].strip()
                                english_part = customer_name_raw[english_start:].strip()
                                
                                # 如果name_en_val为空，使用英文部分
                                if not name_en_val and english_part:
                                    name_en_val = english_part
                                
                                # customer_name只保留中文部分
                                customer_name_val = chinese_part
                                print(f"[DEBUG] 拆分客户姓名: 原始='{customer_name_raw}' -> 中文='{customer_name_val}', 英文='{name_en_val}'")
                    # 如果只有英文，且name_en_val为空，则使用原始值作为英文名
                    elif has_english and not has_chinese and not name_en_val:
                        name_en_val = customer_name_raw.strip()
                        customer_name_val = ''  # 中文名为空
                        print(f"[DEBUG] 纯英文姓名: '{customer_name_raw}' -> 英文='{name_en_val}'")
                
                # 如果中文名和英文名都为空，customer_name_val 保持为空字符串
                # 不设置默认值"未知客户"
                
                # 🔍 日志：会员关联信息
                if member_id_val:
                    print(f"[DEBUG] 会员关联: member_id={member_id_val}, 姓名={customer_name_val}, 证件={id_number_val}")
                else:
                    print(f"[WARN] ⚠️  预约未关联会员！客户={customer_name_val}, 电话={customer_phone_val}")
                    print(f"[WARN] 建议：在等候区开单前，先关联会员，以便在会员管理中显示消费记录")
                
                cursor.execute('''
                    INSERT INTO billing (
                        bill_number, member_id, customer_name, customer_phone, 
                        bill_date, store_id, status, created_at, updated_at,
                        name_en, id_number, total_amount
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    bill_number,
                    member_id_val,
                    customer_name_val,
                    customer_phone_val,
                    billing_date or now.strftime('%Y-%m-%d'),
                    final_store_id,
                    '待付款',
                    now,
                    now,
                    name_en_val,
                    id_number_val,
                    0.0
                ))
            except Exception as insert_error:
                print(f"[ERROR] 插入账单失败: {insert_error}")
                traceback.print_exc()
                raise
            
            bill_id = cursor.lastrowid
            print(f"[DEBUG] 账单ID={bill_id}, 单号={bill_number}")

            # 🔄 同步銷售／介紹人資訊到發票
            try:
                # 取得預約負責員工與介紹人
                referrer_name_val = (appt_dict.get('referrer_name') or '').strip()
                staff_name_val = (appt_dict.get('staff_name') or '').strip()
                staff_id_val = appt_dict.get('staff_id')

                # 搜尋 appointment_staff 取得主要員工
                primary_staff_id = None
                primary_staff_name = None
                cursor.execute(
                    '''
                    SELECT staff_id, staff_name
                    FROM appointment_staff
                    WHERE appointment_id = ?
                    ORDER BY id ASC
                    LIMIT 1
                    ''',
                    (appointment_id,)
                )
                staff_row = cursor.fetchone()
                if staff_row:
                    primary_staff_id, primary_staff_name = staff_row

                # 若 appointment 的 staff 資訊缺失，補上主要員工資料
                if not staff_id_val and primary_staff_id:
                    staff_id_val = primary_staff_id
                if (not staff_name_val) and primary_staff_name:
                    staff_name_val = primary_staff_name or ''

                # 銷售員名稱只使用介紹人（referrer_name），不對應負責員工
                salesperson_name_val = referrer_name_val or ''
                staff_display_name = staff_name_val or ''  # 負責員工顯示

                # 銷售員ID 只使用介紹人ID，不回退到員工ID
                salesperson_id_val = None
                raw_referrer_id = appt_dict.get('referrer')
                if raw_referrer_id is not None:
                    try:
                        salesperson_id_val = int(raw_referrer_id)
                    except (TypeError, ValueError):
                        salesperson_id_val = None
                # 不再回退到 staff_id_val

                cursor.execute(
                    '''
                    UPDATE billing
                    SET staff_id = ?,
                        staff_name = ?,
                        salesperson_id = ?,
                        salesperson_name = ?,
                        referrer = ?
                    WHERE id = ?
                    ''',
                    (
                        staff_id_val,
                        staff_display_name,
                        salesperson_id_val,
                        salesperson_name_val,
                        salesperson_name_val,
                        bill_id,
                    ),
                )
            except Exception as sync_err:
                print(f"[WARN] 同步銷售資訊時發生錯誤: {sync_err}")
            
            # ⚡ 查询并添加服务项目（优化：快速处理）
            print(f"[DEBUG] 查询服务项目")
            cursor.execute('''
                SELECT service_id, service_name, service_price 
                FROM appointment_services 
                WHERE appointment_id = ? 
                ORDER BY id
            ''', (appointment_id,))
            services = cursor.fetchall()
            
            # ✅ 查询预约使用的他人套票
            appointment_packages = []
            try:
                print(f"[DEBUG] ========== 等候区开单：开始查询预约使用的套票 ==========")
                print(f"[DEBUG] 预约ID: {appointment_id} (类型: {type(appointment_id)})")
                
                # 先检查appointment_packages表是否存在记录
                cursor.execute('''
                    SELECT COUNT(*) FROM appointment_packages WHERE appointment_id = ?
                ''', (appointment_id,))
                count_result = cursor.fetchone()
                total_count = count_result[0] if count_result else 0
                print(f"[DEBUG] appointment_packages表中该预约的套票记录数: {total_count}")
                
                # 查询所有相关记录
                cursor.execute('''
                    SELECT member_package_id, package_owner_member_id, package_owner_name, package_name
                    FROM appointment_packages
                    WHERE appointment_id = ?
                ''', (appointment_id,))
                appointment_packages = cursor.fetchall()
                print(f"[DEBUG] 查询到 {len(appointment_packages)} 个预约使用的套票")
                
                if appointment_packages:
                    for idx, pkg in enumerate(appointment_packages):
                        pkg_id, owner_id, owner_name, pkg_name = pkg
                        print(f"[DEBUG] 套票 #{idx+1}: ID={pkg_id}, 拥有者={owner_name} ({owner_id}), 套票名={pkg_name}")
                else:
                    print(f"[WARN] ⚠️ 预约ID {appointment_id} 在appointment_packages表中没有找到套票记录")
                    # 检查是否有其他预约ID的套票记录
                    cursor.execute('SELECT DISTINCT appointment_id FROM appointment_packages LIMIT 5')
                    other_appts = cursor.fetchall()
                    if other_appts:
                        print(f"[DEBUG] 数据库中存在的其他预约ID的套票记录示例: {[row[0] for row in other_appts]}")
                        
            except Exception as pkg_query_error:
                print(f"[ERROR] 查询预约套票失败: {pkg_query_error}")
                import traceback
                traceback.print_exc()
                appointment_packages = []
            
            items_data = []
            total_amount = 0.0
            
            # 添加服务项目
            if services:
                print(f"[DEBUG] 找到 {len(services)} 个服务")
                for service in services:
                    service_id, service_name, service_price = service
                    price = service_price or 0.0
                    items_data.append({
                        'name': service_name or '未知服务',
                        'price': price,
                        'quantity': 1,
                        'amount': price,
                        'category': '第一次'  # 添加category字段，默认为按次消费
                    })
                    total_amount += price
                
                print(f"[DEBUG] 服务项目已添加，总金额: {total_amount}")
            else:
                print(f"[WARN] 无服务项目")
            
            # ✅ 添加预约使用的套票到项目列表并扣减次数（优化：合并处理）
            has_used_package = False
            
            if appointment_packages:
                print(f"[DEBUG] ========== 等候区开单：处理预约使用的套票 ==========")
                print(f"[DEBUG] ✅ 找到 {len(appointment_packages)} 个预约使用的套票，自动添加到开单项目并扣减次数")
                for idx, pkg in enumerate(appointment_packages):
                    pkg_id, owner_member_id, owner_name, pkg_name = pkg
                    print(f"[DEBUG] ========== 处理第 {idx+1}/{len(appointment_packages)} 个套票 ==========")
                    print(f"[DEBUG] 套票ID: {pkg_id}, 套票名称: {pkg_name}, 拥有者: {owner_name} ({owner_member_id})")
                    try:
                        # 查询套票信息以获取价格、剩余次数和状态
                        cursor.execute('''
                            SELECT mp.remaining_services, mp.status, mp.member_id,
                                   (SELECT price FROM package_types pt 
                                    WHERE pt.id = mp.package_type_id LIMIT 1) as package_price
                            FROM member_packages mp
                            WHERE mp.id = ?
                        ''', (pkg_id,))
                        pkg_info = cursor.fetchone()
                        
                        if pkg_info:
                            remaining, status, pkg_owner_member_id, package_price = pkg_info
                            print(f"[DEBUG] 套票状态: {status}, 剩余次数: {remaining}, 价格: {package_price}")
                            
                            # 自动添加套票到项目列表，标记为套票消费
                            items_data.append({
                                'name': pkg_name or '套票使用',
                                'price': package_price or 0.0,
                                'quantity': 1,
                                'amount': 0.0,  # 套票消费金额为0
                                'category': '套票消費',
                                'is_package_consumption': True,  # 标记为套票消费
                                'package_id': pkg_id,  # 套票ID
                                'package_name': pkg_name,
                                'package_owner_member_id': owner_member_id,
                                'package_owner_name': owner_name
                            })
                            print(f"[DEBUG] ✅ 已添加套票到开单项目: {pkg_name} (套票ID: {pkg_id})")
                            
                            # 扣减套票次数
                            if status == '有效' and remaining > 0:
                                # 扣减次数
                                cursor.execute('''
                                    UPDATE member_packages
                                    SET remaining_services = remaining_services - 1,
                                        used_services = COALESCE(used_services, 0) + 1,
                                        updated_at = CURRENT_TIMESTAMP
                                    WHERE id = ?
                                ''', (pkg_id,))
                                
                                # 验证扣减是否成功
                                cursor.execute('SELECT remaining_services FROM member_packages WHERE id = ?', (pkg_id,))
                                updated_row = cursor.fetchone()
                                new_remaining = updated_row[0] if updated_row else None
                                print(f"[DEBUG] 套票ID {pkg_id} 扣减后剩余次数: {new_remaining} (原: {remaining})")
                                
                                # 记录使用
                                cursor.execute('''
                                    INSERT INTO package_usage (
                                        member_package_id, usage_date, service_description, 
                                        staff_name, notes
                                    ) VALUES (?, ?, ?, ?, ?)
                                ''', (
                                    pkg_id,
                                    now.strftime('%Y-%m-%d'),
                                    pkg_name or '套票使用',
                                    staff_display_name or '系统',
                                    f'来源开单: bill_number={bill_number}, appointment_id={appointment_id}'
                                ))
                                
                                # 如果已用完，更新状态（使用更新后的剩余次数）
                                if new_remaining is not None and new_remaining <= 0:
                                    cursor.execute('''
                                        UPDATE member_packages
                                        SET status = '已用完'
                                        WHERE id = ?
                                    ''', (pkg_id,))
                                    print(f"[DEBUG] 套票ID {pkg_id} 已用完，状态已更新为'已用完'")
                                
                                print(f"[DEBUG] ✅ 套票已扣减: {pkg_name}, 剩余次数: {new_remaining}")
                                has_used_package = True
                            else:
                                print(f"[WARN] 套票不可用: {pkg_name}, 状态: {status}, 剩余次数: {remaining}")
                        else:
                            print(f"[WARN] 套票不存在: {pkg_id}")
                            
                    except Exception as pkg_error:
                        print(f"[ERROR] 处理套票失败: {pkg_error}")
                        import traceback
                        traceback.print_exc()
                        # 如果套票处理失败，应该回滚整个事务
                        cursor.execute('ROLLBACK')
                        raise Exception(f"扣减套票次数失败: {str(pkg_error)}")
            else:
                print(f"[DEBUG] ⚠️ 预约未使用任何套票")
            
            # 更新开单的项目数据和总金额
            if items_data:
                import json
                cursor.execute('''
                    UPDATE billing 
                    SET items_data = ?, total_amount = ?
                    WHERE id = ?
                ''', (json.dumps(items_data, ensure_ascii=False), total_amount, bill_id))
                print(f"[DEBUG] 项目数据已更新，共 {len(items_data)} 个项目，总金额: {total_amount}")
            
            # ✅ 如果使用套票，自动设为已付款（优先套票支付）
            if has_used_package:
                print(f"[DEBUG] ========== 套票支付处理 ==========")
                # 检查预约是否有定金
                deposit_amount = appt_dict.get('deposit_amount') or 0.0
                collection_amount = appt_dict.get('collection_amount') or 0.0
                balance = appt_dict.get('balance') or 0.0
                
                try:
                    if isinstance(deposit_amount, str):
                        deposit_amount = float(deposit_amount) if deposit_amount else 0.0
                    else:
                        deposit_amount = float(deposit_amount) if deposit_amount else 0.0
                except:
                    deposit_amount = 0.0
                
                try:
                    if isinstance(collection_amount, str):
                        collection_amount = float(collection_amount) if collection_amount else 0.0
                    else:
                        collection_amount = float(collection_amount) if collection_amount else 0.0
                except:
                    collection_amount = 0.0
                
                print(f"[DEBUG] 预约定金信息: deposit_amount={deposit_amount}, collection_amount={collection_amount}, balance={balance}")
                
                # 使用套票支付，自动设为已付款
                payment_method = '套票'
                if deposit_amount > 0:
                    payment_method = f'套票+定金({deposit_amount})'
                    print(f"[DEBUG] 有定金，支付方式: {payment_method}")
                
                cursor.execute('''
                    UPDATE billing 
                    SET status = '已付款',
                        payment_method = ?,
                        payment_date = ?
                    WHERE id = ?
                ''', (payment_method, now.strftime('%Y-%m-%d'), bill_id))
                print(f"[SUCCESS] ✅ 已标记为已付款，支付方式: {payment_method}")
                
                # 如果有定金，也在billing中记录
                if deposit_amount > 0:
                    cursor.execute('''
                        UPDATE billing 
                        SET deposit_amount = ?,
                            deposit_date = ?
                        WHERE id = ?
                    ''', (deposit_amount, appt_dict.get('deposit_date') or now.strftime('%Y-%m-%d'), bill_id))
                    print(f"[DEBUG] 已记录定金: {deposit_amount}")
            
            # ⚡ 更新预约状态
            print(f"[DEBUG] 更新预约状态")
            cursor.execute('''
                UPDATE appointments 
                SET status = '完成', updated_at = ? 
                WHERE id = ?
            ''', (now, appointment_id))
            
            # ⚡ 记录日志（完全非阻塞，提交后异步记录）
            # 注意：日志记录可能因数据库繁忙而跳过，这是可接受的
            
            # ⚡ 提交事务
            print(f"[DEBUG] ========== 提交事务 ==========")
            conn.commit()  # 提交事务（SQLite使用conn.commit()而不是cursor.execute('COMMIT')）
            print(f"[DEBUG] ✅ 事务已提交")
            
            # ✅ 验证套票扣减是否成功（提交后验证）
            if has_used_package and appointment_packages:
                print(f"[DEBUG] ========== 验证套票扣减结果 ==========")
                for pkg in appointment_packages:
                    pkg_id = pkg[0]  # member_package_id
                    try:
                        cursor.execute('''
                            SELECT remaining_services, status, 
                                   (SELECT package_name FROM package_types pt 
                                    JOIN member_packages mp ON pt.id = mp.package_type_id 
                                    WHERE mp.id = ? LIMIT 1) as package_name
                            FROM member_packages 
                            WHERE id = ?
                        ''', (pkg_id, pkg_id))
                        verify_result = cursor.fetchone()
                        if verify_result:
                            remaining, status, pkg_name = verify_result
                            print(f"[DEBUG] ✅ 验证结果 - 套票ID {pkg_id} ({pkg_name}): 剩余次数={remaining}, 状态={status}")
                        else:
                            print(f"[WARN] ⚠️ 验证失败 - 套票ID {pkg_id}: 查询不到记录")
                    except Exception as verify_error:
                        print(f"[WARN] ⚠️ 验证套票扣减时出错: {verify_error}")
            
            # ⚡ 获取最终金额（优化：在提交后快速查询）
            cursor.execute('SELECT total_amount FROM billing WHERE id = ?', (bill_id,))
            final_amount = cursor.fetchone()[0] or 0.0
            
            elapsed = time.time() - start_time
            print(f"[SUCCESS] ===== 开单完成 ===== 单号: {bill_number}, 金额: {final_amount}, 耗时: {elapsed:.2f}秒")
            
            # ⚡ 在事务完成后异步记录日志（不影响响应时间）
            try:
                log_operation(user_id, 'create', 'billing', f'創建發票: {bill_number}')
            except:
                pass  # 静默失败
            
            # 确保输出被刷新
            sys.stdout.flush()
            
            return jsonify({
                'success': True, 
                'bill_id': bill_id,
                'bill_number': bill_number,
                'total_amount': final_amount,
                'services_count': len(services) if services else 0,
                'elapsed_time': round(elapsed, 2),
                'message': '發票創建成功'
            })
            
        except sqlite3.IntegrityError as e:
            # 数据完整性错误
            if conn:
                try:
                    cursor.execute('ROLLBACK')
                except:
                    pass
            error_msg = str(e)
            print(f"[ERROR] 数据完整性错误: {error_msg}")
            traceback.print_exc()
            sys.stdout.flush()
            return jsonify({'success': False, 'error': f'數據完整性錯誤: {error_msg}'}), 500
            
        except sqlite3.OperationalError as e:
            # 数据库锁定或超时
            if conn:
                try:
                    cursor.execute('ROLLBACK')
                except:
                    pass
            error_msg = str(e)
            print(f"[ERROR] 数据库操作错误: {error_msg}")
            traceback.print_exc()
            sys.stdout.flush()
            
            if 'locked' in error_msg.lower():
                return jsonify({
                    'success': False, 
                    'error': '數據庫繁忙，請稍後重試',
                    'retry_after': 5
                }), 503
            elif 'timeout' in error_msg.lower():
                return jsonify({'success': False, 'error': '操作超時，請重試'}), 504
            else:
                return jsonify({'success': False, 'error': f'數據庫錯誤: {error_msg}'}), 500
        
        except Exception as e:
            # 其他错误
            if conn:
                try:
                    cursor.execute('ROLLBACK')
                except:
                    pass
            error_msg = str(e)
            print(f"[ERROR] 开单异常: {error_msg}")
            traceback.print_exc()
            sys.stdout.flush()
            
            # 返回友好错误信息
            if 'no such table' in error_msg.lower():
                return jsonify({'success': False, 'error': '數據庫結構錯誤'}), 500
            elif 'no such column' in error_msg.lower():
                return jsonify({'success': False, 'error': '數據庫字段缺失'}), 500
            else:
                return jsonify({'success': False, 'error': f'創建發票失敗: {error_msg[:100]}'}), 500
        
        finally:
            if conn:
                try:
                    conn.close()
                    print(f"[INFO] 数据库连接已关闭")
                except Exception as close_err:
                    print(f"[WARN] 关闭连接失败: {close_err}")
    
    except Exception as outer_error:
        # 最外层错误捕获
        print(f"[ERROR] 外层异常: {outer_error}")
        traceback.print_exc()
        sys.stdout.flush()
        return jsonify({'success': False, 'error': f'系統錯誤: {str(outer_error)}'}), 500

@app.route('/api/billing/quick_create', methods=['POST'])
@login_required
def api_quick_create_billing():
    """快速创建发票 - 专门为waiting area优化"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': '未登入'}), 401
    
    data = request.get_json()
    appointment_id = data.get('appointment_id')
    
    if not appointment_id:
        return jsonify({'success': False, 'error': '缺少預約ID'}), 400
    
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=60)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 设置优化参数
        cursor.execute('PRAGMA journal_mode = WAL')
        cursor.execute('PRAGMA cache_size = 100000')
        cursor.execute('PRAGMA temp_store = MEMORY')
        cursor.execute('PRAGMA busy_timeout = 10000')
        
        # 开始事务
        cursor.execute('BEGIN TRANSACTION')
        
        # 并行查询预约信息和生成发票编号
        now = datetime.now()
        year = now.year
        month = now.month
        
        # 获取预约信息
        cursor.execute('''
            SELECT a.*, s.store_name, m.member_id, m.member_name, m.name_en, m.phone, m.id_number
            FROM appointments a
            LEFT JOIN stores s ON a.store_id = s.id
            LEFT JOIN members m ON a.member_id = m.member_id
            WHERE a.id = ?
        ''', (appointment_id,))
        appointment = cursor.fetchone()
        
        if not appointment:
            cursor.execute('ROLLBACK')
            return jsonify({'success': False, 'error': '找不到預約記錄'}), 404
        
        # 生成发票编号
        cursor.execute("""
            SELECT COALESCE(MAX(CAST(SUBSTR(bill_number, -4) AS INTEGER)), 0) + 1
            FROM billing 
            WHERE bill_number LIKE ?
        """, (f'INV-{year:04d}{month:02d}%',))
        next_sequence = cursor.fetchone()[0]
        bill_number = f'INV-{year:04d}{month:02d}-{next_sequence:04d}'
        
        # 获取用户分店ID
        user_store_id = None
        cursor.execute('SELECT store_id FROM users WHERE id = ? LIMIT 1', (session['user_id'],))
        user_result = cursor.fetchone()
        if user_result and user_result[0]:
            user_store_id = user_result[0]
        
        final_store_id = user_store_id if user_store_id else appointment['store_id']
        
        # 创建发票记录
        cursor.execute('''
            INSERT INTO billing (
                bill_number, member_id, customer_name, customer_phone, 
                bill_date, store_id, status, created_at, updated_at,
                name_en, id_number, total_amount, appointment_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            bill_number,
            appointment['member_id'] or '',
            appointment['customer_name'] or '',
            appointment['customer_phone'] or appointment['phone'] or '',
            now.strftime('%Y-%m-%d'),
            final_store_id,
            '待付款',
            now,
            now,
            appointment['name_en'] or '',
            appointment['id_number'] or '',
            appointment['service_price'] or 0.0,
            appointment_id
        ))
        
        bill_id = cursor.lastrowid
        
        # ✅ 检查是否使用了套票
        has_used_package = False
        try:
            cursor.execute('''
                SELECT member_package_id, package_owner_member_id, package_owner_name, package_name
                FROM appointment_packages
                WHERE appointment_id = ?
            ''', (appointment_id,))
            used_packages = cursor.fetchall()
            
            if used_packages:
                print(f"[DEBUG] 找到 {len(used_packages)} 个使用的套票")
                for pkg in used_packages:
                    pkg_id, owner_member_id, owner_name, pkg_name = pkg
                    # 检查套票状态
                    cursor.execute('''
                        SELECT remaining_services, status 
                        FROM member_packages 
                        WHERE id = ?
                    ''', (pkg_id,))
                    pkg_info = cursor.fetchone()
                    
                    if pkg_info and pkg_info[1] == '有效' and pkg_info[0] > 0:
                        # 扣减次数
                        cursor.execute('''
                            UPDATE member_packages
                            SET remaining_services = remaining_services - 1,
                                used_services = COALESCE(used_services, 0) + 1,
                                updated_at = CURRENT_TIMESTAMP
                            WHERE id = ?
                        ''', (pkg_id,))
                        
                        # 记录使用
                        cursor.execute('''
                            INSERT INTO package_usage (
                                member_package_id, usage_date, service_description, 
                                staff_name, notes
                            ) VALUES (?, ?, ?, ?, ?)
                        ''', (
                            pkg_id,
                            now.strftime('%Y-%m-%d'),
                            pkg_name or '套票使用',
                            '系统',
                            f'来源账单: {bill_number}, 预约ID: {appointment_id}'
                        ))
                        
                        # 如果用完了，更新状态
                        if pkg_info[0] - 1 <= 0:
                            cursor.execute('''
                                UPDATE member_packages
                                SET status = '已用完'
                                WHERE id = ?
                            ''', (pkg_id,))
                        
                        print(f"[SUCCESS] 已扣减套票次数: {pkg_name}")
                        has_used_package = True
        except Exception as pkg_error:
            print(f"[WARN] 处理套票失败: {pkg_error}")
        
        # ✅ 如果使用了套票，自动设置为已付款
        if has_used_package:
            print(f"[DEBUG] 检测到使用套票，自动设置账单状态为'已付款'")
            cursor.execute('''
                UPDATE billing 
                SET status = '已付款',
                    payment_method = '套票',
                    payment_date = ?
                WHERE id = ?
            ''', (now.strftime('%Y-%m-%d'), bill_id))
            print(f"[SUCCESS] 账单已自动标记为已付款（套票支付）")
        
        # 更新预约状态
        cursor.execute('''
            UPDATE appointments 
            SET status = '完成', updated_at = ? 
            WHERE id = ?
        ''', (now, appointment_id))
        
        # 异步记录操作日志
        try:
            log_operation(session['user_id'], 'create', 'billing', f'快速創建發票: {bill_number}')
        except Exception as e:
            print(f"日志记录失败: {e}")
        
        # 提交事务
        cursor.execute('COMMIT')
        
        return jsonify({
            'success': True, 
            'bill_id': bill_id,
            'bill_number': bill_number,
            'message': '發票創建成功'
        })
        
    except Exception as e:
        if conn:
            conn.rollback()
        print(f"Quick create billing API error: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    
    finally:
        if conn:
            conn.close()

@app.route('/api/billing/<int:bill_id>/cancel', methods=['POST'])
def api_cancel_billing(bill_id):
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=20)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 檢查發票是否存在且狀態為已付款
        cursor.execute('SELECT bill_number, status FROM billing WHERE id = ?', (bill_id,))
        row = cursor.fetchone()
        
        if not row:
            return jsonify({'success': False, 'error': '找不到該發票記錄'}), 404
        
        if row['status'] != '已付款':
            return jsonify({'success': False, 'error': '只能取消已付款的發票'}), 400
        
        # 更新發票狀態為已取消
        cursor.execute('UPDATE billing SET status = ?, updated_at = ? WHERE id = ?', 
                       ('已取消', datetime.now(), bill_id))
        conn.commit()
        
        if 'user_id' in session:
            log_operation(session['user_id'], 'cancel', 'billing', f'取消發票: {row["bill_number"]}')
        
        return jsonify({'success': True, 'message': '發票已成功取消'})
    
    except Exception as e:
        if conn:
            conn.rollback()
        print(f"Cancel billing API error: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    
    finally:
        if conn:
            conn.close()

@app.route('/api/billing/import', methods=['POST'])
@login_required
def api_import_billing():
    """API：匯入發票資料"""
    import csv
    import io
    from datetime import datetime
    import re
    
    # 日期標準化：統一為 YYYY-MM-DD；解析失敗返回 None
    def normalize_date(value):
        try:
            s = str(value or '').strip()
            if not s:
                return None
            # 清理全形空白與不可見字元
            for ch in ['\u3000', '\xa0', '\u200b', '\u200c', '\u200d']:
                s = s.replace(ch, '')
            s = s.strip()
            # 純數字 8 碼：YYYYMMDD
            if re.fullmatch(r'\d{8}', s):
                return f"{s[0:4]}-{s[4:6]}-{s[6:8]}"
            # 統一分隔符
            s2 = s.replace('.', '-').replace('/', '-')
            parts = s2.split('-')
            if len(parts) == 3:
                # 年在前
                if len(parts[0]) == 4:
                    y, m, d = parts[0], parts[1], parts[2]
                    return f"{y}-{m.zfill(2)}-{d.zfill(2)}"
                # 月/日/年
                if len(parts[2]) == 4:
                    m, d, y = parts[0], parts[1], parts[2]
                    return f"{y}-{m.zfill(2)}-{d.zfill(2)}"
            # 兜底嘗試
            for fmt in ['%Y-%m-%d', '%Y/%m/%d', '%Y.%m.%d', '%m/%d/%Y', '%m-%d-%Y']:
                try:
                    return datetime.strptime(s, fmt).strftime('%Y-%m-%d')
                except Exception:
                    pass
            return None
        except Exception:
            return None

    # 根據會員編號或姓名查找電話與身份證（優化版本，使用緩存）
    def get_member_contact_optimized(member_contact_cache, member_id_code, name_zh, name_en):
        try:
            phone, other_phone, id_number = None, None, None
            # 優先使用會員編號查找
            if member_id_code:
                member_key = str(member_id_code).strip()
                contact = member_contact_cache.get(member_key)
                if contact:
                    phone = contact.get('phone')
                    other_phone = contact.get('other_phone')
                    id_number = contact.get('id_number')
            
            # 如果沒找到，嘗試用姓名查找
            if not id_number or not (phone or other_phone):
                for name in [name_zh, name_en]:
                    if name:
                        name_key = str(name).strip()
                        contact = member_contact_cache.get(name_key)
                        if contact:
                            phone = phone or contact.get('phone')
                            other_phone = other_phone or contact.get('other_phone')
                            id_number = id_number or contact.get('id_number')
                            if id_number and (phone or other_phone):
                                break
            
            # 規範化電話：優先主電話，否則用備用電話
            final_phone = None
            if phone:
                final_phone = str(phone).replace(' ', '').replace('-', '').strip()
            elif other_phone:
                final_phone = str(other_phone).replace(' ', '').replace('-', '').strip()
            return final_phone, (id_number or None)
        except Exception:
            return None, None

    try:
        # 檢查是否有檔案上傳
        if 'csvFile' not in request.files:
            return jsonify({'success': False, 'error': '未找到CSV檔案'}), 400
        
        file = request.files['csvFile']
        if file.filename == '':
            return jsonify({'success': False, 'error': '未選擇檔案'}), 400
        
        if not file.filename.lower().endswith('.csv'):
            return jsonify({'success': False, 'error': '請上傳CSV格式檔案'}), 400
        
        # 讀取CSV檔案內容（優化大文件處理）
        try:
            # 先讀取原始內容
            file_content = file.stream.read()
            file_size_mb = len(file_content) / (1024 * 1024)
            
            # 記錄文件大小
            print(f"📄 CSV文件大小: {file_size_mb:.2f} MB")
            
            # 對於大文件給出提示
            if file_size_mb > 10:
                print(f"⚠️ 檢測到大型CSV文件 ({file_size_mb:.2f} MB)，將使用批量處理模式...")
            
            # 解碼並創建流
            stream = io.StringIO(file_content.decode("UTF8"), newline=None)
            csv_input = csv.reader(stream)
        except UnicodeDecodeError:
            # 嘗試其他編碼
            try:
                stream = io.StringIO(file_content.decode("big5"), newline=None)
                csv_input = csv.reader(stream)
                print("ℹ️ 使用 Big5 編碼讀取CSV文件")
            except Exception as decode_err:
                return jsonify({'success': False, 'error': f'文件編碼錯誤: {str(decode_err)}'}), 400
        except Exception as read_err:
            return jsonify({'success': False, 'error': f'讀取文件失敗: {str(read_err)}'}), 400
        
        # 檢查用戶權限
        user_id = session.get('user_id')
        is_admin = is_super_admin(user_id)
        user_store_id = None if is_admin else get_user_store_id(user_id)
        
        # 增加超時時間至1200秒（20分鐘），以應對大文件導入
        conn = sqlite3.connect(DATABASE_PATH, timeout=1200)
        cursor = conn.cursor()
        
        # 啟用WAL模式和優化設置，提高大批量寫入性能
        try:
            cursor.execute('PRAGMA journal_mode=WAL')  # Write-Ahead Logging，允許讀寫並發
            cursor.execute('PRAGMA synchronous=NORMAL')  # 平衡性能和安全性
            cursor.execute('PRAGMA cache_size=-64000')  # 64MB緩存
            cursor.execute('PRAGMA temp_store=MEMORY')  # 臨時表存儲在內存中
        except Exception as pragma_err:
            print(f"⚠️ 設置PRAGMA失敗（可忽略）: {pragma_err}")
        
        # ⚡ 性能優化：預加載緩存數據，避免重複查詢
        print("🔄 預加載緩存數據...")
        # 預加載分店數據
        cursor.execute('SELECT id, store_name FROM stores')
        store_cache = {row[1]: row[0] for row in cursor.fetchall()}
        print(f"✅ 已緩存 {len(store_cache)} 個分店")
        
        # 預加載付款方式數據
        cursor.execute('SELECT id, payment_method_name FROM payment_methods')
        payment_method_cache = {row[1]: row[0] for row in cursor.fetchall()}
        print(f"✅ 已緩存 {len(payment_method_cache)} 個付款方式")
        
        # 預加載會員聯繫方式數據（只加載常用的）
        cursor.execute('SELECT member_id, phone, other_phone, id_number, member_name, name_zh, name_en FROM members LIMIT 10000')
        member_contact_cache = {}
        for row in cursor.fetchall():
            member_id, phone, other_phone, id_number, member_name, name_zh, name_en = row
            if member_id:
                member_contact_cache[str(member_id).strip()] = {
                    'phone': phone,
                    'other_phone': other_phone,
                    'id_number': id_number
                }
            # 也按姓名索引
            for name in [member_name, name_zh, name_en]:
                if name:
                    key = str(name).strip()
                    if key and key not in member_contact_cache:
                        member_contact_cache[key] = {
                            'phone': phone,
                            'other_phone': other_phone,
                            'id_number': id_number
                        }
        print(f"✅ 已緩存 {len(member_contact_cache)} 個會員聯繫方式")
        
        success_count = 0
        error_count = 0
        total_count = 0
        errors = []
        
        # 用於檢測CSV文件內部的重複發票編號
        csv_bill_numbers = set()
        
        # 批量提交配置：增加批次大小以提高性能
        batch_size = 200  # 增加到200條，減少提交次數
        batch_count = 0
        
        # 讀取首行，若為表頭則建立映射（同時兼容「項目報表」與「付款匯入」兩種格式）
        header_map = None
        try:
            first_row = next(csv_input)
            import re as _re
            def _norm(s):
                return _re.sub(r'\s+', '', str(s or '').strip().lower())
            cand = {_norm(col): idx for idx, col in enumerate(first_row)}
            # 判定是否為表頭：包含任何關鍵欄位視為表頭
            if any(k in cand for k in ['單據編號','發票編號','billnumber','bill_number','會員名稱','項目名稱','itemname','付款方式','paymentmethod']):
                header_map = cand  # 保留表頭映射
            else:
                # 第一行是資料，重新處理
                stream.seek(0)
                csv_input = csv.reader(stream)
        except StopIteration:
            return jsonify({'success': False, 'error': 'CSV檔案為空'}), 400
        
        print(f"📊 開始處理CSV文件...")
        processed_count = 0  # 實際處理的行數（包括成功和失敗）
        
        # 先統計總行數（用於進度顯示）
        import time
        start_time = time.time()
        total_rows_estimate = 0
        try:
            # 嘗試估算總行數（讀取前1000行來估算）
            test_stream = io.StringIO(file_content.decode("UTF8"), newline=None)
            test_reader = csv.reader(test_stream)
            if header_map:
                next(test_reader)  # 跳過表頭
            for i, _ in enumerate(test_reader):
                if i >= 1000:
                    break
                total_rows_estimate = i + 1
            # 如果文件很大，需要重新讀取完整文件來統計
            if total_rows_estimate >= 1000:
                test_stream = io.StringIO(file_content.decode("UTF8"), newline=None)
                test_reader = csv.reader(test_stream)
                if header_map:
                    next(test_reader)
                total_rows_estimate = sum(1 for _ in test_reader)
        except:
            total_rows_estimate = 0  # 如果統計失敗，設為0
        
        print(f"📊 估算CSV文件約有 {total_rows_estimate} 行數據")
        
        for row_num, row in enumerate(csv_input, start=2):  # 從第2行開始計數
            processed_count += 1
            
            # 每100行或每10%輸出一次進度信息
            progress_interval = max(100, int(total_rows_estimate / 10)) if total_rows_estimate > 0 else 100
            if processed_count % progress_interval == 0 or processed_count == total_rows_estimate:
                elapsed_time = time.time() - start_time
                progress_percent = (processed_count / total_rows_estimate * 100) if total_rows_estimate > 0 else 0
                speed = processed_count / elapsed_time if elapsed_time > 0 else 0
                remaining = (total_rows_estimate - processed_count) / speed if speed > 0 else 0
                print(f"⏳ 進度: {progress_percent:.1f}% ({processed_count}/{total_rows_estimate}) - 成功 {success_count} 條，失敗 {error_count} 條 - 速度: {speed:.1f} 行/秒 - 預計剩餘: {remaining:.0f}秒")
            
            # 若為「發票項目報表」格式（含項目），走項目匯入/合併流程
            if header_map and any(k in header_map for k in ['項目名稱','itemname','項目']):
                try:
                    def norm(s):
                        import re as re2
                        return re2.sub(r'\s+', '', str(s or '').strip().lower())
                    def get_val(keys_or_str, default=''):
                        keys = keys_or_str if isinstance(keys_or_str, (list, tuple)) else [keys_or_str]
                        for key in keys:
                            k = norm(key)
                            if k in header_map:
                                idx = header_map[k]
                                if idx < len(row):
                                    return (row[idx] or '').strip()
                        return default
                    # 取值（兼容多語別名）
                    bill_number = get_val(['單據編號','發票編號','billnumber','bill_number'])
                    if not bill_number:
                        continue
                    bill_date = get_val(['單據日期','發票日期','billdate','bill_date','\ufeff單據日期'])


                    store_name = get_val(['購買分店','付款分店','分店','storename','store_name'])
                    member_id = get_val(['會員編號','memberid','member_id'])
                    member_name = get_val(['會員名稱','客戶名稱','membername','customername','member_name'])
                    category = get_val(['項目分類','類別','category'])
                    item_name = get_val(['項目名稱','itemname','項目'])
                    due_date = get_val(['到期日','duedate'])
                    quantity = get_val(['數量','數量／值','數量/值','quantity','value'])
                    amount = get_val(['單價','金額','amount','price'])
                    discount = get_val(['折扣','discount','discount_amount'])  # 添加项目折扣字段读取
                    subtotal = get_val(['項目金額','小計','subtotal'])
                    # 注意：總折扣是發票級折扣，不能誤用單項「折扣/discount」欄，否則會把項目折扣當作發票總折扣
                    # 僅匹配「總折扣/total_discount」等同義欄位
                    total_discount = get_val(['總折扣','总折扣','total_discount','totaldiscount'])

                    # 日期處理（必須成功，否則跳過）
                    bill_date_norm = normalize_date(bill_date)

                    if not bill_date_norm:
                        errors.append({'row': row_num, 'bill_number': bill_number, 'message': '單據日期解析失敗'})
                        error_count += 1
                        continue

                    # 數值處理
                    def to_float(x):
                        try:
                            x = (x or '').strip()
                            x = x.replace('$','').replace(',','').replace('HKD','').replace('HK$','').replace('元','')
                            neg = False
                            if x.startswith('(') and x.endswith(')'):
                                neg = True
                                x = x[1:-1]
                            x = x.strip()
                            v = float(x) if x else 0.0
                            return -v if neg else v
                        except Exception:
                            return 0.0
                    qty_f = to_float(quantity)
                    amount_f = to_float(amount)
                    discount_f = to_float(discount)  # 添加项目折扣数值处理
                    
                    # 优先使用CSV中的"項目金額"（小计）字段，如果存在且有效
                    if subtotal:
                        csv_subtotal = to_float(subtotal)
                        if csv_subtotal >= 0:  # 如果CSV小计有效（>=0），优先使用
                            subtotal_f = csv_subtotal
                        else:
                            # CSV小计无效，使用计算值
                            subtotal_f = amount_f - discount_f
                    else:
                        # 如果CSV中没有小计字段，使用计算值：单价减去折扣等于小计
                        subtotal_f = amount_f - discount_f
                    
                    # 确保小计不为负数
                    if subtotal_f < 0:
                        subtotal_f = 0
                    
                    # 總折扣應該總是正數，如果是負數則取絕對值
                    total_discount_f = abs(to_float(total_discount))

                    # 分店ID - 使用緩存
                    store_id = store_cache.get(store_name) if store_name else None
                    if not store_id:
                        store_id = user_store_id

                    # 姓名拆分（沿用下方邏輯）
                    customer_name_zh = None
                    name_en = None
                    if member_name:
                        chinese_start = -1
                        for i, ch in enumerate(member_name):
                            if '\u4e00' <= ch <= '\u9fff':
                                chinese_start = i
                                break
                        if chinese_start > 0:
                            en = member_name[:chinese_start].strip()
                            zh_part = member_name[chinese_start:].strip()
                            chinese_end = -1
                            for i, ch in enumerate(zh_part):
                                if '\u4e00' <= ch <= '\u9fff':
                                    chinese_end = i
                                else:
                                    break
                            if chinese_end >= 0:
                                pure_zh = zh_part[:chinese_end+1].strip()
                                extra_en = zh_part[chinese_end+1:].strip()
                                if en:
                                    name_en = en
                                if extra_en:
                                    name_en = (name_en + ' ' + extra_en).strip() if name_en else extra_en
                                if pure_zh:
                                    customer_name_zh = pure_zh
                            else:
                                if en:
                                    name_en = en
                                if zh_part:
                                    customer_name_zh = zh_part
                        elif chinese_start == 0:
                            chinese_end = -1
                            for i, ch in enumerate(member_name):
                                if '\u4e00' <= ch <= '\u9fff':
                                    chinese_end = i
                                else:
                                    break
                            if chinese_end >= 0 and chinese_end < len(member_name)-1:
                                zh = member_name[:chinese_end+1].strip()
                                en = member_name[chinese_end+1:].strip()
                                if zh:
                                    customer_name_zh = zh
                                if en:
                                    name_en = en
                            else:
                                customer_name_zh = member_name.strip()
                        else:
                            name_en = member_name.strip()

                    # 構造項目
                    # 如果金额为0，尝试从套票类型获取价格（改进：不限制类别）
                    final_amount = amount_f
                    final_subtotal = subtotal_f
                    
                    # 如果金额为0，先尝试从套票类型表获取价格
                    if (final_amount == 0 or final_subtotal == 0) and item_name:
                        # 查询套票类型的价格（优先匹配完全相同的名称）
                        cursor.execute('''
                            SELECT price FROM package_types
                            WHERE package_name = ? OR package_id = ?
                            ORDER BY 
                                CASE 
                                    WHEN package_name = ? THEN 1
                                    WHEN package_id = ? THEN 2
                                    ELSE 3
                                END,
                                id DESC 
                            LIMIT 1
                        ''', (item_name, item_name, item_name, item_name))
                        price_row = cursor.fetchone()
                        if price_row and price_row[0]:
                            package_price = float(price_row[0])
                            if final_amount == 0:
                                final_amount = package_price
                            if final_subtotal == 0:
                                # 使用新的计算逻辑：单价减去折扣等于小计
                                final_subtotal = package_price - discount_f
                            print(f"💰 从套票类型获取价格：{item_name} = ${package_price}, 折扣={discount_f}, 小计 = ${final_subtotal}")
                    
                    item = {
                        'category': category or '',
                        'name': item_name or '',
                        'due_date': due_date or '',
                        'qty': qty_f,  # 修复：统一使用qty字段名
                        'quantity': qty_f,  # 保持兼容性
                        'price': final_amount,  # 单价
                        'amount': final_amount,  # 金额（兼容）
                        'discount': discount_f,  # 修复：使用实际读取的折扣值
                        'transfer': '',  # 转套票
                        'subtotal': final_subtotal,  # 小计
                        'expiry': due_date or '',  # 到期日
                    }

                    # 存在則追加項目，不存在則建立新單
                    cursor.execute('SELECT id, items_data, total_amount, total_discount FROM billing WHERE bill_number = ?', (bill_number,))
                    exist = cursor.fetchone()
                    now = datetime.now()
                    if exist:
                        bill_id, items_json, total_amount_existing, total_discount_existing = exist
                        items = []
                        if items_json:
                            try:
                                items = json.loads(items_json)
                            except Exception:
                                items = []
                        items.append(item)
                        new_total = sum(i.get('subtotal') or 0 for i in items)
                        # 如果CSV中有總折扣，使用CSV的值，否则保留原有的
                        final_total_discount = total_discount_f if total_discount_f > 0 else (total_discount_existing or 0)
                        # 修复：总金额应该是项目小计总和，不需要再减去總折扣
                        # 總折扣已经在每个项目的小计中体现了（单价-折扣=小计）
                        final_total = new_total
                        # 从项目报表导入的单据默认为已付款，需要设置payments_data以确保欠款金额正确计算
                        # 创建付款记录，付款金额等于应付金额
                        payments_data = [{
                            'date': bill_date_norm,
                            'method': '現金',
                            'amount': final_total,
                            'notes': '從項目報表匯入 - 已付款'
                        }]
                        cursor.execute('''
                            UPDATE billing SET items_data = ?, total_amount = ?, total_discount = ?, status = ?, payment_method = ?, payments_data = ?, updated_at = ? WHERE id = ?
                        ''', (json.dumps(items, ensure_ascii=False), final_total, final_total_discount, '已付款', '現金', json.dumps(payments_data, ensure_ascii=False), now, bill_id))
                        # 確保以CSV提供的單據日期覆蓋（避免預設為今天）
                        try:
                            cursor.execute('UPDATE billing SET bill_date = ? WHERE id = ?', (bill_date_norm, bill_id))
                        except Exception:
                            pass
                        # 若匯入資料缺少聯絡電話/身份證，嘗試用會員資料自動補全（使用緩存）
                        try:
                            auto_phone, auto_id = get_member_contact_optimized(member_contact_cache, member_id, customer_name_zh, name_en)
                            if auto_phone or auto_id:
                                cursor.execute('''
                                    UPDATE billing
                                    SET customer_phone = COALESCE(NULLIF(customer_phone, ''), ?),
                                        id_number = COALESCE(NULLIF(id_number, ''), ?)
                                    WHERE id = ?
                                ''', (auto_phone or '', auto_id or '', bill_id))
                        except Exception:
                            pass
                        
                        # ⚠️ 已屏蔽：自動套票創建：如果項目分類是"套票"，自動為會員創建套票記錄
                        # 以下代碼已被禁用，不再自動創建套票記錄
                        # 导入发票CSV时不再自动创建套票记录
                        """
                        # DISABLED: 以下代码已被完全屏蔽，不会执行
                        try:
                            if category and ('套票' in category or '購買套票' in category or '购买套票' in category) and member_id:
                                # 首先確保會員記錄存在（如果不存在則自動創建）
                                cursor.execute('SELECT member_id FROM members WHERE member_id = ?', (member_id,))
                                member_exists = cursor.fetchone()
                                
                                if not member_exists:
                                    # 自動創建基本的會員記錄
                                    try:
                                        cursor.execute('''
                                            INSERT INTO members (
                                                member_id, member_name, name_zh, name_en, status, created_at
                                            ) VALUES (?, ?, ?, ?, '啟用', ?)
                                        ''', (
                                            member_id,
                                            customer_name_zh or member_name or '',
                                            customer_name_zh or member_name or '',
                                            name_en or '',
                                            now
                                        ))
                                        print(f"✅ 自動創建會員記錄: {member_id} ({customer_name_zh or member_name})")
                                    except Exception as member_err:
                                        print(f"⚠️ 創建會員記錄失敗: {str(member_err)}")
                                        # 如果會員創建失敗，跳過套票創建
                                        raise
                                
                                # 根據項目名稱查找套票類型
                                cursor.execute('''
                                    SELECT id, package_name, value, validity_days
                                    FROM package_types
                                    WHERE package_name = ? OR package_id = ?
                                    ORDER BY id DESC
                                    LIMIT 1
                                ''', (item_name, item_name))
                                pt = cursor.fetchone()
                                
                                if pt:
                                    pt_id, pt_name, pt_value, pt_valid_days = pt
                                    qty = int(qty_f) if qty_f else 1
                                    total_services = int(pt_value or 1) * max(qty, 1)
                                    # 使用修正后的金额（如果CSV中没有金额，会从套票类型获取）
                                    purchase_amount = final_subtotal if final_subtotal > 0 else (final_amount * qty if final_amount > 0 else 0)
                                    purchase_date = bill_date_norm
                                    expiry_date = None
                                    
                                    # 計算到期日期
                                    try:
                                        if pt_valid_days:
                                            from datetime import datetime, timedelta
                                            expiry_date = (datetime.strptime(purchase_date, '%Y-%m-%d') + timedelta(days=int(pt_valid_days))).strftime('%Y-%m-%d')
                                    except Exception:
                                        expiry_date = None
                                    
                                    # 檢查是否已存在相同的套票記錄（避免重複導入）
                                    cursor.execute('''
                                        SELECT id FROM member_packages
                                        WHERE member_id = ? AND package_type_id = ? AND purchase_date = ?
                                        AND notes LIKE ?
                                    ''', (member_id, pt_id, purchase_date, f'%{bill_number}%'))
                                    existing_pkg = cursor.fetchone()
                                    
                                    if not existing_pkg:
                                        # 創建套票記錄
                                        cursor.execute('''
                                            INSERT INTO member_packages (
                                                member_id, package_type_id, purchase_date, expiry_date,
                                                total_services, used_services, remaining_services, status,
                                                purchase_amount, notes
                                            ) VALUES (?, ?, ?, ?, ?, 0, ?, '有效', ?, ?)
                                        ''', (
                                            member_id, pt_id, purchase_date, expiry_date,
                                            total_services, total_services, purchase_amount, 
                                            f'從發票導入: {bill_number} | 項目: {item_name}'
                                        ))
                                        print(f"✅ 已為會員 {member_id} 創建套票: {pt_name} (總次數: {total_services}, 到期日: {expiry_date})")
                                    else:
                                        print(f"ℹ️ 會員 {member_id} 的套票記錄已存在，跳過創建")
                                else:
                                    print(f"⚠️ 未找到匹配的套票類型: {item_name}")
                        except Exception as e:
                            print(f"⚠️ 創建套票記錄時出錯: {str(e)}")
                            # 不影響主流程，繼續處理
                        """
                        # END DISABLED: 创建套票代码已被屏蔽
                        
                        success_count += 1
                    else:
                        # 新增
                        name_final = customer_name_zh or name_en or (member_name or '')

                        # 从项目报表导入的单据默认为已付款（表示已完成的交易）
                        import_status = '已付款'
                        # 计算总金额
                        total_amount_for_bill = final_subtotal if final_subtotal > 0 else subtotal_f
                        
                        # 创建付款记录，付款金额等于应付金额，确保欠款金额正确计算
                        payments_data = [{
                            'date': bill_date_norm,
                            'method': '現金',
                            'amount': total_amount_for_bill,
                            'notes': '從項目報表匯入 - 已付款'
                        }]
                        
                        # 自動取得會員電話與身份證（使用緩存）
                        auto_phone, auto_id = get_member_contact_optimized(member_contact_cache, member_id, customer_name_zh, name_en)
                        cursor.execute('''
                            INSERT INTO billing (
                                bill_number, member_id, customer_name, name_en,
                                bill_date, store_id, status, created_at, updated_at,
                                total_amount, service_price, payment_method, notes,
                                payments_data, items_data, total_discount,
                                customer_phone, id_number
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ''', (
                            bill_number,
                            member_id if member_id else None,
                            name_final,
                            name_en,
                            bill_date_norm,
                            store_id,
                            import_status,  # 使用"已付款"状态
                            now,
                            now,
                            total_amount_for_bill,  # 使用正确计算的总金额
                            final_amount if final_amount > 0 else amount_f,  # 使用正确的单价
                            '現金',  # 默认付款方式为现金
                            '從項目報表匯入 - 已付款',
                            json.dumps(payments_data, ensure_ascii=False),  # 设置付款记录
                            json.dumps([item], ensure_ascii=False),
                            total_discount_f,  # 添加總折扣字段
                            auto_phone or '',
                            auto_id or ''
                        ))
                        print(f"✅ 创建发票: {bill_number}, 状态: {import_status}, 金额: ${total_amount_for_bill}")
                        # 再保險：確保開單日期為CSV日期（避免任何資料庫預設或驅動行為覆蓋）
                        try:

                            cursor.execute('UPDATE billing SET bill_date = ? WHERE bill_number = ?', (bill_date_norm, bill_number))
                        except Exception as e:

                            pass
                    
                    # ⚠️ 已屏蔽：自動套票創建：如果項目分類是"套票"，自動為會員創建套票記錄
                    # 以下代碼已被禁用，不再自動創建套票記錄
                    # 导入发票CSV时不再自动创建套票记录
                    """
                    # DISABLED: 以下代码已被完全屏蔽，不会执行
                    try:
                        if category and ('套票' in category or '購買套票' in category or '购买套票' in category) and member_id:
                            # 首先確保會員記錄存在（如果不存在則自動創建）
                            cursor.execute('SELECT member_id FROM members WHERE member_id = ?', (member_id,))
                            member_exists = cursor.fetchone()
                            
                            if not member_exists:
                                # 自動創建基本的會員記錄
                                try:
                                    cursor.execute('''
                                        INSERT INTO members (
                                            member_id, member_name, name_zh, name_en, status, created_at
                                        ) VALUES (?, ?, ?, ?, '啟用', ?)
                                    ''', (
                                        member_id,
                                        customer_name_zh or member_name or '',
                                        customer_name_zh or member_name or '',
                                        name_en or '',
                                        now
                                    ))
                                    print(f"✅ 自動創建會員記錄: {member_id} ({customer_name_zh or member_name})")
                                except Exception as member_err:
                                    print(f"⚠️ 創建會員記錄失敗: {str(member_err)}")
                                    # 如果會員創建失敗，跳過套票創建
                                    raise
                            
                            # 根據項目名稱查找套票類型
                            cursor.execute('''
                                SELECT id, package_name, value, validity_days
                                FROM package_types
                                WHERE package_name = ? OR package_id = ?
                                ORDER BY id DESC
                                LIMIT 1
                            ''', (item_name, item_name))
                            pt = cursor.fetchone()
                            
                            if pt:
                                pt_id, pt_name, pt_value, pt_valid_days = pt
                                qty = int(qty_f) if qty_f else 1
                                total_services = int(pt_value or 1) * max(qty, 1)
                                # 使用修正后的金额（如果CSV中没有金额，会从套票类型获取）
                                purchase_amount = final_subtotal if final_subtotal > 0 else (final_amount * qty if final_amount > 0 else 0)
                                purchase_date = bill_date_norm
                                expiry_date = None
                                
                                # 計算到期日期
                                try:
                                    if pt_valid_days:
                                        from datetime import datetime, timedelta
                                        expiry_date = (datetime.strptime(purchase_date, '%Y-%m-%d') + timedelta(days=int(pt_valid_days))).strftime('%Y-%m-%d')
                                except Exception:
                                    expiry_date = None
                                
                                # 檢查是否已存在相同的套票記錄（避免重複導入）
                                cursor.execute('''
                                    SELECT id FROM member_packages
                                    WHERE member_id = ? AND package_type_id = ? AND purchase_date = ?
                                    AND notes LIKE ?
                                ''', (member_id, pt_id, purchase_date, f'%{bill_number}%'))
                                existing_pkg = cursor.fetchone()
                                
                                if not existing_pkg:
                                    # 創建套票記錄
                                    cursor.execute('''
                                        INSERT INTO member_packages (
                                            member_id, package_type_id, purchase_date, expiry_date,
                                            total_services, used_services, remaining_services, status,
                                            purchase_amount, notes
                                        ) VALUES (?, ?, ?, ?, ?, 0, ?, '有效', ?, ?)
                                    ''', (
                                        member_id, pt_id, purchase_date, expiry_date,
                                        total_services, total_services, purchase_amount, 
                                        f'從發票導入: {bill_number} | 項目: {item_name}'
                                    ))
                                    print(f"✅ 已為會員 {member_id} 創建套票: {pt_name} (總次數: {total_services}, 到期日: {expiry_date})")
                                else:
                                    print(f"ℹ️ 會員 {member_id} 的套票記錄已存在，跳過創建")
                            else:
                                print(f"⚠️ 未找到匹配的套票類型: {item_name}")
                    except Exception as e:
                        print(f"⚠️ 創建套票記錄時出錯: {str(e)}")
                        # 不影響主流程，繼續處理
                    """
                    # END DISABLED: 创建套票代码已被屏蔽
                    
                    success_count += 1
                    batch_count += 1
                    
                    # 批量提交：每處理batch_size條記錄就提交一次
                    if batch_count >= batch_size:
                        conn.commit()
                        batch_count = 0
                        print(f"✅ 批量提交完成: 已處理 {success_count + error_count} 條記錄，成功 {success_count} 條，失敗 {error_count} 條")
                    
                    # 項目流程完成，進入下一行
                    continue
                except Exception as e:
                    errors.append({'row': row_num, 'bill_number': '', 'message': f'處理錯誤: {str(e)}'})
                    error_count += 1
                    continue
            if len(row) < 4:  # 至少需要基本欄位
                continue
            
            total_count += 1
            
            try:
                # 根據您提供的格式解析CSV欄位
                # 格式：單據日期,單據編號,相關發票,單據類型,付款分店,會員編號,會員名稱,項目總額,購買儲值,轉套票,應付金額,付款方式,付款金額,手續費
                
                bill_date = row[0].strip() if len(row) > 0 else ''
                bill_number = row[1].strip() if len(row) > 1 else ''
                related_invoice = row[2].strip() if len(row) > 2 else ''
                document_type = row[3].strip() if len(row) > 3 else ''
                store_name = row[4].strip() if len(row) > 4 else ''
                member_id = row[5].strip() if len(row) > 5 else ''
                member_name = row[6].strip() if len(row) > 6 else ''
                item_total = row[7].strip() if len(row) > 7 else '0'
                stored_value = row[8].strip() if len(row) > 8 else '0'
                package_transfer = row[9].strip() if len(row) > 9 else '0'
                payable_amount = row[10].strip() if len(row) > 10 else '0'
                payment_method = row[11].strip() if len(row) > 11 else ''
                payment_amount = row[12].strip() if len(row) > 12 else '0'
                handling_fee = row[13].strip() if len(row) > 13 else '0'
                total_discount_val = row[14].strip() if len(row) > 14 else '0'
                
                # 驗證必填欄位
                if not bill_number:
                    errors.append({
                        'row': row_num,
                        'bill_number': bill_number,
                        'message': '單據編號不能為空'
                    })
                    error_count += 1
                    continue
                
                if not bill_date:
                    errors.append({
                        'row': row_num,
                        'bill_number': bill_number,
                        'message': '單據日期不能為空'
                    })
                    error_count += 1
                    continue
                
                # 允許同一CSV內相同單據編號；改為合併付款/項目
                csv_bill_numbers.add(bill_number)
                
                # 檢查數據庫中是否已存在該單據編號
                cursor.execute('SELECT id, payments_data, total_amount, total_discount FROM billing WHERE bill_number = ?', (bill_number,))
                existing_bill = cursor.fetchone()
                existing_bill_id = existing_bill[0] if existing_bill else None
                existing_payments_data = existing_bill[1] if existing_bill else None
                existing_total_amount = existing_bill[2] if existing_bill else 0.0
                existing_total_discount = existing_bill[3] if existing_bill and len(existing_bill) > 3 else 0.0
                
                # 獲取分店ID
                store_id = None
                if store_name:
                    cursor.execute('SELECT id FROM stores WHERE store_name = ?', (store_name,))
                    store_result = cursor.fetchone()
                    if store_result:
                        store_id = store_result[0]
                    else:
                        # 如果找不到分店，使用用戶的分店
                        store_id = user_store_id
                
                # 如果沒有分店ID，使用用戶的分店
                if not store_id:
                    store_id = user_store_id
                
                # 處理日期格式：統一標準化，失敗則記錄錯誤
                bill_date_norm = normalize_date(bill_date)
                if not bill_date_norm:
                    errors.append({
                        'row': row_num,
                        'bill_number': bill_number,
                        'message': '單據日期解析失敗'
                    })
                    error_count += 1
                    continue
                
                # 轉換數值
                try:
                    item_total = float(item_total) if item_total else 0.0
                    stored_value = float(stored_value) if stored_value else 0.0
                    package_transfer = float(package_transfer) if package_transfer else 0.0
                    payable_amount = float(payable_amount) if payable_amount else 0.0
                    payment_amount = float(payment_amount) if payment_amount else 0.0
                    handling_fee = float(handling_fee) if handling_fee else 0.0
                    # 總折扣應該總是正數，如果是負數則取絕對值
                    total_discount_float = abs(float(total_discount_val)) if total_discount_val else 0.0
                except ValueError:
                    errors.append({
                        'row': row_num,
                        'bill_number': bill_number,
                        'message': '數值格式錯誤'
                    })
                    error_count += 1
                    continue
                
                # 在處理前先標準化姓名空白與不可見字符
                if member_name:
                    member_name = member_name.replace('\u3000', ' ').replace('\xa0', ' ').replace('\u200b', '').replace('\u200c', '').replace('\u200d', '')
                    member_name = re.sub(r'\s+', ' ', member_name).strip()

                # 識別姓名語言並分別存儲
                customer_name_zh = None
                name_en = None
                
                if member_name:
                    # 分離英文和中文姓名
                    # 格式通常是：英文姓名 中文姓名 或 中文姓名 英文姓名
                    # 例如：HO SHUK HAN 何淑嫻, 張佩卿 CHEUNG PUI HING FREDA
                    
                    # 找到第一個中文字符的位置
                    chinese_start = -1
                    for i, char in enumerate(member_name):
                        if '\u4e00' <= char <= '\u9fff':
                            chinese_start = i
                            break
                    
                    if chinese_start > 0:
                        # 有英文和中文部分
                        english_part = member_name[:chinese_start].strip()
                        chinese_part = member_name[chinese_start:].strip()
                        
                        # 进一步处理：如果中文部分后面还有英文，需要分离
                        # 例如：張佩卿 CHEUNG PUI HING FREDA
                        chinese_end = -1
                        for i, char in enumerate(chinese_part):
                            if '\u4e00' <= char <= '\u9fff':
                                chinese_end = i
                            else:
                                break
                        
                        if chinese_end >= 0:
                            # 中文部分后面还有英文
                            pure_chinese = chinese_part[:chinese_end + 1].strip()
                            extra_english = chinese_part[chinese_end + 1:].strip()
                            
                            if english_part:
                                name_en = english_part
                            if extra_english:
                                name_en = (name_en + ' ' + extra_english).strip() if name_en else extra_english
                            if pure_chinese:
                                customer_name_zh = pure_chinese
                        else:
                            # 标准格式：英文在前，中文在后
                            if english_part:
                                name_en = english_part
                            if chinese_part:
                                customer_name_zh = chinese_part
                    elif chinese_start == 0:
                        # 中文开头，检查后面是否有英文
                        chinese_end = -1
                        for i, char in enumerate(member_name):
                            if '\u4e00' <= char <= '\u9fff':
                                chinese_end = i
                            else:
                                break
                        
                        if chinese_end >= 0 and chinese_end < len(member_name) - 1:
                            # 中文后面有英文
                            chinese_part = member_name[:chinese_end + 1].strip()
                            english_part = member_name[chinese_end + 1:].strip()
                            
                            if chinese_part:
                                customer_name_zh = chinese_part
                            if english_part:
                                name_en = english_part
                        else:
                            # 只有中文部分
                            customer_name_zh = member_name.strip()
                    else:
                        # 只有英文部分
                        name_en = member_name.strip()

                # NOT NULL 安全：若無中文姓名，回退以英文姓名或原字串填入 customer_name
                customer_name_final = customer_name_zh if customer_name_zh else (name_en if name_en else (member_name if member_name else ''))
                
                # 創建付款數據
                payments_data = []
                if payment_method and payment_amount > 0:
                    # 獲取付款方式ID（使用緩存）
                    payment_method_id = payment_method_cache.get(payment_method, 1)  # 默認為現金
                    
                    payments_data.append({
                        'method': str(payment_method_id),
                        'amount': payment_amount
                    })
                
                now = datetime.now()
                
                if existing_bill_id:
                    # 如果發票已存在，合併付款數據（即使付款方式為空或金額為0）
                    # 獲取付款方式ID（如果為空則默認為現金）
                    payment_method_id = 1  # 默認為現金
                    if payment_method:
                        # 使用緩存查找付款方式ID
                        payment_method_id = payment_method_cache.get(payment_method, 1)
                    
                    # 解析現有的payments_data
                    existing_payments = []
                    if existing_payments_data:
                        try:
                            existing_payments = json.loads(existing_payments_data)
                        except json.JSONDecodeError:
                            existing_payments = []
                    
                    # 只有當付款方式和金額都有意義時才添加付款記錄
                    if payment_method or payment_amount > 0:
                        new_payment = {
                            'method': str(payment_method_id),
                            'amount': payment_amount
                        }
                        # 檢查是否已存在相同的付款記錄（避免重複）
                        payment_exists = False
                        for existing_payment in existing_payments:
                            if (existing_payment.get('method') == new_payment['method'] and 
                                abs(float(existing_payment.get('amount', 0)) - float(new_payment['amount'])) < 0.01):
                                payment_exists = True
                                break
                        
                        if not payment_exists:
                            existing_payments.append(new_payment)
                    
                    # 更新發票的payments_data和payment_method
                    updated_payments_data = json.dumps(existing_payments)
                    # 生成付款方式列表並去重（使用緩存）
                    payment_methods_set = set()  # 使用set去重
                    for payment in existing_payments:
                        # 從緩存獲取付款方式名稱
                        method_id = payment.get('method')
                        # 反向查找付款方式名稱
                        method_name = None
                        for name, cached_id in payment_method_cache.items():
                            if str(cached_id) == str(method_id):
                                method_name = name
                                break
                        if not method_name:
                            method_name = f"方式{method_id}"
                        payment_methods_set.add(method_name)  # 使用set自動去重
                    
                    # 轉換為列表並保持順序
                    payment_methods_list = list(payment_methods_set)
                    updated_payment_method = ', '.join(payment_methods_list) if payment_methods_list else ''
                    
                    # ✅ 計算所有付款記錄的總和，判斷是否已付款
                    total_paid_sum = sum(float(p.get('amount', 0)) for p in existing_payments)
                    # ✅ 獲取應付金額：優先使用已存在的total_amount（第一次創建時的值），不應該被後續行覆蓋
                    # 如果已存在的total_amount為0或空，才使用當前行的payable_amount（但這種情況應該很少見）
                    final_payable_amount = existing_total_amount if existing_total_amount > 0 else payable_amount
                    
                    # ✅ 重要：確保total_amount不被覆蓋，始終使用第一次創建時的值
                    # 如果已存在的total_amount為0，才更新為當前行的payable_amount
                    final_total_amount = existing_total_amount if existing_total_amount > 0 else payable_amount
                    
                    # 如果付款總和 >= 應付金額，設置狀態為已付款
                    updated_status = '已付款' if total_paid_sum >= final_payable_amount and final_payable_amount > 0 else '待付款'
                    
                    # 如果CSV中有總折扣值，使用新值，否則保留原值
                    final_total_discount = total_discount_float if total_discount_float > 0 else existing_total_discount
                    
                    # ✅ 保留現有的total_amount和items_data，不覆蓋項目信息，但更新狀態和付款數據
                    # 如果total_amount為0，才更新它（這種情況應該很少見）
                    if existing_total_amount > 0:
                        # total_amount已存在，不更新它
                        cursor.execute('''
                            UPDATE billing SET 
                                payments_data = ?,
                                payment_method = ?,
                                total_discount = ?,
                                status = ?,
                                updated_at = ?,
                                bill_date = ?
                            WHERE id = ?
                        ''', (updated_payments_data, updated_payment_method, final_total_discount, updated_status, now, bill_date_norm, existing_bill_id))
                    else:
                        # total_amount為0，更新它（但這種情況應該很少見）
                        cursor.execute('''
                            UPDATE billing SET 
                                payments_data = ?,
                                payment_method = ?,
                                total_amount = ?,
                                total_discount = ?,
                                status = ?,
                                updated_at = ?,
                                bill_date = ?
                            WHERE id = ?
                        ''', (updated_payments_data, updated_payment_method, final_total_amount, final_total_discount, updated_status, now, bill_date_norm, existing_bill_id))
                    # 嘗試補全電話與身份證（使用緩存）
                    try:
                        auto_phone, auto_id = get_member_contact_optimized(member_contact_cache, member_id, customer_name_zh, name_en)
                        if auto_phone or auto_id:
                            cursor.execute('''
                                UPDATE billing
                                SET customer_phone = COALESCE(NULLIF(customer_phone, ''), ?),
                                    id_number = COALESCE(NULLIF(id_number, ''), ?)
                                WHERE id = ?
                            ''', (auto_phone or '', auto_id or '', existing_bill_id))
                    except Exception:
                        pass
                    
                    success_count += 1
                else:
                    # 插入新的發票記錄（使用緩存）
                    auto_phone, auto_id = get_member_contact_optimized(member_contact_cache, member_id, customer_name_zh, name_en)
                    cursor.execute('''
                        INSERT INTO billing (
                            bill_number, member_id, customer_name, name_en,
                            bill_date, store_id, status, created_at, updated_at,
                            total_amount, service_price, payment_method, notes,
                            payments_data, items_data, total_discount,
                            customer_phone, id_number
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        bill_number,
                        member_id if member_id else None,
                        customer_name_final,
                        name_en,
                        bill_date_norm,
                        store_id,
                        '已付款' if payment_amount >= payable_amount else '待付款',
                        now,
                        now,
                        payable_amount,
                        item_total,
                        payment_method,
                        f'從CSV匯入 - 原始付款方式: {payment_method}',
                        json.dumps(payments_data) if payments_data else None,
                        json.dumps([]),
                        total_discount_float,
                        auto_phone or '',
                        auto_id or ''
                    ))
                    
                    success_count += 1
                
                # 批量提交：每處理batch_size條記錄就提交一次
                batch_count += 1
                if batch_count >= batch_size:
                    conn.commit()
                    batch_count = 0
                    # 只在每500条或最后一批时输出批量提交信息
                    if (success_count + error_count) % 500 == 0 or processed_count >= total_rows_estimate:
                        print(f"✅ 批量提交: 已處理 {success_count + error_count} 條記錄，成功 {success_count} 條，失敗 {error_count} 條")
                
            except Exception as e:
                errors.append({
                    'row': row_num,
                    'bill_number': bill_number if 'bill_number' in locals() else '未知',
                    'message': f'處理錯誤: {str(e)}'
                })
                error_count += 1
                continue
        
        # 最終提交剩餘的批次
        if batch_count > 0:
            try:
                conn.commit()
                print(f"🎉 最終提交完成!")
            except Exception as commit_err:
                print(f"⚠️ 最終提交失敗: {commit_err}")
                conn.rollback()
        
        # 計算總耗時和性能統計
        total_time = time.time() - start_time
        avg_speed = processed_count / total_time if total_time > 0 else 0
        
        print(f"📊 導入完成統計:")
        print(f"  - 總共處理: {processed_count} 行")
        print(f"  - 成功: {success_count} 條")
        print(f"  - 失敗: {error_count} 條")
        print(f"  - 總耗時: {total_time:.2f} 秒")
        print(f"  - 平均速度: {avg_speed:.1f} 行/秒")
        
        # 記錄操作
        try:
            log_operation(user_id, 'import', 'billing', f'匯入發票資料: 成功{success_count}筆, 失敗{error_count}筆')
        except Exception:
            pass  # 記錄失敗不影響返回結果
        
        # 即使有錯誤，只要成功處理了部分數據，也返回成功（但標記有錯誤）
        is_success = success_count > 0 or error_count == 0
        
        return jsonify({
            'success': is_success,
            'message': f'匯入完成: 成功 {success_count} 條，失敗 {error_count} 條' if is_success else f'匯入失敗: 所有 {error_count} 條記錄都失敗',
            'success_count': success_count,
            'error_count': error_count,
            'total_count': processed_count,
            'total_time': round(total_time, 2),
            'avg_speed': round(avg_speed, 1),
            'errors': errors[:50]  # 返回前50個錯誤（增加錯誤信息）
        })
        
    except Exception as e:
        import traceback
        error_traceback = traceback.format_exc()
        print(f"❌ 匯入發票資料時發生嚴重錯誤: {e}")
        print(f"❌ 錯誤詳情:\n{error_traceback}")
        
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        
        # 即使發生錯誤，也嘗試返回已處理的數據
        if 'success_count' in locals() and success_count > 0:
            try:
                if 'batch_count' in locals() and batch_count > 0:
                    conn.commit()
            except Exception:
                pass
            return jsonify({
                'success': True,
                'message': f'部分導入完成（發生錯誤但已處理部分數據）',
                'success_count': success_count,
                'error_count': error_count + 1,  # 加上這個嚴重錯誤
                'total_count': processed_count if 'processed_count' in locals() else 0,
                'errors': (errors[:50] if 'errors' in locals() else []) + [{'row': '系統', 'message': f'嚴重錯誤: {str(e)}'}]
            })
        
        return jsonify({
            'success': False, 
            'error': f'匯入失敗: {str(e)}',
            'error_count': error_count if 'error_count' in locals() else 0,
            'success_count': success_count if 'success_count' in locals() else 0
        }), 500
        
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass

@app.route('/api/billing/delete_all', methods=['DELETE'])
@login_required
def api_delete_all_billing():
    """API：刪除所有發票記錄"""
    try:
        # 檢查用戶權限
        user_id = session.get('user_id')
        if not is_super_admin(user_id):
            return jsonify({'success': False, 'error': '權限不足，需要超級管理員權限'}), 403
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=30)
        cursor = conn.cursor()
        
        # 獲取刪除前的記錄數量
        cursor.execute('SELECT COUNT(*) FROM billing')
        total_count = cursor.fetchone()[0]
        
        if total_count == 0:
            return jsonify({'success': False, 'error': '沒有發票記錄可刪除'}), 400
        
        # 刪除所有發票記錄
        cursor.execute('DELETE FROM billing')
        deleted_count = cursor.rowcount
        
        # 提交事務
        conn.commit()
        conn.close()
        
        # 記錄操作日誌
        log_operation(user_id, 'delete_all', 'billing', f'刪除所有發票記錄，共 {deleted_count} 條')
        
        return jsonify({
            'success': True,
            'message': f'成功刪除所有發票記錄，共 {deleted_count} 條',
            'deleted_count': deleted_count
        })
        
    except Exception as e:
        print(f"刪除所有發票時發生錯誤: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': f'刪除失敗: {str(e)}'}), 500

@app.route('/api/billing/export')
@login_required
def export_billing_xlsx():
    """匯出發票資料為Excel檔案"""
    try:
        if 'user_id' not in session:
            return jsonify({'success': False, 'error': '未登入'}), 401
        
        # 記錄匯出操作
        log_operation(session['user_id'], 'export', 'billing', '匯出發票資料')
        
        # 取得查詢參數
        store = request.args.get('store')
        status = request.args.get('status')
        name = request.args.get('name')
        phone = request.args.get('phone')
        member_id = request.args.get('member_id')
        id_number = request.args.get('id_number')
        date = request.args.get('date')
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=20)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 檢查用戶權限和商店過濾
        user_id = session.get('user_id')
        if not user_id:
            return jsonify({'success': False, 'error': '未登入'}), 401
        
        # 檢查是否為超級管理員
        is_admin = is_super_admin(user_id)
        user_store_id = None if is_admin else get_user_store_id(user_id)
        
        # 構建查詢，取得基本發票資料
        sql = '''
            SELECT 
                b.id,
                b.bill_number,
                b.bill_date,
                s.store_name,
                b.staff_name as responsible_staff,
                b.salesperson_name as salesperson,
                b.member_id,
                b.customer_phone,
                b.customer_name,
                b.name_en,
                b.id_number,
                b.service_name,
                b.service_price,
                b.due_date,
                b.total_amount,
                b.status,
                b.payment_method,
                b.items_data,
                b.payments_data
            FROM billing b
            LEFT JOIN stores s ON b.store_id = s.id
            WHERE 1=1
        '''
        params = []
        
        # 如果不是超級管理員，添加商店過濾
        if not is_admin and user_store_id:
            sql += " AND b.store_id = ?"
            params.append(user_store_id)
        
        if store:
            sql += " AND s.store_name = ?"
            params.append(store)
        if status:
            sql += " AND b.status = ?"
            params.append(status)
        if name:
            sql += " AND (b.customer_name LIKE ? OR b.name_en LIKE ?)"
            params.extend([f"%{name}%", f"%{name}%"])
        if phone:
            sql += " AND b.customer_phone LIKE ?"
            params.append(f"%{phone}%")
        if member_id:
            sql += " AND b.member_id LIKE ?"
            params.append(f"%{member_id}%")
        if id_number:
            sql += " AND b.id_number LIKE ?"
            params.append(f"%{id_number}%")
        if date:
            sql += " AND b.bill_date = ?"
            params.append(date)
        
        sql += " ORDER BY b.bill_date DESC, b.created_at DESC"
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        
        # 取得分店名稱用於檔案名
        store_name = '全部'
        if store:
            store_name = store
        
        # 先取得所有付款方式資料，用於代碼轉換和手续费計算
        payment_methods_map = {}
        payment_methods_fee_map = {}
        try:
            cursor.execute('SELECT id, payment_method_name, processing_fee FROM payment_methods WHERE status = "啟用"')
            payment_methods = cursor.fetchall()
            for method in payment_methods:
                payment_methods_map[str(method['id'])] = method['payment_method_name']
                payment_methods_fee_map[str(method['id'])] = float(method['processing_fee'] or 0) or 0
        except:
            pass
        
        conn.close()
        
        # 安全轉換數值函數
        def safe_float(value, default=0):
            if value is None or value == '':
                return default
            try:
                result = float(value)
                return result if not (result != result) else default  # 檢查NaN
            except (ValueError, TypeError):
                return default
        
        # 準備匯出資料
        export_data = []
        
        for row in rows:
            bill_data = dict(row)
            
            # 解析項目明細資料
            items = []
            if bill_data.get('items_data'):
                try:
                    parsed_items = json.loads(bill_data['items_data'])
                    if isinstance(parsed_items, list):
                        items = parsed_items
                except:
                    pass
            
            # 如果沒有項目明細但有服務資料，創建一個項目
            if not items and bill_data.get('service_name'):
                items = [{
                    'category': '頭單',
                    'name': bill_data['service_name'],
                    'price': safe_float(bill_data.get('service_price', 0)),
                    'qty': 1,
                    'expiry': bill_data.get('due_date', ''),
                    'discount': 0,
                    'pay': 0,
                    'transfer': 0
                }]
            
            # 解析付款資料
            payments = []
            if bill_data.get('payments_data'):
                try:
                    parsed_payments = json.loads(bill_data['payments_data'])
                    if isinstance(parsed_payments, list):
                        payments = parsed_payments
                except:
                    pass
            
            # 如果沒有付款資料但有付款方式，創建一個付款記錄
            if not payments and bill_data.get('payment_method'):
                payments = [{
                    'method': bill_data['payment_method'],
                    'amount': safe_float(bill_data.get('total_amount', 0))
                }]
            
            # 計算此單欠款
            total_subtotal = 0
            for item in items:
                # 優先使用amount字段（總金額），如果沒有則使用price * qty計算
                if 'amount' in item and item.get('amount') is not None:
                    amount = safe_float(item.get('amount', 0))
                else:
                    # 兼容舊數據：使用price * qty計算
                    amount = safe_float(item.get('price', 0)) * safe_float(item.get('qty', 1), 1)
                discount = safe_float(item.get('discount', 0))
                pay = safe_float(item.get('pay', 0))
                transfer = safe_float(item.get('transfer', 0))
                subtotal = amount - discount - pay - transfer
                total_subtotal += subtotal
            
            total_paid = sum(safe_float(payment.get('amount', 0)) for payment in payments)
            outstanding_amount = total_subtotal - total_paid
            
            # 準備付款方式字串（用於顯示）
            payment_method_str = ''
            payment_amount_total = 0
            if payments:
                payment_methods = []
                for payment in payments:
                    method = payment.get('method', '')
                    amount = safe_float(payment.get('amount', 0))
                    if method and amount > 0:
                        # 將付款方式代碼轉換為名稱
                        method_name = payment_methods_map.get(str(method), method)
                        payment_methods.append(f"{method_name}: ${amount:,.2f}")
                        payment_amount_total += amount
                payment_method_str = '; '.join(payment_methods)
            
            # 為每個項目和付款方式的組合創建一行記錄
            if items:
                for item in items:
                    # 安全轉換數值
                    # 優先使用amount字段（總金額），如果沒有則使用price * qty計算
                    if 'amount' in item and item.get('amount') is not None:
                        amount = safe_float(item.get('amount', 0))
                    else:
                        # 兼容舊數據：使用price * qty計算
                        amount = safe_float(item.get('price', 0)) * safe_float(item.get('qty', 1), 1)
                    discount = safe_float(item.get('discount', 0))
                    pay = safe_float(item.get('pay', 0))
                    transfer = safe_float(item.get('transfer', 0))
                    item_subtotal = amount - discount - pay - transfer
                    
                    # 如果沒有付款記錄，創建一個"未付款"記錄
                    if not payments and total_subtotal > 0:
                        payments = [{'method': '未付款', 'amount': 0}]
                    
                    # 為每個付款方式創建一行
                    if payments:
                        for payment in payments:
                            payment_method = payment.get('method', '未付款')
                            payment_amount = safe_float(payment.get('amount', 0))
                            
                            # 計算此付款方式在此明細項中的金額（按比例分配）
                            item_payment_amount = 0
                            if total_subtotal > 0 and total_paid > 0:
                                # 按比例分配
                                item_payment_amount = (item_subtotal / total_subtotal) * payment_amount
                            elif total_paid > 0:
                                # 如果應付為0但已付款（套票消費），平均分配
                                item_payment_amount = payment_amount / len(items)
                            
                            # 將付款方式代碼轉換為名稱，並獲取手续费率
                            method_name = payment_methods_map.get(str(payment_method), payment_method)
                            processing_fee_rate = payment_methods_fee_map.get(str(payment_method), 0)
                            # 計算手续费：付款金額 * 手续费百分比 / 100
                            processing_fee = (item_payment_amount * processing_fee_rate) / 100
                            
                            export_data.append({
                                'bill_number': bill_data['bill_number'],
                                'bill_date': bill_data['bill_date'],
                                'store_name': bill_data['store_name'],
                                'responsible_staff': bill_data['responsible_staff'],
                                'salesperson': bill_data['salesperson'],
                                'member_id': bill_data['member_id'],
                                'customer_phone': bill_data['customer_phone'],
                                'customer_name': bill_data['customer_name'],
                                'name_en': bill_data['name_en'],
                                'item_category': item.get('category', ''),
                                'item_name': item.get('name', ''),
                                'expiry_date': item.get('expiry', ''),
                                'quantity': safe_float(item.get('qty', 1), 1),
                                'unit_price': safe_float(item.get('price', 0)),
                                'amount': amount,
                                'total_discount': discount,
                                'payable': pay,
                                'transfer_package': transfer,
                                'subtotal': item_subtotal,
                                'payment_method': method_name,
                                'payment_amount': item_payment_amount,
                                'processing_fee': processing_fee,
                                'outstanding_amount': outstanding_amount,
                                'status': bill_data.get('status', '')
                            })
                    else:
                        # 如果沒有付款記錄，創建一行未付款記錄
                        export_data.append({
                            'bill_number': bill_data['bill_number'],
                            'bill_date': bill_data['bill_date'],
                            'store_name': bill_data['store_name'],
                            'responsible_staff': bill_data['responsible_staff'],
                            'salesperson': bill_data['salesperson'],
                            'member_id': bill_data['member_id'],
                            'customer_phone': bill_data['customer_phone'],
                            'customer_name': bill_data['customer_name'],
                            'name_en': bill_data['name_en'],
                            'item_category': item.get('category', ''),
                            'item_name': item.get('name', ''),
                            'expiry_date': item.get('expiry', ''),
                            'quantity': safe_float(item.get('qty', 1), 1),
                            'unit_price': safe_float(item.get('price', 0)),
                            'amount': amount,
                            'total_discount': discount,
                            'payable': pay,
                            'transfer_package': transfer,
                            'subtotal': item_subtotal,
                            'payment_method': '未付款',
                            'payment_amount': 0,
                            'processing_fee': 0,
                            'outstanding_amount': outstanding_amount,
                            'status': bill_data.get('status', '')
                        })
            else:
                # 計算總手续费（如果有付款方式）
                total_processing_fee = 0
                if payments:
                    for payment in payments:
                        payment_method = payment.get('method', '')
                        payment_amount = safe_float(payment.get('amount', 0))
                        if payment_method and payment_amount > 0:
                            processing_fee_rate = payment_methods_fee_map.get(str(payment_method), 0)
                            total_processing_fee += (payment_amount * processing_fee_rate) / 100
                
                # 如果沒有項目資料，創建一行基本記錄
                export_data.append({
                    'bill_number': bill_data['bill_number'],
                    'bill_date': bill_data['bill_date'],
                    'store_name': bill_data['store_name'],
                    'responsible_staff': bill_data['responsible_staff'],
                    'salesperson': bill_data['salesperson'],
                    'member_id': bill_data['member_id'],
                    'customer_phone': bill_data['customer_phone'],
                    'customer_name': bill_data['customer_name'],
                    'name_en': bill_data['name_en'],
                    'item_category': '',
                    'item_name': '',
                    'expiry_date': '',
                    'quantity': 0,
                    'unit_price': 0,
                    'amount': 0,
                    'total_discount': 0,
                    'payable': 0,
                    'transfer_package': 0,
                    'subtotal': 0,
                    'payment_method': payment_method_str,
                    'payment_amount': payment_amount_total,
                    'processing_fee': total_processing_fee,
                    'outstanding_amount': outstanding_amount,
                    'status': bill_data.get('status', '')
                })
        
        if not export_data:
            return jsonify({'success': False, 'error': '沒有資料可匯出'}), 400
        
        # 轉成 DataFrame
        df = pd.DataFrame(export_data)
        
        # 按照要求的欄位順序重新排列
        column_order = [
            'bill_number', 'bill_date', 'store_name', 'responsible_staff', 'salesperson',
            'member_id', 'customer_phone', 'customer_name', 'name_en',
            'item_category', 'item_name', 'expiry_date', 'quantity', 'unit_price',
            'amount', 'total_discount', 'payable', 'transfer_package', 'subtotal',
            'payment_method', 'payment_amount', 'processing_fee', 'outstanding_amount', 'status'
        ]
        
        # 確保所有欄位都存在
        for col in column_order:
            if col not in df.columns:
                df[col] = ''
        
        # 重新排列欄位順序
        df = df[column_order]
        
        # 欄位標題（顯示名稱）
        column_names = [
            '發票編號', '開單日期', '分店', '負責員工', '銷售員',
            '會員編號', '電話', '姓名(中文)', '姓名(英文)',
            '類別', '項目名稱', '到期日', '數量／值', '單價',
            '金額', '總折扣', '應付', '轉套票', '小計',
            '付款方式', '付款金額', '手續費', '此單欠款', '狀態'
        ]
        
        df.columns = column_names
        
        # 安全轉換數值函數
        def safe_format_money(value):
            if value is None or value == '':
                return "$0.00"
            try:
                num_value = float(value)
                if num_value != num_value:  # 檢查NaN
                    return "$0.00"
                return f"${num_value:,.2f}"
            except (ValueError, TypeError):
                return "$0.00"
        
        # 格式化金額欄位
        money_columns = ['單價', '金額', '總折扣', '應付', '轉套票', '小計', '付款金額', '手續費', '此單欠款']
        for col in money_columns:
            if col in df.columns:
                df[col] = df[col].apply(safe_format_money)
        
        # 安全轉換數量函數
        def safe_format_qty(value):
            if value is None or value == '':
                return "1"
            try:
                num_value = float(value)
                if num_value != num_value:  # 檢查NaN
                    return "1"
                return f"{num_value:.0f}"
            except (ValueError, TypeError):
                return "1"
        
        # 格式化數量欄位
        if '數量／值' in df.columns:
            df['數量／值'] = df['數量／值'].apply(safe_format_qty)
        
        # 產生 Excel 檔案
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='發票列表', index=False)
            
            # 取得工作表並調整欄寬
            worksheet = writer.sheets['發票列表']
            for column in worksheet.columns:
                max_length = 0
                column_letter = column[0].column_letter
                for cell in column:
                    try:
                        if len(str(cell.value)) > max_length:
                            max_length = len(str(cell.value))
                    except:
                        pass
                adjusted_width = min(max_length + 2, 50)
                worksheet.column_dimensions[column_letter].width = adjusted_width
        
        output.seek(0)
        
        # 生成檔案名稱（清理 store_name 防止頭注入或奇異字元）
        now = datetime.now()
        timestamp = now.strftime('%Y%m%d%H%M%S')
        filename = f"發票列表_{timestamp}_{sanitize_filename(store_name)}.xlsx"
        
        return send_file(
            output,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=filename
        )
        
    except Exception as e:
        print(f"匯出發票資料時發生錯誤: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

def get_sales_report_data(
    start_date: str = None,
    end_date: str = None,
    store_name: str = None,
    salesperson_keyword: str = None
):
    """取得銷售報表資料與統計"""
    conn = sqlite3.connect(DATABASE_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    sql = '''
        SELECT 
            b.id,
            b.bill_number,
            b.bill_date,
            b.store_id,
            b.salesperson_id,
            b.salesperson_name,
            b.consultant_id,
            b.consultant_name,
            b.referrer,
            b.items_data,
            b.payments_data,
            b.service_name,
            b.service_price,
            b.total_discount,
            b.category,
            COALESCE(s.store_name, b.store_id) AS store_name,
            st.staff_code,
            st.name_zh,
            st.name_en,
            consult_staff.staff_code AS consult_staff_code,
            consult_staff.name_zh AS consult_name_zh,
            consult_staff.name_en AS consult_name_en
        FROM billing b
        LEFT JOIN stores s ON CAST(b.store_id AS TEXT) = CAST(s.id AS TEXT)
        LEFT JOIN staff st ON b.salesperson_id = st.id
        LEFT JOIN staff consult_staff ON b.consultant_id = consult_staff.id
        WHERE 1=1
    '''
    params = []

    if start_date:
        sql += ' AND b.bill_date >= ?'
        params.append(start_date)
    if end_date:
        sql += ' AND b.bill_date <= ?'
        params.append(end_date)
    if store_name:
        sql += ' AND s.store_name = ?'
        params.append(store_name)
    if salesperson_keyword:
        keyword = f'%{salesperson_keyword}%'
        # 搜索条件：支持搜索salesperson_name、staff_code、name_zh、name_en
        # 同时搜索items_data中的销售员信息（JSON格式）
        sql += ''' AND (
            b.salesperson_name LIKE ? 
            OR CAST(b.salesperson_id AS TEXT) LIKE ? 
            OR st.staff_code LIKE ?
            OR st.name_zh LIKE ?
            OR st.name_en LIKE ?
            OR b.items_data LIKE ?
        )'''
        # items_data中可能包含 "salesperson_name" 或 "salesperson_id" 字段
        items_data_keyword = f'%"salesperson_name"%{salesperson_keyword}%'
        params.extend([keyword, keyword, keyword, keyword, keyword, items_data_keyword])

    sql += ' ORDER BY b.bill_date DESC, b.created_at DESC, b.id DESC'

    cursor.execute(sql, params)
    rows = cursor.fetchall()

    report_rows = []
    total_payment = 0.0
    total_performance = 0.0

    for row in rows:
        bill = dict(row)
        items = []
        payments = []

        if bill.get('items_data'):
            try:
                parsed_items = json.loads(bill['items_data'])
                if isinstance(parsed_items, list):
                    items = parsed_items
            except Exception as parse_err:
                print(f"解析項目資料失敗: {parse_err}")

        # 解析payments_data以获取入帳類別
        if bill.get('payments_data'):
            try:
                parsed_payments = json.loads(bill['payments_data'])
                if isinstance(parsed_payments, list):
                    payments = parsed_payments
            except Exception as parse_err:
                print(f"解析付款資料失敗: {parse_err}")

        if not items and bill.get('service_name'):
            price = safe_float(bill.get('service_price', 0))
            discount = safe_float(bill.get('total_discount', 0))
            subtotal = max(price - discount, 0)
            items = [{
                'category': bill.get('category') or '',
                'name': bill.get('service_name'),
                'qty': 1,
                'amount': price,
                'discount': discount,
                'pay': 0,
                'transfer': 0,
                'subtotal': subtotal,
            }]

        if not items:
            continue

        for item_index, item in enumerate(items):
            item_name = item.get('name')
            if not item_name:
                continue

            amount = safe_float(item.get('amount', 0))
            discount = safe_float(item.get('discount', 0))
            pay = safe_float(item.get('pay', 0))
            transfer = safe_float(item.get('transfer', 0))
            subtotal = item.get('subtotal')
            subtotal_value = safe_float(
                subtotal if subtotal is not None else amount - discount - pay - transfer
            )
            ratio_raw = (
                item.get('ratio')
                or item.get('performance_ratio')
                or item.get('ratio_percentage')
                or item.get('ratio_percent')
            )
            ratio_value = safe_float(ratio_raw, 100.0)
            if ratio_value <= 0:
                ratio_value = 100.0

            performance_value = subtotal_value * (ratio_value / 100.0)

            # ✅ 从项目级别获取销售员信息（优先使用项目级别的销售员）
            item_salesperson_id = item.get('salesperson_id') or item.get('salespersonId') or ''
            item_salesperson_name = item.get('salesperson_name') or item.get('salespersonName') or ''
            
            # 如果项目级别有销售员信息，使用项目级别的
            if item_salesperson_id or item_salesperson_name:
                # 如果有销售员ID，尝试从staff表获取详细信息
                if item_salesperson_id:
                    try:
                        cursor.execute('SELECT staff_code, name_zh, name_en FROM staff WHERE id = ?', (item_salesperson_id,))
                        staff_row = cursor.fetchone()
                        if staff_row:
                            salesperson_code = staff_row[0] or item_salesperson_id
                            salesperson_name = staff_row[1] or staff_row[2] or item_salesperson_name or ''
                        else:
                            # 如果staff表中找不到，使用项目中的信息
                            salesperson_code = item_salesperson_id
                            salesperson_name = item_salesperson_name or ''
                    except Exception as e:
                        print(f"查询销售员信息失败: {e}")
                        salesperson_code = item_salesperson_id
                        salesperson_name = item_salesperson_name or ''
                else:
                    # 只有名称，没有ID
                    salesperson_code = ''
                    salesperson_name = item_salesperson_name
            else:
                # 如果项目级别没有销售员信息，回退到订单级别的销售员信息
                # 从staff表中获取正确的编号和名称
                salesperson_code = bill.get('staff_code') or ''
                salesperson_name = bill.get('name_zh') or bill.get('name_en') or ''
                
                # 如果没有从staff表获取到，尝试从salesperson_name中解析
                if not salesperson_code and not salesperson_name:
                    salesperson_name_raw = bill.get('salesperson_name') or ''
                    if salesperson_name_raw:
                        # 尝试分离编号和名称（格式可能是"编号 名称"）
                        parts = salesperson_name_raw.strip().split(' ', 1)
                        if len(parts) > 1:
                            salesperson_code = parts[0]
                            salesperson_name = parts[1]
                        else:
                            # 如果只有一个部分，可能是名称或编号
                            salesperson_name = salesperson_name_raw
            
            # 如果提供了销售员关键词，需要过滤结果
            if salesperson_keyword:
                keyword_lower = salesperson_keyword.lower()
                salesperson_match = (
                    (salesperson_code and keyword_lower in str(salesperson_code).lower()) or
                    (salesperson_name and keyword_lower in salesperson_name.lower())
                )
                if not salesperson_match:
                    continue  # 跳过不匹配的项目
            
            # ✅ 获取 consult 信息（项目级别，每个项目对应一个consult）
            # 从项目级别的导购员信息获取（staff_id, staff_name对应consult）
            item_consult_id = item.get('staff_id') or item.get('consultant_id') or ''
            item_consult_name = item.get('staff_name') or item.get('consultant_name') or ''
            
            consult_code = ''
            consult_name = ''
            
            if item_consult_id:
                try:
                    cursor.execute('SELECT staff_code, name_zh, name_en FROM staff WHERE id = ?', (item_consult_id,))
                    staff_row = cursor.fetchone()
                    if staff_row:
                        consult_code = staff_row[0] or item_consult_id
                        consult_name = staff_row[1] or staff_row[2] or item_consult_name or ''
                    else:
                        consult_code = item_consult_id
                        consult_name = item_consult_name or ''
                except Exception as e:
                    print(f"查询consult信息失败: {e}")
                    consult_code = item_consult_id
                    consult_name = item_consult_name or ''
            elif item_consult_name:
                consult_name = item_consult_name
            
            # ✅ 获取 source 信息（订单级别，一张单只有一个）
            item_source = bill.get('referrer') or ''
            
            # ✅ 获取入帳類別：通过item_index查找对应的payment
            entry_category = ''
            for payment in payments:
                payment_item_index = payment.get('item_index')
                # 如果payment有item_index，必须匹配；如果没有item_index，说明该payment对应整张单，所有item都可以使用
                if payment_item_index is None or payment_item_index == item_index:
                    entry_category = payment.get('entry_category', '')
                    if entry_category:  # 如果找到了非空的entry_category，就使用它
                        break  # 使用第一个匹配的payment的entry_category
            
            report_rows.append({
                'salesperson_id': salesperson_code,  # 显示员工编号
                'salesperson_name': salesperson_name,  # 显示员工姓名
                'bill_date': bill.get('bill_date') or '',
                'bill_number': bill.get('bill_number') or '',
                'document_type': '發票',
                'store_name': bill.get('store_name') or '',
                'item_category': item.get('category') or bill.get('category') or '',
                'item_code': item.get('code') or item.get('item_code') or item.get('package_code') or '',
                'item_name': item_name,
                'consult_code': consult_code,  # consult 编号
                'consult_name': consult_name,  # consult 名称
                'source': item_source,  # source（项目级别）
                'entry_category': entry_category,  # 入帳類別
                'payment_amount': subtotal_value,
                'ratio': ratio_value,
                'performance': performance_value,
            })

            total_payment += subtotal_value
            total_performance += performance_value

    conn.close()

    summary = {
        'total_payment': round(total_payment, 2),
        'total_performance': round(total_performance, 2),
        'rows': len(report_rows),
    }

    return report_rows, summary

@app.route('/api/billing/item_report/export')
@login_required
def export_item_report_xlsx():
    """匯出項目業績報表"""
    try:
        if 'user_id' not in session:
            return jsonify({'success': False, 'error': '未登入'}), 401

        log_operation(session['user_id'], 'export', 'billing', '匯出項目業績報表')

        date = request.args.get('date', '').strip()
        store = request.args.get('store', '').strip()

        conn = sqlite3.connect(DATABASE_PATH, timeout=20)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        user_id = session.get('user_id')
        is_admin = is_super_admin(user_id)
        user_store_id = None if is_admin else get_user_store_id(user_id)
        only_own, user_staff_id, _, _ = user_has_own_scope(user_id)

        sql = '''
            SELECT 
                b.id,
                b.bill_number,
                b.bill_date,
                b.store_id,
                b.staff_id,
                b.salesperson_id,
                b.salesperson_name,
                b.consultant_id,
                b.service_name,
                b.service_price,
                b.total_discount,
                b.category,
                b.items_data,
                b.payments_data,
                COALESCE(s.store_name, b.store_id) AS store_name
            FROM billing b
            LEFT JOIN stores s ON CAST(b.store_id AS TEXT) = CAST(s.id AS TEXT)
            WHERE 1=1
        '''
        params = []

        if not is_admin and user_store_id:
            cursor.execute('SELECT store_name FROM stores WHERE id=?', (user_store_id,))
            srow = cursor.fetchone()
            user_store_name = srow[0] if srow else ''
            sql += ' AND (CAST(b.store_id AS TEXT) = CAST(? AS TEXT) OR b.store_id = ? OR b.store_id IS NULL OR b.store_id = "")'
            params.extend([user_store_id, user_store_name])

        if store:
            sql += ' AND s.store_name = ?'
            params.append(store)

        if date:
            sql += ' AND b.bill_date = ?'
            params.append(date)

        if only_own and user_staff_id:
            sql += ' AND (b.staff_id = ? OR b.salesperson_id = ? OR b.consultant_id = ?)'
            params.extend([user_staff_id, user_staff_id, user_staff_id])

        sql += ' ORDER BY b.bill_date DESC, b.created_at DESC, b.id DESC'
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        conn.close()

        report_data = []

        for row in rows:
            bill_data = dict(row)
            items = []

            if bill_data.get('items_data'):
                try:
                    parsed_items = json.loads(bill_data['items_data'])
                    if isinstance(parsed_items, list):
                        items = parsed_items
                except Exception as parse_err:
                    print(f"解析項目資料失敗: {parse_err}")

            if not items and bill_data.get('service_name'):
                price = safe_float(bill_data.get('service_price', 0))
                discount = safe_float(bill_data.get('total_discount', 0))
                subtotal = max(price - discount, 0)
                items = [{
                    'category': bill_data.get('category') or '',
                    'name': bill_data.get('service_name'),
                    'qty': 1,
                    'amount': price,
                    'discount': discount,
                    'pay': 0,
                    'transfer': 0,
                    'subtotal': subtotal,
                }]

            if not items:
                continue

            for item in items:
                item_name = item.get('name')
                if not item_name:
                    continue

                qty = safe_float(item.get('qty', 1))
                amount = safe_float(item.get('amount', 0))
                discount = safe_float(item.get('discount', 0))
                pay = safe_float(item.get('pay', 0))
                transfer = safe_float(item.get('transfer', 0))
                subtotal = item.get('subtotal')
                subtotal_value = safe_float(subtotal if subtotal is not None else amount - discount - pay - transfer)

                ratio_raw = item.get('ratio') or item.get('performance_ratio') or item.get('ratio_percentage')
                ratio_value = safe_float(ratio_raw) if ratio_raw is not None else 100.0
                if ratio_value <= 0:
                    ratio_value = 100.0

                report_data.append({
                    'salesperson_id': bill_data.get('salesperson_id') or '',
                    'salesperson_name': bill_data.get('salesperson_name') or '',
                    'bill_date': bill_data.get('bill_date') or '',
                    'bill_number': bill_data.get('bill_number') or '',
                    'document_type': '發票',
                    'store_name': bill_data.get('store_name') or '',
                    'item_category': item.get('category') or bill_data.get('category') or '',
                    'item_code': item.get('code') or item.get('item_code') or item.get('package_code') or '',
                    'item_name': item_name,
                    'payment_amount': subtotal_value,
                    'ratio': ratio_value,
                    'performance': subtotal_value,
                })

        if not report_data:
            return jsonify({'success': False, 'error': '沒有資料可匯出'}), 400

        df = pd.DataFrame(report_data)

        column_order = [
            'salesperson_id',
            'salesperson_name',
            'bill_date',
            'bill_number',
            'document_type',
            'store_name',
            'item_category',
            'item_code',
            'item_name',
            'payment_amount',
            'ratio',
            'performance',
        ]

        for column in column_order:
            if column not in df.columns:
                df[column] = ''

        df = df[column_order]

        df.columns = [
            '銷售員編號',
            '銷售員名稱',
            '單據日期',
            '單據編號',
            '單據類型',
            '購買分店',
            '項目分類',
            '項目編號',
            '項目名稱',
            '付款金額',
            '比例%',
            '業績',
        ]

        numeric_columns = ['付款金額', '比例%', '業績']
        for col in numeric_columns:
            df[col] = df[col].apply(lambda x: safe_float(x))

        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='項目業績報表', index=False)
            worksheet = writer.sheets['項目業績報表']
            for column in worksheet.columns:
                max_length = 0
                column_letter = column[0].column_letter
                for cell in column:
                    try:
                        cell_value = '' if cell.value is None else str(cell.value)
                        if len(cell_value) > max_length:
                            max_length = len(cell_value)
                    except Exception:
                        pass
                adjusted_width = min(max_length + 2, 50)
                worksheet.column_dimensions[column_letter].width = adjusted_width

        output.seek(0)

        now = datetime.now()
        timestamp = now.strftime('%Y%m%d%H%M%S')
        store_name_for_file = store if store else '全部'
        filename = f"項目業績報表_{timestamp}_{sanitize_filename(store_name_for_file)}.xlsx"

        return send_file(
            output,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=filename
        )

    except Exception as e:
        print(f"匯出項目業績報表時發生錯誤: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/reports/sales')
@login_required
def api_sales_report():
    try:
        user_id = session.get('user_id')
        if not user_id or not is_super_admin(user_id):
            return jsonify({'success': False, 'error': '權限不足'}), 403

        start_date = request.args.get('start_date', '').strip()
        end_date = request.args.get('end_date', '').strip()
        store = request.args.get('store', '').strip()
        salesperson = request.args.get('salesperson', '').strip()

        if start_date and end_date and start_date > end_date:
            start_date, end_date = end_date, start_date

        data, summary = get_sales_report_data(
            start_date=start_date or None,
            end_date=end_date or None,
            store_name=store or None,
            salesperson_keyword=salesperson or None,
        )

        return jsonify({'success': True, 'data': data, 'summary': summary})
    except Exception as e:
        print(f"销售报表API错误: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/report_reports')
@login_required
def report_reports():
    """報告報表頁面"""
    return render_template('report_reports.html')

@app.route('/api/report_reports', methods=['GET', 'PUT'])
@login_required
def api_report_reports():
    """報告報表API"""
    conn = None
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=20)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        if request.method == 'GET':
            # 檢查並更新14天後的報告狀態
            cursor.execute('''
                UPDATE report_reports
                SET report_status = '報告可領取',
                    updated_at = CURRENT_TIMESTAMP
                WHERE report_status = '等待報告'
                AND date(created_at, '+14 days') <= date('now')
            ''')
            conn.commit()
            
            # 查詢報告記錄
            cursor.execute('''
                SELECT rr.*, b.customer_name, b.name_en, b.bill_date
                FROM report_reports rr
                LEFT JOIN billing b ON rr.bill_id = b.id
                ORDER BY rr.created_at DESC
            ''')
            rows = cursor.fetchall()
            data = [dict(row) for row in rows]
            return jsonify({'success': True, 'data': data})
        
        elif request.method == 'PUT':
            data = request.get_json()
            report_id = data.get('id')
            collection_status = data.get('collection_status', 0)
            remarks = data.get('remarks', '')
            
            cursor.execute('''
                UPDATE report_reports
                SET collection_status = ?,
                    remarks = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            ''', (collection_status, remarks, report_id))
            conn.commit()
            return jsonify({'success': True})
    
    except Exception as e:
        if conn:
            conn.rollback()
        print(f"報告報表API錯誤: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        if conn:
            conn.close()

@app.route('/api/reports/sales/export')
@login_required
def export_sales_report():
    user_id = session.get('user_id')
    if not user_id or not is_super_admin(user_id):
        return jsonify({'success': False, 'error': '權限不足'}), 403

    start_date = request.args.get('start_date', '').strip()
    end_date = request.args.get('end_date', '').strip()
    store = request.args.get('store', '').strip()
    salesperson = request.args.get('salesperson', '').strip()

    if start_date and end_date and start_date > end_date:
        start_date, end_date = end_date, start_date

    data, summary = get_sales_report_data(
        start_date=start_date or None,
        end_date=end_date or None,
        store_name=store or None,
        salesperson_keyword=salesperson or None,
    )

    if not data:
        return jsonify({'success': False, 'error': '沒有資料可匯出'}), 400

    df = pd.DataFrame(data)
    column_order = [
        'bill_date',
        'bill_number',
        'document_type',
        'store_name',
        'item_category',
        'item_code',
        'item_name',
        'consult_name',
        'source',
        'entry_category',
        'payment_amount',
        'ratio',
        'performance',
    ]

    for column in column_order:
        if column not in df.columns:
            df[column] = ''

    df = df[column_order]
    df.columns = [
        '單據日期',
        '單據編號',
        '單據類型',
        '購買分店',
        '項目分類',
        '項目編號',
        '項目名稱',
        'consult',
        'source',
        '入帳類別',
        '付款金額',
        '比例%',
        '業績',
    ]

    numeric_columns = ['付款金額', '比例%', '業績']
    for col in numeric_columns:
        df[col] = df[col].apply(lambda x: round(safe_float(x), 2))

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='銷售報表', index=False)
        worksheet = writer.sheets['銷售報表']

        # 加入總計列
        total_row_index = len(df) + 2
        worksheet.cell(row=total_row_index, column=9, value='總計')
        worksheet.cell(row=total_row_index, column=10, value=summary.get('total_payment', 0))
        worksheet.cell(row=total_row_index, column=12, value=summary.get('total_performance', 0))

        # 調整欄寬
        for column in worksheet.columns:
            max_length = 0
            column_letter = column[0].column_letter
            for cell in column:
                try:
                    cell_value = '' if cell.value is None else str(cell.value)
                    if len(cell_value) > max_length:
                        max_length = len(cell_value)
                except Exception:
                    pass
            adjusted_width = min(max_length + 2, 50)
            worksheet.column_dimensions[column_letter].width = adjusted_width

    output.seek(0)

    now = datetime.now()
    timestamp = now.strftime('%Y%m%d%H%M%S')
    store_name_for_file = store if store else '全部'
    filename = f"銷售報表_{timestamp}_{sanitize_filename(store_name_for_file)}.xlsx"

    return send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=filename
    )

@app.route('/api/item_search', methods=['GET'])
@login_required
def api_item_search():
    """API：搜尋項目（服務/產品/套票）"""
    try:
        keyword = request.args.get('keyword', '').strip()
        category = request.args.get('category', '').strip()
        
        if not keyword:
            return jsonify({'success': False, 'error': '請提供搜尋關鍵字'}), 400
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        results = []
        
        # 根據類別搜尋對應的資料表
        if category == '第一次' or not category:
            # 搜尋服務資料
            cursor.execute('''
                SELECT '第一次' as type, service_id as code, service_name as name, price, 
                       category as main_category, subcategory as sub_category, status
                FROM services 
                WHERE (service_id LIKE ? OR service_name LIKE ?) AND status = '啟用'
                ORDER BY service_name
                LIMIT 10
            ''', (f'%{keyword}%', f'%{keyword}%'))
            
            services = cursor.fetchall()
            for row in services:
                results.append(dict(row))
        
        elif category == '第二次' or not category:
            # 搜尋套票資料
            cursor.execute('''
                SELECT '第二次' as type, package_code as code, package_name as name, price, 
                       main_category, sub_category, status
                FROM package_data 
                WHERE (package_code LIKE ? OR package_name LIKE ?) AND status = '啟用'
                ORDER BY package_name
                LIMIT 10
            ''', (f'%{keyword}%', f'%{keyword}%'))
            
            packages = cursor.fetchall()
            for row in packages:
                results.append(dict(row))
        
        elif category == '其它' or category == '報告消費' or not category:
            # 搜尋產品資料
            cursor.execute('''
                SELECT ? as type, product_id as code, product_name as name, price, 
                       main_category, sub_category, status
                FROM products 
                WHERE (product_id LIKE ? OR product_name LIKE ?) AND status = '發售中'
                ORDER BY product_name
                LIMIT 10
            ''', (category, f'%{keyword}%', f'%{keyword}%'))
            
            products = cursor.fetchall()
            for row in products:
                results.append(dict(row))
        
        conn.close()
        
        return jsonify({'success': True, 'items': results})
        
    except Exception as e:
        import traceback
        print(f"搜尋項目時發生錯誤: {e}")
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/appointments/export')
def export_appointments_xlsx():
    log_operation(session['user_id'], 'export', 'appointment', '匯出預約資料')
    
    # 檢查用戶權限和商店過濾
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'success': False, 'error': '未登入'}), 401
    
    # 檢查是否為超級管理員
    is_admin = is_super_admin(user_id)
    user_store_id = None if is_admin else get_user_store_id(user_id)
    
    # 取得查詢參數
    date = request.args.get('date')
    store_id = request.args.get('store_id')
    status = request.args.get('status')
    customer_name = request.args.get('customer_name')
    phone = request.args.get('phone')

    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # 構建查詢，JOIN stores, rooms, staff
    sql = '''
        SELECT a.*, s.store_name, r.room_name, st.name_zh as staff_name_zh
        FROM appointments a
        LEFT JOIN stores s ON a.store_id = s.id
        LEFT JOIN rooms r ON a.room_id = r.id
        LEFT JOIN staff st ON a.staff_id = st.id
        WHERE 1=1
    '''
    params = []
    
    # 如果不是超級管理員，添加商店過濾
    if not is_admin and user_store_id:
        sql += " AND a.store_id = ?"
        params.append(user_store_id)
    
    if date:
        sql += " AND a.appointment_date = ?"
        params.append(date)
    if store_id:
        sql += " AND a.store_id = ?"
        params.append(store_id)
    if status:
        sql += " AND a.status = ?"
        params.append(status)
    if customer_name:
        sql += " AND a.customer_name LIKE ?"
        params.append(f"%{customer_name}%")
    if phone:
        sql += " AND (a.customer_phone LIKE ? OR a.phone LIKE ?)"
        params.extend([f"%{phone}%", f"%{phone}%"])

    sql += " ORDER BY a.appointment_date DESC, a.appointment_time ASC"
    cursor.execute(sql, params)
    rows = cursor.fetchall()

    # 取得分店名稱
    store_name = '全部分店'
    if store_id:
        cursor.execute('SELECT store_name FROM stores WHERE id=?', (store_id,))
        row = cursor.fetchone()
        if row and row['store_name']:
            store_name = row['store_name']

    conn.close()

    # 轉成 DataFrame
    df = pd.DataFrame([dict(row) for row in rows])

    # 欄位標題（顯示名稱）
    columns = [
        ('customer_name', '客戶姓名'),
        ('gender', '性別'),
        ('member_id', '會員編號'),
        ('id_type', '證件類別'),
        ('id_number', '證件號碼'),
        ('customer_phone', '聯絡電話'),
        ('store_name', '分店'),
        ('appointment_date', '預約日期'),
        ('appointment_time', '預約時間'),
        ('service_id', '服務編號'),
        ('service_name', '服務名稱'),
        ('service_price', '服務售價'),
        ('deposit_date', '交付訂金日期'),
        ('deposit_amount', '訂金/預付'),
        ('collection_amount', '代收'),
        ('balance', '餘額'),
        ('referrer_name', '介紹人姓名'),
        ('register_date', '登記日期'),
        ('notes', '備註'),
        ('room_name', '分配房間'),
        ('staff_name_zh', '負責員工'),
        ('status', '狀態')
    ]
    # 只保留需要的欄位
    df = df[[col[0] for col in columns if col[0] in df.columns]]
    df.columns = [col[1] for col in columns if col[0] in df.columns]

    # 產生 Excel 檔案
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='Appointments')
    output.seek(0)

    # 檔名
    filename = f"預約記錄_{sanitize_filename(date) if date else '全部'}_{sanitize_filename(store_name)}.xlsx"
    return send_file(
        output,
        as_attachment=True,
        download_name=filename,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )

@app.route('/api/test_member_search')
@login_required
def test_member_search():
    """測試端點：直接檢查特定會員記錄"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 檢查特定記錄
        test_id_type = "香港身份證"
        test_id_number = "A6543(3)"
        
        print(f"Testing search for: id_type='{test_id_type}', id_number='{test_id_number}'")
        
        # 檢查所有會員記錄
        cursor.execute('SELECT member_id, id_type, id_number FROM members LIMIT 50')
        all_members = cursor.fetchall()
        print(f"All members (first 50): {[dict(row) for row in all_members]}")
        
        # 檢查是否有匹配的記錄
        cursor.execute('''
            SELECT * FROM members 
            WHERE id_type = ? AND id_number = ?
        ''', (test_id_type, test_id_number))
        
        results = cursor.fetchall()
        print(f"Exact match results: {[dict(row) for row in results]}")
        
        # 檢查部分匹配
        cursor.execute('''
            SELECT * FROM members 
            WHERE id_type LIKE ? OR id_number LIKE ?
        ''', (f'%{test_id_type}%', f'%{test_id_number}%'))
        
        partial_results = cursor.fetchall()
        print(f"Partial match results: {[dict(row) for row in partial_results]}")
        
        conn.close()
        
        return jsonify({
            'success': True,
            'test_params': {'id_type': test_id_type, 'id_number': test_id_number},
            'all_members': [dict(row) for row in all_members],
            'exact_matches': [dict(row) for row in results],
            'partial_matches': [dict(row) for row in partial_results]
        })
        
    except Exception as e:
        print(f"Test search error: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/print_records', methods=['GET', 'POST'])
def api_print_records():
    import sqlite3
    import json
    from datetime import datetime
    import pytz
    if request.method == 'GET':
        if 'user_id' in session:
            log_operation(session['user_id'], 'view', 'print_record', '查詢打印記錄列表')
        conn = sqlite3.connect(DATABASE_PATH, timeout=30, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        # 確保 print_records 表存在
        ensure_print_records_table(cursor, conn)
        cursor.execute('SELECT * FROM print_records ORDER BY created_at DESC')
        rows = cursor.fetchall()
        data = [dict(row) for row in rows]
        conn.close()
        return jsonify({'success': True, 'data': data})
    elif request.method == 'POST':
        try:
            data = request.get_json()
            print(f"--- 收到打印記錄資料 ---")
            print(f"資料內容: {data}")
            
            conn = sqlite3.connect(DATABASE_PATH, timeout=30, check_same_thread=False)
            cursor = conn.cursor()
            
            # 確保 print_records 表存在
            ensure_print_records_table(cursor, conn)
            
            # 使用香港時區
            hk_tz = pytz.timezone('Asia/Hong_Kong')
            now = datetime.now(hk_tz)
            print_date = now.strftime('%Y-%m-%d %H:%M:%S')
            
            # 準備插入資料
            # 根據分店生成記錄ID - 使用分店名稱映射到簡稱
            store_id = data.get('store_id', '')
            store_code = 'X'  # 預設值
            
            # 香港分店簡稱映射表
            store_name_to_code = {
                '荃灣': 'TW',
                '尖沙咀': 'TST',
                '佐敦': 'JD',
                '中環': 'CT',
                'Tsuen Wan': 'TW',
                'Tsim Sha Tsui': 'TST',
                'Jordan': 'JD',
                'Central': 'CT'
            }
            
            # 從數據庫查詢分店名稱
            if store_id:
                try:
                    cursor.execute('SELECT store_name FROM stores WHERE id = ?', (store_id,))
                    store_result = cursor.fetchone()
                    if store_result and store_result[0]:
                        store_name = store_result[0].strip()
                        print(f"🔍 查詢到的分店名稱: '{store_name}' (ID: {store_id})")
                        
                        # 首先嘗試精確匹配
                        store_code = store_name_to_code.get(store_name, None)
                        
                        # 如果精確匹配失敗，嘗試部分匹配（支持包含關係）
                        if not store_code:
                            for key, code in store_name_to_code.items():
                                if key in store_name or store_name in key:
                                    store_code = code
                                    print(f"✅ 通過部分匹配找到: '{key}' -> {code}")
                                    break
                        
                        # 如果還是找不到，使用預設值
                        if not store_code:
                            store_code = 'X'
                            print(f"⚠️ 無法匹配分店名稱 '{store_name}'，使用預設簡稱 X")
                            print(f"   可用的映射鍵: {list(store_name_to_code.keys())}")
                        
                        print(f"✅ 最終分店簡稱: {store_code} (分店: {store_name}, ID: {store_id})")
                    else:
                        print(f"⚠️ 找不到分店ID {store_id}，使用預設簡稱 X")
                except Exception as e:
                    print(f"⚠️ 查詢分店名稱時發生錯誤: {e}，使用預設簡稱 X")
                    import traceback
                    traceback.print_exc()
            else:
                print(f"⚠️ 未提供分店ID，使用預設簡稱 X")
            
            # 生成年月格式
            year_month = now.strftime('%Y%m')
            
            # 查詢當前最大流水號
            cursor.execute('''
                SELECT MAX(CAST(SUBSTR(record_id, -5) AS INTEGER)) as max_num 
                FROM print_records 
                WHERE record_id LIKE ?
            ''', (f'Ref. {store_code}-{year_month}-%',))
            
            result = cursor.fetchone()
            current_max = result[0] if result and result[0] else 0
            next_number = current_max + 1
            
            # 生成完整記錄ID
            record_id = f"Ref. {store_code}-{year_month}-{next_number:05d}"
            
            # 準備服務資料 - 確保每個服務都包含service_code
            services = data.get('services', [])
            # 為每個服務補充service_code（如果沒有）
            if services:
                for service in services:
                    if 'service_code' not in service or not service.get('service_code'):
                        # 從數據庫查詢服務的service_code
                        service_id = service.get('id') or service.get('service_id')
                        if service_id:
                            cursor.execute('SELECT service_code FROM services WHERE id = ? OR service_id = ?', (service_id, service_id))
                            result = cursor.fetchone()
                            if result and result[0]:
                                service['service_code'] = result[0]
            selected_services_json = json.dumps(services, ensure_ascii=False) if services else ''
            
            # 獲取修改後的標籤內容（如果有的話）
            modified_label_content = data.get('modified_label_content', '')
            if modified_label_content:
                modified_label_content = json.dumps(modified_label_content, ensure_ascii=False)
            
            insert_data = (
                data.get('id_number', ''),
                data.get('name_zh', ''),
                data.get('is_member', ''),
                data.get('store_id', ''),
                data.get('member_id', ''),
                data.get('temp_member_id', ''),
                data.get('id_type', ''),
                data.get('name_en', ''),
                data.get('birthday', ''),
                data.get('age', ''),
                data.get('gender', ''),
                selected_services_json,
                modified_label_content,
                print_date,
                now.strftime('%Y-%m-%d %H:%M:%S'),
                record_id
            )
            print(f"插入資料: {insert_data}")
            print(f"插入資料數量: {len(insert_data)}")
            print(f"生成記錄ID: {record_id}")
            
            cursor.execute('''
                INSERT INTO print_records (
                    id_number, name_zh, is_member, store_id, member_id, temp_member_id, id_type, 
                    name_en, birthday, age, gender, selected_services, modified_label_content, print_date, created_at, record_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', insert_data)
            
            conn.commit()
            db_id = cursor.lastrowid
            
            # 處理會員管理邏輯
            member_updated = False
            member_updated_id = ''
            member_deleted = False
            member_deleted_id = ''
            try:
                is_member = data.get('is_member', '')
                temp_member_id = data.get('temp_member_id', '')
                
                if is_member == '是' and temp_member_id:
                    cursor.execute('DELETE FROM members WHERE member_id = ?', (temp_member_id,))
                    print(f"✅ 已刪除會員管理記錄，會員編號: {temp_member_id}")
                    member_deleted = True
                    member_deleted_id = temp_member_id
                elif is_member == '否' and temp_member_id:
                    gender_mapping = {'F': '女', 'M': '男'}
                    member_gender = gender_mapping.get(data.get('gender', ''), '')
                    cursor.execute('''
                        UPDATE members SET 
                            id_type = ?,
                            id_number = ?,
                            member_name_zh = ?,
                            member_name_en = ?,
                            birthday = ?,
                            gender = ?
                        WHERE member_id = ?
                    ''', (
                        data.get('id_type', ''),
                        data.get('id_number', ''),
                        data.get('name_zh', ''),
                        data.get('name_en', ''),
                        data.get('birthday', ''),
                        member_gender,
                        temp_member_id
                    ))
                    print(f"✅ 已更新會員管理記錄，會員編號: {temp_member_id}")
                    member_updated = True
                    member_updated_id = temp_member_id
                
                conn.commit()
            except Exception as e:
                print(f"❌ 會員管理處理錯誤: {e}")
                conn.rollback()
            
            if 'user_id' in session:
                log_operation(session['user_id'], 'create', 'print_record', f'新增打印記錄: {record_id}')
            return jsonify({
                'success': True,
                'record_id': record_id,
                'member_updated': member_updated,
                'member_id': member_updated_id,
                'member_deleted': member_deleted,
                'deleted_member_id': member_deleted_id
            })
        except Exception as e:
            import traceback
            print('--- 打印記錄寫入錯誤 ---')
            print(f"錯誤訊息: {str(e)}")
            traceback.print_exc()
            return jsonify({'success': False, 'error': str(e)}), 500
    elif request.method == 'GET':
        try:
            conn = sqlite3.connect('eplus_system.db', timeout=30, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            # 支援條件查詢
            id_number = request.args.get('id_number', '').strip()
            name_en = request.args.get('name_en', '').strip()
            name_zh = request.args.get('name_zh', '').strip()
            store_id = request.args.get('store_id', '').strip()
            
            # 如果沒有傳送 store_id，根據用戶權限自動過濾
            if not store_id:
                user_id = session.get('user_id')
                if user_id:
                    cursor.execute('SELECT store_id FROM users WHERE id=?', (user_id,))
                    row = cursor.fetchone()
                    if row and row['store_id']:
                        store_id = str(row['store_id'])
                        print(f"根據用戶權限自動過濾分店: {store_id}")
            
            sql = 'SELECT * FROM print_records WHERE 1=1'
            params = []
            if id_number:
                sql += ' AND id_number LIKE ?'
                params.append(f'%{id_number}%')
            if name_en:
                sql += ' AND name_en LIKE ?'
                params.append(f'%{name_en}%')
            if name_zh:
                sql += ' AND name_zh LIKE ?'
                params.append(f'%{name_zh}%')
            if store_id:
                sql += ' AND store_id = ?'
                params.append(store_id)
            sql += ' ORDER BY print_date DESC, record_id DESC'
            cursor.execute(sql, params)
            records = [dict(row) for row in cursor.fetchall()]
            conn.close()
            return jsonify({'success': True, 'data': records})
        except Exception as e:
            import traceback
            print('--- 打印記錄查詢錯誤 ---')
            print(f"錯誤訊息: {str(e)}")
            traceback.print_exc()
            return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/print_records/<record_id>', methods=['GET', 'PUT'])
def api_get_print_record(record_id):
    """根據記錄ID獲取單個打印記錄的詳細數據，或更新標籤內容"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=30, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 確保 print_records 表存在
        ensure_print_records_table(cursor, conn)
        
        if request.method == 'GET':
            # 查詢指定記錄ID的記錄
            cursor.execute('SELECT * FROM print_records WHERE record_id = ?', (record_id,))
            record = cursor.fetchone()
            
            if record:
                # 轉換為字典格式
                record_dict = dict(record)
                
                # 解析服務數據
                if record_dict.get('selected_services'):
                    try:
                        services = json.loads(record_dict['selected_services'])
                        record_dict['services'] = services
                    except:
                        record_dict['services'] = []
                else:
                    record_dict['services'] = []
                
                # 解析修改後的標籤內容
                if record_dict.get('modified_label_content'):
                    try:
                        record_dict['modified_label_content'] = json.loads(record_dict['modified_label_content'])
                    except:
                        pass
                
                conn.close()
                return jsonify({'success': True, 'data': record_dict})
            else:
                conn.close()
                return jsonify({'success': False, 'error': '找不到該記錄'}), 404
        
        elif request.method == 'PUT':
            # 更新標籤內容
            data = request.get_json()
            modified_label_content = data.get('modified_label_content', '')
            
            if modified_label_content:
                modified_label_content_json = json.dumps(modified_label_content, ensure_ascii=False)
                
                # 先獲取當前記錄的信息，以便基於證件號碼和服務名稱更新所有相關記錄
                cursor.execute('SELECT id_number, selected_services FROM print_records WHERE record_id = ?', (record_id,))
                current_record = cursor.fetchone()
                
                if current_record:
                    id_number = current_record[0]
                    selected_services_json = current_record[1]
                    
                    # 更新當前記錄
                    cursor.execute('''
                        UPDATE print_records 
                        SET modified_label_content = ?
                        WHERE record_id = ?
                    ''', (modified_label_content_json, record_id))
                    
                    # 同時更新所有相同證件號碼和相同服務名稱的記錄（確保一致性）
                    if id_number and selected_services_json:
                        try:
                            services = json.loads(selected_services_json)
                            if isinstance(services, list) and len(services) > 0:
                                # 獲取第一個服務名稱作為匹配條件
                                first_service_name = services[0].get('name', '') or services[0].get('service_name', '')
                                if first_service_name:
                                    # 查找所有相同證件號碼且包含相同服務名稱的記錄
                                    cursor.execute('''
                                        SELECT record_id, selected_services FROM print_records 
                                        WHERE id_number = ? AND modified_label_content IS NOT NULL
                                    ''', (id_number,))
                                    related_records = cursor.fetchall()
                                    
                                    for related_record in related_records:
                                        related_record_id = related_record[0]
                                        related_services_json = related_record[1]
                                        if related_services_json:
                                            try:
                                                related_services = json.loads(related_services_json)
                                                if isinstance(related_services, list):
                                                    for service in related_services:
                                                        service_name_in_record = service.get('name', '') or service.get('service_name', '')
                                                        if service_name_in_record == first_service_name or first_service_name in service_name_in_record:
                                                            # 更新匹配的記錄
                                                            cursor.execute('''
                                                                UPDATE print_records 
                                                                SET modified_label_content = ?
                                                                WHERE record_id = ?
                                                            ''', (modified_label_content_json, related_record_id))
                                                            break
                                            except:
                                                pass
                        except:
                            pass
                    
                    conn.commit()
                    conn.close()
                    return jsonify({'success': True, 'message': '標籤內容已更新'})
                else:
                    conn.close()
                    return jsonify({'success': False, 'error': '找不到該記錄'}), 404
            else:
                conn.close()
                return jsonify({'success': False, 'error': '缺少標籤內容'}), 400
            
    except Exception as e:
        import traceback
        print('--- 獲取/更新打印記錄錯誤 ---')
        print(f"錯誤訊息: {str(e)}")
        traceback.print_exc()
        if 'conn' in locals():
            conn.close()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/print_records/label_content', methods=['GET', 'POST'])
def api_get_label_content_by_service():
    """根據證件號碼和服務名稱獲取最新的標籤內容"""
    if request.method == 'GET':
        try:
            id_number = request.args.get('id_number', '')
            service_name = request.args.get('service_name', '')
            
            conn = sqlite3.connect(DATABASE_PATH, timeout=30, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            # 確保 print_records 表存在
            ensure_print_records_table(cursor, conn)
            
            # 優先基於證件號碼和服務名稱查找
            if id_number and id_number.strip() != '' and id_number != 'N/A':
                # 查詢相同證件號碼的記錄，按創建時間降序排列
                cursor.execute('''
                    SELECT * FROM print_records 
                    WHERE id_number = ? 
                    ORDER BY created_at DESC
                ''', (id_number,))
                records = cursor.fetchall()
                
                # 如果提供了服務名稱，查找包含相同服務名稱的記錄
                if service_name and service_name.strip():
                    for record in records:
                        record_dict = dict(record)
                        selected_services = record_dict.get('selected_services', '')
                        
                        if selected_services:
                            try:
                                services = json.loads(selected_services)
                                # 檢查服務列表中是否包含指定的服務名稱（支持部分匹配）
                                if isinstance(services, list):
                                    for service in services:
                                        service_name_in_record = service.get('name', '') or service.get('service_name', '')
                                        # 支持完全匹配或包含匹配
                                        if service_name_in_record == service_name or service_name in service_name_in_record or service_name_in_record in service_name:
                                            # 找到匹配的記錄，返回其標籤內容
                                            modified_label_content = record_dict.get('modified_label_content', '')
                                            if modified_label_content:
                                                try:
                                                    modified_label_content = json.loads(modified_label_content)
                                                    conn.close()
                                                    return jsonify({
                                                        'success': True, 
                                                        'data': modified_label_content,
                                                        'record_id': record_dict.get('record_id', '')
                                                    })
                                                except Exception as e:
                                                    print(f"解析標籤內容錯誤: {e}")
                                                    pass
                            except Exception as e:
                                print(f"解析服務列表錯誤: {e}")
                                pass
                
                # 如果沒提供服務名稱或沒找到匹配的服務，返回最新的記錄的標籤內容（如果有）
                if records:
                    latest_record = dict(records[0])
                    modified_label_content = latest_record.get('modified_label_content', '')
                    if modified_label_content:
                        try:
                            modified_label_content = json.loads(modified_label_content)
                            conn.close()
                            return jsonify({
                                'success': True, 
                                'data': modified_label_content,
                                'record_id': latest_record.get('record_id', '')
                            })
                        except Exception as e:
                            print(f"解析標籤內容錯誤: {e}")
                            pass
            
            # 如果沒有證件號碼，嘗試基於服務名稱查找
            if service_name and service_name.strip():
                cursor.execute('''
                    SELECT * FROM print_records 
                    WHERE selected_services LIKE ?
                    ORDER BY created_at DESC
                ''', (f'%{service_name}%',))
                records_by_service = cursor.fetchall()
                
                for record in records_by_service:
                    record_dict = dict(record)
                    selected_services = record_dict.get('selected_services', '')
                    
                    if selected_services:
                        try:
                            services = json.loads(selected_services)
                            if isinstance(services, list):
                                for service in services:
                                    service_name_in_record = service.get('name', '') or service.get('service_name', '')
                                    if service_name_in_record == service_name or service_name in service_name_in_record or service_name_in_record in service_name:
                                        # 找到匹配的記錄，返回其標籤內容
                                        modified_label_content = record_dict.get('modified_label_content', '')
                                        if modified_label_content:
                                            try:
                                                modified_label_content = json.loads(modified_label_content)
                                                conn.close()
                                                return jsonify({
                                                    'success': True, 
                                                    'data': modified_label_content,
                                                    'record_id': record_dict.get('record_id', '')
                                                })
                                            except Exception as e:
                                                print(f"解析標籤內容錯誤: {e}")
                                                pass
                        except Exception as e:
                            print(f"解析服務列表錯誤: {e}")
                            pass
            
            conn.close()
            return jsonify({'success': True, 'data': None, 'message': '未找到保存的標籤內容'})
            
        except Exception as e:
            import traceback
            print('--- 獲取標籤內容錯誤 ---')
            print(f"錯誤訊息: {str(e)}")
            traceback.print_exc()
            if 'conn' in locals():
                conn.close()
            return jsonify({'success': False, 'error': str(e)}), 500
    
    elif request.method == 'POST':
        # 保存標籤內容
        try:
            data = request.get_json()
            id_number = data.get('id_number', '')
            service_name = data.get('service_name', '')
            modified_label_content = data.get('modified_label_content', {})
            
            if not modified_label_content:
                return jsonify({'success': False, 'error': '缺少標籤內容'}), 400
            
            conn = sqlite3.connect(DATABASE_PATH, timeout=30, check_same_thread=False)
            conn.row_factory = sqlite3.Row  # 設置 row_factory 以便將查詢結果轉換為字典
            cursor = conn.cursor()
            
            # 確保 print_records 表存在
            ensure_print_records_table(cursor, conn)
            
            # 確保 modified_label_content 中包含服務名稱，以便下次查找
            if service_name and service_name.strip() and 'service_name' not in modified_label_content:
                modified_label_content['service_name'] = service_name
            
            modified_label_content_json = json.dumps(modified_label_content, ensure_ascii=False)
            updated_count = 0
            
            print(f"💾 開始保存標籤內容: id_number={id_number}, service_name={service_name}, label_content_keys={list(modified_label_content.keys())}")
            
            # 如果有證件號碼，先基於證件號碼和服務名稱查找記錄
            if id_number and id_number.strip() != '' and id_number != 'N/A':
                # 查找相同證件號碼的記錄
                cursor.execute('''
                    SELECT * FROM print_records 
                    WHERE id_number = ? 
                    ORDER BY created_at DESC
                ''', (id_number,))
                records = cursor.fetchall()
                
                # 如果提供了服務名稱，更新匹配的記錄
                if service_name and service_name.strip():
                    for record in records:
                        record_dict = dict(record)
                        selected_services = record_dict.get('selected_services', '')
                        
                        if selected_services:
                            try:
                                services = json.loads(selected_services)
                                if isinstance(services, list):
                                    for service in services:
                                        service_name_in_record = service.get('name', '') or service.get('service_name', '')
                                        if service_name_in_record == service_name or service_name in service_name_in_record or service_name_in_record in service_name:
                                            # 更新匹配的記錄
                                            cursor.execute('''
                                                UPDATE print_records 
                                                SET modified_label_content = ?
                                                WHERE record_id = ?
                                            ''', (modified_label_content_json, record_dict.get('record_id')))
                                            updated_count += 1
                                            break
                            except Exception as e:
                                print(f"解析服務列表錯誤: {e}")
                                pass
                
                # 如果沒有找到匹配的記錄，更新最新的記錄
                if updated_count == 0 and records:
                    latest_record = dict(records[0])
                    cursor.execute('''
                        UPDATE print_records 
                        SET modified_label_content = ?
                        WHERE record_id = ?
                    ''', (modified_label_content_json, latest_record.get('record_id')))
                    updated_count = 1
            
            # 如果沒有證件號碼或沒找到記錄，嘗試基於服務名稱查找並更新（支持基於服務名稱的保存）
            if updated_count == 0 and service_name and service_name.strip():
                print(f"🔍 基於服務名稱查找記錄: {service_name}")
                
                # 優先查找包含該服務名稱的最新記錄（無論在哪個字段中）
                # 先嘗試通過 selected_services 查找
                # 使用 INSTR 函數來避免 ESCAPE 語法問題
                cursor.execute('''
                    SELECT * FROM print_records 
                    WHERE INSTR(selected_services, ?) > 0
                    ORDER BY created_at DESC
                    LIMIT 20
                ''', (service_name,))
                records_by_service = cursor.fetchall()
                print(f"🔍 通過 selected_services 找到 {len(records_by_service)} 條記錄")
                
                # 如果沒找到，通過 modified_label_content 查找
                if not records_by_service:
                    cursor.execute('''
                        SELECT * FROM print_records 
                        WHERE INSTR(modified_label_content, ?) > 0
                        ORDER BY created_at DESC
                        LIMIT 20
                    ''', (service_name,))
                    records_by_service = cursor.fetchall()
                    print(f"🔍 通過 modified_label_content 找到 {len(records_by_service)} 條記錄")
                
                # 如果還是沒找到，同時查找兩個字段
                if not records_by_service:
                    cursor.execute('''
                        SELECT * FROM print_records 
                        WHERE INSTR(selected_services, ?) > 0 OR INSTR(modified_label_content, ?) > 0
                        ORDER BY created_at DESC
                        LIMIT 20
                    ''', (service_name, service_name))
                    records_by_service = cursor.fetchall()
                    print(f"🔍 通過組合查詢找到 {len(records_by_service)} 條記錄")
                
                # 如果還是沒找到，嘗試解析 JSON 進行精確匹配
                if not records_by_service:
                    # 獲取所有最近的記錄，然後在 Python 中匹配
                    cursor.execute('''
                        SELECT * FROM print_records 
                        ORDER BY created_at DESC
                        LIMIT 50
                    ''')
                    all_recent_records = cursor.fetchall()
                    for record in all_recent_records:
                        record_dict = dict(record)
                        # 檢查 selected_services
                        selected_services = record_dict.get('selected_services', '')
                        if selected_services:
                            try:
                                services = json.loads(selected_services)
                                if isinstance(services, list):
                                    for svc in services:
                                        svc_name = svc.get('name', '') or svc.get('service_name', '')
                                        if svc_name == service_name:
                                            records_by_service = [record]
                                            print(f"🔍 通過精確匹配 selected_services 找到記錄: {record_dict.get('record_id')}")
                                            break
                                if records_by_service:
                                    break
                            except:
                                pass
                        
                        # 檢查 modified_label_content
                        modified_content = record_dict.get('modified_label_content', '')
                        if modified_content and not records_by_service:
                            try:
                                content_dict = json.loads(modified_content)
                                if isinstance(content_dict, dict):
                                    if content_dict.get('service_name') == service_name:
                                        records_by_service = [record]
                                        print(f"🔍 通過精確匹配 modified_label_content 找到記錄: {record_dict.get('record_id')}")
                                        break
                            except:
                                pass
                
                if records_by_service:
                    # 直接更新第一條記錄（已經按時間降序排列，第一條是最新的）
                    first_record = dict(records_by_service[0])
                    first_record_id = first_record.get('record_id', '')
                    
                    # 確保 selected_services 包含當前服務名稱
                    existing_services = first_record.get('selected_services', '')
                    need_update_services = False
                    updated_services_json = existing_services
                    
                    if not existing_services or service_name not in existing_services:
                        try:
                            if existing_services:
                                try:
                                    services = json.loads(existing_services)
                                    if not isinstance(services, list):
                                        services = []
                                except:
                                    services = []
                            else:
                                services = []
                            
                            # 檢查服務列表是否包含當前服務名稱
                            service_exists = False
                            for svc in services:
                                svc_name = svc.get('name', '') or svc.get('service_name', '')
                                if svc_name == service_name or service_name in svc_name or svc_name in service_name:
                                    service_exists = True
                                    break
                            
                            if not service_exists:
                                services.append({'name': service_name, 'service_name': service_name})
                                updated_services_json = json.dumps(services, ensure_ascii=False)
                                need_update_services = True
                        except Exception as e:
                            print(f"⚠️ 處理 selected_services 時出錯: {e}")
                    
                    # 更新記錄
                    if need_update_services:
                        cursor.execute('''
                            UPDATE print_records 
                            SET modified_label_content = ?, selected_services = ?
                            WHERE record_id = ?
                        ''', (modified_label_content_json, updated_services_json, first_record_id))
                        print(f"✅ 更新記錄（包含 selected_services）: {first_record_id}, 服務名稱: {service_name}")
                    else:
                        cursor.execute('''
                            UPDATE print_records 
                            SET modified_label_content = ?
                            WHERE record_id = ?
                        ''', (modified_label_content_json, first_record_id))
                        print(f"✅ 更新記錄: {first_record_id}, 服務名稱: {service_name}")
                    
                    updated_count = 1
            
            # 如果還是沒有找到任何記錄，創建一條新的打印記錄用於保存標籤內容
            if updated_count == 0 and service_name and service_name.strip():
                print(f"⚠️ 未找到匹配的記錄，創建新記錄用於保存標籤內容，服務名稱: {service_name}")
                try:
                    # 生成記錄ID（使用默認分店代碼）
                    from datetime import datetime
                    import pytz
                    hk_tz = pytz.timezone('Asia/Hong_Kong')
                    now = datetime.now(hk_tz)
                    year_month = now.strftime('%Y%m')
                    
                    # 使用默認分店代碼 X
                    store_code = 'X'
                    
                    # 查詢當前最大流水號
                    cursor.execute('''
                        SELECT MAX(CAST(SUBSTR(record_id, -5) AS INTEGER)) as max_num 
                        FROM print_records 
                        WHERE record_id LIKE ?
                    ''', (f'Ref. {store_code}-{year_month}-%',))
                    
                    result = cursor.fetchone()
                    current_max = result[0] if result and result[0] else 0
                    next_number = current_max + 1
                    
                    # 生成完整記錄ID
                    record_id = f"Ref. {store_code}-{year_month}-{next_number:05d}"
                    
                    # 準備服務資料（確保格式一致，包含服務名稱以便下次查找）
                    service_data = [{'name': service_name, 'service_name': service_name}]
                    selected_services_json = json.dumps(service_data, ensure_ascii=False)
                    
                    # 注意：modified_label_content_json 已經在上面定義了，並且已經包含了 service_name
                    # 直接使用它即可
                    
                    # 創建新的打印記錄
                    cursor.execute('''
                        INSERT INTO print_records (
                            id_number, name_zh, is_member, store_id, member_id, temp_member_id, id_type, 
                            name_en, birthday, age, gender, selected_services, modified_label_content, print_date, created_at, record_id
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        id_number if id_number and id_number != 'N/A' else '',
                        modified_label_content.get('name_zh', ''),
                        '否',
                        '',
                        '',
                        '',
                        '',
                        modified_label_content.get('name_en', ''),
                        '',
                        '',
                        '',
                        selected_services_json,
                        modified_label_content_json,
                        now.strftime('%Y-%m-%d %H:%M:%S'),
                        now.strftime('%Y-%m-%d %H:%M:%S'),
                        record_id
                    ))
                    updated_count = 1
                    print(f"✅ 基於服務名稱創建新記錄: {record_id}, 服務名稱: {service_name}, 證件號碼: {id_number}, selected_services包含服務名: {service_name in selected_services_json}")
                except Exception as e:
                    print(f"❌ 創建新記錄失敗: {e}")
                    import traceback
                    traceback.print_exc()
            
            conn.commit()
            conn.close()
            
            print(f"💾 保存結果: updated_count={updated_count}")
            
            if updated_count > 0:
                return jsonify({
                    'success': True, 
                    'message': f'標籤內容已保存，更新了 {updated_count} 條記錄'
                })
            else:
                # 如果沒有找到任何記錄，返回提示信息
                print(f"❌ 保存失敗: 未找到匹配的打印記錄且無法創建新記錄, id_number={id_number}, service_name={service_name}")
                return jsonify({
                    'success': False, 
                    'error': '未找到匹配的打印記錄且無法創建新記錄'
                })
            
        except Exception as e:
            import traceback
            print('--- 保存標籤內容錯誤 ---')
            print(f"錯誤訊息: {str(e)}")
            traceback.print_exc()
            if 'conn' in locals():
                conn.close()
            return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/accounts/<int:account_id>', methods=['PUT'])
def api_update_account(account_id):
    """更新帳號API"""
    conn = None
    try:
        data = request.json
        
        # 驗證必填欄位
        required_fields = ['staff_name', 'email', 'password', 'store_permission', 'position', 'email_display']
        for field in required_fields:
            if not data.get(field):
                return jsonify({'success': False, 'error': f'{field}為必填欄位'}), 400
        
        # 使用更長的timeout和更好的連接管理
        conn = sqlite3.connect(DATABASE_PATH, timeout=30)
        cursor = conn.cursor()
        
        # 檢查帳號是否存在
        cursor.execute('SELECT COUNT(*) FROM staff WHERE id = ?', (account_id,))
        if cursor.fetchone()[0] == 0:
            return jsonify({'success': False, 'error': '找不到該帳號'}), 404
        
        # 更新staff表（只使用staff表實際存在的欄位）
        cursor.execute('''UPDATE staff SET name_zh = ?, position = ?, email = ?
            WHERE id = ?''',
            (data.get('staff_name'), data.get('position'), data.get('email_display'), account_id))
        
        conn.commit()
        
        return jsonify({'success': True, 'message': '帳號更新成功'})
        
    except sqlite3.IntegrityError as e:
        if conn:
            conn.rollback()
        print(f"資料庫完整性錯誤: {e}")
        return jsonify({'success': False, 'error': '資料重複或格式錯誤'}), 400
    except sqlite3.OperationalError as e:
        if conn:
            conn.rollback()
        print(f"資料庫操作錯誤: {e}")
        return jsonify({'success': False, 'error': '資料庫操作失敗'}), 500
    except Exception as e:
        if conn:
            conn.rollback()
        print(f"更新帳號時發生錯誤: {e}")
        return jsonify({'success': False, 'error': '系統錯誤'}), 500
    finally:
        if conn:
            conn.close()

@app.route('/settings')
@login_required
def settings():
    return render_template('settings.html')

@app.route('/permission_management')
@login_required
@permission_required_any(['user.view', 'role.view', 'permission.view', 'log.view'])
def permission_management():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'permission', '訪問權限管理頁面')
    return render_template('permission_management.html')

@app.route('/api/users', methods=['GET'])
@login_required
@permission_required('user.view')
def api_get_users():
    """獲取用戶列表"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT u.id, u.username, u.full_name, u.email, u.role, u.status, 
                   u.last_login, u.failed_login_attempts, u.locked_until, u.store_id,
                   COALESCE(u.staff_id, ''), COALESCE(u.staff_code, ''),
                   GROUP_CONCAT(r.display_name), GROUP_CONCAT(r.id)
            FROM users u
            LEFT JOIN user_roles ur ON u.id = ur.user_id
            LEFT JOIN roles r ON ur.role_id = r.id
            GROUP BY u.id
            ORDER BY u.created_at DESC
        ''')
        users = cursor.fetchall()
        user_list = []
        for user in users:
            user_list.append({
                'id': user[0],
                'username': user[1],
                'full_name': user[2],
                'email': user[3],
                'role': user[4],
                'status': user[5],
                'last_login': user[6],
                'failed_login_attempts': user[7],
                'locked_until': user[8],
                'store_id': user[9],
                'staff_id': user[10],
                'staff_code': user[11],
                'roles': user[12],
                'role_ids': [int(rid) for rid in user[13].split(',')] if user[13] else []
            })
        conn.close()
        return jsonify({'success': True, 'users': user_list})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/users', methods=['POST'])
@login_required
@permission_required('user.create')
def api_create_user():
    """創建新用戶"""
    try:
        data = request.get_json()
        username = data.get('username')
        password = data.get('password')
        full_name = data.get('full_name')
        email = data.get('email')
        role_ids = data.get('role_ids', [])
        store_id = data.get('store_id')
        staff_id = data.get('staff_id')
        staff_code = data.get('staff_code')
        
        if not username or not password:
            return jsonify({'success': False, 'message': '用戶名和密碼不能為空'}), 400
        
        # 檢查用戶名是否已存在
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        cursor.execute('SELECT id FROM users WHERE username = ?', (username,))
        if cursor.fetchone():
            conn.close()
            return jsonify({'success': False, 'message': '用戶名已存在'}), 400
        
        # 若所選角色包含 record_scope = 'own'，必須提供員工編號
        if role_ids:
            cursor.execute(
                f"SELECT record_scope FROM roles WHERE id IN ({','.join(['?']*len(role_ids))})",
                tuple(role_ids)
            )
            scopes = [row[0] for row in cursor.fetchall()]
            requires_staff = any((s or 'all') == 'own' for s in scopes)
            if requires_staff and not data.get('staff_code'):
                conn.close()
                return jsonify({'success': False, 'message': '此角色為「只有自己紀錄」，必須填寫員工編號'}), 400

        # 自動從員工編號補全 staff_id
        if data.get('staff_code'):
            cursor.execute('SELECT id FROM staff WHERE staff_code = ?', (data.get('staff_code'),))
            srow = cursor.fetchone()
            if srow:
                data['staff_id'] = srow[0]
                staff_id = data['staff_id']
            elif requires_staff:
                conn.close()
                return jsonify({'success': False, 'message': '找不到此員工編號，請先在員工資料建立對應員工'}), 400

        # 創建用戶
        password_hash = generate_password_hash(password)
        cursor.execute('''
            INSERT INTO users (username, password_hash, full_name, email, store_id, staff_id, staff_code)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (username, password_hash, full_name, email, store_id, staff_id, staff_code))
        user_id = cursor.lastrowid
        
        # 分配角色
        for role_id in role_ids:
            cursor.execute('INSERT INTO user_roles (user_id, role_id) VALUES (?, ?)', (user_id, role_id))
        
        conn.commit()
        conn.close()
        
        log_operation(session['user_id'], 'create', 'user', f'創建用戶: {username}')
        return jsonify({'success': True, 'message': '用戶創建成功'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/users/<int:user_id>/reset-password', methods=['POST'])
@login_required
@permission_required('user.update')
def api_reset_user_password(user_id):
    """重置用戶密碼"""
    try:
        data = request.get_json()
        new_password = data.get('new_password')
        
        if not new_password:
            return jsonify({'success': False, 'message': '新密碼不能為空'}), 400
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        # 檢查用戶是否存在
        cursor.execute('SELECT username FROM users WHERE id = ?', (user_id,))
        user = cursor.fetchone()
        if not user:
            conn.close()
            return jsonify({'success': False, 'message': '用戶不存在'}), 404
        
        # 更新密碼
        password_hash = generate_password_hash(new_password)
        cursor.execute('''
            UPDATE users SET password_hash = ?, failed_login_attempts = 0, locked_until = NULL
            WHERE id = ?
        ''', (password_hash, user_id))
        
        conn.commit()
        conn.close()
        
        log_operation(session['user_id'], 'reset_password', 'user', f'重置用戶密碼: {user[0]}')
        return jsonify({'success': True, 'message': '密碼重置成功'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/users/<int:user_id>/unlock', methods=['POST'])
@login_required
@permission_required('user.update')
def api_unlock_user(user_id):
    """解鎖用戶帳號"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        # 檢查用戶是否存在
        cursor.execute('SELECT username FROM users WHERE id = ?', (user_id,))
        user = cursor.fetchone()
        if not user:
            conn.close()
            return jsonify({'success': False, 'message': '用戶不存在'}), 404
        
        # 解鎖帳號
        cursor.execute('''
            UPDATE users SET failed_login_attempts = 0, locked_until = NULL
            WHERE id = ?
        ''', (user_id,))
        
        conn.commit()
        conn.close()
        
        log_operation(session['user_id'], 'unlock', 'user', f'解鎖用戶帳號: {user[0]}')
        return jsonify({'success': True, 'message': '帳號解鎖成功'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/roles', methods=['GET'])
@login_required
@permission_required('role.view')
def api_get_roles():
    """獲取角色列表"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT r.id, r.name, r.display_name, r.description, r.record_scope, r.is_system_role,
                   COUNT(rp.permission_id) as permission_count
            FROM roles r
            LEFT JOIN role_permissions rp ON r.id = rp.role_id
            GROUP BY r.id
            ORDER BY r.is_system_role DESC, r.name
        ''')
        roles = cursor.fetchall()
        
        role_list = []
        for role in roles:
            role_list.append({
                'id': role[0],
                'name': role[1],
                'display_name': role[2],
                'description': role[3],
                'record_scope': role[4] or 'all',
                'is_system_role': bool(role[5]),
                'permission_count': role[6]
            })
        
        conn.close()
        return jsonify({'success': True, 'roles': role_list})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/roles', methods=['POST'])
@login_required
@permission_required('role.create')
def api_create_role():
    """創建新角色"""
    try:
        data = request.get_json()
        name = data.get('name')
        display_name = data.get('display_name')
        description = data.get('description')
        permission_ids = data.get('permission_ids', [])
        record_scope = data.get('record_scope', 'all')
        
        if not name or not display_name:
            return jsonify({'success': False, 'message': '角色名稱和顯示名稱不能為空'}), 400
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        # 檢查角色名是否已存在
        cursor.execute('SELECT id FROM roles WHERE name = ?', (name,))
        if cursor.fetchone():
            conn.close()
            return jsonify({'success': False, 'message': '角色名已存在'}), 400
        
        # 創建角色
        cursor.execute('''
            INSERT INTO roles (name, display_name, description, record_scope, is_system_role)
            VALUES (?, ?, ?, ?, 0)
        ''', (name, display_name, description, record_scope))
        role_id = cursor.lastrowid
        
        # 分配權限
        for permission_id in permission_ids:
            cursor.execute('INSERT INTO role_permissions (role_id, permission_id) VALUES (?, ?)', (role_id, permission_id))
        
        conn.commit()
        conn.close()
        
        log_operation(session['user_id'], 'create', 'role', f'創建角色: {display_name}')
        return jsonify({'success': True, 'message': '角色創建成功'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/permissions', methods=['GET'])
@login_required
@permission_required('permission.view')
def api_get_permissions():
    """獲取權限列表"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT id, name, display_name, description, module, action
            FROM permissions
            ORDER BY module, action
        ''')
        permissions = cursor.fetchall()
        
        permission_list = []
        for perm in permissions:
            permission_list.append({
                'id': perm[0],
                'name': perm[1],
                'display_name': perm[2],
                'description': perm[3],
                'module': perm[4],
                'action': perm[5]
            })
        
        conn.close()
        return jsonify({'success': True, 'permissions': permission_list})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/logs', methods=['GET', 'DELETE'])
@login_required
@permission_required('log.view')
def api_get_logs():
    """獲取系統日誌"""
    try:
        log_type = request.args.get('type', 'operation')
        page = request.args.get('page', 1, type=int)
        page_size = request.args.get('page_size', 20, type=int)
        limit = request.args.get('limit', None, type=int)  # 保持向後相容
        
        # 篩選參數
        date_from = request.args.get('date_from')
        date_to = request.args.get('date_to')
        name = request.args.get('name')
        module = request.args.get('module')
        action = request.args.get('action')
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        if log_type == 'login':
            # 構建查詢條件
            where_conditions = []
            params = []
            
            if date_from:
                where_conditions.append("login_time >= ?")
                params.append(date_from)
            if date_to:
                where_conditions.append("login_time <= ?")
                params.append(date_to + " 23:59:59")
            if name:
                where_conditions.append("username LIKE ?")
                params.append(f"%{name}%")
            
            where_clause = " WHERE " + " AND ".join(where_conditions) if where_conditions else ""
            
            # 計算總數
            count_sql = f"SELECT COUNT(*) FROM login_logs{where_clause}"
            cursor.execute(count_sql, params)
            total_count = cursor.fetchone()[0]
            
            # 分頁查詢
            if limit:
                # 向後相容：使用 limit
                offset = 0
                actual_limit = limit
            else:
                # 使用分頁
                offset = (page - 1) * page_size
                actual_limit = page_size
            
            query_sql = f'''
                SELECT login_time, username, success, ip_address, failure_reason
                FROM login_logs{where_clause}
                ORDER BY login_time DESC
                LIMIT ? OFFSET ?
            '''
            cursor.execute(query_sql, params + [actual_limit, offset])
            logs = cursor.fetchall()
            
            log_list = []
            for log in logs:
                log_list.append({
                    'login_time': log[0],
                    'username': log[1],
                    'success': bool(log[2]),
                    'ip_address': log[3],
                    'failure_reason': log[4]
                })
        else:
            # 構建查詢條件
            where_conditions = []
            params = []
            
            if date_from:
                where_conditions.append("o.created_at >= ?")
                params.append(date_from)
            if date_to:
                where_conditions.append("o.created_at <= ?")
                params.append(date_to + " 23:59:59")
            if name:
                where_conditions.append("(o.username LIKE ? OR u.full_name LIKE ?)")
                params.extend([f"%{name}%", f"%{name}%"])
            if module:
                where_conditions.append("o.module = ?")
                params.append(module)
            if action:
                where_conditions.append("o.action = ?")
                params.append(action)
            
            where_clause = " WHERE " + " AND ".join(where_conditions) if where_conditions else ""
            
            # 計算總數
            count_sql = f'''
                SELECT COUNT(*) 
                FROM operation_logs o
                LEFT JOIN users u ON o.username = u.username{where_clause}
            '''
            cursor.execute(count_sql, params)
            total_count = cursor.fetchone()[0]
            
            # 分頁查詢
            if limit:
                # 向後相容：使用 limit
                offset = 0
                actual_limit = limit
            else:
                # 使用分頁
                offset = (page - 1) * page_size
                actual_limit = page_size
            
            query_sql = f'''
                SELECT o.created_at, o.username, u.full_name, o.action, o.module, o.ip_address, o.details
                FROM operation_logs o
                LEFT JOIN users u ON o.username = u.username{where_clause}
                ORDER BY o.created_at DESC
                LIMIT ? OFFSET ?
            '''
            cursor.execute(query_sql, params + [actual_limit, offset])
            logs = cursor.fetchall()
            
            log_list = []
            for log in logs:
                log_list.append({
                    'time': log[0],
                    'username': log[1],
                    'full_name': log[2] or '-',
                    'action': log[3],
                    'module': log[4],
                    'ip_address': log[5],
                    'details': log[6]
                })
        
        conn.close()
        
        # 返回結果
        result = {
            'success': True, 
            'logs': log_list,
            'total': total_count
        }
        
        # 如果是分頁查詢，加入分頁資訊
        if not limit:
            result.update({
                'page': page,
                'page_size': page_size,
                'total_pages': (total_count + page_size - 1) // page_size
            })
        
        return jsonify(result)
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/logs', methods=['DELETE'])
@login_required
@permission_required('log.delete')
def api_clear_logs():
    """清空系統記錄"""
    try:
        log_type = request.args.get('type', 'operation')
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        if log_type == 'login':
            cursor.execute('DELETE FROM login_logs')
            cursor.execute('DELETE FROM sqlite_sequence WHERE name="login_logs"')
        else:
            cursor.execute('DELETE FROM operation_logs')
            cursor.execute('DELETE FROM sqlite_sequence WHERE name="operation_logs"')
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'message': f'已清空{log_type}記錄'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/staff/<int:staff_id>', methods=['PUT'])
def api_update_staff(staff_id):
    """API：更新員工資料"""
    data = request.get_json()
    fields = [
        'staff_code', 'name_zh', 'name_en', 'id_number', 'birth', 'position',
        'gender', 'phone', 'email', 'address', 'join_date', 'leave_date'
    ]
    sets = []
    values = []
    for field in fields:
        if field in data:
            sets.append(f"{field}=?")
            values.append(data[field])
    if not sets:
        return jsonify({'success': False, 'error': '沒有可更新欄位'}), 400
    values.append(staff_id)
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        sql = f"UPDATE staff SET {', '.join(sets)} WHERE id=?"
        cursor.execute(sql, values)
        conn.commit()
        conn.close()
        if 'user_id' in session:
            log_operation(session['user_id'], 'update', 'staff', f'更新員工: {data.get("staff_code", staff_id)}')
        return jsonify({'success': True, 'msg': '員工資料已更新'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/users/<int:user_id>', methods=['GET'])
@login_required
@permission_required('user.view')
def api_get_user(user_id):
    """獲取單一用戶詳情"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT u.id, u.username, u.full_name, u.email, u.role, u.status, 
                   u.last_login, u.failed_login_attempts, u.locked_until, u.store_id,
                   COALESCE(u.staff_id, ''), COALESCE(u.staff_code, ''),
                   GROUP_CONCAT(r.display_name), GROUP_CONCAT(r.id)
            FROM users u
            LEFT JOIN user_roles ur ON u.id = ur.user_id
            LEFT JOIN roles r ON ur.role_id = r.id
            WHERE u.id = ?
            GROUP BY u.id
        ''', (user_id,))
        user = cursor.fetchone()
        if not user:
            conn.close()
            return jsonify({'success': False, 'message': '用戶不存在'}), 404
        user_data = {
            'id': user[0],
            'username': user[1],
            'full_name': user[2],
            'email': user[3],
            'role': user[4],
            'status': user[5],
            'last_login': user[6],
            'failed_login_attempts': user[7],
            'locked_until': user[8],
            'store_id': user[9],
            'staff_id': user[10],
            'staff_code': user[11],
            'roles': user[12],
            'role_ids': [int(rid) for rid in user[13].split(',')] if user[13] else []
        }
        conn.close()
        return jsonify({'success': True, 'user': user_data})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/users/<int:user_id>', methods=['PUT'])
@login_required
@permission_required('user.update')
def api_update_user(user_id):
    """更新用戶詳情"""
    try:
        data = request.get_json()
        full_name = data.get('full_name')
        email = data.get('email')
        status = data.get('status')
        role_ids = data.get('role_ids', [])
        store_id = data.get('store_id')
        staff_id = data.get('staff_id')
        staff_code = data.get('staff_code')
        # 若提供員工編號，嘗試映射 staff_id
        if staff_code and not staff_id:
            try:
                conn_lookup = sqlite3.connect(DATABASE_PATH, timeout=10)
                cur_lookup = conn_lookup.cursor()
                cur_lookup.execute('SELECT id FROM staff WHERE staff_code = ?', (staff_code,))
                r = cur_lookup.fetchone()
                conn_lookup.close()
                if r:
                    staff_id = r[0]
            except Exception as _:
                pass
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        # 更新用戶基本資料
        cursor.execute('''
            UPDATE users SET full_name = ?, email = ?, status = ?, store_id = ?, staff_id = ?, staff_code = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (full_name, email, status, store_id, staff_id, staff_code, user_id))
        # 更新用戶角色（先刪除再新增）
        cursor.execute('DELETE FROM user_roles WHERE user_id = ?', (user_id,))
        for role_id in role_ids:
            cursor.execute('INSERT INTO user_roles (user_id, role_id) VALUES (?, ?)', (user_id, role_id))
        conn.commit()
        conn.close()
        log_operation(session['user_id'], 'update', 'user', f'更新用戶: {full_name}')
        return jsonify({'success': True, 'message': '用戶已更新'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/roles/<int:role_id>', methods=['GET'])
@login_required
@permission_required('role.view')
def api_get_role(role_id):
    """獲取單一角色詳情"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT id, name, display_name, description, record_scope, is_system_role
            FROM roles WHERE id = ?
        ''', (role_id,))
        role = cursor.fetchone()
        if not role:
            conn.close()
            return jsonify({'success': False, 'message': '角色不存在'}), 404
        # 查詢角色的權限ID
        cursor.execute('SELECT permission_id FROM role_permissions WHERE role_id = ?', (role_id,))
        perm_rows = cursor.fetchall()
        permission_ids = [row[0] for row in perm_rows]
        role_data = {
            'id': role[0],
            'name': role[1],
            'display_name': role[2],
            'description': role[3],
            'record_scope': role[4] or 'all',
            'is_system_role': bool(role[5]),
            'permission_ids': permission_ids
        }
        conn.close()
        return jsonify({'success': True, 'role': role_data})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/roles/<int:role_id>', methods=['PUT'])
@login_required
@permission_required('role.edit')
def api_update_role(role_id):
    """更新角色詳情"""
    try:
        data = request.get_json()
        display_name = data.get('display_name')
        description = data.get('description')
        permission_ids = data.get('permission_ids', [])
        record_scope = data.get('record_scope', 'all')
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        # 更新角色基本資料
        cursor.execute('''
            UPDATE roles SET display_name = ?, description = ?, record_scope = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (display_name, description, record_scope, role_id))
        # 更新角色權限（先刪除再新增）
        cursor.execute('DELETE FROM role_permissions WHERE role_id = ?', (role_id,))
        for perm_id in permission_ids:
            cursor.execute('INSERT INTO role_permissions (role_id, permission_id) VALUES (?, ?)', (role_id, perm_id))
        conn.commit()
        conn.close()
        return jsonify({'success': True, 'message': '角色已更新'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/roles/<int:role_id>', methods=['DELETE'])
@login_required
@permission_required('role.delete')
def api_delete_role(role_id):
    """刪除角色（允許刪除任何角色，包括系統角色）"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        # 檢查角色是否存在
        cursor.execute('SELECT id, display_name FROM roles WHERE id = ?', (role_id,))
        role = cursor.fetchone()
        if not role:
            conn.close()
            return jsonify({'success': False, 'message': '角色不存在'}), 404
        # 刪除角色相關的權限和用戶關聯
        cursor.execute('DELETE FROM role_permissions WHERE role_id = ?', (role_id,))
        cursor.execute('DELETE FROM user_roles WHERE role_id = ?', (role_id,))
        # 刪除角色本身
        cursor.execute('DELETE FROM roles WHERE id = ?', (role_id,))
        conn.commit()
        conn.close()
        log_operation(session['user_id'], 'delete', 'role', f'刪除角色: {role[1]}')
        return jsonify({'success': True, 'message': '角色刪除成功'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/users/<int:user_id>', methods=['DELETE'])
@login_required
@permission_required('user.delete')
def api_delete_user(user_id):
    """刪除用戶（允許刪除任何用戶，包括超級管理員）"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        # 檢查用戶是否存在
        cursor.execute('SELECT username FROM users WHERE id = ?', (user_id,))
        user = cursor.fetchone()
        if not user:
            conn.close()
            return jsonify({'success': False, 'message': '用戶不存在'}), 404
        # 刪除用戶相關的角色和權限
        cursor.execute('DELETE FROM user_roles WHERE user_id = ?', (user_id,))
        cursor.execute('DELETE FROM user_permissions WHERE user_id = ?', (user_id,))
        # 刪除用戶本身
        cursor.execute('DELETE FROM users WHERE id = ?', (user_id,))
        conn.commit()
        conn.close()
        log_operation(session['user_id'], 'delete', 'user', f'刪除用戶: {user[0]}')
        return jsonify({'success': True, 'message': '用戶刪除成功'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/my_modules', methods=['GET'])
@login_required
def api_my_modules():
    """回傳當前用戶有 CRUD 權限的模組清單"""
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'success': False, 'modules': []})
    permissions = get_user_permissions(user_id)
    # 只要有 CRUD 任一權限就算有該模組
    crud_actions = {'create', 'view', 'update', 'delete'}
    modules = set()
    for perm in permissions:
        if perm['granted'] and perm['action'] in crud_actions:
            modules.add(perm['module'])
    return jsonify({'success': True, 'modules': sorted(list(modules))})

@app.route('/api/my_store', methods=['GET'])
@login_required
def api_my_store():
    """獲取當前用戶的分店信息（已修改為返回None，讓用戶手動選擇分店）"""
    try:
        user_id = session.get('user_id')
        username = session.get('username')
        print(f"[DEBUG] /api/my_store 被調用 - 用戶ID: {user_id}, 用戶名: {username}")
        
        if not user_id:
            print(f"[DEBUG] 用戶未登入")
            return jsonify({'success': False, 'message': '用戶未登入'}), 401
        
        # 現在返回 None，讓前端顯示所有分店選項
        print(f"[DEBUG] 返回 None 讓用戶手動選擇分店")
        return jsonify({'success': True, 'store_id': None, 'store_name': None})
            
    except Exception as e:
        print(f"獲取用戶分店信息錯誤: {e}")
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/my_permissions', methods=['GET'])
@login_required
def api_my_permissions():
    """回傳用戶對所有模組的 CRUD 權限和用戶資訊"""
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'success': False, 'permissions': {}, 'user_info': None})
    
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        # 獲取用戶詳細資訊
        cursor.execute('''
            SELECT u.id, u.username, u.full_name, u.email, u.store_id, s.store_name
            FROM users u
            LEFT JOIN stores s ON u.store_id = s.id
            WHERE u.id = ?
        ''', (user_id,))
        user_data = cursor.fetchone()
        
        user_info = None
        if user_data:
            user_info = {
                'id': user_data[0],
                'username': user_data[1],
                'full_name': user_data[2],
                'email': user_data[3],
                'store_id': user_data[4],
                'store_name': user_data[5]
            }
        
        # 獲取權限資訊
        permissions = get_user_permissions(user_id)
        perm_map = {}
        for perm in permissions:
            if perm['granted']:
                mod = (perm['module'] or '').lower()
                if mod not in perm_map:
                    perm_map[mod] = set()
                perm_map[mod].add(perm['action'])
        # 轉成 list 方便前端處理
        perm_map = {k: list(v) for k, v in perm_map.items()}
        
        conn.close()
        return jsonify({
            'success': True, 
            'permissions': perm_map,
            'user_info': user_info
        })
    except Exception as e:
        return jsonify({'success': False, 'permissions': {}, 'user_info': None, 'error': str(e)})

# 出入貨記錄 API
@app.route('/api/stock_records', methods=['GET'])
@login_required
def api_get_stock_records():
    """獲取出入貨記錄"""
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # 獲取查詢參數
        product_id = request.args.get('product_id')
        
        query = '''
            SELECT id, timestamp, store, employee, product_id, product_name, 
                   quantity, unit, cost, unit_price, supplier_customer, notes, type,
                   created_at, updated_at
            FROM stock_records
        '''
        params = []
        
        if product_id:
            query += ' WHERE product_id = ?'
            params.append(product_id)
        
        query += ' ORDER BY created_at DESC'
        
        cursor.execute(query, params)
        records = cursor.fetchall()
        
        # 轉換為字典格式
        result = []
        for record in records:
            result.append({
                'id': record[0],
                'timestamp': record[1],
                'store': record[2],
                'employee': record[3],
                'product_id': record[4],
                'product_name': record[5],
                'quantity': record[6],
                'unit': record[7],
                'cost': record[8],
                'unit_price': record[9],
                'supplier_customer': record[10],
                'notes': record[11],
                'type': record[12],
                'created_at': record[13],
                'updated_at': record[14]
            })
        
        conn.close()
        return jsonify({'success': True, 'data': result})
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/stock_records', methods=['POST'])
@login_required
def api_create_stock_record():
    """創建出入貨記錄"""
    try:
        data = request.get_json()
        print(f"收到創建出貨記錄請求: {data}")
        
        # 驗證必填字段
        required_fields = ['timestamp', 'store', 'employee', 'product_id', 'product_name', 'quantity', 'type']
        for field in required_fields:
            if not data.get(field):
                print(f"缺少必填字段: {field}")
                return jsonify({'success': False, 'error': f'缺少必填字段: {field}'}), 400
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # 準備插入數據
        insert_data = (
            data['timestamp'],
            data['store'],
            data['employee'],
            data['product_id'],
            data['product_name'],
            data['quantity'],
            data.get('unit'),
            data.get('cost'),
            data.get('unit_price'),
            data.get('supplier_customer'),
            data.get('notes'),
            data['type']
        )
        
        print(f"插入數據: {insert_data}")
        
        cursor.execute('''
            INSERT INTO stock_records 
            (timestamp, store, employee, product_id, product_name, quantity, unit, cost, unit_price, supplier_customer, notes, type)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', insert_data)
        
        record_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        print(f"出貨記錄創建成功，ID: {record_id}")
        return jsonify({'success': True, 'id': record_id, 'message': '記錄創建成功'})
        
    except Exception as e:
        print(f"創建出貨記錄時發生錯誤: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/stock_records/<int:record_id>', methods=['DELETE'])
@login_required
def api_delete_stock_record(record_id):
    """刪除出入貨記錄"""
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # 檢查記錄是否存在
        cursor.execute('SELECT id FROM stock_records WHERE id = ?', (record_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({'success': False, 'error': '記錄不存在'}), 404
        
        # 刪除記錄
        cursor.execute('DELETE FROM stock_records WHERE id = ?', (record_id,))
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'message': '記錄刪除成功'})
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/stock_records/<int:record_id>', methods=['GET'])
@login_required
def api_get_stock_record(record_id):
    """獲取單筆出入貨記錄"""
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT id, timestamp, store, employee, product_id, product_name, quantity, unit, cost, unit_price, supplier_customer, notes, type, created_at, updated_at
            FROM stock_records WHERE id = ?
        ''', (record_id,))
        row = cursor.fetchone()
        conn.close()
        if not row:
            return jsonify({'success': False, 'error': '記錄不存在'}), 404
        record = {
            'id': row[0],
            'timestamp': row[1],
            'store': row[2],
            'employee': row[3],
            'product_id': row[4],
            'product_name': row[5],
            'quantity': row[6],
            'unit': row[7],
            'cost': row[8],
            'unit_price': row[9],
            'supplier_customer': row[10],
            'notes': row[11],
            'type': row[12],
            'created_at': row[13],
            'updated_at': row[14]
        }
        return jsonify({'success': True, 'data': record})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/stock_records/<int:record_id>', methods=['PUT'])
@login_required
def api_update_stock_record(record_id):
    """更新出入貨記錄"""
    try:
        data = request.get_json()
        
        # 驗證必填字段
        required_fields = ['timestamp', 'store', 'employee', 'product_id', 'product_name', 'quantity', 'type']
        for field in required_fields:
            if not data.get(field):
                return jsonify({'success': False, 'error': f'缺少必填字段: {field}'}), 400
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # 檢查記錄是否存在
        cursor.execute('SELECT id FROM stock_records WHERE id = ?', (record_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({'success': False, 'error': '記錄不存在'}), 404
        
        # 更新記錄
        cursor.execute('''
            UPDATE stock_records 
            SET timestamp = ?, store = ?, employee = ?, product_id = ?, product_name = ?, 
                quantity = ?, unit = ?, cost = ?, unit_price = ?, supplier_customer = ?, 
                notes = ?, type = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (
            data['timestamp'],
            data['store'],
            data['employee'],
            data['product_id'],
            data['product_name'],
            data['quantity'],
            data.get('unit'),
            data.get('cost'),
            data.get('unit_price'),
            data.get('supplier_customer'),
            data.get('notes'),
            data['type'],
            record_id
        ))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'message': '記錄更新成功'})
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/stats', methods=['GET'])
@login_required
def api_stats():
    """獲取儀表板統計數據"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        # 會員統計
        cursor.execute('SELECT COUNT(*) FROM members WHERE status = "活躍"')
        total_members = cursor.fetchone()[0] or 0
        
        cursor.execute('SELECT COUNT(*) FROM members')
        member_total = cursor.fetchone()[0] or 0
        
        cursor.execute('SELECT COUNT(*) FROM members WHERE status = "活躍"')
        member_active = cursor.fetchone()[0] or 0
        
        cursor.execute('SELECT COALESCE(SUM(total_amount), 0) FROM members')
        member_total_amount = cursor.fetchone()[0] or 0
        
        # 計算平均消費
        member_avg_amount = member_total_amount / member_total if member_total > 0 else 0
        
        # 本月統計
        cursor.execute('''
            SELECT COUNT(*) FROM billing 
            WHERE strftime('%Y-%m', created_at) = strftime('%Y-%m', 'now')
        ''')
        monthly_invoices = cursor.fetchone()[0] or 0
        
        cursor.execute('''
            SELECT COUNT(*) FROM billing 
            WHERE strftime('%Y-%m', created_at) = strftime('%Y-%m', 'now')
            AND status = '已付款'
        ''')
        monthly_payments = cursor.fetchone()[0] or 0
        
        cursor.execute('''
            SELECT COALESCE(SUM(total_amount), 0) FROM billing 
            WHERE strftime('%Y-%m', created_at) = strftime('%Y-%m', 'now')
        ''')
        monthly_amount = cursor.fetchone()[0] or 0
        
        # 庫存統計
        cursor.execute('SELECT COUNT(*) FROM products')
        inventory_total = cursor.fetchone()[0] or 0
        
        cursor.execute('SELECT COUNT(*) FROM products WHERE status = "啟用"')
        inventory_active = cursor.fetchone()[0] or 0
        
        cursor.execute('SELECT COALESCE(SUM(price * stock_quantity), 0) FROM products')
        inventory_value = cursor.fetchone()[0] or 0
        
        cursor.execute('SELECT COUNT(*) FROM products WHERE stock_quantity < min_stock_level')
        inventory_low = cursor.fetchone()[0] or 0
        
        cursor.execute('''
            SELECT COUNT(*) FROM products 
            WHERE expiry_date IS NOT NULL 
            AND expiry_date <= date('now', '+30 days')
        ''')
        inventory_expiring = cursor.fetchone()[0] or 0
        
        # 套票統計
        cursor.execute('SELECT COUNT(*) FROM package_types')
        package_types = cursor.fetchone()[0] or 0
        
        cursor.execute('SELECT COALESCE(SUM(price), 0) FROM package_data')
        package_revenue = cursor.fetchone()[0] or 0
        
        cursor.execute('SELECT COUNT(*) FROM package_data')
        package_sold = cursor.fetchone()[0] or 0
        
        cursor.execute('SELECT COUNT(*) FROM package_data WHERE status = "啟用"')
        package_active = cursor.fetchone()[0] or 0
        
        # 付款方式統計
        cursor.execute('''
            SELECT payment_method, COUNT(*) as count 
            FROM billing 
            WHERE payment_method IS NOT NULL 
            GROUP BY payment_method
        ''')
        payment_methods = [{'method': row[0], 'count': row[1]} for row in cursor.fetchall()]
        
        # 本週趨勢（簡化版）
        cursor.execute('''
            SELECT date(created_at) as date, COUNT(*) as count 
            FROM billing 
            WHERE created_at >= date('now', '-7 days')
            GROUP BY date(created_at)
            ORDER BY date
        ''')
        weekly_trend = [{'date': row[0], 'count': row[1]} for row in cursor.fetchall()]
        
        # 優惠券統計
        cursor.execute('SELECT COUNT(*) FROM vouchers')
        voucher_total = cursor.fetchone()[0] or 0
        
        cursor.execute('SELECT COUNT(*) FROM vouchers WHERE status = "已使用"')
        voucher_used = cursor.fetchone()[0] or 0
        
        cursor.execute('SELECT COUNT(*) FROM vouchers WHERE status = "未使用"')
        voucher_unused = cursor.fetchone()[0] or 0
        
        cursor.execute('SELECT COUNT(*) FROM vouchers WHERE status = "已過期"')
        voucher_expired = cursor.fetchone()[0] or 0
        
        # 使用率
        voucher_usage_rate = f'{(voucher_used / voucher_total * 100):.1f}%' if voucher_total > 0 else '0%'
        
        conn.close()
        
        return jsonify({
            'total_members': total_members,
            'monthly_invoices': monthly_invoices,
            'monthly_payments': monthly_payments,
            'monthly_amount': monthly_amount,
            'member_total': member_total,
            'member_active': member_active,
            'member_total_amount': member_total_amount,
            'member_avg_amount': member_avg_amount,
            'inventory_total': inventory_total,
            'inventory_active': inventory_active,
            'inventory_value': inventory_value,
            'inventory_change': '+8%',  # 固定值，可以後續改為動態計算
            'inventory_low': inventory_low,
            'inventory_expiring': inventory_expiring,
            'package_types': package_types,
            'package_revenue': package_revenue,
            'package_sold': package_sold,
            'package_active': package_active,
            'sms_sent': 2456,  # 固定值，可以後續改為動態計算
            'sms_growth': '+15%',
            'sms_delivered': 2340,
            'sms_delivery_rate': '95.3%',
            'sms_responses': 468,
            'sms_response_rate': '20%',
            'sms_balance': 1200,
            'sms_remaining': 800,
            'accounting_income': 485600,  # 固定值，可以後續改為動態計算
            'accounting_income_growth': '+12%',
            'accounting_expense': 156800,
            'accounting_expense_growth': '+5%',
            'accounting_profit': 328800,
            'accounting_profit_rate': '67.7%',
            'accounting_cash': 1245600,
            'report_monthly': 12,
            'report_total': 156,
            'report_pending': 3,
            'report_downloads': 487,
            'voucher_total': voucher_total,
            'voucher_used': voucher_used,
            'voucher_unused': voucher_unused,
            'voucher_expired': voucher_expired,
            'voucher_usage_rate': voucher_usage_rate,
            'payment_methods': payment_methods,
            'weekly_trend': weekly_trend
        })
    except Exception as e:
        print(f"Stats API error: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/debug_session')
@login_required
def debug_session():
    """调试session信息"""
    return jsonify({
        'user_id': session.get('user_id'),
        'username': session.get('username'),
        'full_name': session.get('full_name'),
        'role': session.get('role'),
        'session_keys': list(session.keys())
    })

@app.route('/inspection_records')
@login_required
def inspection_records():
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'inspection_records', '訪問檢查記錄頁面')
    return render_template('inspection_records.html')

@app.route('/package_query')
@login_required
def package_query():
    """套票查詢頁面"""
    # 記錄用戶訪問
    if 'user_id' in session:
        log_operation(session['user_id'], 'view', 'package_query', '訪問套票查詢頁面')
    return render_template('package_query.html')

@app.route('/api/package_query', methods=['GET', 'POST'])
@login_required
def api_package_query():
    """套票查詢API"""
    try:
        # 同時支援 GET 與 POST
        if request.method == 'POST':
            data = request.get_json() or {}
        else:
            # 將查詢字串轉為 dict 結構
            data = {
                'member_id': request.args.get('member_id', '').strip(),
                'member_name': request.args.get('member_name', '').strip(),
                'phone': request.args.get('phone', '').strip(),
                'package_name': request.args.get('package_name', '').strip(),
                'status': request.args.get('status', '').strip(),
                'purchase_date_from': request.args.get('purchase_date_from', '').strip(),
                'purchase_date_to': request.args.get('purchase_date_to', '').strip(),
            }
        
        # 構建查詢條件
        conditions = []
        params = []
        
        # 用于查询使用他人套票的条件（需要单独构建）
        used_others_conditions = []
        used_others_params = []
        
        if data.get('member_id'):
            conditions.append("mp.member_id LIKE ?")
            params.append(f"%{data['member_id']}%")
            used_others_conditions.append("a.member_id LIKE ?")
            used_others_params.append(f"%{data['member_id']}%")
        
        if data.get('member_name'):
            conditions.append("m.member_name LIKE ?")
            params.append(f"%{data['member_name']}%")
            used_others_conditions.append("m.member_name LIKE ?")
            used_others_params.append(f"%{data['member_name']}%")
        
        if data.get('phone'):
            conditions.append("m.phone LIKE ?")
            params.append(f"%{data['phone']}%")
            # 使用他人套票时，通过appointments表关联会员的电话
            used_others_conditions.append("a.customer_phone LIKE ?")
            used_others_params.append(f"%{data['phone']}%")
        
        if data.get('package_name'):
            conditions.append("pt.package_name LIKE ?")
            params.append(f"%{data['package_name']}%")
            used_others_conditions.append("ap.package_name LIKE ?")
            used_others_params.append(f"%{data['package_name']}%")
        
        if data.get('status'):
            if data['status'] == '有效':
                conditions.append("mp.status = '有效' AND mp.expiry_date >= date('now') AND mp.remaining_services > 0")
                used_others_conditions.append("mp.status = '有效' AND mp.expiry_date >= date('now') AND mp.remaining_services > 0")
            elif data['status'] == '已過期':
                conditions.append("mp.expiry_date < date('now')")
                used_others_conditions.append("mp.expiry_date < date('now')")
            elif data['status'] == '已用完':
                conditions.append("mp.remaining_services <= 0")
                used_others_conditions.append("mp.remaining_services <= 0")
        
        if data.get('purchase_date_from'):
            conditions.append("mp.purchase_date >= ?")
            params.append(data['purchase_date_from'])
            used_others_conditions.append("a.appointment_date >= ?")
            used_others_params.append(data['purchase_date_from'])
        
        if data.get('purchase_date_to'):
            conditions.append("mp.purchase_date <= ?")
            params.append(data['purchase_date_to'])
            used_others_conditions.append("a.appointment_date <= ?")
            used_others_params.append(data['purchase_date_to'])
        
        # 構建SQL查詢 - 包含套票购买和使用他人套票的记录
        where_clause = " AND ".join(conditions) if conditions else "1=1"
        
        # 查询1: 该会员购买的套票（member_packages表）
        query_purchased = f"""
            SELECT 
                mp.id,
                mp.member_id,
                m.member_name,
                pt.package_name,
                mp.purchase_date,
                mp.expiry_date,
                mp.total_services,
                mp.used_services,
                mp.remaining_services,
                mp.status,
                mp.purchase_invoice_number,
                'purchase' as record_type  -- 标记为购买记录
            FROM member_packages mp
            LEFT JOIN members m ON mp.member_id = m.member_id
            LEFT JOIN package_types pt ON mp.package_type_id = pt.id
            WHERE {where_clause}
        """
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        packages = []
        
        # 执行购买套票查询
        cursor.execute(query_purchased, params)
        for row in cursor.fetchall():
            # 将 Row 对象转换为字典以便使用 .get() 方法
            row_dict = dict(row)
            packages.append({
                'id': row['id'],
                'member_id': row['member_id'],
                'member_name': row['member_name'],
                'package_name': row['package_name'],
                'purchase_date': row['purchase_date'],
                'expiry_date': row['expiry_date'],
                'total_services': row['total_services'],
                'used_services': row['used_services'],
                'remaining_services': row['remaining_services'],
                'status': row['status'],
                'purchase_invoice_number': row_dict.get('purchase_invoice_number'),
                'record_type': row['record_type'],
                'package_owner_member_id': None,
                'package_owner_name': None
            })
        
        # 查询2: 该会员使用他人套票的记录（通过appointment_packages关联appointments表）
        # 如果有任何查询条件（member_id, member_name, phone），都要查询使用他人套票的记录
        if used_others_conditions or data.get('member_id') or data.get('member_name') or data.get('phone'):
            used_where_clause = " AND ".join(used_others_conditions) if used_others_conditions else "1=1"
            query_used_others = f"""
                SELECT 
                    ap.member_package_id as id,
                    a.member_id,  -- 使用者的member_id（预约客户的member_id）
                    m.member_name,
                    ap.package_name,
                    a.appointment_date as purchase_date,  -- 使用预约日期
                    NULL as expiry_date,
                    mp.total_services,
                    mp.used_services,
                    mp.remaining_services,
                    mp.status,
                    'used_others' as record_type,  -- 标记为使用他人套票记录
                    ap.package_owner_member_id,  -- 套票拥有者的member_id
                    ap.package_owner_name  -- 套票拥有者的姓名
                FROM appointment_packages ap
                INNER JOIN appointments a ON ap.appointment_id = a.id
                LEFT JOIN members m ON a.member_id = m.member_id
                LEFT JOIN member_packages mp ON ap.member_package_id = mp.id
                WHERE {used_where_clause}
            """
            cursor.execute(query_used_others, used_others_params)
            for row in cursor.fetchall():
                # 将 Row 对象转换为字典以便使用 .get() 方法
                row_dict = dict(row)
                packages.append({
                    'id': row['id'],
                    'member_id': row['member_id'],
                    'member_name': row['member_name'],
                    'package_name': row['package_name'],
                    'purchase_date': row['purchase_date'],
                    'expiry_date': row['expiry_date'],
                    'total_services': row['total_services'],
                    'used_services': row['used_services'],
                    'remaining_services': row['remaining_services'],
                    'status': row['status'],
                    'record_type': row['record_type'],
                    'package_owner_member_id': row_dict.get('package_owner_member_id'),
                    'package_owner_name': row_dict.get('package_owner_name')
                })
        
        # ✅ 合并相同会员ID和套票名称的记录，累加次数
        merged_packages = {}  # 使用(member_id, package_name)作为key
        
        for pkg in packages:
            # 使用member_id和package_name作为合并key
            merge_key = (pkg.get('member_id'), pkg.get('package_name'))
            
            if merge_key not in merged_packages:
                # 第一条记录，直接添加
                merged_packages[merge_key] = {
                    'id': pkg.get('id'),  # 保留第一个ID
                    'ids': [str(pkg.get('id'))],  # 保存所有ID的列表
                    'member_id': pkg.get('member_id'),
                    'member_name': pkg.get('member_name'),
                    'package_name': pkg.get('package_name'),
                    'purchase_date': pkg.get('purchase_date'),  # 最早的购买日期
                    'expiry_date': pkg.get('expiry_date'),  # 最晚的到期日期
                    'total_services': int(pkg.get('total_services', 0) or 0),
                    'used_services': int(pkg.get('used_services', 0) or 0),
                    'remaining_services': int(pkg.get('remaining_services', 0) or 0),
                    'status': pkg.get('status', '有效'),
                    'record_type': pkg.get('record_type', 'purchase'),
                    'package_owner_member_id': pkg.get('package_owner_member_id'),
                    'package_owner_name': pkg.get('package_owner_name')
                }
            else:
                # 已存在相同key的记录，合并数据
                merged = merged_packages[merge_key]
                pkg_id = str(pkg.get('id'))
                if pkg_id and pkg_id not in merged['ids']:
                    merged['ids'].append(pkg_id)
                
                # 累加次数
                merged['total_services'] += int(pkg.get('total_services', 0) or 0)
                merged['used_services'] += int(pkg.get('used_services', 0) or 0)
                merged['remaining_services'] += int(pkg.get('remaining_services', 0) or 0)
                
                # 更新购买日期（取最早的）
                pkg_purchase_date = pkg.get('purchase_date')
                if pkg_purchase_date and str(pkg_purchase_date).strip():
                    current_purchase_date = merged.get('purchase_date')
                    if not current_purchase_date or not str(current_purchase_date).strip():
                        merged['purchase_date'] = pkg_purchase_date
                    elif str(pkg_purchase_date) < str(current_purchase_date):
                        merged['purchase_date'] = pkg_purchase_date
                
                # 更新到期日期（取最晚的）
                pkg_expiry_date = pkg.get('expiry_date')
                if pkg_expiry_date and str(pkg_expiry_date).strip():
                    current_expiry_date = merged.get('expiry_date')
                    if not current_expiry_date or not str(current_expiry_date).strip():
                        merged['expiry_date'] = pkg_expiry_date
                    elif str(pkg_expiry_date) > str(current_expiry_date):
                        merged['expiry_date'] = pkg_expiry_date
                
                # 更新状态（根据剩余次数判断）
                if merged['remaining_services'] <= 0:
                    merged['status'] = '已用完'
                elif merged['status'] == '已用完' and merged['remaining_services'] > 0:
                    # 如果合并后剩余次数大于0，状态应该是"有效"
                    merged['status'] = '有效'
        
        # 转换为列表，并最终更新状态
        unique_packages = []
        for pkg in merged_packages.values():
            # 最终状态判断：根据剩余次数
            if pkg['remaining_services'] <= 0:
                pkg['status'] = '已用完'
            elif pkg.get('status') not in ['有效', '已用完', '已過期']:
                pkg['status'] = '有效'
            unique_packages.append(pkg)
        
        # 按购买日期排序
        unique_packages.sort(key=lambda x: x['purchase_date'] or '', reverse=True)
        
        # ✅ 添加分页支持
        page = int(data.get('page', 1))
        page_size = int(data.get('page_size', 20))  # 默认每页20条
        
        total_count = len(unique_packages)
        total_pages = (total_count + page_size - 1) // page_size if total_count > 0 else 1
        
        # 计算分页范围
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        paginated_packages = unique_packages[start_idx:end_idx]
        
        conn.close()
        
        return jsonify({
            'success': True,
            'packages': paginated_packages,
            'pagination': {
                'page': page,
                'page_size': page_size,
                'total_count': total_count,
                'total_pages': total_pages
            }
        })
        
    except Exception as e:
        print(f"Package query API error: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/package_detail/<int:package_id>')
@login_required
def api_package_detail(package_id):
    """套票詳情API"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        query = """
            SELECT 
                mp.id,
                mp.member_id,
                m.member_name,
                pt.package_name,
                mp.purchase_date,
                mp.expiry_date,
                mp.total_services,
                mp.used_services,
                mp.remaining_services,
                mp.status,
                mp.purchase_amount,
                mp.notes,
                mp.purchase_invoice_number
            FROM member_packages mp
            LEFT JOIN members m ON mp.member_id = m.member_id
            LEFT JOIN package_types pt ON mp.package_type_id = pt.id
            WHERE mp.id = ?
        """
        
        cursor.execute(query, (package_id,))
        row = cursor.fetchone()
        
        if not row:
            return jsonify({
                'success': False,
                'error': '套票記錄不存在'
            }), 404
        
        package = {
            'id': row[0],
            'member_id': row[1],
            'member_name': row[2],
            'package_name': row[3],
            'purchase_date': row[4],
            'expiry_date': row[5],
            'total_services': row[6],
            'used_services': row[7],
            'remaining_services': row[8],
            'status': row[9],
            'purchase_amount': row[10],
            'notes': row[11],
            'purchase_invoice_number': row[12] if len(row) > 12 else None
        }
        
        conn.close()
        
        return jsonify({
            'success': True,
            'package': package
        })
        
    except Exception as e:
        print(f"Package detail API error: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/package_usage/<int:package_id>')
@login_required
def api_package_usage(package_id):
    """套票使用記錄API"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        query = """
            SELECT 
                usage_date,
                service_description,
                staff_name,
                notes,
                usage_invoice_number
            FROM package_usage
            WHERE member_package_id = ?
            ORDER BY usage_date DESC
        """
        
        cursor.execute(query, (package_id,))
        
        usage_records = []
        for row in cursor.fetchall():
            # 清理 usage_invoice_number：如果是 'nan' 或空字符串，返回 None
            usage_invoice = row[4] if len(row) > 4 else None
            if usage_invoice:
                usage_invoice_str = str(usage_invoice).strip()
                if usage_invoice_str.lower() in ['nan', 'none', 'null', 'n/a', 'na', '']:
                    usage_invoice = None
                else:
                    usage_invoice = usage_invoice_str
            else:
                usage_invoice = None
            
            usage_records.append({
                'usage_date': row[0],
                'service_description': row[1],
                'staff_name': row[2],
                'notes': row[3],
                'usage_invoice_number': usage_invoice
            })
        
        conn.close()
        
        return jsonify({
            'success': True,
            'usage_records': usage_records
        })
        
    except Exception as e:
        print(f"Package usage API error: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/package_query/export', methods=['GET'])
@login_required
def api_export_package_query():
    """匯出套票查詢結果為Excel"""
    try:
        import io
        from datetime import datetime
        
        # 獲取查詢條件（與api_package_query相同）
        data = {
            'member_id': request.args.get('member_id', '').strip(),
            'member_name': request.args.get('member_name', '').strip(),
            'phone': request.args.get('phone', '').strip(),
            'package_name': request.args.get('package_name', '').strip(),
            'status': request.args.get('status', '').strip(),
            'purchase_date_from': request.args.get('purchase_date_from', '').strip(),
            'purchase_date_to': request.args.get('purchase_date_to', '').strip(),
        }
        
        # 使用與api_package_query相同的查詢邏輯
        conditions = []
        params = []
        
        if data.get('member_id'):
            conditions.append("mp.member_id LIKE ?")
            params.append(f"%{data['member_id']}%")
        
        if data.get('member_name'):
            conditions.append("m.member_name LIKE ?")
            params.append(f"%{data['member_name']}%")
        
        if data.get('phone'):
            conditions.append("m.phone LIKE ?")
            params.append(f"%{data['phone']}%")
        
        if data.get('package_name'):
            conditions.append("pt.package_name LIKE ?")
            params.append(f"%{data['package_name']}%")
        
        if data.get('status'):
            if data['status'] == '有效':
                conditions.append("mp.status = '有效' AND mp.expiry_date >= date('now') AND mp.remaining_services > 0")
            elif data['status'] == '已過期':
                conditions.append("mp.expiry_date < date('now')")
            elif data['status'] == '已用完':
                conditions.append("mp.remaining_services <= 0")
        
        if data.get('purchase_date_from'):
            conditions.append("mp.purchase_date >= ?")
            params.append(data['purchase_date_from'])
        
        if data.get('purchase_date_to'):
            conditions.append("mp.purchase_date <= ?")
            params.append(data['purchase_date_to'])
        
        where_clause = " AND ".join(conditions) if conditions else "1=1"
        
        # 查詢套票資料（包含會員資訊）
        query = f"""
            SELECT 
                mp.member_id,
                mp.purchase_date,
                m.name_en,
                m.member_name as name_zh,
                m.referrer,
                m.phone,
                m.id_number,
                pt.package_name,
                mp.total_services,
                mp.purchase_amount,
                mp.expiry_date,
                mp.notes,
                mp.id as package_id
            FROM member_packages mp
            LEFT JOIN members m ON mp.member_id = m.member_id
            LEFT JOIN package_types pt ON mp.package_type_id = pt.id
            WHERE {where_clause}
            ORDER BY mp.purchase_date DESC, mp.id DESC
        """
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute(query, params)
        rows = cursor.fetchall()
        
        # 獲取每個套票的使用日期（從package_usage表）
        package_ids = [row['package_id'] for row in rows if row['package_id']]
        usage_dates_map = {}
        if package_ids:
            placeholders = ','.join(['?'] * len(package_ids))
            cursor.execute(f"""
                SELECT member_package_id, MIN(usage_date) as first_usage_date
                FROM package_usage
                WHERE member_package_id IN ({placeholders})
                GROUP BY member_package_id
            """, package_ids)
            for usage_row in cursor.fetchall():
                usage_dates_map[usage_row['member_package_id']] = usage_row['first_usage_date']
        
        conn.close()
        
        # 準備導出數據
        export_data = []
        for row in rows:
            package_id = row['package_id']
            usage_date = usage_dates_map.get(package_id, '')
            
            export_data.append({
                '會員號碼': row['member_id'] or '',
                '購買日期': row['purchase_date'] or '',
                '英文名': row['name_en'] or '',
                '中文名': row['name_zh'] or '',
                '介紹人': row['referrer'] or '',
                '電話': row['phone'] or '',
                '證件號碼': row['id_number'] or '',
                '購買產品': row['package_name'] or '',
                '購買數量': row['total_services'] or 1,
                '價錢': row['purchase_amount'] or 0,
                '使用日期': usage_date,
                '註釋': row['notes'] or ''
            })
        
        # 轉換為DataFrame
        df = pd.DataFrame(export_data)
        
        # 生成Excel文件
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='套票查詢結果')
            
            # 調整欄寬
            worksheet = writer.sheets['套票查詢結果']
            for column in worksheet.columns:
                max_length = 0
                column_letter = column[0].column_letter
                for cell in column:
                    try:
                        if len(str(cell.value)) > max_length:
                            max_length = len(str(cell.value))
                    except:
                        pass
                adjusted_width = min(max_length + 2, 50)
                worksheet.column_dimensions[column_letter].width = adjusted_width
        
        output.seek(0)
        
        # 生成檔名
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"套票查詢結果_{timestamp}.xlsx"
        
        # 記錄操作日誌
        if 'user_id' in session:
            log_operation(session['user_id'], 'export', 'package_query', f'匯出套票查詢結果: {len(export_data)}筆')
        
        return send_file(
            output,
            as_attachment=True,
            download_name=filename,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        
    except Exception as e:
        print(f"匯出套票查詢結果時發生錯誤: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/package_query/import', methods=['POST'])
@login_required
def api_import_package_query():
    """匯入套票資料從Excel"""
    try:
        import io
        from datetime import datetime, timedelta
        
        if 'csvFile' not in request.files:
            return jsonify({'success': False, 'error': '未找到Excel檔案'}), 400
        
        file = request.files['csvFile']
        if file.filename == '':
            return jsonify({'success': False, 'error': '未選擇檔案'}), 400
        
        # ✅ 根據檔案類型讀取（支援 Excel 和 CSV）
        filename = file.filename.lower()
        try:
            if filename.endswith('.csv'):
                # 讀取CSV檔案（支援多種編碼）
                file_content = file.read()
                file.seek(0)  # 重置文件指針
                
                # 嘗試UTF-8-sig編碼（帶BOM，Excel導出CSV常用）
                try:
                    file_str = file_content.decode('utf-8-sig')
                    from io import StringIO
                    df = pd.read_csv(StringIO(file_str))
                except UnicodeDecodeError:
                    try:
                        # 嘗試UTF-8編碼
                        file_str = file_content.decode('utf-8')
                        from io import StringIO
                        df = pd.read_csv(StringIO(file_str))
                    except UnicodeDecodeError:
                        # 嘗試GBK編碼（中文Windows常用）
                        file_str = file_content.decode('gbk')
                        from io import StringIO
                        df = pd.read_csv(StringIO(file_str))
            else:
                # 讀取Excel檔案
                df = pd.read_excel(file, sheet_name=0)
        except Exception as e:
            return jsonify({'success': False, 'error': f'讀取檔案失敗: {str(e)}'}), 400
        
        # 欄位映射（支援多種可能的欄位名稱）
        column_mapping = {
            '會員號碼': ['會員號碼', '會員編號', 'member_id', 'Member ID'],
            '購買日期': ['購買日期', 'Purchase Date', 'purchase_date'],
            '英文名': ['英文名', 'English Name', 'name_en'],
            '中文名': ['中文名', 'Chinese Name', 'name_zh', 'member_name'],
            '介紹人': ['介紹人', 'Referrer', 'referrer'],
            '電話': ['電話', 'Phone', 'phone'],
            '證件號碼': ['證件號碼', 'Document Number', 'id_number'],
            '購買產品': ['購買產品', 'Purchased Product', 'package_name'],
            '購買數量': ['購買數量', 'Purchase Quantity', 'total_services'],
            '價錢': ['價錢', 'Price', 'price', 'purchase_amount'],
            '使用日期': ['使用日期', 'Usage Date', 'usage_date'],
            '購買發票編號': ['購買發票編號', '購買發票', 'Purchase Invoice', 'purchase_invoice', '購買單據編號', '購買單據', '發票編號', 'Invoice Number', 'invoice_number'],
            '使用發票編號': ['使用發票編號', '使用發票', 'Usage Invoice', 'usage_invoice', '使用單據編號', '使用單據', '使用這張套票的發票編號', '使用這張套票的發票', 'Invoice number for this ticket package'],
            '註釋': ['註釋', 'Notes', 'notes']
        }
        
        # 標準化欄位名稱
        normalized_df = pd.DataFrame()
        for standard_name, possible_names in column_mapping.items():
            for col in df.columns:
                if col in possible_names:
                    normalized_df[standard_name] = df[col]
                    break
        
        if normalized_df.empty:
            return jsonify({'success': False, 'error': 'Excel檔案格式不正確，請檢查欄位名稱'}), 400
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=60, check_same_thread=False)
        cursor = conn.cursor()
        
        # ✅ 确保数据库字段存在（如果迁移代码没有执行）
        try:
            # 检查 member_packages 表的字段
            cursor.execute("PRAGMA table_info(member_packages)")
            member_pkg_columns = [column[1] for column in cursor.fetchall()]
            
            if 'purchase_invoice_number' not in member_pkg_columns:
                cursor.execute('ALTER TABLE member_packages ADD COLUMN purchase_invoice_number TEXT')
                conn.commit()
                print("✅ 已添加 member_packages.purchase_invoice_number 字段")
            
            # 检查 package_usage 表的字段
            cursor.execute("PRAGMA table_info(package_usage)")
            pkg_usage_columns = [column[1] for column in cursor.fetchall()]
            
            if 'usage_invoice_number' not in pkg_usage_columns:
                cursor.execute('ALTER TABLE package_usage ADD COLUMN usage_invoice_number TEXT')
                conn.commit()
                print("✅ 已添加 package_usage.usage_invoice_number 字段")
        except Exception as e:
            print(f"⚠️ 检查数据库字段时出错（非致命）: {e}")
            # 继续执行，不中断导入
        
        success_count = 0
        error_count = 0
        errors = []
        
        for index, row in normalized_df.iterrows():
            try:
                member_id = str(row.get('會員號碼', '')).strip()
                purchase_date_str = str(row.get('購買日期', '')).strip()
                package_name = str(row.get('購買產品', '')).strip()
                
                # 驗證必填欄位
                if not member_id:
                    errors.append({'row': index + 2, 'error': '會員號碼為空'})
                    error_count += 1
                    continue
                
                if not package_name:
                    errors.append({'row': index + 2, 'error': '購買產品為空'})
                    error_count += 1
                    continue
                
                # 處理購買日期
                purchase_date = None
                if purchase_date_str:
                    try:
                        # 嘗試多種日期格式
                        if isinstance(purchase_date_str, pd.Timestamp):
                            purchase_date = purchase_date_str.strftime('%Y-%m-%d')
                        else:
                            # 嘗試解析日期字符串
                            for fmt in ['%Y-%m-%d', '%d/%m/%Y', '%Y/%m/%d', '%d-%m-%Y']:
                                try:
                                    purchase_date = datetime.strptime(str(purchase_date_str), fmt).strftime('%Y-%m-%d')
                                    break
                                except:
                                    continue
                    except:
                        pass
                
                if not purchase_date:
                    purchase_date = datetime.now().strftime('%Y-%m-%d')
                
                # 查找或創建會員
                cursor.execute('SELECT member_id FROM members WHERE member_id = ?', (member_id,))
                member_exists = cursor.fetchone()
                
                if not member_exists:
                    # 創建新會員
                    name_zh = str(row.get('中文名', '')).strip() or ''
                    name_en = str(row.get('英文名', '')).strip() or ''
                    phone = str(row.get('電話', '')).strip() or ''
                    id_number = str(row.get('證件號碼', '')).strip() or ''
                    referrer = str(row.get('介紹人', '')).strip() or ''
                    
                    cursor.execute('''
                        INSERT INTO members (member_id, member_name, name_en, phone, id_number, referrer, join_date, status)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (member_id, name_zh, name_en, phone, id_number, referrer, purchase_date, '有效'))
                
                # ✅ 查找套票類型（使用value字段，這個字段肯定存在）
                try:
                    # 查詢套票類型，使用value字段作為默認服務次數
                    cursor.execute('SELECT id, value FROM package_types WHERE package_name = ? ORDER BY id DESC LIMIT 1', (package_name,))
                    package_type = cursor.fetchone()
                    
                    if not package_type:
                        # ✅ 如果找不到套票類型，自動創建一個新的套票類型，有效期為一年（365天）
                        print(f"⚠️  找不到套票類型: {package_name}，正在自動創建...")
                        
                        # 獲取價格信息（用於創建套票）
                        purchase_amount = float(row.get('價錢', 0)) if pd.notna(row.get('價錢')) else 0
                        
                        # 獲取購買數量（作為套票的value，即服務次數）
                        purchase_qty_raw = row.get('購買數量', '')
                        default_value = 1  # 默認服務次數
                        if purchase_qty_raw is not None and pd.notna(purchase_qty_raw):
                            try:
                                import re
                                qty_str = str(purchase_qty_raw).strip().replace(',', '').replace(' ', '')
                                numbers = re.findall(r'\d+', qty_str)
                                if numbers:
                                    qty_value = int(numbers[0])
                                    if 1 <= qty_value <= 1000:
                                        default_value = qty_value
                            except (ValueError, TypeError):
                                pass
                        
                        # 生成package_id（使用package_name，如果已存在則添加時間戳）
                        package_id = package_name
                        cursor.execute('SELECT id FROM package_types WHERE package_id = ?', (package_id,))
                        if cursor.fetchone():
                            # 如果package_id已存在，添加時間戳使其唯一
                            package_id = f"{package_name}_{datetime.now().strftime('%Y%m%d%H%M%S')}"
                        
                        # 設置默認值
                        main_category = '其他'  # 默認主類別
                        sub_category = ''  # 默認次類別
                        validity_days = 365  # 有效期一年
                        status = '啟用'
                        
                        # 創建新的套票類型
                        cursor.execute('''
                            INSERT INTO package_types (package_id, package_name, main_category, sub_category, 
                                                      original_price, package_price, price, value, validity_days, 
                                                      status, created_at, updated_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                        ''', (package_id, package_name, main_category, sub_category, 
                              purchase_amount, purchase_amount, purchase_amount, default_value, 
                              validity_days, status))
                        
                        # 同步插入 package_data
                        cursor.execute('''
                            INSERT INTO package_data (package_code, package_name, main_category, sub_category, 
                                                     price, value, validity_days, status, created_at, updated_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'))
                        ''', (package_id, package_name, main_category, sub_category, 
                              purchase_amount, default_value, validity_days, status))
                        
                        # 獲取新創建的套票類型ID
                        package_type_id = cursor.lastrowid
                        default_service_count = default_value
                        
                        print(f"✅ 已自動創建套票類型: {package_name} (ID: {package_type_id}, 服務次數: {default_value}, 有效期: {validity_days}天)")
                    else:
                        package_type_id = package_type[0]
                        # value字段可能是小數，轉換為整數（服務次數）
                        value_raw = package_type[1] if len(package_type) > 1 else None
                        if value_raw is not None:
                            try:
                                default_service_count = int(float(value_raw))
                                if default_service_count <= 0:
                                    default_service_count = 1
                            except (ValueError, TypeError):
                                default_service_count = 1
                        else:
                            default_service_count = 1
                        
                except Exception as pkg_error:
                    errors.append({'row': index + 2, 'error': f'查詢或創建套票類型失敗: {str(pkg_error)}'})
                    error_count += 1
                    continue
                
                # ✅ 獲取購買數量（添加數據驗證和清理）
                purchase_qty_raw = row.get('購買數量', '')
                total_services = None
                
                # 嘗試從Excel讀取購買數量
                if purchase_qty_raw is not None and pd.notna(purchase_qty_raw):
                    try:
                        # 清理數據：移除空格、轉換為字符串、提取數字
                        qty_str = str(purchase_qty_raw).strip().replace(',', '').replace(' ', '')
                        # 嘗試提取數字（只取數字部分，忽略其他字符）
                        import re
                        numbers = re.findall(r'\d+', qty_str)
                        if numbers:
                            qty_value = int(numbers[0])  # 取第一個數字
                            # ✅ 數據驗證：購買次數應該在合理範圍內（1-1000）
                            if 1 <= qty_value <= 1000:
                                total_services = qty_value
                            else:
                                errors.append({'row': index + 2, 'error': f'購買數量 {qty_value} 不在合理範圍內（1-1000），使用默認值 {default_service_count}'})
                                total_services = int(default_service_count)
                        else:
                            total_services = int(default_service_count)
                    except (ValueError, TypeError) as e:
                        print(f"[WARN] 解析購買數量失敗: {purchase_qty_raw}, 錯誤: {e}")
                        total_services = int(default_service_count)
                else:
                    total_services = int(default_service_count)
                
                # 如果還是沒有有效值，使用默認值
                if total_services is None or total_services <= 0:
                    total_services = int(default_service_count) if default_service_count else 1
                
                # 獲取價格
                purchase_amount = float(row.get('價錢', 0)) if pd.notna(row.get('價錢')) else 0
                
                # 獲取購買發票編號和使用發票編號
                purchase_invoice_raw = row.get('購買發票編號', '')
                usage_invoice_raw = row.get('使用發票編號', '')
                
                # 清理數據：處理 NaN、None、空字符串等
                purchase_invoice = ''
                if purchase_invoice_raw is not None and pd.notna(purchase_invoice_raw):
                    purchase_invoice_str = str(purchase_invoice_raw).strip()
                    if purchase_invoice_str and purchase_invoice_str.lower() not in ['nan', 'none', 'null', 'n/a', 'na', '']:
                        purchase_invoice = purchase_invoice_str
                
                usage_invoice = ''
                if usage_invoice_raw is not None and pd.notna(usage_invoice_raw):
                    usage_invoice_str = str(usage_invoice_raw).strip()
                    if usage_invoice_str and usage_invoice_str.lower() not in ['nan', 'none', 'null', 'n/a', 'na', '']:
                        usage_invoice = usage_invoice_str
                
                # 構建notes字段，包含購買發票編號和使用發票編號
                notes_parts = []
                original_notes = str(row.get('註釋', '')).strip() or ''
                if original_notes:
                    notes_parts.append(original_notes)
                if purchase_invoice:
                    notes_parts.append(f'購買發票: {purchase_invoice}')
                if usage_invoice:
                    notes_parts.append(f'使用發票: {usage_invoice}')
                
                notes = ' | '.join(notes_parts) if notes_parts else ''
                
                # ✅ 最終驗證：確保總次數在合理範圍內
                if total_services > 1000:
                    errors.append({'row': index + 2, 'error': f'購買數量 {total_services} 異常，已限制為1000'})
                    total_services = 1000
                
                # 計算到期日期（假設365天有效期）
                purchase_date_obj = datetime.strptime(purchase_date, '%Y-%m-%d')
                expiry_date = (purchase_date_obj + timedelta(days=365)).strftime('%Y-%m-%d')
                
                # ✅ 檢查是否有使用日期（如果使用日期不為空，應該扣除次數）
                usage_date_str = row.get('使用日期', '')
                has_usage_date = False
                usage_date = None
                
                # 檢查使用日期是否有效（不為空、不為NaN、不是空字符串）
                if usage_date_str is not None and pd.notna(usage_date_str):
                    usage_date_str_clean = str(usage_date_str).strip()
                    # 排除常見的空值表示
                    if usage_date_str_clean and usage_date_str_clean.lower() not in ['nan', 'none', '', 'null', 'n/a', 'na']:
                        try:
                            # 處理使用日期
                            if isinstance(usage_date_str, pd.Timestamp):
                                usage_date = usage_date_str.strftime('%Y-%m-%d')
                                has_usage_date = True
                            else:
                                # 嘗試解析日期字符串（支援多種格式）
                                date_formats = [
                                    '%Y-%m-%d', '%d/%m/%Y', '%Y/%m/%d', '%d-%m-%Y',
                                    '%d/%m/%y', '%d-%m-%y', '%d-%b-%Y', '%d/%b/%Y',
                                    '%d-%b', '%d/%b', '%Y%m%d'
                                ]
                                for fmt in date_formats:
                                    try:
                                        usage_date = datetime.strptime(usage_date_str_clean, fmt).strftime('%Y-%m-%d')
                                        has_usage_date = True
                                        break
                                    except:
                                        continue
                        except Exception as usage_error:
                            print(f"[WARN] 解析使用日期失敗: {usage_error}, 原始值: {usage_date_str}")
                
                # 調試輸出
                if has_usage_date:
                    print(f"[DEBUG] ✅ 檢測到使用日期: {usage_date}, 將扣除1次")
                else:
                    print(f"[DEBUG] ℹ️ 無使用日期或使用日期為空，不扣除次數")
                
                # 如果有使用日期，需要扣除次數
                used_services = 1 if has_usage_date else 0
                remaining_services = max(0, total_services - used_services)
                
                # 插入套票記錄
                cursor.execute('''
                    INSERT INTO member_packages (
                        member_id, package_type_id, purchase_date, expiry_date,
                        total_services, used_services, remaining_services, status,
                        purchase_amount, notes, purchase_invoice_number
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, '有效', ?, ?, ?)
                ''', (member_id, package_type_id, purchase_date, expiry_date, total_services, used_services, remaining_services, purchase_amount, notes, purchase_invoice))
                
                package_id = cursor.lastrowid
                
                # 如果有使用日期，創建使用記錄並確保已扣除次數
                if has_usage_date and usage_date:
                    try:
                        # 構建使用記錄的notes，包含使用發票編號
                        usage_notes_parts = ['從Excel匯入']
                        if usage_invoice:
                            usage_notes_parts.append(f'使用發票: {usage_invoice}')
                        usage_notes = ' | '.join(usage_notes_parts)
                        
                        cursor.execute('''
                            INSERT INTO package_usage (
                                member_package_id, usage_date, service_description, notes, usage_invoice_number
                            ) VALUES (?, ?, ?, ?, ?)
                        ''', (package_id, usage_date, package_name, usage_notes, usage_invoice))
                        
                        # ✅ 驗證：如果套票次數已用完，更新狀態
                        if remaining_services <= 0:
                            cursor.execute('''
                                UPDATE member_packages
                                SET status = '已用完'
                                WHERE id = ?
                            ''', (package_id,))
                        
                        print(f"[DEBUG] ✅ 匯入套票並扣除次數 - 套票ID: {package_id}, 剩餘次數: {remaining_services}")
                    except Exception as usage_error:
                        print(f"創建使用記錄失敗: {usage_error}")
                
                success_count += 1
                
            except Exception as e:
                errors.append({'row': index + 2, 'error': str(e)})
                error_count += 1
                import traceback
                traceback.print_exc()
        
        conn.commit()
        conn.close()
        
        # 記錄操作日誌
        if 'user_id' in session:
            log_operation(session['user_id'], 'import', 'package_query', f'匯入套票資料: 成功{success_count}筆, 失敗{error_count}筆')
        
        return jsonify({
            'success': True,
            'success_count': success_count,
            'error_count': error_count,
            'total_count': len(normalized_df),
            'errors': errors[:50]  # 最多返回50個錯誤
        })
        
    except Exception as e:
        print(f"匯入套票資料時發生錯誤: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/package_query/delete_all', methods=['POST'])
@login_required
def api_delete_all_packages():
    """刪除所有套票記錄"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=60, check_same_thread=False)
        cursor = conn.cursor()
        
        # 統計刪除前的記錄數
        cursor.execute('SELECT COUNT(*) FROM member_packages')
        package_count = cursor.fetchone()[0]
        
        cursor.execute('SELECT COUNT(*) FROM package_usage')
        usage_count = cursor.fetchone()[0]
        
        # 刪除套票使用記錄（先刪除外鍵相關記錄）
        cursor.execute('DELETE FROM package_usage')
        
        # 刪除所有套票記錄
        cursor.execute('DELETE FROM member_packages')
        
        conn.commit()
        conn.close()
        
        # 記錄操作日誌
        if 'user_id' in session:
            log_operation(session['user_id'], 'delete', 'package_query', f'刪除所有套票記錄: {package_count}筆套票, {usage_count}筆使用記錄')
        
        return jsonify({
            'success': True,
            'deleted_count': package_count,
            'deleted_usage_count': usage_count,
            'message': f'已刪除 {package_count} 筆套票記錄和 {usage_count} 筆使用記錄'
        })
        
    except Exception as e:
        print(f"刪除所有套票記錄時發生錯誤: {e}")
        import traceback
        traceback.print_exc()
        if conn:
            conn.rollback()
            conn.close()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/member_packages', methods=['POST'])
@login_required
def api_create_member_package():
    """为会员购买套票"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'success': False, 'message': '缺少请求数据'})
        
        required_fields = ['member_id', 'package_type_id', 'purchase_date', 'purchase_amount']
        for field in required_fields:
            if field not in data:
                return jsonify({'success': False, 'message': f'缺少必要字段: {field}'})
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        # 获取套票类型信息
        cursor.execute("""
            SELECT package_name, value, validity_days
            FROM package_types
            WHERE id = ?
        """, (data['package_type_id'],))
        
        package_info = cursor.fetchone()
        if not package_info:
            conn.close()
            return jsonify({'success': False, 'message': '套票类型不存在'})
        
        package_name, service_count, validity_days = package_info
        
        # 计算到期日期
        purchase_date = datetime.strptime(data['purchase_date'], '%Y-%m-%d')
        if validity_days:
            expiry_date = purchase_date + timedelta(days=validity_days)
        else:
            expiry_date = None
        
        # 插入会员套票记录
        cursor.execute("""
            INSERT INTO member_packages (
                member_id, package_type_id, purchase_date, 
                expiry_date, total_services, remaining_services, 
                purchase_amount, status, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            data['member_id'], data['package_type_id'],
            data['purchase_date'], expiry_date.strftime('%Y-%m-%d') if expiry_date else None,
            service_count, service_count, data['purchase_amount'],
            '有效', data.get('notes', '')
        ))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'message': '套票购买成功'})
        
    except Exception as e:
        print(f"购买套票失败: {e}")
        return jsonify({'success': False, 'message': '购买套票失败'})

@app.route('/api/member_packages/<int:package_id>/use', methods=['POST'])
@login_required
def api_use_member_package(package_id):
    """使用套票服务"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        # 获取套票信息（聯表取得 package_name）
        cursor.execute("""
            SELECT mp.remaining_services, mp.status, mp.member_id, COALESCE(pt.package_name, '')
            FROM member_packages mp
            LEFT JOIN package_types pt ON mp.package_type_id = pt.id
            WHERE mp.id = ?
        """, (package_id,))
        
        package_info = cursor.fetchone()
        if not package_info:
            conn.close()
            return jsonify({'success': False, 'message': '套票不存在'})
        
        remaining_services, status, member_id, package_name = package_info
        
        # 检查套票状态
        if status != '有效':
            conn.close()
            return jsonify({'success': False, 'message': '套票已失效'})
        
        if remaining_services <= 0:
            conn.close()
            return jsonify({'success': False, 'message': '套票次数已用完'})
        
        # 更新剩余次数
        cursor.execute("""
            UPDATE member_packages
            SET remaining_services = remaining_services - 1,
                used_services = used_services + 1
            WHERE id = ?
        """, (package_id,))
        
        # 记录使用历史（兼容欄位結構）
        # 檢查 package_usage 是否存在 member_id 欄位
        try:
            cursor.execute("PRAGMA table_info(package_usage)")
            cols = [c[1] for c in cursor.fetchall()]
            has_member_id_col = 'member_id' in cols
        except Exception:
            has_member_id_col = False

        if has_member_id_col:
            cursor.execute("""
                INSERT INTO package_usage (
                    member_package_id, member_id, usage_date, service_description, 
                    staff_name, notes
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (
                package_id, member_id, datetime.now().strftime('%Y-%m-%d'),
                package_name, '系统操作员', '套票服务使用'
            ))
        else:
            cursor.execute("""
                INSERT INTO package_usage (
                    member_package_id, usage_date, service_description, 
                    staff_name, notes
                ) VALUES (?, ?, ?, ?, ?)
            """, (
                package_id, datetime.now().strftime('%Y-%m-%d'),
                package_name, '系统操作员', '套票服务使用'
            ))
        
        # 检查是否需要更新套票状态
        if remaining_services - 1 <= 0:
            cursor.execute("""
                UPDATE member_packages
                SET status = '已用完'
                WHERE id = ?
            """, (package_id,))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'message': '服务使用成功'})
        
    except Exception as e:
        print(f"使用套票服务失败: {e}")
        return jsonify({'success': False, 'message': '使用服务失败'})

@app.route('/api/member_packages/<int:package_id>/usage')
@login_required
def api_get_member_package_usage(package_id):
    """获取套票使用记录"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        # 查询使用记录
        cursor.execute("""
            SELECT usage_date, service_description, staff_name, notes
            FROM package_usage
            WHERE member_package_id = ?
            ORDER BY usage_date DESC
        """, (package_id,))
        
        usage_history = cursor.fetchall()
        
        # 转换为字典列表
        result = []
        for record in usage_history:
            usage_date_val = record[0]
            # SQLite 返回的是字串，保持字串回傳
            result.append({
                'usage_date': usage_date_val,
                'service_name': record[1],
                'staff_name': record[2],
                'notes': record[3]
            })
        
        conn.close()
        return jsonify({'success': True, 'usage_history': result})
        
    except Exception as e:
        print(f"获取套票使用记录失败: {e}")
        return jsonify({'success': False, 'message': '获取使用记录失败'})

@app.route('/api/member/<member_id>/services', methods=['GET'])
@login_required
def api_get_member_services(member_id):
    """获取会员的服务记录"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        cursor = conn.cursor()
        
        # 先获取会员信息，支持通过证件号或电话匹配
        member_info = None
        cursor.execute("SELECT member_id, id_number, phone FROM members WHERE member_id = ?", (member_id,))
        member_row = cursor.fetchone()
        if member_row:
            member_info = {
                'member_id': member_row[0],
                'id_number': member_row[1],
                'phone': member_row[2]
            }
        
        # 查询会员的服务记录（从预约记录中提取）
        # 支持通过member_id、id_number或phone匹配
        if member_info:
            # 使用member_id查询
            query = """
                SELECT a.id, a.appointment_date, a.appointment_time, a.status,
                       s.service_name, s.service_price, s.service_id,
                       a.staff_name, a.notes
                FROM appointments a
                LEFT JOIN appointment_services s ON a.id = s.appointment_id
                WHERE a.member_id = ? OR a.id_number = ? OR a.customer_phone = ?
                ORDER BY a.appointment_date DESC, a.appointment_time DESC
            """
            params = (member_id, member_info.get('id_number', ''), member_info.get('phone', ''))
        else:
            # 如果找不到会员信息，只通过member_id查询
            query = """
                SELECT a.id, a.appointment_date, a.appointment_time, a.status,
                       s.service_name, s.service_price, s.service_id,
                       a.staff_name, a.notes
                FROM appointments a
                LEFT JOIN appointment_services s ON a.id = s.appointment_id
                WHERE a.member_id = ?
                ORDER BY a.appointment_date DESC, a.appointment_time DESC
            """
            params = (member_id,)
        
        cursor.execute(query, params)
        services = cursor.fetchall()
        service_list = []
        
        for svc in services:
            service_list.append({
                'id': svc[0],
                'appointment_date': svc[1],
                'appointment_time': svc[2],
                'status': svc[3],
                'service_name': svc[4] or '未知服务',
                'service_price': svc[5] or 0,
                'service_id': svc[6],
                'staff_name': svc[7] or '',
                'notes': svc[8] or ''
            })
        
        print(f"🔍 [DEBUG] 查询会员服务记录: member_id={member_id}, 找到 {len(service_list)} 条记录")
        
        conn.close()
        return jsonify({'success': True, 'services': service_list})
        
    except Exception as e:
        print(f"❌ [ERROR] 查询会员服务记录失败: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/member/<member_id>/packages', methods=['GET'])
@login_required
def api_get_member_packages(member_id):
    """获取会员的套票记录 - 使用和套票查询API相同的逻辑"""
    try:
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 使用和套票查询API相同的查询逻辑
        # 先尝试精确匹配，如果找不到再尝试模糊匹配
        query_purchased = """
            SELECT 
                mp.id,
                mp.member_id,
                m.member_name,
                pt.package_name,
                mp.purchase_date,
                mp.expiry_date,
                mp.total_services,
                mp.used_services,
                mp.remaining_services,
                mp.status,
                mp.purchase_amount,
                mp.notes,
                mp.purchase_invoice_number
            FROM member_packages mp
            LEFT JOIN members m ON mp.member_id = m.member_id
            LEFT JOIN package_types pt ON mp.package_type_id = pt.id
            WHERE mp.member_id = ? OR mp.member_id LIKE ?
            ORDER BY mp.purchase_date DESC
        """
        
        packages = []
        
        # 先尝试精确匹配，如果找不到再尝试模糊匹配（和套票查询API保持一致）
        # 使用 OR 条件，优先精确匹配
        cursor.execute(query_purchased, (member_id, f"%{member_id}%"))
        for row in cursor.fetchall():
            # 将 Row 对象转换为字典以便使用 .get() 方法
            row_dict = dict(row)
            packages.append({
                'id': row['id'],
                'member_id': row['member_id'],
                'member_name': row['member_name'],
                'package_name': row['package_name'] or '未知套票',
                'purchase_date': row['purchase_date'],
                'expiry_date': row['expiry_date'],
                'total_services': row['total_services'],
                'used_services': row['used_services'] or 0,
                'remaining_services': row['remaining_services'],
                'status': row['status'],
                'purchase_amount': row['purchase_amount'],
                'notes': row['notes'],
                'purchase_invoice_number': row_dict.get('purchase_invoice_number')
            })
        
        print(f"🔍 [DEBUG] 查询会员套票记录: member_id={member_id}, 找到 {len(packages)} 条记录")
        
        conn.close()
        return jsonify({'success': True, 'packages': packages})
        
    except Exception as e:
        print(f"❌ [ERROR] 查询会员套票记录失败: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/member_packages/search', methods=['GET'])
@login_required
def api_search_member_packages():
    """搜索会员套票 - 用于"使用他人套票"功能（支持分页）"""
    try:
        # 获取查询参数
        member_id = request.args.get('member_id', '').strip()
        phone = request.args.get('phone', '').strip()
        name = request.args.get('name', '').strip()
        
        # 获取分页参数
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 10))  # 默认每页10条
        
        # 至少需要一个查询条件
        if not member_id and not phone and not name:
            return jsonify({'success': False, 'message': '请提供至少一个查询条件'})
        
        conn = sqlite3.connect(DATABASE_PATH, timeout=10)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 构建查询条件
        where_conditions = []
        params = []
        
        if member_id:
            where_conditions.append("m.member_id LIKE ?")
            params.append(f'%{member_id}%')
        if phone:
            where_conditions.append("m.phone LIKE ?")
            params.append(f'%{phone}%')
        if name:
            where_conditions.append("(m.member_name LIKE ? OR m.name_en LIKE ?)")
            params.append(f'%{name}%')
            params.append(f'%{name}%')
        
        where_clause = " AND ".join(where_conditions)
        
        # 先查询总数
        count_query = f"""
            SELECT COUNT(*) as total
            FROM member_packages mp
            LEFT JOIN members m ON mp.member_id = m.member_id
            LEFT JOIN package_types pt ON mp.package_type_id = pt.id
            WHERE ({where_clause})
                AND mp.status = '有效'
                AND mp.remaining_services > 0
                AND (mp.expiry_date IS NULL OR mp.expiry_date >= date('now'))
        """
        cursor.execute(count_query, params)
        total_count = cursor.fetchone()['total']
        
        # 计算分页
        total_pages = (total_count + per_page - 1) // per_page  # 向上取整
        offset = (page - 1) * per_page
        
        # 查询会员的有效套票（带分页）
        query = f"""
            SELECT 
                mp.id,
                mp.member_id,
                m.member_name,
                m.name_en,
                m.phone,
                mp.package_type_id,
                COALESCE(pt.package_name, '未知套票') as package_name,
                mp.total_services,
                mp.remaining_services,
                mp.purchase_date,
                mp.expiry_date,
                mp.status,
                mp.purchase_amount
            FROM member_packages mp
            LEFT JOIN members m ON mp.member_id = m.member_id
            LEFT JOIN package_types pt ON mp.package_type_id = pt.id
            WHERE ({where_clause})
                AND mp.status = '有效'
                AND mp.remaining_services > 0
                AND (mp.expiry_date IS NULL OR mp.expiry_date >= date('now'))
            ORDER BY mp.purchase_date DESC
            LIMIT ? OFFSET ?
        """
        
        params_with_pagination = params + [per_page, offset]
        cursor.execute(query, params_with_pagination)
        rows = cursor.fetchall()
        
        # 转换为字典列表
        packages = []
        for row in rows:
            packages.append({
                'id': row['id'],
                'member_id': row['member_id'],
                'member_name': row['member_name'],
                'member_name_en': row['name_en'],
                'phone': row['phone'],
                'package_type_id': row['package_type_id'],
                'package_name': row['package_name'],
                'total_services': row['total_services'],
                'remaining_services': row['remaining_services'],
                'purchase_date': row['purchase_date'],
                'expiry_date': row['expiry_date'],
                'status': row['status'],
                'purchase_amount': row['purchase_amount']
            })
        
        conn.close()
        
        return jsonify({
            'success': True,
            'packages': packages,
            'count': len(packages),
            'total': total_count,
            'page': page,
            'per_page': per_page,
            'total_pages': total_pages
        })
        
    except Exception as e:
        print(f"搜索会员套票失败: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': f'搜索失败: {str(e)}'})

if __name__ == '__main__':
    print("🚀 啟動E-Plus管理系統...")
    init_database()
    # ✅ 自动检查并修复数据库结构（支持套票自动付款等功能）
    check_and_fix_database_structure()
    # init_default_appointment_data()  # 已移除此行，避免NameError
    
    # 檢查是否需要導入Excel資料
    # if not check_database_exists():
    #     print("🔄 首次啟動或資料庫為空，開始導入Excel資料...")
    #     success = import_excel_to_sqlite()
    #     if success:
    #         print("✅ 資料載入成功")
    #     else:
    #         print("❌ Excel資料導入失敗")
    # else:
    #     print("✅ 資料庫已存在資料，跳過Excel導入")
    
    app.run(host='0.0.0.0', port=5500, debug=True)