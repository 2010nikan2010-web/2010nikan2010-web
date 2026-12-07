from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters
)

from config import BOT_TOKEN, ADMIN_ID, CARD_NUMBER, CARD_NAME

from database import (
    create_database,
    add_or_update_user,
    get_user_count,
    create_order,
    update_receipt,
    update_payment_status,
    update_config,
    update_config_message_id,
    get_order,
    get_order_by_config_message_id,
    get_user_orders,
    get_orders_by_status,
    get_sales_stats,
    get_price,
    get_prices,
    update_price,
    delete_price,
    create_discount,
    get_discount,
    get_discounts,
    increment_discount_usage,
    deactivate_discount,
    activate_discount,
    get_bot_text,
    update_bot_text,
    get_all_bot_texts,
    cancel_order,
    add_mandatory_channel,
    get_mandatory_channels,
    delete_mandatory_channel,
    add_referral,
    get_referral_count,
    get_referral_credit,
    sync_referral_credit,
    use_referral_credit,
    has_accepted_terms,
    accept_terms
)


# =========================
# HELPERS
# =========================

def get_text(key, **kwargs):

    text = get_bot_text(key)

    if text is None:
        return ""

    try:
        return text.format(**kwargs)
    except Exception:
        return text


def terms_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ قوانین را می‌پذیرم", callback_data="accept_terms")]
    ])


async def show_terms(update, context):
    text = (
        "📜 <b>قوانین و شرایط استفاده</b>\n\n"
        "لطفاً قبل از استفاده از ربات، قوانین زیر را مطالعه و تأیید کنید.\n\n"
        "• استفاده از ربات به معنی پذیرش قوانین و شرایط سرویس است.\n"
        "• مسئولیت اطلاعات واردشده هنگام ثبت سفارش بر عهده کاربر است.\n"
        "• پرداخت‌ها پس از بررسی رسید توسط مدیریت تأیید می‌شوند.\n"
        "• در صورت وجود مشکل، از بخش پشتیبانی با مدیریت در ارتباط باشید.\n\n"
        "با زدن دکمه زیر، پذیرش قوانین خود را تأیید می‌کنید."
    )
    if update.callback_query:
        await update.callback_query.edit_message_text(text, parse_mode="HTML", reply_markup=terms_keyboard())
    else:
        await update.message.reply_text(text, parse_mode="HTML", reply_markup=terms_keyboard())




def admin_keyboard():

    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "سفارش‌های در انتظار",
                callback_data="admin_pending"
            )
        ],
        [
            InlineKeyboardButton(
                "سفارش‌های تأیید شده",
                callback_data="admin_approved"
            )
        ],
        [
            InlineKeyboardButton(
                "سفارش‌های تکمیل شده",
                callback_data="admin_completed"
            )
        ],
        [
            InlineKeyboardButton(
                "سفارش‌های لغوشده",
                callback_data="admin_cancelled"
            )
        ],
        [
            InlineKeyboardButton(
                "آمار فروش",
                callback_data="admin_stats"
            )
        ],
        [
            InlineKeyboardButton(
                "جستجوی سفارش",
                callback_data="admin_search"
            )
        ],
        [
            InlineKeyboardButton(
                "مدیریت قیمت‌ها",
                callback_data="admin_prices"
            )
        ],
        [
            InlineKeyboardButton(
                "مدیریت کاربران",
                callback_data="admin_users"
            )
        ],
        [
            InlineKeyboardButton(
                "کدهای تخفیف",
                callback_data="admin_discounts"
            )
        ],
        [
            InlineKeyboardButton(
                "🔒 عضویت اجباری",
                callback_data="admin_mandatory_channels"
            )
        ],
        [
            InlineKeyboardButton(
                "🎁 سیستم دعوت",
                callback_data="admin_referrals"
            )
        ],
        [
            InlineKeyboardButton(
                "مدیریت متن‌ها",
                callback_data="admin_texts"
            )
        ]
    ])


async def check_subscription(bot_app, user_id):
    """بررسی عضویت کاربر در تمام کانال‌های اجباری.

    chat_id از دیتابیس برای کانال عمومی می‌تواند @username یا لینک t.me باشد
    و برای کانال خصوصی باید -100... باشد. لینک دعوت فقط برای دکمه عضویت است.
    """
    channels = get_mandatory_channels()
    if not channels:
        return True

    for channel in channels:
        raw_chat_id = str(channel[1]).strip()
        chat_id = raw_chat_id

        # لینک عمومی را به @username تبدیل می‌کنیم.
        if chat_id.startswith(("https://t.me/", "http://t.me/", "t.me/")):
            part = chat_id.rstrip("/").split("/")[-1]
            if part and not part.startswith(("+", "joinchat")):
                chat_id = "@" + part.lstrip("@")

        # لینک دعوت خصوصی به تنهایی chat_id معتبر برای get_chat_member نیست.
        if chat_id.startswith(("https://t.me/+", "http://t.me/+", "t.me/+", "https://t.me/joinchat/", "http://t.me/joinchat/", "t.me/joinchat/")):
            return False

        try:
            member = await bot_app.get_chat_member(chat_id=chat_id, user_id=user_id)
            if member.status in ("left", "kicked"):
                return False
            if member.status == "restricted" and getattr(member, "is_member", True) is False:
                return False
        except Exception:
            # اگر کانال اشتباه ثبت شده یا ربات دسترسی لازم ندارد،
            # عضویت قابل تأیید نیست و کاربر نباید وارد ربات شود.
            return False

    return True

def subscription_keyboard():
    channels = get_mandatory_channels()
    keyboard = []

    for channel in channels:
        title = (channel[3] or "").strip()

        # جلوگیری از تکرار عبارت «عضویت در»
        if not title:
            button_text = "عضویت در کانال"
        elif title.startswith("عضویت در"):
            button_text = title
        else:
            button_text = f"عضویت در {title}"

        keyboard.append([
            InlineKeyboardButton(
                button_text,
                url=channel[2]
            )
        ])

    keyboard.append([
        InlineKeyboardButton(
            "✅ بررسی عضویت",
            callback_data="check_subscription"
        )
    ])

    return InlineKeyboardMarkup(keyboard)


async def show_subscription_required(update, context):
    text = (
        "برای استفاده از ربات ابتدا باید در کانال‌های زیر عضو شوید.\n\n"
        "بعد از عضویت، روی «بررسی عضویت» بزنید."
    )

    if update.callback_query:
        await update.callback_query.edit_message_text(
            text,
            reply_markup=subscription_keyboard()
        )
    else:
        await update.message.reply_text(
            text,
            reply_markup=subscription_keyboard()
        )


def main_user_keyboard():

    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🛒 خرید کانفیگ",
                callback_data="buy"
            )
        ],
        [
            InlineKeyboardButton(
                "📦 سفارش‌های من",
                callback_data="my_orders"
            )
        ],
        [
            InlineKeyboardButton(
                "🎁 لینک دعوت شما",
                callback_data="my_referral"
            )
        ],
        [
            InlineKeyboardButton(
                "💬 پشتیبانی",
                url="https://t.me/MarketVPN_Admin"
            )
        ]
    ])


# =========================
# START
# =========================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    user = update.effective_user
    username = f"@{user.username}" if user.username else "ندارد"

    add_or_update_user(user.id, username, user.first_name)

    # نگه‌داشتن لینک دعوت تا بعد از پذیرش قوانین
    context.user_data.clear()
    if context.args:
        try:
            referrer_id = int(context.args[0])
            if referrer_id != user.id:
                context.user_data["pending_referrer_id"] = referrer_id
        except (ValueError, TypeError):
            pass

    if user.id != ADMIN_ID and not has_accepted_terms(user.id):
        await show_terms(update, context)
        return

    if user.id != ADMIN_ID and not await check_subscription(context.bot, user.id):
        await show_subscription_required(update, context)
        return

    # ثبت دعوت فقط بعد از پذیرش قوانین
    pending_referrer = context.user_data.get("pending_referrer_id")
    if pending_referrer and pending_referrer != user.id:
        add_referral(pending_referrer, user.id)
        context.user_data.pop("pending_referrer_id", None)

    text = get_text("welcome", first_name=user.first_name)
    await update.message.reply_text(text, reply_markup=main_user_keyboard())


# =========================
# TERMS ACCEPTANCE
# =========================

async def accept_terms_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user = query.from_user

    accept_terms(user.id)

    pending_referrer = context.user_data.get("pending_referrer_id")
    if pending_referrer and pending_referrer != user.id:
        add_referral(pending_referrer, user.id)
        context.user_data.pop("pending_referrer_id", None)

    if user.id != ADMIN_ID and not await check_subscription(context.bot, user.id):
        await show_subscription_required(update, context)
        return

    await query.edit_message_text(
        get_text("welcome", first_name=user.first_name),
        reply_markup=main_user_keyboard()
    )


# =========================
# HELP
# =========================

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):

    user = update.effective_user

    if user.id != ADMIN_ID:
        if not await check_subscription(context.bot, user.id):
            await show_subscription_required(update, context)
            return

    text = (
        "📚 راهنمای ربات VPN\n\n"
        "🛒 <b>خرید کانفیگ</b>\n"
        "از منوی اصلی سرویس مورد نظر خود را انتخاب کنید و مراحل خرید را انجام دهید.\n\n"
        "📦 <b>سفارش‌های من</b>\n"
        "وضعیت سفارش‌ها و سرویس‌های خریداری‌شده خود را مشاهده کنید.\n\n"
        "🎁 <b>لینک دعوت شما</b>\n"
        "لینک اختصاصی خود را برای دوستانتان ارسال کنید. هر ۵ دعوت موفق، ۱۰٬۰۰۰ تومان از خرید شما کم می‌شود.\n\n"
        "🏷 <b>کد تخفیف</b>\n"
        "در زمان خرید، در صورت داشتن کد تخفیف می‌توانید آن را وارد کنید.\n\n"
        "💬 <b>پشتیبانی</b>\n"
        "اگر در خرید یا دریافت سرویس مشکلی داشتید، از بخش پشتیبانی با ما در ارتباط باشید.\n\n"
        "👇 برای شروع، از منوی اصلی یکی از گزینه‌ها را انتخاب کنید."
    )

    await update.message.reply_text(
        text,
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🏠 منوی اصلی", callback_data="user_home")]
        ])
    )



# =========================
# ADMIN
# =========================

async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if update.effective_user.id != ADMIN_ID:

        await update.message.reply_text(
            "شما اجازه دسترسی به این بخش را ندارید."
        )

        return

    context.user_data.clear()

    await update.message.reply_text(
        "پنل مدیریت\n\n"
        "بخش مورد نظر را انتخاب کنید:",
        reply_markup=admin_keyboard()
    )


# =========================
# SHOW ORDERS
# =========================

async def show_orders(query, status, title):

    orders = get_orders_by_status(status)

    if not orders:

        await query.edit_message_text(
            f"{title}\n\n"
            "هیچ سفارشی در این بخش وجود ندارد.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "🔙 بازگشت",
                        callback_data="admin_back"
                    )
                ]
            ])
        )

        return

    keyboard = []

    for order in orders:

        order_id = order[0]
        volume = order[5]
        price = order[6]

        keyboard.append([
            InlineKeyboardButton(
                f"#{order_id} | {volume} گیگ | {price:,} تومان",
                callback_data=f"order_{order_id}"
            )
        ])

    keyboard.append([
        InlineKeyboardButton(
            "🔙 بازگشت",
            callback_data="admin_back"
        )
    ])

    await query.edit_message_text(
        title,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


# =========================
# ORDER DETAILS ADMIN
# =========================

async def show_order_details(query, order_id):

    order = get_order(order_id)

    if not order:

        await query.edit_message_text(
            "سفارش پیدا نشد.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "🔙 بازگشت",
                        callback_data="admin_back"
                    )
                ]
            ])
        )

        return

    payment_status = order[8]
    config_status = order[9]
    receipt_file_id = order[7]

    keyboard = []

    if receipt_file_id:

        keyboard.append([
            InlineKeyboardButton(
                "🧾 مشاهده رسید",
                callback_data=f"view_receipt_{order_id}"
            )
        ])

    if payment_status == "pending" and receipt_file_id:

        keyboard.append([
            InlineKeyboardButton(
                "✅ تأیید پرداخت",
                callback_data=f"approve_{order_id}"
            ),
            InlineKeyboardButton(
                "❌ رد پرداخت",
                callback_data=f"reject_{order_id}"
            )
        ])

    if payment_status == "pending":

        keyboard.append([
            InlineKeyboardButton(
                "لغو سفارش",
                callback_data=f"admin_cancel_{order_id}"
            )
        ])

    keyboard.append([
        InlineKeyboardButton(
            "🔙 بازگشت",
            callback_data="admin_back"
        )
    ])

    await query.edit_message_text(
        f"جزئیات سفارش #{order[0]}\n\n"
        f"نام مشتری: {order[3]}\n"
        f"Username: {order[2]}\n"
        f"Telegram ID: {order[1]}\n\n"
        f"نوع کانفیگ: {order[4]}\n"
        f"حجم: {order[5]} گیگ\n"
        f"مبلغ: {order[6]:,} تومان\n\n"
        f"وضعیت پرداخت: {payment_status}\n"
        f"وضعیت کانفیگ: {config_status}\n\n"
        f"رسید: {'ثبت شده' if receipt_file_id else 'ثبت نشده'}\n"
        f"زمان سفارش: {order[11]}",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


# =========================
# PRICE MANAGEMENT
# =========================

async def show_price_menu(query):

    await query.edit_message_text(
        "مدیریت قیمت‌ها\n\n"
        "نوع کانفیگ را انتخاب کنید:",
        reply_markup=InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "قیمت‌های اقتصادی",
                    callback_data="prices_economic"
                )
            ],
            [
                InlineKeyboardButton(
                    "قیمت‌های حرفه‌ای",
                    callback_data="prices_professional"
                )
            ],
            [
                InlineKeyboardButton(
                    "🔙 بازگشت",
                    callback_data="admin_back"
                )
            ]
        ])
    )


async def show_price_list(query, config_type):

    prices = get_prices(config_type)

    keyboard = []

    for volume, price in prices:

        keyboard.append([
            InlineKeyboardButton(
                f"{volume} گیگ | {price:,} تومان",
                callback_data=f"price_edit_{config_type}_{volume}"
            ),
            InlineKeyboardButton(
                "حذف",
                callback_data=f"price_delete_{config_type}_{volume}"
            )
        ])

    keyboard.append([
        InlineKeyboardButton(
            "افزودن حجم جدید",
            callback_data=f"price_add_{config_type}"
        )
    ])

    keyboard.append([
        InlineKeyboardButton(
            "🔙 بازگشت",
            callback_data="admin_prices"
        )
    ])

    await query.edit_message_text(
        f"قیمت‌های {config_type}\n\n"
        "برای تغییر قیمت روی قیمت بزنید.\n"
        "برای حذف، دکمه حذف را بزنید.",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


# =========================
# DISCOUNT MANAGEMENT
# =========================

async def show_discount_menu(query):

    discounts = get_discounts()

    keyboard = [
        [
            InlineKeyboardButton(
                "ساخت کد تخفیف",
                callback_data="discount_create"
            )
        ]
    ]

    for discount in discounts:

        discount_id = discount[0]
        code = discount[1]
        discount_type = discount[2]
        value = discount[3]
        max_uses = discount[4]
        used_count = discount[5]
        active = discount[6]

        if discount_type == "percent":
            value_text = f"{value}%"
        else:
            value_text = f"{value:,} تومان"

        status = "فعال" if active else "غیرفعال"

        keyboard.append([
            InlineKeyboardButton(
                f"{code} | {value_text} | {status}",
                callback_data=f"discount_info_{discount_id}"
            )
        ])

    keyboard.append([
        InlineKeyboardButton(
            "🔙 بازگشت",
            callback_data="admin_back"
        )
    ])

    await query.edit_message_text(
        "مدیریت کدهای تخفیف\n\n"
        "برای ساخت کد جدید روی گزینه زیر بزنید.",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


# =========================
# USER ORDERS
# =========================

async def show_my_orders(query, user_id):

    orders = get_user_orders(user_id)

    if not orders:

        await query.edit_message_text(
            "سفارش‌های من\n\n"
            "شما هنوز سفارشی ثبت نکرده‌اید.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "🛒 خرید کانفیگ",
                        callback_data="buy"
                    )
                ],
                [
                    InlineKeyboardButton(
                        "🔙 بازگشت",
                        callback_data="user_home"
                    )
                ]
            ])
        )

        return

    keyboard = []

    for order in orders:

        order_id = order[0]
        volume = order[5]
        status = order[8]

        if status == "pending":
            status_text = "در انتظار بررسی"

        elif status == "approved":
            status_text = "پرداخت تأیید شد"

        elif status == "rejected":
            status_text = "پرداخت رد شد"

        elif status == "cancelled":
            status_text = "لغوشده"

        else:
            status_text = status

        keyboard.append([
            InlineKeyboardButton(
                f"#{order_id} | {volume} گیگ | {status_text}",
                callback_data=f"user_order_{order_id}"
            )
        ])

    keyboard.append([
        InlineKeyboardButton(
            "🔙 بازگشت",
            callback_data="user_home"
        )
    ])

    await query.edit_message_text(
        "سفارش‌های من\n\n"
        "سفارش مورد نظر را انتخاب کنید:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def show_user_order(query, order_id):

    order = get_order(order_id)

    if not order or order[1] != query.from_user.id:

        await query.answer(
            "این سفارش متعلق به شما نیست.",
            show_alert=True
        )

        return

    payment_status = order[8]
    config_status = order[9]

    if payment_status == "pending":
        payment_text = "در انتظار بررسی پرداخت"

    elif payment_status == "approved":
        payment_text = "پرداخت تأیید شده"

    elif payment_status == "rejected":
        payment_text = "پرداخت رد شده"

    elif payment_status == "cancelled":
        payment_text = "لغو شده"

    else:
        payment_text = payment_status

    if config_status == "sent":
        config_text = "ارسال شده"

    elif config_status == "cancelled":
        config_text = "لغو شده"

    else:
        config_text = "در انتظار آماده‌سازی"

    keyboard = []

    if (
        payment_status == "pending"
        and not order[7]
    ):
        keyboard.append([
            InlineKeyboardButton(
                "لغو سفارش",
                callback_data=f"user_cancel_{order_id}"
            )
        ])

    keyboard.append([
        InlineKeyboardButton(
            "بازگشت به سفارش‌های من",
            callback_data="my_orders"
        )
    ])

    text = (
        f"سفارش #{order_id}\n\n"
        f"نوع کانفیگ: {order[4]}\n"
        f"حجم: {order[5]} گیگ\n"
        f"مبلغ: {order[6]:,} تومان\n\n"
        f"وضعیت پرداخت: {payment_text}\n"
        f"وضعیت کانفیگ: {config_text}\n"
        f"تاریخ سفارش: {order[11]}"
    )

    if order[9] == "sent" and order[10]:

        text += (
            "\n\n"
            "کانفیگ شما قبلاً برایتان ارسال شده است."
        )

    await query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


# =========================
# BUTTONS
# =========================

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):

    query = update.callback_query
    await query.answer()

    data = query.data
    user = query.from_user

    # عضویت اجباری برای کاربران عادی
    if (
        user.id != ADMIN_ID
        and data != "check_subscription"
        and not await check_subscription(context.bot, user.id)
    ):
        await show_subscription_required(update, context)
        return

    # =====================
    # SUBSCRIPTION CHECK
    # =====================

    if data == "check_subscription":

        if user.id == ADMIN_ID or await check_subscription(context.bot, user.id):
            await query.edit_message_text(
                get_text(
                    "welcome",
                    first_name=user.first_name
                ),
                reply_markup=main_user_keyboard()
            )
        else:
            await query.answer(
                "هنوز در همه کانال‌های اجباری عضو نشده‌اید.",
                show_alert=True
            )

        return

    # =====================
    # NOOP
    # =====================

    if data == "noop":
        await query.answer("در حال حاضر حجمی برای این نوع تعریف نشده است.", show_alert=True)
        return

    # =====================
    # REFERRAL
    # =====================

    if data == "my_referral":

        try:
            bot_username = (await context.bot.get_me()).username
            referral_link = f"https://t.me/{bot_username}?start={user.id}"
        except Exception:
            referral_link = "لینک دعوت موقتاً قابل دریافت نیست."

        count = get_referral_count(user.id)
        credit = sync_referral_credit(user.id)
        remaining = 5 - (count % 5)
        if remaining == 0:
            remaining = 5

        await query.edit_message_text(
            "🎁 لینک دعوت شما\n\n"
            f"{referral_link}\n\n"
            f"👥 دعوت‌های موفق: {count} نفر\n"
            f"💰 اعتبار دعوت: {credit:,} تومان\n"
            f"🎯 {remaining} دعوت دیگر تا پاداش بعدی\n\n"
            "هر ۵ دعوت موفق = ۱۰,۰۰۰ تومان کسر از خرید.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "🔙 بازگشت",
                        callback_data="user_home"
                    )
                ]
            ])
        )

        return

    # =====================
    # HOME
    # =====================

    if data == "user_home":

        await query.edit_message_text(
            get_text(
                "welcome",
                first_name=user.first_name
            ),
            reply_markup=main_user_keyboard()
        )

        return

    # =====================
    # BUY
    # =====================

    if data == "buy":

        await query.edit_message_text(
            get_text("buy"),
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "⚡ کانفیگ اقتصادی",
                        callback_data="economic"
                    )
                ],
                [
                    InlineKeyboardButton(
                        "💎 کانفیگ حرفه‌ای",
                        callback_data="professional"
                    )
                ],
                [
                    InlineKeyboardButton(
                        "🔙 بازگشت",
                        callback_data="user_home"
                    )
                ]
            ])
        )

        return

    # =====================
    # ECONOMIC
    # =====================

    if data == "economic":

        prices = get_prices("اقتصادی")

        keyboard = []
        row = []

        for volume, price in prices:

            row.append(
                InlineKeyboardButton(
                    f"{volume} گیگ",
                    callback_data=f"e{volume}"
                )
            )

            if len(row) == 2:
                keyboard.append(row)
                row = []

        if row:
            keyboard.append(row)

        if not prices:
            keyboard.append([InlineKeyboardButton(
                "⚠️ هنوز حجمی برای این نوع ثبت نشده",
                callback_data="noop"
            )])

        keyboard.append([
            InlineKeyboardButton(
                "🔙 بازگشت",
                callback_data="buy"
            )
        ])

        await query.edit_message_text(
            get_text("economic"),
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

        return

    # =====================
    # PROFESSIONAL
    # =====================

    if data == "professional":

        prices = get_prices("حرفه‌ای")

        keyboard = []

        for volume, price in prices:

            keyboard.append([
                InlineKeyboardButton(
                    f"{volume} گیگ",
                    callback_data=f"p{volume}"
                )
            ])

        if not prices:
            keyboard.append([InlineKeyboardButton(
                "⚠️ هنوز حجمی برای این نوع ثبت نشده",
                callback_data="noop"
            )])

        keyboard.append([
            InlineKeyboardButton(
                "🔙 بازگشت",
                callback_data="buy"
            )
        ])

        await query.edit_message_text(
            get_text("professional"),
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

        return

    # =====================
    # ECONOMIC VOLUME
    # =====================

    if data.startswith("e") and data[1:].isdigit():

        volume = int(data[1:])
        price = get_price("اقتصادی", volume)

        if price is None:

            await query.answer(
                "این حجم وجود ندارد.",
                show_alert=True
            )

            return

        context.user_data["order_volume"] = volume
        context.user_data["order_price"] = price
        context.user_data["order_type"] = "اقتصادی"
        context.user_data["discount_code"] = None
        referral_credit = sync_referral_credit(user.id)
        referral_discount = min(price, referral_credit)
        context.user_data["referral_credit_applied"] = referral_discount
        final_price = price - referral_discount
        context.user_data["order_price"] = final_price

        await query.edit_message_text(
            f"حجم انتخابی: {volume} گیگ\n\n"
            f"مبلغ اصلی: {price:,} تومان\n"
            f"🎁 تخفیف دعوت: {referral_discount:,} تومان\n"
            f"💰 مبلغ نهایی: {final_price:,} تومان\n\n"
            f"شماره کارت:\n{CARD_NUMBER}\n\n"
            f"به نام:\n{CARD_NAME}\n\n"
            "پس از پرداخت، رسید خود را ارسال کنید.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "💳 ارسال رسید پرداخت",
                        callback_data="send_receipt"
                    )
                ],
                [
                    InlineKeyboardButton(
                        "🏷️ کد تخفیف",
                        callback_data="enter_discount"
                    )
                ],
                [
                    InlineKeyboardButton(
                        "🔙 بازگشت",
                        callback_data="economic"
                    )
                ]
            ])
        )

        return

    # =====================
    # PROFESSIONAL VOLUME
    # =====================

    if data.startswith("p") and data[1:].isdigit():

        volume = int(data[1:])
        price = get_price("حرفه‌ای", volume)

        if price is None:

            await query.answer(
                "این حجم وجود ندارد.",
                show_alert=True
            )

            return

        context.user_data["order_volume"] = volume
        context.user_data["order_price"] = price
        context.user_data["order_type"] = "حرفه‌ای"
        context.user_data["discount_code"] = None
        referral_credit = sync_referral_credit(user.id)
        referral_discount = min(price, referral_credit)
        context.user_data["referral_credit_applied"] = referral_discount
        final_price = price - referral_discount
        context.user_data["order_price"] = final_price

        await query.edit_message_text(
            f"حجم انتخابی: {volume} گیگ\n\n"
            f"مبلغ اصلی: {price:,} تومان\n"
            f"🎁 تخفیف دعوت: {referral_discount:,} تومان\n"
            f"💰 مبلغ نهایی: {final_price:,} تومان\n\n"
            f"شماره کارت:\n{CARD_NUMBER}\n\n"
            f"به نام:\n{CARD_NAME}\n\n"
            "پس از پرداخت، رسید خود را ارسال کنید.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "💳 ارسال رسید پرداخت",
                        callback_data="send_receipt"
                    )
                ],
                [
                    InlineKeyboardButton(
                        "🏷️ کد تخفیف",
                        callback_data="enter_discount"
                    )
                ],
                [
                    InlineKeyboardButton(
                        "🔙 بازگشت",
                        callback_data="professional"
                    )
                ]
            ])
        )

        return

    # =====================
    # DISCOUNT INPUT
    # =====================

    if data == "enter_discount":

        context.user_data["waiting_discount"] = True

        await query.edit_message_text(
            "کد تخفیف خود را ارسال کنید.\n\n"
            "اگر کد تخفیف ندارید، از گزینه بازگشت استفاده کنید.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "🔙 بازگشت",
                        callback_data="discount_back"
                    )
                ]
            ])
        )

        return

    if data == "discount_back":

        context.user_data["waiting_discount"] = False

        volume = context.user_data.get("order_volume")
        order_type = context.user_data.get("order_type")

        if not volume or not order_type:
            try:
                await query.message.edit_text(
                    "اطلاعات سفارش پیدا نشد.\n\nلطفاً دوباره سفارش خود را شروع کنید.",
                    reply_markup=main_user_keyboard()
                )
            except Exception:
                await context.bot.send_message(
                    chat_id=user.id,
                    text="اطلاعات سفارش پیدا نشد.\n\nلطفاً دوباره سفارش خود را شروع کنید.",
                    reply_markup=main_user_keyboard()
                )
            return

        base_price = get_price(order_type, volume)

        if base_price is None:
            try:
                await query.message.edit_text(
                    "قیمت این سفارش پیدا نشد.",
                    reply_markup=main_user_keyboard()
                )
            except Exception:
                await context.bot.send_message(
                    chat_id=user.id,
                    text="قیمت این سفارش پیدا نشد.",
                    reply_markup=main_user_keyboard()
                )
            return

        # کد تخفیف لغو شد؛ اعتبار دعوت همچنان اعمال می‌شود.
        context.user_data["discount_code"] = None
        credit = sync_referral_credit(user.id)
        referral_discount = min(base_price, credit)
        final_price = base_price - referral_discount
        context.user_data["order_price"] = final_price
        context.user_data["referral_credit_applied"] = referral_discount

        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("💳 ارسال رسید پرداخت", callback_data="send_receipt")],
            [InlineKeyboardButton("🏷️ کد تخفیف", callback_data="enter_discount")],
            [InlineKeyboardButton("🔙 بازگشت به انتخاب حجم", callback_data="economic" if order_type == "اقتصادی" else "professional")]
        ])

        text = (
            f"🛒 سفارش {order_type} — {volume} گیگ\n\n"
            f"💵 مبلغ اصلی: {base_price:,} تومان\n"
            f"🎁 اعتبار دعوت: {referral_discount:,} تومان\n"
            f"💰 مبلغ نهایی: {final_price:,} تومان\n\n"
            f"💳 شماره کارت:\n{CARD_NUMBER}\n\n"
            f"👤 به نام:\n{CARD_NAME}\n\n"
            "📸 پس از پرداخت، رسید خود را ارسال کنید."
        )

        try:
            await query.message.edit_text(text, reply_markup=keyboard)
        except Exception:
            await context.bot.send_message(chat_id=user.id, text=text, reply_markup=keyboard)

        return

    # =====================
    # CREATE ORDER
    # =====================

    if data == "send_receipt":

        volume = context.user_data.get("order_volume")
        price = context.user_data.get("order_price")
        order_type = context.user_data.get("order_type")

        if not volume or price is None or not order_type:

            await query.edit_message_text(
                "اطلاعات سفارش پیدا نشد.\n"
                "لطفاً دوباره از /start شروع کنید."
            )

            return

        referral_discount = context.user_data.get("referral_credit_applied", 0)
        if referral_discount > 0:
            used_credit = use_referral_credit(user.id, referral_discount)
            if used_credit != referral_discount:
                price = max(0, price - (referral_discount - used_credit))
                context.user_data["order_price"] = price

        username = (
            f"@{user.username}"
            if user.username
            else "ندارد"
        )

        order_id = create_order(
            user_id=user.id,
            username=username,
            first_name=user.first_name,
            config_type=order_type,
            volume=volume,
            price=price
        )

        context.user_data["order_id"] = order_id
        context.user_data["waiting_receipt"] = True

        await query.edit_message_text(
            f"شماره سفارش شما: #{order_id}\n\n"
            "لطفاً تصویر رسید پرداخت را ارسال کنید."
        )

        return

    # =====================
    # MY ORDERS
    # =====================

    if data == "my_orders":

        await show_my_orders(
            query,
            user.id
        )

        return

    # =====================
    # USER ORDER
    # =====================

    if data.startswith("user_order_"):

        order_id = int(
            data.split("_")[2]
        )

        await show_user_order(
            query,
            order_id
        )

        return

    # =====================
    # USER CANCEL
    # =====================

    if data.startswith("user_cancel_"):

        order_id = int(
            data.split("_")[2]
        )

        order = get_order(order_id)

        if not order or order[1] != user.id:

            await query.answer(
                "این سفارش متعلق به شما نیست.",
                show_alert=True
            )

            return

        if order[8] != "pending":

            await query.answer(
                "این سفارش دیگر قابل لغو نیست.",
                show_alert=True
            )

            return

        cancel_order(order_id)

        await query.edit_message_text(
            f"سفارش #{order_id} لغو شد.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "📦 سفارش‌های من",
                        callback_data="my_orders"
                    )
                ],
                [
                    InlineKeyboardButton(
                        "🔙 بازگشت",
                        callback_data="user_home"
                    )
                ]
            ])
        )

        return

    # =====================
    # ADMIN BACK
    # =====================

    if data == "admin_back":

        if user.id != ADMIN_ID:
            return

        context.user_data.clear()

        await query.edit_message_text(
            "پنل مدیریت\n\n"
            "بخش مورد نظر را انتخاب کنید:",
            reply_markup=admin_keyboard()
        )

        return

    # =====================
    # ADMIN ORDER LISTS
    # =====================

    if data == "admin_pending":

        if user.id != ADMIN_ID:
            return

        await show_orders(
            query,
            "pending",
            "سفارش‌های در انتظار"
        )

        return

    if data == "admin_approved":

        if user.id != ADMIN_ID:
            return

        await show_orders(
            query,
            "approved",
            "سفارش‌های تأیید شده"
        )

        return

    if data == "admin_completed":

        if user.id != ADMIN_ID:
            return

        await show_orders(
            query,
            "completed",
            "سفارش‌های تکمیل شده"
        )

        return

    if data == "admin_cancelled":

        if user.id != ADMIN_ID:
            return

        await show_orders(
            query,
            "cancelled",
            "سفارش‌های لغوشده"
        )

        return

    # =====================
    # ADMIN STATS
    # =====================

    if data == "admin_stats":

        if user.id != ADMIN_ID:
            return

        stats = get_sales_stats()

        await query.edit_message_text(
            "آمار فروش\n\n"
            f"کل سفارش‌ها: {stats['total_orders']}\n"
            f"در انتظار: {stats['pending_orders']}\n"
            f"تأیید شده: {stats['approved_orders']}\n"
            f"تکمیل شده: {stats['completed_orders']}\n"
            f"لغوشده: {stats['cancelled_orders']}\n\n"
            f"کل فروش: {stats['total_sales']:,} تومان\n"
            f"فروش امروز: {stats['today_sales']:,} تومان\n"
            f"فروش امروز: {stats['today_orders']} سفارش",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "🔙 بازگشت",
                        callback_data="admin_back"
                    )
                ]
            ])
        )

        return

    # =====================
    # ADMIN SEARCH
    # =====================

    if data == "admin_search":

        if user.id != ADMIN_ID:
            return

        context.user_data["admin_search"] = True

        await query.edit_message_text(
            "شماره سفارش را وارد کنید.\n\n"
            "مثلاً:\n"
            "15"
        )

        return

    # =====================
    # ADMIN PRICE MENU
    # =====================

    if data == "admin_prices":

        if user.id != ADMIN_ID:
            return

        await show_price_menu(query)

        return

    if data == "prices_economic":

        if user.id != ADMIN_ID:
            return

        await show_price_list(
            query,
            "اقتصادی"
        )

        return

    if data == "prices_professional":

        if user.id != ADMIN_ID:
            return

        await show_price_list(
            query,
            "حرفه‌ای"
        )

        return

    # =====================
    # DELETE PRICE
    # =====================

    if data.startswith("price_delete_yes_"):

        if user.id != ADMIN_ID:
            return

        parts = data.split("_")

        config_type = parts[3]
        volume = int(parts[4])

        delete_price(
            config_type,
            volume
        )

        await query.answer(
            "حجم حذف شد."
        )

        await show_price_list(
            query,
            config_type
        )

        return

    if data.startswith("price_delete_no_"):

        if user.id != ADMIN_ID:
            return

        config_type = data.replace(
            "price_delete_no_",
            ""
        )

        await show_price_list(
            query,
            config_type
        )

        return

    if data.startswith("price_delete_"):

        if user.id != ADMIN_ID:
            return

        parts = data.split("_")

        config_type = parts[2]
        volume = int(parts[3])

        await query.edit_message_text(
            f"آیا مطمئن هستید که {volume} گیگ "
            f"از کانفیگ {config_type} حذف شود؟",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "بله، حذف شود",
                        callback_data=f"price_delete_yes_{config_type}_{volume}"
                    )
                ],
                [
                    InlineKeyboardButton(
                        "انصراف",
                        callback_data=f"price_delete_no_{config_type}"
                    )
                ]
            ])
        )

        return

    # =====================
    # EDIT PRICE
    # =====================

    if data.startswith("price_edit_"):

        if user.id != ADMIN_ID:
            return

        parts = data.split("_")

        config_type = parts[2]
        volume = int(parts[3])

        price = get_price(
            config_type,
            volume
        )

        context.user_data["price_action"] = "edit"
        context.user_data["price_type"] = config_type
        context.user_data["price_volume"] = volume
        context.user_data["waiting_price"] = True

        await query.edit_message_text(
            f"ویرایش قیمت\n\n"
            f"نوع: {config_type}\n"
            f"حجم: {volume} گیگ\n"
            f"قیمت فعلی: {price:,} تومان\n\n"
            "قیمت جدید را فقط به صورت عدد وارد کنید.\n"
            "مثلاً:\n"
            "40000"
        )

        return

    # =====================
    # ADD PRICE
    # =====================

    if data.startswith("price_add_"):

        if user.id != ADMIN_ID:
            return

        config_type = data.replace(
            "price_add_",
            ""
        )

        context.user_data["price_action"] = "add_volume"
        context.user_data["price_type"] = config_type
        context.user_data["waiting_price"] = True

        await query.edit_message_text(
            f"افزودن حجم جدید به کانفیگ {config_type}\n\n"
            "ابتدا حجم را به صورت عدد وارد کنید.\n"
            "مثلاً:\n"
            "20"
        )

        return

    # =====================
    # ADMIN USERS
    # =====================

    if data == "admin_users":

        if user.id != ADMIN_ID:
            return

        count = get_user_count()

        await query.edit_message_text(
            "مدیریت کاربران\n\n"
            f"تعداد کل کاربران: {count}\n\n"
            "لیست کامل کاربران در نسخه فعلی نمایش داده نمی‌شود.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "🔙 بازگشت",
                        callback_data="admin_back"
                    )
                ]
            ])
        )

        return

    # =====================
    # DISCOUNTS
    # =====================

    if data == "admin_discounts":

        if user.id != ADMIN_ID:
            return

        await show_discount_menu(query)

        return

    if data == "discount_create":

        if user.id != ADMIN_ID:
            return

        context.user_data["discount_action"] = "code"

        await query.edit_message_text(
            "ساخت کد تخفیف\n\n"
            "کد تخفیف را وارد کنید.\n"
            "مثلاً:\n"
            "VIP20"
        )

        return

    if data.startswith("discount_info_"):

        if user.id != ADMIN_ID:
            return

        discount_id = int(
            data.split("_")[2]
        )

        discounts = get_discounts()

        discount = None

        for item in discounts:

            if item[0] == discount_id:
                discount = item
                break

        if not discount:

            await query.answer(
                "کد تخفیف پیدا نشد.",
                show_alert=True
            )

            return

        code = discount[1]
        discount_type = discount[2]
        value = discount[3]
        max_uses = discount[4]
        used_count = discount[5]
        active = discount[6]

        if discount_type == "percent":
            value_text = f"{value}%"
        else:
            value_text = f"{value:,} تومان"

        status = "فعال" if active else "غیرفعال"

        action = (
            "غیرفعال کردن"
            if active
            else
            "فعال کردن"
        )

        await query.edit_message_text(
            f"کد تخفیف: {code}\n\n"
            f"مقدار تخفیف: {value_text}\n"
            f"استفاده شده: {used_count}\n"
            f"حداکثر استفاده: "
            f"{max_uses if max_uses > 0 else 'نامحدود'}\n"
            f"وضعیت: {status}",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        action,
                        callback_data=f"discount_toggle_{discount_id}"
                    )
                ],
                [
                    InlineKeyboardButton(
                        "🔙 بازگشت",
                        callback_data="admin_discounts"
                    )
                ]
            ])
        )

        return

    if data.startswith("discount_toggle_"):

        if user.id != ADMIN_ID:
            return

        discount_id = int(
            data.split("_")[2]
        )

        discounts = get_discounts()

        for discount in discounts:

            if discount[0] == discount_id:

                if discount[6]:

                    deactivate_discount(
                        discount[1]
                    )

                else:

                    activate_discount(
                        discount[1]
                    )

                break

        await show_discount_menu(query)

        return

    # =====================
    # MANDATORY CHANNELS
    # =====================

    if data == "admin_mandatory_channels":

        if user.id != ADMIN_ID:
            return

        channels = get_mandatory_channels()
        keyboard = [
            [
                InlineKeyboardButton(
                    "➕ افزودن کانال",
                    callback_data="mandatory_add"
                )
            ]
        ]

        for channel in channels:
            title = channel[3] or channel[1]
            keyboard.append([
                InlineKeyboardButton(
                    f"❌ حذف {title}",
                    callback_data=f"mandatory_delete_{channel[0]}"
                )
            ])

        keyboard.append([
            InlineKeyboardButton(
                "🔙 بازگشت",
                callback_data="admin_back"
            )
        ])

        text = "🔒 مدیریت عضویت اجباری\n\n"
        if channels:
            text += "کانال‌های فعال:\n"
            for channel in channels:
                text += f"• {channel[3] or channel[1]} | {channel[2]}\n"
        else:
            text += "هنوز کانالی اضافه نشده است."

        await query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

        return

    if data == "mandatory_add":

        if user.id != ADMIN_ID:
            return

        context.user_data["waiting_mandatory_channel"] = True

        await query.edit_message_text(
            "اطلاعات کانال را در یک پیام بفرستید.\n\n"
            "فرمت پیشنهادی برای کانال عمومی:\n"
            "@ChannelUsername | https://t.me/ChannelUsername | نام کانال\n\n"
            "برای کانال خصوصی می‌توانید chat_id را با -100 شروع کنید و لینک دعوت را بعد از | قرار دهید."
        )

        return

    if data.startswith("mandatory_delete_"):

        if user.id != ADMIN_ID:
            return

        channel_id = int(data.split("_")[2])
        delete_mandatory_channel(channel_id)

        await query.answer("کانال حذف شد.")
        query.data = "admin_mandatory_channels"
        await buttons(update, context)

        return

    # =====================
    # REFERRAL SYSTEM
    # =====================

    if data == "admin_referrals":

        if user.id != ADMIN_ID:
            return

        await query.edit_message_text(
            "🎁 سیستم دعوت\n\n"
            "در حال حاضر تعداد دعوت موفق هر کاربر ثبت می‌شود.\n"
            "هدف سیستم: هر ۵ دعوت موفق = یک پاداش.\n\n"
            "پیشنهاد من برای پاداش:\n"
            "هر ۵ دعوت موفق → ۱۰,۰۰۰ تومان اعتبار خرید\n\n"
            "اگر این مقدار را تأیید کنی، مرحله بعدی را طوری اضافه می‌کنیم "
            "که اعتبار واقعاً از مبلغ خرید کاربر کم شود.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "🔙 بازگشت",
                        callback_data="admin_back"
                    )
                ]
            ])
        )

        return

    # =====================
    # TEXT MANAGEMENT
    # =====================

    if data == "admin_texts":

        if user.id != ADMIN_ID:
            return

        texts = get_all_bot_texts()

        keyboard = []

        names = {
            "welcome": "پیام خوش‌آمدگویی",
            "buy": "پیام انتخاب نوع",
            "economic": "پیام اقتصادی",
            "professional": "پیام حرفه‌ای",
            "receipt_received": "پیام دریافت رسید",
            "payment_approved": "پیام تأیید پرداخت",
            "payment_rejected": "پیام رد پرداخت",
            "config_sent": "پیام ارسال کانفیگ"
        }

        for key, value in texts:

            keyboard.append([
                InlineKeyboardButton(
                    names.get(key, key),
                    callback_data=f"text_edit_{key}"
                )
            ])

        keyboard.append([
            InlineKeyboardButton(
                "🔙 بازگشت",
                callback_data="admin_back"
            )
        ])

        await query.edit_message_text(
            "مدیریت متن‌های ربات\n\n"
            "متنی که می‌خواهید تغییر دهید را انتخاب کنید:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

        return

    if data.startswith("text_edit_"):

        if user.id != ADMIN_ID:
            return

        key = data.replace(
            "text_edit_",
            ""
        )

        current_text = get_bot_text(key)

        context.user_data["waiting_bot_text"] = True
        context.user_data["bot_text_key"] = key

        await query.edit_message_text(
            "متن فعلی:\n\n"
            f"{current_text}\n\n"
            "متن جدید را ارسال کنید.\n\n"
            "نکته:\n"
            "متغیرهای زیر را در صورت نیاز می‌توانید نگه دارید:\n"
            "{first_name}\n"
            "{order_id}\n"
            "{config}"
        )

        return

    # =====================
    # VIEW RECEIPT
    # =====================

    if data.startswith("view_receipt_"):

        if user.id != ADMIN_ID:
            return

        order_id = int(
            data.split("_")[2]
        )

        order = get_order(order_id)

        if not order or not order[7]:

            await query.answer(
                "رسیدی وجود ندارد.",
                show_alert=True
            )

            return

        await context.bot.send_photo(
            chat_id=ADMIN_ID,
            photo=order[7],
            caption=f"رسید سفارش #{order_id}"
        )

        await query.answer(
            "رسید ارسال شد."
        )

        return

    # =====================
    # ORDER DETAILS
    # =====================

    if data.startswith("order_"):

        if user.id != ADMIN_ID:
            return

        order_id = int(
            data.split("_")[1]
        )

        await show_order_details(
            query,
            order_id
        )

        return

    # =====================
    # ADMIN CANCEL
    # =====================

    if data.startswith("admin_cancel_"):

        if user.id != ADMIN_ID:
            return

        order_id = int(
            data.split("_")[2]
        )

        order = get_order(order_id)

        if not order:

            await query.answer(
                "سفارش پیدا نشد.",
                show_alert=True
            )

            return

        if order[8] != "pending":

            await query.answer(
                "این سفارش قابل لغو نیست.",
                show_alert=True
            )

            return

        cancel_order(order_id)

        try:

            await context.bot.send_message(
                chat_id=order[1],
                text=f"سفارش #{order_id} توسط مدیریت لغو شد."
            )

        except Exception:
            pass

        await query.edit_message_text(
            f"سفارش #{order_id} لغو شد.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "🔙 بازگشت",
                        callback_data="admin_back"
                    )
                ]
            ])
        )

        return

    # =====================
    # APPROVE
    # =====================

    if data.startswith("approve_"):

        if user.id != ADMIN_ID:
            return

        order_id = int(
            data.split("_")[1]
        )

        order = get_order(order_id)

        if not order:

            await query.answer(
                "سفارش پیدا نشد.",
                show_alert=True
            )

            return

        if order[8] == "approved":

            await query.answer(
                "این سفارش قبلاً تأیید شده.",
                show_alert=True
            )

            return

        if order[8] == "rejected":

            await query.answer(
                "این سفارش قبلاً رد شده.",
                show_alert=True
            )

            return

        if order[8] == "cancelled":

            await query.answer(
                "این سفارش لغو شده.",
                show_alert=True
            )

            return

        update_payment_status(
            order_id,
            "approved"
        )

        await context.bot.send_message(
            chat_id=order[1],
            text=get_text(
                "payment_approved",
                order_id=order_id
            )
        )

        admin_message = await context.bot.send_message(
            chat_id=ADMIN_ID,
            text=(
                f"سفارش #{order_id} تأیید شد.\n\n"
                f"مشتری: {order[3]}\n"
                f"حجم: {order[5]} گیگ\n"
                f"مبلغ: {order[6]:,} تومان\n\n"
                "روی همین پیام Reply بزنید و کانفیگ این سفارش را ارسال کنید."
            )
        )

        update_config_message_id(
            order_id,
            admin_message.message_id
        )

        await query.answer(
            "پرداخت تأیید شد."
        )

        return

    # =====================
    # REJECT
    # =====================

    if data.startswith("reject_"):

        if user.id != ADMIN_ID:
            return

        order_id = int(
            data.split("_")[1]
        )

        order = get_order(order_id)

        if not order:

            await query.answer(
                "سفارش پیدا نشد.",
                show_alert=True
            )

            return

        if order[8] != "pending":

            await query.answer(
                "این سفارش دیگر در انتظار بررسی نیست.",
                show_alert=True
            )

            return

        update_payment_status(
            order_id,
            "rejected"
        )

        await context.bot.send_message(
            chat_id=order[1],
            text=get_text(
                "payment_rejected",
                order_id=order_id
            )
        )

        await query.answer(
            "پرداخت رد شد."
        )

        return

    # اگر callback ناشناخته بود، به کاربر بازخورد بدهیم تا دکمه بی‌صدا نماند.
    await query.answer("این گزینه دیگر معتبر نیست. لطفاً از /start دوباره وارد شوید.", show_alert=True)


# =========================
# RECEIVE RECEIPT
# =========================

async def receive_receipt(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not context.user_data.get("waiting_receipt"):
        return

    if not update.message.photo:

        await update.message.reply_text(
            "لطفاً فقط تصویر رسید پرداخت را ارسال کنید."
        )

        return

    user = update.effective_user

    order_id = context.user_data.get("order_id")

    if not order_id:

        await update.message.reply_text(
            "شماره سفارش پیدا نشد."
        )

        return

    order = get_order(order_id)

    if not order:

        await update.message.reply_text(
            "سفارش پیدا نشد."
        )

        return

    if order[8] == "cancelled":

        await update.message.reply_text(
            "این سفارش لغو شده است."
        )

        return

    photo = update.message.photo[-1]

    update_receipt(
        order_id,
        photo.file_id
    )

    username = (
        f"@{user.username}"
        if user.username
        else "ندارد"
    )

    caption = (
        "رسید پرداخت جدید\n\n"
        f"شماره سفارش: #{order_id}\n"
        f"نام کاربر: {user.first_name}\n"
        f"Username: {username}\n"
        f"Telegram ID: {user.id}\n\n"
        f"نوع کانفیگ: {order[4]}\n"
        f"حجم: {order[5]} گیگ\n"
        f"مبلغ: {order[6]:,} تومان\n\n"
        "وضعیت: در انتظار بررسی"
    )

    keyboard = [
        [
            InlineKeyboardButton(
                "✅ تأیید پرداخت",
                callback_data=f"approve_{order_id}"
            ),
            InlineKeyboardButton(
                "❌ رد پرداخت",
                callback_data=f"reject_{order_id}"
            )
        ]
    ]

    await context.bot.send_photo(
        chat_id=ADMIN_ID,
        photo=photo.file_id,
        caption=caption,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

    context.user_data["waiting_receipt"] = False

    await update.message.reply_text(
        get_text(
            "receipt_received",
            order_id=order_id
        )
    )


# =========================
# RECEIVE TEXT
# =========================

async def receive_text(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    user = update.effective_user
    text = update.message.text.strip()

    # =====================
    # MANDATORY CHANNEL
    # =====================

    if user.id == ADMIN_ID and context.user_data.get("waiting_mandatory_channel"):

        parts = [p.strip() for p in text.split("|") if p.strip()]
        chat_id = None
        link = None
        title = None

        if len(parts) == 1:
            value = parts[0]
            if value.startswith("@"):
                chat_id = value
                link = f"https://t.me/{value[1:]}"
            elif (value.startswith("https://t.me/") or value.startswith("http://t.me/") or value.startswith("t.me/")) and "/+" not in value and "/joinchat/" not in value:
                username = value.rstrip("/").split("/", 3)[-1]
                if username and username.startswith("@") is False:
                    chat_id = "@" + username
                    link = value
        elif len(parts) >= 2:
            first, second = parts[0], parts[1]
            if first.startswith("-100"):
                chat_id = first
                link = second
                title = parts[2] if len(parts) >= 3 else None
            elif first.startswith("@"):
                chat_id = first
                link = second
                title = parts[2] if len(parts) >= 3 else None

        if not chat_id or not link or not (link.startswith("https://t.me/") or link.startswith("http://t.me/") or link.startswith("t.me/")):
            await update.message.reply_text(
                "❌ فرمت اشتباه است.\n\n"
                "برای کانال عمومی فقط لینک را بفرستید:\n"
                "https://t.me/ChannelUsername\n\n"
                "یا:\n@ChannelUsername\n\n"
                "برای کانال خصوصی:\n"
                "-1001234567890 | https://t.me/+xxxxxxxx | نام کانال"
            )
            return

        result = add_mandatory_channel(chat_id, link, title)
        context.user_data["waiting_mandatory_channel"] = False

        if result:
            await update.message.reply_text(
                "✅ کانال با موفقیت به عضویت اجباری اضافه شد.",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔒 مدیریت عضویت اجباری", callback_data="admin_mandatory_channels")
                ]])
            )
        else:
            await update.message.reply_text("⚠️ این کانال قبلاً اضافه شده است.")

        return

    # =====================
    # DISCOUNT
    # =====================

    if context.user_data.get("waiting_discount"):

        discount = get_discount(text)

        context.user_data["waiting_discount"] = False

        if not discount:

            await update.message.reply_text(
                "کد تخفیف نامعتبر است.",
                reply_markup=InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(
                            "🔙 بازگشت",
                            callback_data="discount_back"
                        )
                    ]
                ])
            )

            return

        max_uses = discount[4]
        used_count = discount[5]

        if max_uses > 0 and used_count >= max_uses:

            await update.message.reply_text(
                "ظرفیت استفاده از این کد تخفیف تمام شده است."
            )

            return

        original_price = context.user_data.get(
            "order_price"
        )

        if original_price is None:

            await update.message.reply_text(
                "اطلاعات سفارش پیدا نشد."
            )

            return

        discount_type = discount[2]
        discount_value = discount[3]

        if discount_type == "percent":

            discount_amount = (
                original_price * discount_value
            ) // 100

        else:

            discount_amount = discount_value

        final_price = original_price - discount_amount

        if final_price < 0:
            final_price = 0

        context.user_data["order_price"] = final_price
        context.user_data["discount_code"] = discount[1]

        await update.message.reply_text(
            f"کد تخفیف با موفقیت اعمال شد.\n\n"
            f"قیمت اصلی: {original_price:,} تومان\n"
            f"مقدار تخفیف: {discount_amount:,} تومان\n"
            f"قیمت نهایی: {final_price:,} تومان",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "💳 ارسال رسید پرداخت",
                        callback_data="send_receipt"
                    )
                ]
            ])
        )

        increment_discount_usage(
            discount[1]
        )

        return

    # =====================
    # PRICE MANAGEMENT
    # =====================

    if user.id == ADMIN_ID and context.user_data.get("waiting_price"):

        action = context.user_data.get("price_action")
        config_type = context.user_data.get("price_type")

        if action == "edit":

            if not text.isdigit():

                await update.message.reply_text(
                    "لطفاً قیمت را فقط به صورت عدد وارد کنید."
                )

                return

            price = int(text)

            volume = context.user_data.get(
                "price_volume"
            )

            update_price(
                config_type,
                volume,
                price
            )

            context.user_data["waiting_price"] = False
            context.user_data["price_action"] = None

            await update.message.reply_text(
                f"قیمت {volume} گیگ {config_type} "
                f"به {price:,} تومان تغییر کرد.",
                reply_markup=InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(
                            "مدیریت قیمت‌ها",
                            callback_data="admin_prices"
                        )
                    ]
                ])
            )

            return

        if action == "add_volume":

            if not text.isdigit():

                await update.message.reply_text(
                    "لطفاً حجم را فقط به صورت عدد وارد کنید."
                )

                return

            volume = int(text)

            context.user_data["price_action"] = "add_price"
            context.user_data["price_volume"] = volume

            await update.message.reply_text(
                f"حجم {volume} گیگ ثبت شد.\n\n"
                "حالا قیمت این حجم را وارد کنید."
            )

            return

        if action == "add_price":

            if not text.isdigit():

                await update.message.reply_text(
                    "لطفاً قیمت را فقط به صورت عدد وارد کنید."
                )

                return

            price = int(text)

            volume = context.user_data.get(
                "price_volume"
            )

            update_price(
                config_type,
                volume,
                price
            )

            context.user_data["waiting_price"] = False
            context.user_data["price_action"] = None

            await update.message.reply_text(
                f"{volume} گیگ {config_type} "
                f"با قیمت {price:,} تومان اضافه شد.",
                reply_markup=InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(
                            "مدیریت قیمت‌ها",
                            callback_data="admin_prices"
                        )
                    ]
                ])
            )

            return

    # =====================
    # DISCOUNT CREATION
    # =====================

    if user.id == ADMIN_ID and context.user_data.get("discount_action"):

        action = context.user_data.get(
            "discount_action"
        )

        if action == "code":

            context.user_data["discount_code_new"] = text.upper()
            context.user_data["discount_action"] = "type"

            await update.message.reply_text(
                "نوع تخفیف را انتخاب کنید:\n\n"
                "درصدی یا مبلغ ثابت",
                reply_markup=InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(
                            "درصدی",
                            callback_data="discount_type_percent"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            "مبلغ ثابت",
                            callback_data="discount_type_fixed"
                        )
                    ]
                ])
            )

            return

        if action == "value":

            if not text.isdigit():

                await update.message.reply_text(
                    "مقدار تخفیف را فقط به صورت عدد وارد کنید."
                )

                return

            value = int(text)

            discount_type = context.user_data.get(
                "discount_type_new"
            )

            if discount_type == "percent" and value > 100:

                await update.message.reply_text(
                    "تخفیف درصدی نمی‌تواند بیشتر از 100 باشد."
                )

                return

            context.user_data["discount_value_new"] = value
            context.user_data["discount_action"] = "max_uses"

            await update.message.reply_text(
                "حداکثر تعداد استفاده را وارد کنید.\n\n"
                "اگر نامحدود می‌خواهید، عدد 0 را وارد کنید."
            )

            return

        if action == "max_uses":

            if not text.isdigit():

                await update.message.reply_text(
                    "لطفاً فقط عدد وارد کنید."
                )

                return

            max_uses = int(text)

            code = context.user_data.get(
                "discount_code_new"
            )

            discount_type = context.user_data.get(
                "discount_type_new"
            )

            value = context.user_data.get(
                "discount_value_new"
            )

            result = create_discount(
                code,
                discount_type,
                value,
                max_uses
            )

            context.user_data.pop(
                "discount_action",
                None
            )

            if not result:

                await update.message.reply_text(
                    "این کد تخفیف قبلاً وجود دارد."
                )

                return

            await update.message.reply_text(
                f"کد تخفیف {code} با موفقیت ساخته شد.",
                reply_markup=InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(
                            "مدیریت کدهای تخفیف",
                            callback_data="admin_discounts"
                        )
                    ]
                ])
            )

            return

    # =====================
    # BOT TEXT MANAGEMENT
    # =====================

    if user.id == ADMIN_ID and context.user_data.get("waiting_bot_text"):

        key = context.user_data.get(
            "bot_text_key"
        )

        update_bot_text(
            key,
            text
        )

        context.user_data["waiting_bot_text"] = False
        context.user_data["bot_text_key"] = None

        await update.message.reply_text(
            "متن ربات با موفقیت تغییر کرد.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "مدیریت متن‌ها",
                        callback_data="admin_texts"
                    )
                ]
            ])
        )

        return

    # =====================
    # ADMIN SEARCH
    # =====================

    if user.id == ADMIN_ID and context.user_data.get("admin_search"):

        if not text.isdigit():

            await update.message.reply_text(
                "لطفاً فقط شماره سفارش را وارد کنید."
            )

            return

        order_id = int(text)

        context.user_data["admin_search"] = False

        order = get_order(order_id)

        if not order:

            await update.message.reply_text(
                f"سفارش #{order_id} پیدا نشد.",
                reply_markup=admin_keyboard()
            )

            return

        await update.message.reply_text(
            "سفارش پیدا شد.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        f"#{order[0]} | {order[5]} گیگ | {order[6]:,} تومان",
                        callback_data=f"order_{order[0]}"
                    )
                ],
                [
                    InlineKeyboardButton(
                        "🔙 بازگشت",
                        callback_data="admin_back"
                    )
                ]
            ])
        )

        return

    # =====================
    # WAITING RECEIPT
    # =====================

    if context.user_data.get("waiting_receipt"):

        await update.message.reply_text(
            "لطفاً تصویر رسید پرداخت را ارسال کنید."
        )

        return

    # =====================
    # ADMIN SEND CONFIG
    # =====================

    if user.id != ADMIN_ID:
        return

    if not update.message.reply_to_message:
        return

    replied_message_id = (
        update.message.reply_to_message.message_id
    )

    order = get_order_by_config_message_id(
        replied_message_id
    )

    if not order:
        return

    order_id = order[0]

    if order[8] != "approved":

        await update.message.reply_text(
            "این سفارش هنوز پرداخت تأییدشده ندارد."
        )

        return

    if order[9] == "sent":

        await update.message.reply_text(
            "کانفیگ این سفارش قبلاً ارسال شده است."
        )

        return

    config = update.message.text

    update_config(
        order_id,
        config
    )

    await context.bot.send_message(
        chat_id=order[1],
        text=get_text(
            "config_sent",
            order_id=order_id,
            config=config
        )
    )

    await update.message.reply_text(
        f"کانفیگ سفارش #{order_id} با موفقیت برای مشتری ارسال شد."
    )


# =========================
# DISCOUNT CALLBACK
# =========================

async def discount_buttons(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    if query.from_user.id != ADMIN_ID:
        return

    await query.answer()

    if query.data == "discount_type_percent":

        context.user_data["discount_type_new"] = "percent"
        context.user_data["discount_action"] = "value"

        await query.edit_message_text(
            "مقدار تخفیف درصدی را وارد کنید.\n\n"
            "مثلاً:\n"
            "20"
        )

        return

    if query.data == "discount_type_fixed":

        context.user_data["discount_type_new"] = "fixed"
        context.user_data["discount_action"] = "value"

        await query.edit_message_text(
            "مقدار تخفیف را به تومان وارد کنید.\n\n"
            "مثلاً:\n"
            "50000"
        )

        return


# =========================
# MAIN
# =========================

def main():

    create_database()

    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .connect_timeout(30)
        .read_timeout(30)
        .write_timeout(30)
        .pool_timeout(30)
        .build()
    )

    app.add_handler(
        CommandHandler(
            "start",
            start
        )
    )

    app.add_handler(
        CommandHandler(
            "admin",
            admin
        )
    )

    app.add_handler(
        CallbackQueryHandler(
            accept_terms_callback,
            pattern="^accept_terms$"
        )
    )

    app.add_handler(
        CommandHandler(
            "help",
            help_command
        )
    )

    app.add_handler(
        CallbackQueryHandler(
            discount_buttons,
            pattern="^discount_type_"
        )
    )

    app.add_handler(
        CallbackQueryHandler(
            buttons
        )
    )

    app.add_handler(
        MessageHandler(
            filters.PHOTO,
            receive_receipt
        )
    )

    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            receive_text
        )
    )

    print(
        "VPN Market Bot is running..."
    )

    app.run_polling()


if __name__ == "__main__":
    main()