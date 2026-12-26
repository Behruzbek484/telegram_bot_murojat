from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

telefon_kb = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(
                text="📱 Telefon raqamni yuborish",
                request_contact=True,
            )
        ]
    ],
    resize_keyboard=True,
    one_time_keyboard=True,
)

cancel_kb = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text="❌ Bekor qilish")]],
    resize_keyboard=True,
    one_time_keyboard=True,
)

user_main_kb = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="✍️ Murojaat yuborish"),
            KeyboardButton(text="📋 Mening murojaatlarim"),
        ],
        [
            KeyboardButton(text="👤 Profilim"),
            KeyboardButton(text="🎮 Qiziqarli bo'lim"),
        ],
        [
            KeyboardButton(text="❓ FAQ"),
            KeyboardButton(text="⚙️ Sozlamalar"),
        ],
    ],
    resize_keyboard=True,
)

APPEAL_CATEGORIES = [
    ("💡 Taklif", "Taklif"),
    ("⚠️ Shikoyat", "Shikoyat"),
    ("❓ Savol", "Savol"),
    ("🛠 Texnik yordam", "Texnik yordam"),
    ("🤝 Hamkorlik", "Hamkorlik"),
    ("📝 Boshqa", "Boshqa"),
]


def appeal_categories_kb() -> InlineKeyboardMarkup:
    rows = []
    for i in range(0, len(APPEAL_CATEGORIES), 2):
        row = [
            InlineKeyboardButton(
                text=label,
                callback_data=f"cat_{cat}",
            )
            for label, cat in APPEAL_CATEGORIES[i : i + 2]
        ]
        rows.append(row)
    rows.append([InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cat_cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def rate_ticket_kb(ticket_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=f"⭐ {i}", callback_data=f"rate_{ticket_id}_{i}")
                for i in range(1, 6)
            ]
        ]
    )


def profile_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🎁 Kunlik bonus", callback_data="game_checkin"),
                InlineKeyboardButton(text="🏆 Liderlar", callback_data="game_leaderboard"),
            ],
            [
                InlineKeyboardButton(text="🔗 Referal havola", callback_data="my_referral"),
            ],
        ]
    )


def settings_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✏️ Ismni o'zgartirish", callback_data="set_name"),
                InlineKeyboardButton(text="📝 Bio qo'shish", callback_data="set_bio"),
            ]
        ]
    )


# ---------------------------------------------------------------------------
# Admin Keyboards
# ---------------------------------------------------------------------------

def admin_dashboard_kb(settings: dict) -> InlineKeyboardMarkup:
    maint = "🟢 Texnik rejim: YOQILGAN" if settings.get("maintenance_mode") else "⚪️ Texnik rejim: O'CHIQ"
    spam = "🛡 Anti-spam: YOQILGAN" if settings.get("anti_spam", True) else "⚠️ Anti-spam: O'CHIQ"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📊 Statistika", callback_data="adm_stats"),
                InlineKeyboardButton(text="📋 Ochiq murojaatlar", callback_data="adm_tickets"),
            ],
            [
                InlineKeyboardButton(text="👥 Foydalanuvchilar", callback_data="adm_users_0"),
                InlineKeyboardButton(text="🚫 Bloklanganlar", callback_data="adm_blocked"),
            ],
            [
                InlineKeyboardButton(text="📢 Hammaga xabar", callback_data="adm_broadcast"),
                InlineKeyboardButton(text="📥 Eksport (JSON)", callback_data="adm_export"),
            ],
            [
                InlineKeyboardButton(text=maint, callback_data="adm_toggle_maintenance_mode"),
            ],
            [
                InlineKeyboardButton(text=spam, callback_data="adm_toggle_anti_spam"),
            ],
        ]
    )


def appeal_admin_kb(
    user_id: int,
    ticket_id: str,
    is_blocked: bool = False,
) -> InlineKeyboardMarkup:
    block_btn = (
        InlineKeyboardButton(text="✅ Blokdan chiqarish", callback_data=f"adm_unblock_{user_id}")
        if is_blocked
        else InlineKeyboardButton(text="🚫 Bloklash", callback_data=f"adm_block_{user_id}")
    )
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="💬 Javob yozish",
                    callback_data=f"adm_reply_{user_id}_{ticket_id}",
                ),
                InlineKeyboardButton(text="👤 Profil", callback_data=f"user_{user_id}"),
            ],
            [
                InlineKeyboardButton(
                    text="⏳ Jarayonda",
                    callback_data=f"adm_status_{ticket_id}_in_progress",
                ),
                InlineKeyboardButton(
                    text="✅ Hal qilindi",
                    callback_data=f"adm_status_{ticket_id}_resolved",
                ),
            ],
            [
                InlineKeyboardButton(text="⚠️ Ogohlantirish", callback_data=f"adm_warn_{user_id}"),
                block_btn,
            ],
        ]
    )


def users_kb(users: list, page: int = 0, per_page: int = 8) -> InlineKeyboardMarkup:
    total = len(users)
    start = page * per_page
    end = start + per_page
    slice_users = users[start:end]

    buttons = []
    for u in slice_users:
        status_icon = "🚫 " if u.get("is_blocked") else ""
        text = f"{status_icon}{u.get('name', 'Nomsiz')} | {u.get('phone', '-')}"
        buttons.append(
            [InlineKeyboardButton(text=text[:60], callback_data=f"user_{u['_id']}")]
        )

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="⬅️ Oldingi", callback_data=f"adm_users_{page - 1}"))
    if end < total:
        nav.append(InlineKeyboardButton(text="Keyingi ➡️", callback_data=f"adm_users_{page + 1}"))
    if nav:
        buttons.append(nav)

    buttons.append([InlineKeyboardButton(text="🏠 Admin panel", callback_data="adm_home")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def user_detail_kb(user_id: int, is_blocked: bool) -> InlineKeyboardMarkup:
    block_btn = (
        InlineKeyboardButton(text="✅ Blokdan chiqarish", callback_data=f"adm_unblock_{user_id}")
        if is_blocked
        else InlineKeyboardButton(text="🚫 Bloklash", callback_data=f"adm_block_{user_id}")
    )
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="💬 Xabar yozish", callback_data=f"adm_msg_{user_id}"),
                block_btn,
            ],
            [
                InlineKeyboardButton(text="⚠️ Ogohlantirish", callback_data=f"adm_warn_{user_id}"),
                InlineKeyboardButton(text="🔄 Ogoh. tozalash", callback_data=f"adm_resetwarn_{user_id}"),
            ],
            [
                InlineKeyboardButton(text="📋 Murojaatlari", callback_data=f"adm_utickets_{user_id}"),
                InlineKeyboardButton(text="⬅️ Ro'yxat", callback_data="adm_users_0"),
            ],
        ]
    )


def blocked_users_kb(users: list) -> InlineKeyboardMarkup:
    buttons = []
    for u in users[:20]:
        buttons.append(
            [
                InlineKeyboardButton(
                    text=f"✅ Ochish: {u.get('name', 'Nomsiz')} ({u['_id']})",
                    callback_data=f"adm_unblock_{u['_id']}",
                )
            ]
        )
    buttons.append([InlineKeyboardButton(text="🏠 Admin panel", callback_data="adm_home")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)
