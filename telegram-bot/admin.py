import asyncio
import json

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

import database as db
from config import ADMIN_IDS, AUTO_BLOCK_WARNINGS
from keyboards import (
    admin_dashboard_kb,
    blocked_users_kb,
    rate_ticket_kb,
    user_detail_kb,
    users_kb,
)
from security import compute_level, esc, format_user_link, rate_limiter

router = Router()
router.message.filter(F.from_user.id.in_(ADMIN_IDS))
router.callback_query.filter(F.from_user.id.in_(ADMIN_IDS))


class AdminYozish(StatesGroup):
    xabar = State()


class AdminBlockState(StatesGroup):
    reason = State()


class AdminBroadcastState(StatesGroup):
    content = State()
    confirm = State()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _render_dashboard_text() -> str:
    s = await db.get_stats()
    return (
        "🛡 <b>Admin Boshqaruv Paneli</b>\n\n"
        f"👥 Jami foydalanuvchilar: <b>{s['total_users']}</b>\n"
        f"✅ Faol: <b>{s['active_users']}</b> | 🚫 Bloklangan: <b>{s['blocked_users']}</b>\n"
        f"📩 Jami murojaatlar: <b>{s['total_appeals']}</b> "
        f"(🆕 {s['open_appeals']} | ⏳ {s['in_progress_appeals']} | ✅ {s['resolved_appeals']})\n"
        f"⭐ O'rtacha baho: <b>{s['avg_rating']}</b> ({s['rated_count']} ta)\n\n"
        "<i>Tezkor buyruqlar:</i>\n"
        "/users — foydalanuvchilar\n"
        "/find &lt;matn&gt; — qidirish\n"
        "/block &lt;id&gt; [sabab] — bloklash (yoki reply)\n"
        "/unblock &lt;id&gt; — blokdan chiqarish (yoki reply)\n"
        "/blocked — bloklanganlar ro'yxati\n"
        "/tickets — ochiq murojaatlar\n"
        "/broadcast — hammaga xabar\n"
        "/addfaq Savol | Javob — FAQ qo'shish\n"
        "/export — JSON eksport"
    )


def _format_user_card(user: dict) -> str:
    xp = int(user.get("xp", 0))
    level, rank, _ = compute_level(xp)
    blocked_line = (
        f"🚫 Holat: <b>BLOKLANGAN</b>\n"
        f"📝 Sabab: <i>{esc(user.get('block_reason') or '-')}</i>\n"
        if user.get("is_blocked")
        else "✅ Holat: <b>Faol</b>\n"
    )
    return (
        f"👤 <b>Foydalanuvchi profili</b>\n\n"
        f"📛 Ism: {format_user_link(user['_id'], user.get('name', 'Nomsiz'), user.get('username'))}\n"
        f"🆔 ID: <code>{user['_id']}</code>\n"
        f"📱 Telefon: <code>{esc(user.get('phone', '-'))}</code>\n"
        f"{blocked_line}"
        f"⚠️ Ogohlantirishlar: <b>{user.get('warnings', 0)}/{AUTO_BLOCK_WARNINGS}</b>\n"
        f"✉️ Murojaatlar: <b>{user.get('appeals_count', 0)} ta</b>\n"
        f"🏅 Daraja: <b>{level}-daraja</b> ({rank}, {xp} XP)"
    )


async def _resolve_target_user_id(
    message: Message,
    command: CommandObject | None,
) -> tuple[int | None, str | None]:
    """Extract target user_id and optional trailing text from args or reply."""
    args_text = (command.args or "").strip() if command else ""
    if message.reply_to_message:
        owner = await db.get_message_owner(message.reply_to_message.message_id)
        if owner:
            return owner, args_text or None

    if not args_text:
        return None, None

    parts = args_text.split(maxsplit=1)
    if parts[0].isdigit():
        uid = int(parts[0])
        rest = parts[1].strip() if len(parts) > 1 else None
        return uid, rest
    return None, None


# ---------------------------------------------------------------------------
# Dashboard & Commands
# ---------------------------------------------------------------------------

@router.message(CommandStart())
@router.message(Command("admin"))
async def admin_start(message: Message, state: FSMContext):
    await state.clear()
    cfg = await db.get_settings()
    await message.answer(
        await _render_dashboard_text(),
        reply_markup=admin_dashboard_kb(cfg),
        parse_mode="HTML",
    )


@router.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("❌ Amal bekor qilindi.")


@router.message(Command("stats"))
async def cmd_stats(message: Message):
    await message.answer(await _render_dashboard_text(), parse_mode="HTML")


@router.message(Command("users"))
async def users_list(message: Message):
    all_users = await db.get_all_users()
    if not all_users:
        await message.answer("Hali hech kim ro'yxatdan o'tmagan.")
        return
    await message.answer(
        f"👥 <b>Foydalanuvchilar ({len(all_users)} ta):</b>",
        reply_markup=users_kb(all_users, page=0),
        parse_mode="HTML",
    )


@router.message(Command("find"))
async def cmd_find(message: Message, command: CommandObject):
    query = (command.args or "").strip()
    if not query:
        await message.answer("Foydalanish: <code>/find ism_yoki_telefon_yoki_id</code>", parse_mode="HTML")
        return
    found = await db.search_users(query)
    if not found:
        await message.answer("Hech kim topilmadi.")
        return
    await message.answer(
        f"🔍 Topildi: <b>{len(found)} ta</b>",
        reply_markup=users_kb(found, page=0),
        parse_mode="HTML",
    )


@router.message(Command("blocked"))
async def cmd_blocked(message: Message):
    blocked = await db.get_blocked_users()
    if not blocked:
        await message.answer("✅ Hozircha bloklangan foydalanuvchilar yo'q.")
        return
    await message.answer(
        f"🚫 <b>Bloklangan foydalanuvchilar ({len(blocked)} ta):</b>",
        reply_markup=blocked_users_kb(blocked),
        parse_mode="HTML",
    )


@router.message(Command("block"))
async def cmd_block(message: Message, command: CommandObject):
    uid, reason = await _resolve_target_user_id(message, command)
    if not uid:
        await message.answer(
            "Foydalanish: <code>/block user_id [sabab]</code>\n"
            "Yoki foydalanuvchi xabariga reply qilib <code>/block [sabab]</code> yozing.",
            parse_mode="HTML",
        )
        return
    if uid in ADMIN_IDS:
        await message.answer("⚠️ Adminni bloklab bo'lmaydi.")
        return

    user = await db.get_user(uid)
    if not user:
        await message.answer("Foydalanuvchi bazada topilmadi.")
        return

    reason_text = reason or "Admin tomonidan bloklandi"
    await db.block_user(uid, reason_text)
    await message.answer(
        f"🚫 <b>{esc(user.get('name', 'Nomsiz'))}</b> (<code>{uid}</code>) bloklandi.\n"
        f"Sabab: <i>{esc(reason_text)}</i>",
        parse_mode="HTML",
    )
    try:
        await message.bot.send_message(
            uid,
            f"🚫 <b>Sizning hisobingiz admin tomonidan bloklandi.</b>\n"
            f"Sabab: <i>{esc(reason_text)}</i>",
            parse_mode="HTML",
        )
    except Exception:
        pass


@router.message(Command("unblock"))
async def cmd_unblock(message: Message, command: CommandObject):
    uid, _ = await _resolve_target_user_id(message, command)
    if not uid:
        await message.answer(
            "Foydalanish: <code>/unblock user_id</code>\n"
            "Yoki foydalanuvchi xabariga reply qilib <code>/unblock</code> yozing.",
            parse_mode="HTML",
        )
        return

    user = await db.get_user(uid)
    if not user:
        await message.answer("Foydalanuvchi topilmadi.")
        return

    await db.unblock_user(uid)
    rate_limiter.reset(uid)
    await message.answer(
        f"✅ <b>{esc(user.get('name', 'Nomsiz'))}</b> (<code>{uid}</code>) blokdan chiqarildi.",
        parse_mode="HTML",
    )
    try:
        await message.bot.send_message(
            uid,
            "✅ <b>Hisobingiz blokdan chiqarildi!</b> Endi botdan foydalanishingiz mumkin.",
            parse_mode="HTML",
        )
    except Exception:
        pass


@router.message(Command("warn"))
async def cmd_warn(message: Message, command: CommandObject):
    uid, _ = await _resolve_target_user_id(message, command)
    if not uid or uid in ADMIN_IDS:
        await message.answer("Foydalanish: <code>/warn user_id</code> (yoki reply).", parse_mode="HTML")
        return
    user = await db.get_user(uid)
    if not user:
        await message.answer("Foydalanuvchi topilmadi.")
        return
    warns = await db.add_warning(uid)
    if warns >= AUTO_BLOCK_WARNINGS:
        await db.block_user(uid, f"{AUTO_BLOCK_WARNINGS} ta ogohlantirish sababli avtomatik blok")
        await message.answer(
            f"🚫 <b>{esc(user.get('name'))}</b> {warns}/{AUTO_BLOCK_WARNINGS} ogohlantirish oldi va avtomatik bloklandi!",
            parse_mode="HTML",
        )
        try:
            await message.bot.send_message(uid, "🚫 Ogohlantirishlar limiti tugaganligi sababli hisobingiz bloklandi.")
        except Exception:
            pass
    else:
        await message.answer(
            f"⚠️ <b>{esc(user.get('name'))}</b> ogohlantirildi ({warns}/{AUTO_BLOCK_WARNINGS}).",
            parse_mode="HTML",
        )
        try:
            await message.bot.send_message(
                uid,
                f"⚠️ <b>Admin ogohlantirishi ({warns}/{AUTO_BLOCK_WARNINGS})</b>\n"
                "Iltimos, bot qoidalariga rioya qiling, aks holda bloklanasiz.",
                parse_mode="HTML",
            )
        except Exception:
            pass


@router.message(Command("tickets"))
async def cmd_tickets(message: Message):
    items = await db.get_open_appeals(limit=15)
    if not items:
        await message.answer("✅ Ochiq murojaatlar yo'q.")
        return
    lines = ["📋 <b>Ochiq va jarayondagi murojaatlar:</b>\n"]
    for a in items:
        st = "🆕" if a.get("status") == "open" else "⏳"
        lines.append(
            f"{st} <b>#{esc(a['_id'])}</b> [{esc(a.get('category', 'Umumiy'))}] "
            f"— ID: <code>{a['user_id']}</code>\n"
            f"   <i>{esc(a.get('preview', '')[:80])}</i>"
        )
    await message.answer("\n".join(lines), parse_mode="HTML")


@router.message(Command("addfaq"))
async def cmd_addfaq(message: Message, command: CommandObject):
    raw = (command.args or "").strip()
    if "|" not in raw:
        await message.answer(
            "Foydalanish: <code>/addfaq Savol matni | Javob matni</code>",
            parse_mode="HTML",
        )
        return
    q, a = [part.strip() for part in raw.split("|", 1)]
    if not q or not a:
        await message.answer("Savol va javob bo'sh bo'lmasligi kerak.")
        return
    await db.add_faq(q, a)
    await message.answer(f"✅ FAQ qo'shildi:\n<b>{esc(q)}</b>", parse_mode="HTML")


@router.message(Command("delfaq"))
async def cmd_delfaq(message: Message, command: CommandObject):
    raw = (command.args or "").strip()
    if not raw.isdigit():
        await message.answer("Foydalanish: <code>/delfaq 1</code>", parse_mode="HTML")
        return
    ok = await db.delete_faq_by_index(int(raw) - 1)
    if ok:
        await message.answer("✅ FAQ o'chirildi.")
    else:
        await message.answer("Bunday raqamli maxsus FAQ topilmadi.")


@router.message(Command("broadcast"))
async def cmd_broadcast(message: Message, state: FSMContext):
    await state.set_state(AdminBroadcastState.content)
    await message.answer(
        "📢 <b>Hammaga xabar yuborish</b>\n\n"
        "Yubormoqchi bo'lgan xabaringizni (matn, rasm, video...) yozing.\n"
        "Bekor qilish: /cancel",
        parse_mode="HTML",
    )


@router.message(AdminBroadcastState.content)
async def broadcast_preview(message: Message, state: FSMContext):
    active = await db.get_active_users()
    await state.update_data(
        from_chat_id=message.chat.id,
        message_id=message.message_id,
        count=len(active),
    )
    await state.set_state(AdminBroadcastState.confirm)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Ha, yuborilsin", callback_data="adm_bcast_go"),
                InlineKeyboardButton(text="❌ Bekor qilish", callback_data="adm_bcast_cancel"),
            ]
        ]
    )
    await message.answer(
        f"📢 Ushbu xabar <b>{len(active)} ta</b> faol foydalanuvchiga yuborilsinmi?",
        reply_markup=kb,
        parse_mode="HTML",
    )


@router.message(Command("export"))
async def cmd_export(message: Message):
    await _send_export(message)


async def _send_export(target_msg: Message) -> None:
    all_users = await db.get_all_users()
    stats = await db.get_stats()
    payload = {
        "stats": stats,
        "users": [
            {
                "id": u["_id"],
                "name": u.get("name"),
                "phone": u.get("phone"),
                "username": u.get("username"),
                "is_blocked": u.get("is_blocked", False),
                "block_reason": u.get("block_reason"),
                "xp": u.get("xp", 0),
                "appeals_count": u.get("appeals_count", 0),
            }
            for u in all_users
        ],
    }
    raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    doc = BufferedInputFile(raw, filename="murojaat_bot_export.json")
    await target_msg.answer_document(doc, caption="📥 Bot ma'lumotlari eksporti (JSON)")


# ---------------------------------------------------------------------------
# Admin Callbacks
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "adm_home")
async def cb_admin_home(call: CallbackQuery, state: FSMContext):
    await state.clear()
    cfg = await db.get_settings()
    await call.message.edit_text(
        await _render_dashboard_text(),
        reply_markup=admin_dashboard_kb(cfg),
        parse_mode="HTML",
    )
    await call.answer()


@router.callback_query(F.data == "adm_stats")
async def cb_admin_stats(call: CallbackQuery):
    cfg = await db.get_settings()
    await call.message.edit_text(
        await _render_dashboard_text(),
        reply_markup=admin_dashboard_kb(cfg),
        parse_mode="HTML",
    )
    await call.answer("Yangilandi")


@router.callback_query(F.data.startswith("adm_toggle_"))
async def cb_toggle_setting(call: CallbackQuery):
    key = call.data.replace("adm_toggle_", "", 1)
    if key not in {"maintenance_mode", "anti_spam"}:
        await call.answer()
        return
    new_val = await db.toggle_setting(key)
    cfg = await db.get_settings()
    await call.message.edit_reply_markup(reply_markup=admin_dashboard_kb(cfg))
    await call.answer(f"{'Yoqildi ✅' if new_val else 'O‘chirildi ⚪️'}")


@router.callback_query(F.data.startswith("adm_users_"))
async def cb_users_page(call: CallbackQuery):
    page = int(call.data.split("_")[2])
    all_users = await db.get_all_users()
    if not all_users:
        await call.answer("Foydalanuvchilar yo'q.", show_alert=True)
        return
    await call.message.edit_text(
        f"👥 <b>Foydalanuvchilar ({len(all_users)} ta):</b>",
        reply_markup=users_kb(all_users, page=page),
        parse_mode="HTML",
    )
    await call.answer()


@router.callback_query(F.data == "adm_blocked")
async def cb_blocked(call: CallbackQuery):
    blocked = await db.get_blocked_users()
    if not blocked:
        await call.answer("Bloklangan foydalanuvchilar yo'q.", show_alert=True)
        return
    await call.message.edit_text(
        f"🚫 <b>Bloklangan foydalanuvchilar ({len(blocked)} ta):</b>",
        reply_markup=blocked_users_kb(blocked),
        parse_mode="HTML",
    )
    await call.answer()


@router.callback_query(F.data == "adm_tickets")
async def cb_tickets(call: CallbackQuery):
    items = await db.get_open_appeals(limit=15)
    if not items:
        await call.answer("Ochiq murojaatlar yo'q!", show_alert=True)
        return
    lines = ["📋 <b>Ochiq murojaatlar:</b>\n"]
    for a in items:
        st = "🆕" if a.get("status") == "open" else "⏳"
        lines.append(
            f"{st} <b>#{esc(a['_id'])}</b> [{esc(a.get('category', 'Umumiy'))}] "
            f"— <code>{a['user_id']}</code>\n"
            f"   <i>{esc(a.get('preview', '')[:80])}</i>"
        )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="🏠 Admin panel", callback_data="adm_home")]]
    )
    await call.message.edit_text("\n".join(lines), reply_markup=kb, parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "adm_broadcast")
async def cb_broadcast(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminBroadcastState.content)
    await call.message.answer(
        "📢 Hammaga yuboriladigan xabarni yuboring (matn, rasm, video...).\nBekor qilish: /cancel"
    )
    await call.answer()


@router.callback_query(F.data == "adm_bcast_cancel")
async def cb_bcast_cancel(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_text("❌ Hammaga xabar yuborish bekor qilindi.")
    await call.answer()


@router.callback_query(F.data == "adm_bcast_go")
async def cb_bcast_go(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    await state.clear()
    from_chat_id = data.get("from_chat_id")
    msg_id = data.get("message_id")
    if not from_chat_id or not msg_id:
        await call.answer("Xabar topilmadi.", show_alert=True)
        return

    active = await db.get_active_users()
    await call.message.edit_text(f"📤 Yuborilmoqda... (0/{len(active)})")
    sent = 0
    failed = 0
    for u in active:
        try:
            await call.bot.copy_message(
                chat_id=u["_id"],
                from_chat_id=from_chat_id,
                message_id=msg_id,
            )
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)

    await call.message.edit_text(
        f"✅ <b>Xabar yuborish yakunlandi!</b>\n\n"
        f"📨 Yuborildi: <b>{sent}</b>\n"
        f"❌ Xatolik: <b>{failed}</b>",
        parse_mode="HTML",
    )
    await call.answer("Tayyor!")


@router.callback_query(F.data == "adm_export")
async def cb_export(call: CallbackQuery):
    await call.answer("Tayyorlanmoqda...")
    await _send_export(call.message)


@router.callback_query(F.data.startswith("user_"))
async def user_tanlash(call: CallbackQuery):
    user_id = int(call.data.split("_")[1])
    user = await db.get_user(user_id)
    if not user:
        await call.answer("Foydalanuvchi topilmadi.", show_alert=True)
        return
    await call.message.answer(
        _format_user_card(user),
        reply_markup=user_detail_kb(user_id, bool(user.get("is_blocked", False))),
        parse_mode="HTML",
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm_msg_"))
async def cb_adm_msg(call: CallbackQuery, state: FSMContext):
    user_id = int(call.data.split("_")[2])
    user = await db.get_user(user_id)
    if not user:
        await call.answer("Foydalanuvchi topilmadi.", show_alert=True)
        return
    await state.set_state(AdminYozish.xabar)
    await state.update_data(user_id=user_id, ticket_id=None)
    await call.message.answer(
        f"💬 <b>{esc(user.get('name'))}</b> ga xabaringizni yozing.\nBekor qilish: /cancel",
        parse_mode="HTML",
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm_reply_"))
async def cb_adm_reply(call: CallbackQuery, state: FSMContext):
    parts = call.data.split("_", 3)
    user_id = int(parts[2])
    ticket_id = parts[3] if len(parts) > 3 else None
    user = await db.get_user(user_id)
    if not user:
        await call.answer("Foydalanuvchi topilmadi.", show_alert=True)
        return
    await state.set_state(AdminYozish.xabar)
    await state.update_data(user_id=user_id, ticket_id=ticket_id)
    await call.message.answer(
        f"💬 <b>#{esc(ticket_id)}</b> ({esc(user.get('name'))}) uchun javob yozing.\nBekor qilish: /cancel",
        parse_mode="HTML",
    )
    await call.answer()


@router.callback_query(F.data.startswith("adm_block_"))
async def cb_adm_block(call: CallbackQuery, state: FSMContext):
    user_id = int(call.data.split("_")[2])
    if user_id in ADMIN_IDS:
        await call.answer("Adminni bloklab bo'lmaydi!", show_alert=True)
        return
    user = await db.get_user(user_id)
    if not user:
        await call.answer("Foydalanuvchi topilmadi.", show_alert=True)
        return
    await state.set_state(AdminBlockState.reason)
    await state.update_data(block_user_id=user_id)
    await call.message.answer(
        f"🚫 <b>{esc(user.get('name'))}</b> ni bloklash sababini yozing "
        f"(yoki <code>-</code> deb yozing):\nBekor qilish: /cancel",
        parse_mode="HTML",
    )
    await call.answer()


@router.message(AdminBlockState.reason, F.text)
async def process_block_reason(message: Message, state: FSMContext):
    data = await state.get_data()
    uid = data["block_user_id"]
    await state.clear()
    raw = message.text.strip()
    reason = "Admin tomonidan bloklandi" if raw == "-" else raw
    await db.block_user(uid, reason)
    await message.answer(
        f"🚫 Foydalanuvchi (<code>{uid}</code>) bloklandi.\nSabab: <i>{esc(reason)}</i>",
        parse_mode="HTML",
    )
    try:
        await message.bot.send_message(
            uid,
            f"🚫 <b>Sizning hisobingiz admin tomonidan bloklandi.</b>\n"
            f"Sabab: <i>{esc(reason)}</i>",
            parse_mode="HTML",
        )
    except Exception:
        pass


@router.callback_query(F.data.startswith("adm_unblock_"))
async def cb_adm_unblock(call: CallbackQuery):
    user_id = int(call.data.split("_")[2])
    await db.unblock_user(user_id)
    rate_limiter.reset(user_id)
    await call.answer("✅ Blokdan chiqarildi!", show_alert=True)
    user = await db.get_user(user_id)
    if user:
        try:
            await call.message.edit_text(
                _format_user_card(user),
                reply_markup=user_detail_kb(user_id, False),
                parse_mode="HTML",
            )
        except Exception:
            pass
    try:
        await call.bot.send_message(
            user_id,
            "✅ <b>Hisobingiz blokdan chiqarildi!</b> Endi botdan foydalanishingiz mumkin.",
            parse_mode="HTML",
        )
    except Exception:
        pass


@router.callback_query(F.data.startswith("adm_warn_"))
async def cb_adm_warn(call: CallbackQuery):
    user_id = int(call.data.split("_")[2])
    if user_id in ADMIN_IDS:
        await call.answer("Adminni ogohlantirib bo'lmaydi.", show_alert=True)
        return
    warns = await db.add_warning(user_id)
    if warns >= AUTO_BLOCK_WARNINGS:
        await db.block_user(user_id, f"{AUTO_BLOCK_WARNINGS} ta ogohlantirish sababli avtomatik blok")
        await call.answer("🚫 Limit to'ldi — foydalanuvchi bloklandi!", show_alert=True)
        try:
            await call.bot.send_message(user_id, "🚫 Ogohlantirishlar limiti tugaganligi sababli hisobingiz bloklandi.")
        except Exception:
            pass
    else:
        await call.answer(f"⚠️ Ogohlantirildi ({warns}/{AUTO_BLOCK_WARNINGS})", show_alert=True)
        try:
            await call.bot.send_message(
                user_id,
                f"⚠️ <b>Admin ogohlantirishi ({warns}/{AUTO_BLOCK_WARNINGS})</b>\n"
                "Iltimos, qoidalarga rioya qiling.",
                parse_mode="HTML",
            )
        except Exception:
            pass


@router.callback_query(F.data.startswith("adm_resetwarn_"))
async def cb_adm_resetwarn(call: CallbackQuery):
    user_id = int(call.data.split("_")[2])
    await db.reset_warnings(user_id)
    await call.answer("🔄 Ogohlantirishlar tozalandi.")
    user = await db.get_user(user_id)
    if user:
        try:
            await call.message.edit_text(
                _format_user_card(user),
                reply_markup=user_detail_kb(user_id, bool(user.get("is_blocked", False))),
                parse_mode="HTML",
            )
        except Exception:
            pass


@router.callback_query(F.data.startswith("adm_utickets_"))
async def cb_adm_utickets(call: CallbackQuery):
    user_id = int(call.data.split("_")[2])
    items = await db.get_user_appeals(user_id, limit=10)
    if not items:
        await call.answer("Murojaatlar topilmadi.", show_alert=True)
        return
    lines = [f"📋 <b>Foydalanuvchi (<code>{user_id}</code>) murojaatlari:</b>\n"]
    for a in items:
        lines.append(
            f"• <b>#{esc(a['_id'])}</b> [{esc(a.get('status'))}] — <i>{esc(a.get('preview', '')[:70])}</i>"
        )
    await call.message.answer("\n".join(lines), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data.startswith("adm_status_"))
async def cb_adm_status(call: CallbackQuery):
    parts = call.data.split("_", 3)
    if len(parts) != 4:
        await call.answer()
        return
    ticket_id = parts[2]
    new_status = parts[3]
    appeal = await db.update_appeal_status(ticket_id, new_status)
    if not appeal:
        await call.answer("Murojaat topilmadi.", show_alert=True)
        return

    if new_status == "in_progress":
        await call.answer("⏳ Jarayonda deb belgilandi.")
        try:
            await call.bot.send_message(
                appeal["user_id"],
                f"⏳ <b>#{esc(ticket_id)}</b> raqamli murojaatingiz ko'rib chiqilmoqda.",
                parse_mode="HTML",
            )
        except Exception:
            pass
    elif new_status == "resolved":
        await call.answer("✅ Hal qilindi deb belgilandi.")
        try:
            await call.bot.send_message(
                appeal["user_id"],
                f"✅ <b>#{esc(ticket_id)}</b> raqamli murojaatingiz hal qilindi!\n"
                "Xizmat sifatini baholang:",
                reply_markup=rate_ticket_kb(ticket_id),
                parse_mode="HTML",
            )
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Sending messages & Replies
# ---------------------------------------------------------------------------

@router.message(AdminYozish.xabar)
async def xabar_yuborish(message: Message, state: FSMContext):
    data = await state.get_data()
    uid = data["user_id"]
    ticket_id = data.get("ticket_id")
    await state.clear()

    try:
        if ticket_id:
            await message.bot.send_message(
                uid,
                f"📩 <b>#{esc(ticket_id)} murojaatingizga admin javobi:</b>",
                parse_mode="HTML",
            )
        await message.copy_to(uid)
        if ticket_id:
            await db.update_appeal_status(
                ticket_id,
                "resolved",
                admin_reply=message.text or "[media]",
            )
            await message.bot.send_message(
                uid,
                "Javob sifatini baholashingiz mumkin:",
                reply_markup=rate_ticket_kb(ticket_id),
            )
    except Exception as e:
        await message.answer(f"❌ Xabar yuborilmadi: {e}")
        return
    await message.answer("✅ Yuborildi.")


@router.message(F.reply_to_message)
async def reply_javob(message: Message):
    rec = await db.get_message_record(message.reply_to_message.message_id)
    if not rec:
        await message.answer("Bu xabar qaysi foydalanuvchidan kelgani topilmadi.")
        return

    user_id = rec["user_id"]
    ticket_id = rec.get("ticket_id")
    try:
        if ticket_id:
            await message.bot.send_message(
                user_id,
                f"📩 <b>#{esc(ticket_id)} murojaatingizga admin javobi:</b>",
                parse_mode="HTML",
            )
        await message.copy_to(user_id)
        if ticket_id:
            await db.update_appeal_status(
                ticket_id,
                "resolved",
                admin_reply=message.text or "[media]",
            )
            await message.bot.send_message(
                user_id,
                "Javob sifatini baholashingiz mumkin:",
                reply_markup=rate_ticket_kb(ticket_id),
            )
    except Exception as e:
        await message.answer(f"❌ Javob yuborilmadi: {e}")
        return
    await message.answer("✅ Javob yuborildi.")


@router.message()
async def boshqa(message: Message):
    await message.answer(
        "Javob berish uchun xabarga reply qiling yoki /admin panelidan foydalaning."
    )
