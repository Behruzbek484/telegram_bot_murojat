from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.filters.command import CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message, ReplyKeyboardRemove

import database as db
from config import ADMIN_ID, AUTO_BLOCK_WARNINGS, MAX_APPEAL_LENGTH
from games import games_menu_kb
from keyboards import (
    appeal_admin_kb,
    appeal_categories_kb,
    cancel_kb,
    profile_kb,
    settings_kb,
    telefon_kb,
    user_main_kb,
)
from security import (
    check_text_safety,
    compute_level,
    esc,
    format_user_link,
    rate_limiter,
)

router = Router()


class Royxat(StatesGroup):
    ism = State()
    telefon = State()


class MurojaatState(StatesGroup):
    category = State()
    content = State()


class SettingsState(StatesGroup):
    new_name = State()
    new_bio = State()


async def _guard_user(message: Message, check_maintenance: bool = True) -> dict | None:
    """Check registration, block status, maintenance mode, and rate limit."""
    user_id = message.from_user.id
    user = await db.get_user(user_id)
    if not user:
        await message.answer("Avval /start bosib ro'yxatdan o'ting.")
        return None

    if user.get("is_blocked"):
        reason = user.get("block_reason") or "Admin tomonidan cheklangan"
        await message.answer(
            f"🚫 <b>Sizning hisobingiz bloklangan.</b>\n"
            f"Sabab: <i>{esc(reason)}</i>",
            parse_mode="HTML",
        )
        return None

    cfg = await db.get_settings()
    if check_maintenance and cfg.get("maintenance_mode"):
        await message.answer(
            "🛠 <b>Botda texnik ishlar olib borilmoqda.</b>\n"
            "Iltimos, birozdan so'ng qayta urinib ko'ring.",
            parse_mode="HTML",
        )
        return None

    if cfg.get("anti_spam", True):
        allowed, retry_after, should_notify = rate_limiter.check(user_id)
        if not allowed:
            strikes = rate_limiter.get_strikes(user_id)
            if strikes >= AUTO_BLOCK_WARNINGS * 2:
                await db.block_user(user_id, "Avtomatik blok: juda ko'p spam/flood")
                await message.answer(
                    "🚫 Spam sababli hisobingiz avtomatik bloklandi."
                )
                try:
                    await message.bot.send_message(
                        ADMIN_ID,
                        f"🛡 <b>Auto-Blok:</b> {format_user_link(user_id, user.get('name', 'Nomsiz'), message.from_user.username)} "
                        f"(<code>{user_id}</code>) spam/flood sababli avtomatik bloklandi.",
                        parse_mode="HTML",
                    )
                except Exception:
                    pass
                return None

            if should_notify:
                await message.answer(
                    f"⏳ Juda tez yozmoqdasiz! Iltimos, <b>{retry_after} soniya</b> kuting.",
                    parse_mode="HTML",
                )
            return None

    await db.touch_user(user_id, message.from_user.username)
    return user


# ---------------------------------------------------------------------------
# /start & Registration
# ---------------------------------------------------------------------------

@router.message(CommandStart())
async def start(message: Message, state: FSMContext, command: CommandObject):
    user_id = message.from_user.id
    user = await db.get_user(user_id)
    if user:
        await state.clear()
        if user.get("is_blocked"):
            reason = user.get("block_reason") or "Admin tomonidan cheklangan"
            await message.answer(
                f"🚫 <b>Sizning hisobingiz bloklangan.</b>\n"
                f"Sabab: <i>{esc(reason)}</i>",
                parse_mode="HTML",
            )
            return

        await db.touch_user(user_id, message.from_user.username)
        await message.answer(
            f"Assalomu alaykum, <b>{esc(user['name'])}</b>! 👋\n\n"
            "Murojaat yuborishingiz yoki quyidagi menyudan foydalanishingiz mumkin.",
            reply_markup=user_main_kb,
            parse_mode="HTML",
        )
        return

    ref_id: int | None = None
    if command.args and command.args.startswith("ref_"):
        raw_ref = command.args[4:]
        if raw_ref.isdigit() and int(raw_ref) != user_id:
            ref_id = int(raw_ref)

    await state.clear()
    if ref_id:
        await state.update_data(referred_by=ref_id)

    await message.answer(
        "Assalomu alaykum! 🌟\n"
        "Ro'yxatdan o'tish uchun <b>ismingizni</b> kiriting:",
        reply_markup=ReplyKeyboardRemove(),
        parse_mode="HTML",
    )
    await state.set_state(Royxat.ism)


@router.message(Royxat.ism, F.text)
async def ism_olish(message: Message, state: FSMContext):
    name = message.text.strip()
    if len(name) < 2 or len(name) > 60:
        await message.answer("Iltimos, ismingizni to'g'ri kiriting (2-60 belgi):")
        return

    await state.update_data(ism=name)
    await message.answer(
        "📱 Telefon raqamingizni pastdagi tugma orqali yuboring:",
        reply_markup=telefon_kb,
    )
    await state.set_state(Royxat.telefon)


@router.message(Royxat.telefon, F.contact)
async def telefon_olish(message: Message, state: FSMContext):
    if (
        message.contact.user_id is not None
        and message.contact.user_id != message.from_user.id
    ):
        await message.answer(
            "⚠️ Xavfsizlik tekshiruvi: faqat o'zingizning telefon raqamingizni yuboring!"
        )
        return

    data = await state.get_data()
    phone = message.contact.phone_number
    referred_by = data.get("referred_by")

    await db.add_user(
        message.from_user.id,
        data["ism"],
        phone,
        message.from_user.username,
        referred_by=referred_by,
    )
    await state.clear()
    await message.answer(
        "🎉 <b>Ro'yxatdan muvaffaqiyatli o'tdingiz!</b> (+20 XP bonus)\n\n"
        "Endi murojaatingizni yuborishingiz yoki menyudan foydalanishingiz mumkin.",
        reply_markup=user_main_kb,
        parse_mode="HTML",
    )
    try:
        await message.bot.send_message(
            ADMIN_ID,
            text=(
                f"🆕 <b>Yangi foydalanuvchi:</b>\n"
                f"👤 {format_user_link(message.from_user.id, data['ism'], message.from_user.username)}\n"
                f"📱 <code>{esc(phone)}</code>\n"
                f"🆔 <code>{message.from_user.id}</code>"
            ),
            parse_mode="HTML",
        )
    except Exception:
        pass


@router.message(Royxat.telefon)
async def telefon_xato(message: Message):
    await message.answer(
        "Iltimos, pastdagi <b>📱 Telefon raqamni yuborish</b> tugmasini bosing.",
        parse_mode="HTML",
    )


# ---------------------------------------------------------------------------
# Cancel helper
# ---------------------------------------------------------------------------

@router.message(F.text == "❌ Bekor qilish")
@router.message(Command("cancel"))
async def user_cancel(message: Message, state: FSMContext):
    await state.clear()
    user = await db.get_user(message.from_user.id)
    kb = user_main_kb if user else ReplyKeyboardRemove()
    await message.answer("Amal bekor qilindi.", reply_markup=kb)


# ---------------------------------------------------------------------------
# Menu Actions
# ---------------------------------------------------------------------------

@router.message(F.text == "✍️ Murojaat yuborish")
async def start_appeal(message: Message, state: FSMContext):
    user = await _guard_user(message)
    if not user:
        return
    await state.set_state(MurojaatState.category)
    await message.answer(
        "📂 <b>Murojaat turini tanlang:</b>",
        reply_markup=appeal_categories_kb(),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("cat_"))
async def choose_appeal_category(call: CallbackQuery, state: FSMContext):
    val = call.data.split("_", 1)[1]
    if val == "cancel":
        await state.clear()
        await call.message.edit_text("❌ Murojaat yuborish bekor qilindi.")
        await call.answer()
        return

    await state.update_data(category=val)
    await state.set_state(MurojaatState.content)
    await call.message.edit_text(
        f"📂 Kategoriya: <b>{esc(val)}</b>\n\n"
        "Endi murojaatingizni yozing (matn, rasm, video, ovozli xabar yoki hujjat yuborishingiz mumkin):",
        parse_mode="HTML",
    )
    await call.message.answer(
        "Xabaringizni yuboring yoki bekor qiling:",
        reply_markup=cancel_kb,
    )
    await call.answer()


@router.message(F.text == "📋 Mening murojaatlarim")
async def my_appeals(message: Message):
    user = await _guard_user(message, check_maintenance=False)
    if not user:
        return
    items = await db.get_user_appeals(message.from_user.id, limit=10)
    if not items:
        await message.answer(
            "📭 Sizda hali murojaatlar yo'q.\n"
            "<b>✍️ Murojaat yuborish</b> tugmasi orqali yozishingiz mumkin.",
            parse_mode="HTML",
        )
        return

    status_map = {
        "open": "🆕 Ochiq",
        "in_progress": "⏳ Jarayonda",
        "resolved": "✅ Hal qilindi",
    }
    lines = ["📋 <b>Oxirgi murojaatlaringiz:</b>\n"]
    for a in items:
        st = status_map.get(a.get("status", "open"), "🆕 Ochiq")
        rating = f" | ⭐ {a['rating']}/5" if a.get("rating") else ""
        lines.append(
            f"• <b>#{esc(a['_id'])}</b> [{esc(a.get('category', 'Umumiy'))}] — {st}{rating}\n"
            f"  <i>{esc(a.get('preview', '')[:80])}</i>"
        )
    await message.answer("\n".join(lines), parse_mode="HTML")


@router.message(F.text == "👤 Profilim")
async def my_profile(message: Message):
    user = await _guard_user(message, check_maintenance=False)
    if not user:
        return
    xp = int(user.get("xp", 0))
    level, rank, next_xp = compute_level(xp)
    badges = " ".join(user.get("badges", [])) or "Hali yo'q"
    bio = user.get("bio") or "Kiritilmagan"

    text = (
        f"👤 <b>Sizning profilingiz</b>\n\n"
        f"📛 Ism: <b>{esc(user.get('name'))}</b>\n"
        f"📱 Telefon: <code>{esc(user.get('phone'))}</code>\n"
        f"📝 Bio: <i>{esc(bio)}</i>\n\n"
        f"🏅 Daraja: <b>{level}-daraja</b> ({rank})\n"
        f"✨ XP: <b>{xp}</b> / {next_xp}\n"
        f"🔥 Kunlik seriya: <b>{user.get('streak_days', 0)} kun</b>\n"
        f"✉️ Murojaatlar: <b>{user.get('appeals_count', 0)} ta</b>\n"
        f"👥 Takliflar: <b>{user.get('referrals_count', 0)} ta</b>\n"
        f"🎖 Nishonlar: {esc(badges)}"
    )
    await message.answer(text, reply_markup=profile_kb(), parse_mode="HTML")


@router.callback_query(F.data == "my_referral")
async def my_referral(call: CallbackQuery):
    me = await call.bot.get_me()
    link = f"https://t.me/{me.username}?start=ref_{call.from_user.id}"
    await call.message.answer(
        f"🔗 <b>Sizning referal havolangiz:</b>\n\n"
        f"<code>{link}</code>\n\n"
        f"Har bir taklif qilingan do'stingiz uchun <b>+50 XP</b> olasiz!",
        parse_mode="HTML",
    )
    await call.answer()


@router.message(F.text == "🎮 Qiziqarli bo'lim")
async def open_games(message: Message):
    user = await _guard_user(message, check_maintenance=False)
    if not user:
        return
    await message.answer(
        "🎮 <b>Qiziqarli bo'lim</b>\n\n"
        "O'yinlar o'ynang, kunlik bonus oling va XP to'plang!",
        reply_markup=games_menu_kb(),
        parse_mode="HTML",
    )


@router.message(F.text == "❓ FAQ")
async def show_faq(message: Message):
    user = await _guard_user(message, check_maintenance=False)
    if not user:
        return
    items = await db.get_faqs()
    lines = ["❓ <b>Ko'p so'raladigan savollar (FAQ):</b>\n"]
    for idx, item in enumerate(items, start=1):
        lines.append(
            f"<b>{idx}. {esc(item['question'])}</b>\n"
            f"└ {esc(item['answer'])}\n"
        )
    await message.answer("\n".join(lines), parse_mode="HTML")


@router.message(F.text == "⚙️ Sozlamalar")
async def open_settings(message: Message):
    user = await _guard_user(message, check_maintenance=False)
    if not user:
        return
    await message.answer(
        f"⚙️ <b>Sozlamalar</b>\n\n"
        f"📛 Joriy ism: <b>{esc(user.get('name'))}</b>\n"
        f"📝 Bio: <i>{esc(user.get('bio') or 'Yo‘q')}</i>",
        reply_markup=settings_kb(),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "set_name")
async def ask_new_name(call: CallbackQuery, state: FSMContext):
    await state.set_state(SettingsState.new_name)
    await call.message.answer(
        "✏️ Yangi ismingizni yozing (2-60 belgi):",
        reply_markup=cancel_kb,
    )
    await call.answer()


@router.message(SettingsState.new_name, F.text)
async def save_new_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if len(name) < 2 or len(name) > 60:
        await message.answer("Ism 2 dan 60 tagacha belgi bo'lishi kerak.")
        return
    await db.update_user_field(message.from_user.id, "name", name)
    await state.clear()
    await message.answer(
        f"✅ Ismingiz <b>{esc(name)}</b> ga o'zgartirildi.",
        reply_markup=user_main_kb,
        parse_mode="HTML",
    )


@router.callback_query(F.data == "set_bio")
async def ask_new_bio(call: CallbackQuery, state: FSMContext):
    await state.set_state(SettingsState.new_bio)
    await call.message.answer(
        "📝 O'zingiz haqingizda qisqacha bio yozing (maksimal 150 belgi):",
        reply_markup=cancel_kb,
    )
    await call.answer()


@router.message(SettingsState.new_bio, F.text)
async def save_new_bio(message: Message, state: FSMContext):
    bio = message.text.strip()
    if len(bio) > 150:
        await message.answer("Bio 150 belgidan oshmasligi kerak.")
        return
    await db.update_user_field(message.from_user.id, "bio", bio)
    await state.clear()
    await message.answer(
        "✅ Bio saqlandi!",
        reply_markup=user_main_kb,
    )


# ---------------------------------------------------------------------------
# Rating callback
# ---------------------------------------------------------------------------

@router.callback_query(F.data.startswith("rate_"))
async def rate_ticket(call: CallbackQuery):
    parts = call.data.split("_")
    if len(parts) != 3:
        await call.answer()
        return
    ticket_id = parts[1]
    stars = int(parts[2])
    if not (1 <= stars <= 5):
        await call.answer()
        return

    appeal = await db.get_appeal(ticket_id)
    if not appeal or appeal["user_id"] != call.from_user.id:
        await call.answer("Murojaat topilmadi.", show_alert=True)
        return
    if appeal.get("rating") is not None:
        await call.answer("Siz allaqachon baho bergansiz.", show_alert=True)
        return

    await db.rate_appeal(ticket_id, stars)
    await db.add_xp(call.from_user.id, 5)
    await call.message.edit_text(
        f"🙏 Bahoyingiz uchun rahmat! (<b>{'⭐' * stars}</b> | +5 XP)",
        parse_mode="HTML",
    )
    await call.answer("Rahmat!")


# ---------------------------------------------------------------------------
# Appeal submission (categorized or direct fallback)
# ---------------------------------------------------------------------------

def _extract_preview(message: Message) -> tuple[str, str]:
    if message.text:
        return message.text, "text"
    if message.caption:
        return message.caption, message.content_type
    return f"[{message.content_type}]", message.content_type


async def _dispatch_appeal(message: Message, user: dict, category: str) -> None:
    preview, media_type = _extract_preview(message)
    if message.text or message.caption:
        ok, err = check_text_safety(preview, max_len=MAX_APPEAL_LENGTH)
        if not ok:
            await message.answer(f"⚠️ {err}")
            return

    appeal = await db.create_appeal(
        user_id=message.from_user.id,
        category=category,
        preview_text=preview,
        media_type=media_type,
    )
    ticket_id = appeal["_id"]

    header = (
        f"📩 <b>Yangi murojaat #{esc(ticket_id)}</b>\n"
        f"📂 Tur: <b>{esc(category)}</b>\n"
        f"👤 {format_user_link(message.from_user.id, user.get('name', 'Nomsiz'), message.from_user.username)}\n"
        f"📱 <code>{esc(user.get('phone', '-'))}</code> | 🆔 <code>{message.from_user.id}</code>"
    )
    card_msg = await message.bot.send_message(
        ADMIN_ID,
        header,
        reply_markup=appeal_admin_kb(
            message.from_user.id,
            ticket_id,
            is_blocked=bool(user.get("is_blocked", False)),
        ),
        parse_mode="HTML",
    )
    forwarded = await message.forward(ADMIN_ID)

    await db.attach_admin_msg_to_appeal(ticket_id, forwarded.message_id)
    await db.save_message(card_msg.message_id, message.from_user.id, ticket_id=ticket_id)
    await db.save_message(forwarded.message_id, message.from_user.id, ticket_id=ticket_id)

    await message.answer(
        f"✅ Murojaatingiz qabul qilindi!\n"
        f"🎫 Raqam: <b>#{esc(ticket_id)}</b> (+10 XP)\n"
        f"Admin javobini shu yerda kuting.",
        reply_markup=user_main_kb,
        parse_mode="HTML",
    )


@router.message(MurojaatState.content)
async def receive_categorized_appeal(message: Message, state: FSMContext):
    user = await _guard_user(message)
    if not user:
        await state.clear()
        return
    data = await state.get_data()
    category = data.get("category", "Umumiy")
    await state.clear()
    await _dispatch_appeal(message, user, category)


@router.message()
async def direct_appeal(message: Message):
    user = await _guard_user(message)
    if not user:
        return
    await _dispatch_appeal(message, user, "Umumiy")
