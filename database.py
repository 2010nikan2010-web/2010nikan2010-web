import sqlite3
from datetime import datetime


DB_NAME = "orders.db"


def connect():
    return sqlite3.connect(DB_NAME)


# =========================
# DATABASE
# =========================

def create_database():

    conn = connect()
    cursor = conn.cursor()

    # سفارش‌ها
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            username TEXT,
            first_name TEXT,
            config_type TEXT,
            volume INTEGER,
            price INTEGER,
            receipt_file_id TEXT,
            payment_status TEXT DEFAULT 'pending',
            config_status TEXT DEFAULT 'waiting',
            config TEXT,
            created_at TEXT,
            admin_config_message_id INTEGER
        )
    """)

    # بررسی ستون‌های قدیمی
    cursor.execute("PRAGMA table_info(orders)")
    columns = [column[1] for column in cursor.fetchall()]

    if "admin_config_message_id" not in columns:
        cursor.execute("""
            ALTER TABLE orders
            ADD COLUMN admin_config_message_id INTEGER
        """)

    # قیمت‌ها
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS prices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            config_type TEXT NOT NULL,
            volume INTEGER NOT NULL,
            price INTEGER NOT NULL,
            UNIQUE(config_type, volume)
        )
    """)

    # کاربران
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            created_at TEXT,
            last_seen TEXT
        )
    """)

    # عضویت اجباری
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS mandatory_channels (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id TEXT UNIQUE NOT NULL,
            link TEXT NOT NULL,
            title TEXT
        )
    """)

    # دعوت کاربران
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS referrals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            referrer_id INTEGER NOT NULL,
            referred_id INTEGER UNIQUE NOT NULL,
            created_at TEXT
        )
    """)

    # پذیرش قوانین کاربران
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_terms (
            user_id INTEGER PRIMARY KEY,
            accepted_at TEXT NOT NULL
        )
    """)

    # اعتبار دعوت
    # مهاجرت سازگار با نسخه قدیمی: نسخه‌های قبلی از balance/awarded_count استفاده می‌کردند.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS referral_credits (
            user_id INTEGER PRIMARY KEY,
            credit INTEGER NOT NULL DEFAULT 0
        )
    """)
    cursor.execute("PRAGMA table_info(referral_credits)")
    referral_columns = [column[1] for column in cursor.fetchall()]
    if "credit" not in referral_columns:
        source_column = next(
            (c for c in ("balance", "amount", "credits", "referral_credit", "value") if c in referral_columns),
            None,
        )
        cursor.execute("ALTER TABLE referral_credits ADD COLUMN credit INTEGER NOT NULL DEFAULT 0")
        if source_column:
            cursor.execute(
                f'UPDATE referral_credits SET credit = COALESCE("{source_column}", 0)'
            )
    cursor.execute("PRAGMA table_info(referral_credits)")
    referral_columns = [column[1] for column in cursor.fetchall()]
    if "awarded_count" not in referral_columns:
        cursor.execute("ALTER TABLE referral_credits ADD COLUMN awarded_count INTEGER NOT NULL DEFAULT 0")

    # کدهای تخفیف
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS discounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            discount_type TEXT NOT NULL,
            discount_value INTEGER NOT NULL,
            max_uses INTEGER DEFAULT 0,
            used_count INTEGER DEFAULT 0,
            active INTEGER DEFAULT 1,
            created_at TEXT
        )
    """)

    # متن‌های ربات
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS bot_texts (
            text_key TEXT PRIMARY KEY,
            text_value TEXT NOT NULL
        )
    """)

    # قیمت‌های اولیه
    default_prices = [
        ("اقتصادی", 5, 35000),
        ("اقتصادی", 6, 42000),
        ("اقتصادی", 7, 49000),
        ("اقتصادی", 8, 56000),
        ("اقتصادی", 9, 63000),
        ("اقتصادی", 10, 70000),

        ("حرفه‌ای", 15, 165000),
        ("حرفه‌ای", 30, 330000),
        ("حرفه‌ای", 50, 550000),
        ("حرفه‌ای", 100, 1100000)
    ]

    cursor.executemany("""
        INSERT OR IGNORE INTO prices (
            config_type,
            volume,
            price
        )
        VALUES (?, ?, ?)
    """, default_prices)

    # متن‌های پیش‌فرض
    default_texts = [
        (
            "welcome",
            "سلام {first_name}!\n\n"
            "به VPN Market خوش آمدید.\n"
            "لطفاً یکی از گزینه‌های زیر را انتخاب کنید:"
        ),
        (
            "buy",
            "نوع کانفیگ را انتخاب کنید:"
        ),
        (
            "economic",
            "حجم کانفیگ اقتصادی را انتخاب کنید:"
        ),
        (
            "professional",
            "حجم کانفیگ حرفه‌ای را انتخاب کنید:"
        ),
        (
            "receipt_received",
            "رسید سفارش #{order_id} با موفقیت دریافت شد.\n"
            "پس از بررسی پرداخت، نتیجه به شما اطلاع داده می‌شود."
        ),
        (
            "payment_approved",
            "پرداخت سفارش #{order_id} تأیید شد.\n\n"
            "سفارش شما در حال آماده‌سازی است."
        ),
        (
            "payment_rejected",
            "پرداخت سفارش #{order_id} تأیید نشد.\n\n"
            "در صورت نیاز با پشتیبانی تماس بگیرید."
        ),
        (
            "config_sent",
            "کانفیگ سفارش #{order_id} آماده است.\n\n"
            "کانفیگ شما:\n\n"
            "{config}\n\n"
            "ممنون از خرید شما."
        )
    ]

    cursor.executemany("""
        INSERT OR IGNORE INTO bot_texts (
            text_key,
            text_value
        )
        VALUES (?, ?)
    """, default_texts)

    conn.commit()
    conn.close()


# =========================
# USERS
# =========================

def add_or_update_user(
    user_id,
    username,
    first_name
):

    conn = connect()
    cursor = conn.cursor()

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    cursor.execute("""
        INSERT INTO users (
            user_id,
            username,
            first_name,
            created_at,
            last_seen
        )
        VALUES (?, ?, ?, ?, ?)

        ON CONFLICT(user_id)
        DO UPDATE SET
            username = excluded.username,
            first_name = excluded.first_name,
            last_seen = excluded.last_seen
    """, (
        user_id,
        username,
        first_name,
        now,
        now
    ))

    conn.commit()
    conn.close()


def get_users():

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT *
        FROM users
        ORDER BY last_seen DESC
    """)

    users = cursor.fetchall()

    conn.close()

    return users


def get_user_count():

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT COUNT(*)
        FROM users
    """)

    count = cursor.fetchone()[0]

    conn.close()

    return count


# =========================
# ORDERS
# =========================

def create_order(
    user_id,
    username,
    first_name,
    config_type,
    volume,
    price
):

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO orders (
            user_id,
            username,
            first_name,
            config_type,
            volume,
            price,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        user_id,
        username,
        first_name,
        config_type,
        volume,
        price,
        datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ))

    order_id = cursor.lastrowid

    conn.commit()
    conn.close()

    return order_id


def update_receipt(order_id, receipt_file_id):

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE orders
        SET receipt_file_id = ?
        WHERE id = ?
    """, (
        receipt_file_id,
        order_id
    ))

    conn.commit()
    conn.close()


def update_payment_status(order_id, status):

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE orders
        SET payment_status = ?
        WHERE id = ?
    """, (
        status,
        order_id
    ))

    conn.commit()
    conn.close()


def update_config(order_id, config):

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE orders
        SET config = ?,
            config_status = 'sent',
            admin_config_message_id = NULL
        WHERE id = ?
    """, (
        config,
        order_id
    ))

    conn.commit()
    conn.close()


def update_config_message_id(order_id, message_id):

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE orders
        SET admin_config_message_id = ?
        WHERE id = ?
    """, (
        message_id,
        order_id
    ))

    conn.commit()
    conn.close()


def get_order(order_id):

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT *
        FROM orders
        WHERE id = ?
    """, (
        order_id,
    ))

    order = cursor.fetchone()

    conn.close()

    return order


def get_order_by_config_message_id(message_id):

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT *
        FROM orders
        WHERE admin_config_message_id = ?
    """, (
        message_id,
    ))

    order = cursor.fetchone()

    conn.close()

    return order


def get_user_orders(user_id):

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT *
        FROM orders
        WHERE user_id = ?
        ORDER BY id DESC
    """, (
        user_id,
    ))

    orders = cursor.fetchall()

    conn.close()

    return orders


def cancel_order(order_id):

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE orders
        SET payment_status = 'cancelled',
            config_status = 'cancelled'
        WHERE id = ?
    """, (
        order_id,
    ))

    conn.commit()
    conn.close()


def get_orders_by_status(status):

    conn = connect()
    cursor = conn.cursor()

    if status == "pending":

        cursor.execute("""
            SELECT *
            FROM orders
            WHERE payment_status = 'pending'
            ORDER BY id DESC
        """)

    elif status == "approved":

        cursor.execute("""
            SELECT *
            FROM orders
            WHERE payment_status = 'approved'
            AND config_status = 'waiting'
            ORDER BY id DESC
        """)

    elif status == "completed":

        cursor.execute("""
            SELECT *
            FROM orders
            WHERE config_status = 'sent'
            ORDER BY id DESC
        """)

    elif status == "cancelled":

        cursor.execute("""
            SELECT *
            FROM orders
            WHERE payment_status = 'cancelled'
            OR config_status = 'cancelled'
            ORDER BY id DESC
        """)

    else:

        cursor.execute("""
            SELECT *
            FROM orders
            ORDER BY id DESC
        """)

    orders = cursor.fetchall()

    conn.close()

    return orders


# =========================
# SALES STATS
# =========================

def get_sales_stats():

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT COUNT(*)
        FROM orders
    """)

    total_orders = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*)
        FROM orders
        WHERE payment_status = 'pending'
    """)

    pending_orders = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*)
        FROM orders
        WHERE payment_status = 'approved'
    """)

    approved_orders = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*)
        FROM orders
        WHERE config_status = 'sent'
    """)

    completed_orders = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*)
        FROM orders
        WHERE payment_status = 'cancelled'
        OR config_status = 'cancelled'
    """)

    cancelled_orders = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COALESCE(SUM(price), 0)
        FROM orders
        WHERE payment_status = 'approved'
    """)

    total_sales = cursor.fetchone()[0]

    today = datetime.now().strftime("%Y-%m-%d")

    cursor.execute("""
        SELECT COALESCE(SUM(price), 0)
        FROM orders
        WHERE payment_status = 'approved'
        AND created_at LIKE ?
    """, (
        f"{today}%",
    ))

    today_sales = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*)
        FROM orders
        WHERE payment_status = 'approved'
        AND created_at LIKE ?
    """, (
        f"{today}%",
    ))

    today_orders = cursor.fetchone()[0]

    conn.close()

    return {
        "total_orders": total_orders,
        "pending_orders": pending_orders,
        "approved_orders": approved_orders,
        "completed_orders": completed_orders,
        "cancelled_orders": cancelled_orders,
        "total_sales": total_sales,
        "today_sales": today_sales,
        "today_orders": today_orders
    }


# =========================
# PRICE MANAGEMENT
# =========================

def get_price(config_type, volume):

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT price
        FROM prices
        WHERE config_type = ?
        AND volume = ?
    """, (
        config_type,
        volume
    ))

    result = cursor.fetchone()

    conn.close()

    if result:
        return result[0]

    return None


def get_prices(config_type):

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT volume, price
        FROM prices
        WHERE config_type = ?
        ORDER BY volume ASC
    """, (
        config_type,
    ))

    prices = cursor.fetchall()

    conn.close()

    return prices


def update_price(config_type, volume, price):

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO prices (
            config_type,
            volume,
            price
        )
        VALUES (?, ?, ?)

        ON CONFLICT(config_type, volume)
        DO UPDATE SET
            price = excluded.price
    """, (
        config_type,
        volume,
        price
    ))

    conn.commit()
    conn.close()


def delete_price(config_type, volume):

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        DELETE FROM prices
        WHERE config_type = ?
        AND volume = ?
    """, (
        config_type,
        volume
    ))

    conn.commit()
    conn.close()


# =========================
# MANDATORY CHANNELS
# =========================

def add_mandatory_channel(chat_id, link, title=None):
    conn = connect()
    cursor = conn.cursor()

    try:
        cursor.execute("""
            INSERT INTO mandatory_channels (chat_id, link, title)
            VALUES (?, ?, ?)
        """, (str(chat_id), link, title))
        conn.commit()
        result = True
    except sqlite3.IntegrityError:
        result = False

    conn.close()
    return result


def get_mandatory_channels():
    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, chat_id, link, title
        FROM mandatory_channels
        ORDER BY id ASC
    """)

    channels = cursor.fetchall()
    conn.close()
    return channels


def delete_mandatory_channel(channel_id):
    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        DELETE FROM mandatory_channels
        WHERE id = ?
    """, (channel_id,))

    conn.commit()
    conn.close()


# =========================
# REFERRALS
# =========================

def add_referral(referrer_id, referred_id):
    if referrer_id == referred_id:
        return False

    conn = connect()
    cursor = conn.cursor()

    try:
        cursor.execute("""
            INSERT INTO referrals (
                referrer_id,
                referred_id,
                created_at
            )
            VALUES (?, ?, ?)
        """, (
            referrer_id,
            referred_id,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ))

        conn.commit()
        result = True
    except sqlite3.IntegrityError:
        result = False

    conn.close()
    return result


def get_referral_count(user_id):
    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT COUNT(*)
        FROM referrals
        WHERE referrer_id = ?
    """, (user_id,))

    count = cursor.fetchone()[0]
    conn.close()
    return count


def get_user_referrer(user_id):
    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT referrer_id
        FROM referrals
        WHERE referred_id = ?
    """, (user_id,))

    result = cursor.fetchone()
    conn.close()

    return result[0] if result else None


def get_referral_credit(user_id):
    conn = connect()
    cursor = conn.cursor()
    cursor.execute("SELECT credit FROM referral_credits WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else 0


def sync_referral_credit(user_id):
    """اعتبار دعوت را بر اساس دعوت‌های موفق، بدون برگرداندن اعتبار مصرف‌شده، همگام می‌کند."""
    count = get_referral_count(user_id)
    eligible = count // 5

    conn = connect()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT awarded_count, credit FROM referral_credits WHERE user_id = ?",
        (user_id,),
    )
    row = cursor.fetchone()

    if row is None:
        awarded_count = eligible
        credit = eligible * 10000
        cursor.execute(
            "INSERT INTO referral_credits (user_id, awarded_count, credit) VALUES (?, ?, ?)",
            (user_id, awarded_count, credit),
        )
    else:
        awarded_count = max(0, int(row[0] or 0))
        credit = max(0, int(row[1] or 0))
        if eligible > awarded_count:
            credit += (eligible - awarded_count) * 10000
            awarded_count = eligible
        cursor.execute(
            "UPDATE referral_credits SET awarded_count = ?, credit = ? WHERE user_id = ?",
            (awarded_count, credit, user_id),
        )

    conn.commit()
    conn.close()
    return credit


def use_referral_credit(user_id, amount):
    current = get_referral_credit(user_id)
    used = min(max(0, amount), current)
    if used <= 0:
        return 0
    conn = connect()
    cursor = conn.cursor()
    cursor.execute("UPDATE referral_credits SET credit = credit - ? WHERE user_id = ?", (used, user_id))
    conn.commit()
    conn.close()
    return used


def has_accepted_terms(user_id):
    conn = connect()
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM user_terms WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    conn.close()
    return result is not None


def accept_terms(user_id):
    conn = connect()
    cursor = conn.cursor()
    cursor.execute("INSERT OR REPLACE INTO user_terms (user_id, accepted_at) VALUES (?, ?)", (user_id, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    conn.commit()
    conn.close()


# =========================
# DISCOUNT CODES
# =========================

def create_discount(
    code,
    discount_type,
    discount_value,
    max_uses=0
):

    conn = connect()
    cursor = conn.cursor()

    try:

        cursor.execute("""
            INSERT INTO discounts (
                code,
                discount_type,
                discount_value,
                max_uses,
                used_count,
                active,
                created_at
            )
            VALUES (?, ?, ?, ?, 0, 1, ?)
        """, (
            code.upper(),
            discount_type,
            discount_value,
            max_uses,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ))

        conn.commit()

        result = True

    except sqlite3.IntegrityError:

        result = False

    conn.close()

    return result


def get_discount(code):

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT *
        FROM discounts
        WHERE code = ?
        AND active = 1
    """, (
        code.upper(),
    ))

    discount = cursor.fetchone()

    conn.close()

    return discount


def get_discounts():

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT *
        FROM discounts
        ORDER BY id DESC
    """)

    discounts = cursor.fetchall()

    conn.close()

    return discounts


def increment_discount_usage(code):

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE discounts
        SET used_count = used_count + 1
        WHERE code = ?
    """, (
        code.upper(),
    ))

    conn.commit()
    conn.close()


def deactivate_discount(code):

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE discounts
        SET active = 0
        WHERE code = ?
    """, (
        code.upper(),
    ))

    conn.commit()
    conn.close()


def activate_discount(code):

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE discounts
        SET active = 1
        WHERE code = ?
    """, (
        code.upper(),
    ))

    conn.commit()
    conn.close()


# =========================
# BOT TEXTS
# =========================

def get_bot_text(text_key):

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT text_value
        FROM bot_texts
        WHERE text_key = ?
    """, (
        text_key,
    ))

    result = cursor.fetchone()

    conn.close()

    if result:
        return result[0]

    return None


def update_bot_text(text_key, text_value):

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO bot_texts (
            text_key,
            text_value
        )
        VALUES (?, ?)

        ON CONFLICT(text_key)
        DO UPDATE SET
            text_value = excluded.text_value
    """, (
        text_key,
        text_value
    ))

    conn.commit()
    conn.close()


def get_all_bot_texts():

    conn = connect()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT text_key, text_value
        FROM bot_texts
        ORDER BY text_key
    """)

    texts = cursor.fetchall()

    conn.close()

    return texts