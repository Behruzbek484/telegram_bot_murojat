import asyncio
import random
import time

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

import database as db
from security import compute_level, esc

router = Router()

_DICE_COOLDOWN: dict[int, float] = {}

QUIZ_QUESTIONS = [
    {
        "q": "Python dasturlash tilini kim yaratgan?",
        "options": ["Guido van Rossum", "Elon Musk", "Linus Torvalds", "Bill Gates"],
        "ans": 0,
    },
    {
        "q": "O'zbekiston poytaxti qaysi shahar?",
        "options": ["Samarqand", "Toshkent", "Buxoro", "Xiva"],
        "ans": 1,
    },
    {
        "q": "1 kilobaytda nechta bayt bor (ikkilik tizimda)?",
        "options": ["1000", "512", "1024", "2048"],
        "ans": 2,
    },
    {
        "q": "Quyosh sistemasidagi eng katta sayyora qaysi?",
        "options": ["Mars", "Saturn", "Yupiter", "Yer"],
        "ans": 2,
    },
    {
        "q": "Telegram asoschisi kim?",
        "options": ["Pavel Durov", "Mark Zuckerberg", "Jan Koum", "Jack Dorsey"],
        "ans": 0,
    },
    {
        "q": "HTML nimani anglatadi?",
        "options": [
            "High Text Machine Language",
            "HyperText Markup Language",
            "Hyperlink Text Mode",
            "Home Tool Markup",
        ],
        "ans": 1,
    },
    {
        "q": "Dunyodagi eng baland cho'qqi qaysi?",
        "options": ["K2", "Elbrus", "Everest", "Monblan"],
        "ans": 2,
    },
    {
        "q": "Suvning kimyoviy formulasi qanday?",
        "options": ["CO2", "H2O", "O2", "NaCl"],
        "ans": 1,
    },
]

MOTIVATIONS = [
    "🌟 Bugun kichik qadam tashlang — ertaga katta natija ko'rasiz!",
    "🚀 Har bir muammo — yangi imkoniyat eshigi.",
    "💡 Bilimga sarflangan vaqt hech qachon zoye ketmaydi.",
    "🔥 Sabr va izchillik eng qiyin cho'qqilarni ham zabt etadi.",
    "🌈 Yaxshi kayfiyat va halol mehnat har doim g'alaba keltiradi!",
    "🎯 Maqsadingiz aniq bo'lsa, yo'l o'z-o'zidan ochiladi.",
    "⚡ Bugungi mehnatingiz — ertangi muvaffaqiyatingiz poydevori.",
]


def games_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🎁 Kunlik bonus", callback_data="game_checkin"),
                InlineKeyboardButton(text="🏆 Liderlar", callback_data="game_leaderboard"),
            ],
            [
                InlineKeyboardButton(text="✊✌️🖐 Tosh-Qaychi-Qog'oz", callback_data="game_rps_menu"),
            ],
            [
                InlineKeyboardButton(text="🎲 Kubik tashlash", callback_data="game_dice_🎲"),
                InlineKeyboardButton(text="🎯 Nishon", callback_data="game_dice_🎯"),
            ],
            [
                InlineKeyboardButton(text="🧠 Viktorina", callback_data="game_quiz"),
                InlineKeyboardButton(text="🔮 Kun maslahati", callback_data="game_quote"),
            ],
        ]
    )


async def _ensure_allowed(call: CallbackQuery) -> dict | None:
    user = await db.get_user(call.from_user.id)
    if not user:
        await call.answer("Avval /start bosib ro'yxatdan o'ting!", show_alert=True)
        return None
    if user.get("is_blocked"):
        reason = user.get("block_reason") or "Sabab ko'rsatilmagan"
        await call.answer(f"🚫 Siz bloklangansiz: {reason}", show_alert=True)
        return None
    return user


@router.callback_query(F.data == "game_menu")
async def show_game_menu(call: CallbackQuery):
    if not await _ensure_allowed(call):
        return
    await call.message.edit_text(
        "🎮 <b>Qiziqarli bo'lim</b>\n\n"
        "O'yinlar o'ynang, kunlik bonus oling va XP to'plab liderlar jadvalida yuqoriga chiqing!",
        reply_markup=games_menu_kb(),
        parse_mode="HTML",
    )
    await call.answer()


@router.callback_query(F.data == "game_checkin")
async def game_checkin(call: CallbackQuery):
    if not await _ensure_allowed(call):
        return
    claimed, streak, xp_earned = await db.claim_daily_checkin(call.from_user.id)
    if not claimed:
        await call.answer(
            f"Bugungi bonusni allaqachon olgansiz! 🔥 Seriya: {streak} kun",
            show_alert=True,
        )
        return

    user = await db.get_user(call.from_user.id)
    total_xp = user.get("xp", 0) if user else xp_earned
    level, rank, _ = compute_level(total_xp)
    await call.message.answer(
        f"🎁 <b>Kunlik bonus olindi!</b>\n\n"
        f"➕ <b>+{xp_earned} XP</b>\n"
        f"🔥 Ketma-ket kunlar: <b>{streak}</b>\n"
        f"📊 Jami XP: <b>{total_xp}</b> ({rank}, {level}-daraja)",
        parse_mode="HTML",
    )
    await call.answer("Bonus berildi! 🎉")


@router.callback_query(F.data == "game_leaderboard")
async def game_leaderboard(call: CallbackQuery):
    if not await _ensure_allowed(call):
        return
    top = await db.get_leaderboard(10)
    if not top:
        await call.answer("Hali ma'lumot yo'q.", show_alert=True)
        return

    medals = ["🥇", "🥈", "🥉"]
    lines = ["🏆 <b>Eng faol foydalanuvchilar (TOP 10)</b>\n"]
    for idx, u in enumerate(top):
        prefix = medals[idx] if idx < 3 else f"{idx + 1}."
        xp = int(u.get("xp", 0))
        level, rank, _ = compute_level(xp)
        lines.append(
            f"{prefix} <b>{esc(u.get('name', 'Foydalanuvchi'))}</b> — "
            f"{xp} XP ({rank}, {level}-daraja)"
        )

    back_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ O'yinlarga qaytish", callback_data="game_menu")]
        ]
    )
    await call.message.edit_text(
        "\n".join(lines),
        reply_markup=back_kb,
        parse_mode="HTML",
    )
    await call.answer()


@router.callback_query(F.data == "game_rps_menu")
async def game_rps_menu(call: CallbackQuery):
    if not await _ensure_allowed(call):
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✊ Tosh", callback_data="rps_rock"),
                InlineKeyboardButton(text="✌️ Qaychi", callback_data="rps_scissors"),
                InlineKeyboardButton(text="🖐 Qog'oz", callback_data="rps_paper"),
            ],
            [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="game_menu")],
        ]
    )
    await call.message.edit_text(
        "✊✌️🖐 <b>Tosh-Qaychi-Qog'oz</b>\n\nTanlang:",
        reply_markup=kb,
        parse_mode="HTML",
    )
    await call.answer()


@router.callback_query(F.data.startswith("rps_"))
async def game_rps_play(call: CallbackQuery):
    if not await _ensure_allowed(call):
        return
    choice = call.data.split("_", 1)[1]
    names = {"rock": "✊ Tosh", "scissors": "✌️ Qaychi", "paper": "🖐 Qog'oz"}
    if choice not in names:
        await call.answer()
        return

    bot_choice = random.choice(["rock", "scissors", "paper"])
    if choice == bot_choice:
        outcome = "🤝 Durang! (+5 XP)"
        xp_gain = 5
    elif (
        (choice == "rock" and bot_choice == "scissors")
        or (choice == "scissors" and bot_choice == "paper")
        or (choice == "paper" and bot_choice == "rock")
    ):
        outcome = "🎉 Siz yutdingiz! (+15 XP)"
        xp_gain = 15
    else:
        outcome = "😅 Bot yutdi! (+2 XP)"
        xp_gain = 2

    new_xp = await db.add_xp(call.from_user.id, xp_gain)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✊ Tosh", callback_data="rps_rock"),
                InlineKeyboardButton(text="✌️ Qaychi", callback_data="rps_scissors"),
                InlineKeyboardButton(text="🖐 Qog'oz", callback_data="rps_paper"),
            ],
            [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="game_menu")],
        ]
    )
    await call.message.edit_text(
        f"✊✌️🖐 <b>Natija:</b>\n\n"
        f"Siz: {names[choice]}\n"
        f"Bot: {names[bot_choice]}\n\n"
        f"<b>{outcome}</b>\n"
        f"Jami XP: <b>{new_xp}</b>",
        reply_markup=kb,
        parse_mode="HTML",
    )
    await call.answer()


@router.callback_query(F.data.startswith("game_dice_"))
async def game_dice(call: CallbackQuery):
    if not await _ensure_allowed(call):
        return
    now = time.monotonic()
    last = _DICE_COOLDOWN.get(call.from_user.id, 0.0)
    if now - last < 8.0:
        wait = int(8.0 - (now - last)) + 1
        await call.answer(f"⏳ {wait} soniya kuting.", show_alert=False)
        return
    _DICE_COOLDOWN[call.from_user.id] = now

    emoji = call.data.split("_", 2)[2]
    if emoji not in {"🎲", "🎯"}:
        emoji = "🎲"

    await call.answer()
    msg = await call.message.answer_dice(emoji=emoji)
    val = msg.dice.value if msg.dice else 1
    xp_gain = val * 3
    new_xp = await db.add_xp(call.from_user.id, xp_gain)
    await asyncio.sleep(2.5)
    await call.message.answer(
        f"{emoji} Sizga <b>{val}</b> tushdi!\n➕ <b>+{xp_gain} XP</b> (Jami: <b>{new_xp}</b>)",
        parse_mode="HTML",
    )


@router.callback_query(F.data == "game_quiz")
async def game_quiz(call: CallbackQuery):
    if not await _ensure_allowed(call):
        return
    q_idx = random.randrange(len(QUIZ_QUESTIONS))
    item = QUIZ_QUESTIONS[q_idx]
    buttons = [
        [
            InlineKeyboardButton(
                text=opt,
                callback_data=f"quiz_{q_idx}_{opt_idx}",
            )
        ]
        for opt_idx, opt in enumerate(item["options"])
    ]
    buttons.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data="game_menu")])
    await call.message.edit_text(
        f"🧠 <b>Viktorina savoli:</b>\n\n{esc(item['q'])}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode="HTML",
    )
    await call.answer()


@router.callback_query(F.data.startswith("quiz_"))
async def game_quiz_answer(call: CallbackQuery):
    if not await _ensure_allowed(call):
        return
    parts = call.data.split("_")
    if len(parts) != 3:
        await call.answer()
        return
    q_idx, chosen = int(parts[1]), int(parts[2])
    if not (0 <= q_idx < len(QUIZ_QUESTIONS)):
        await call.answer()
        return

    item = QUIZ_QUESTIONS[q_idx]
    correct = item["ans"]
    if chosen == correct:
        new_xp = await db.add_xp(call.from_user.id, 20)
        await db.add_badge(call.from_user.id, "🧠 Bilimdon")
        result_text = (
            f"✅ <b>To'g'ri javob!</b> (+20 XP)\n"
            f"Jami XP: <b>{new_xp}</b>"
        )
    else:
        result_text = (
            f"❌ <b>Noto'g'ri!</b>\n"
            f"To'g'ri javob: <b>{esc(item['options'][correct])}</b>"
        )

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Yana savol", callback_data="game_quiz")],
            [InlineKeyboardButton(text="⬅️ O'yinlar menyusi", callback_data="game_menu")],
        ]
    )
    await call.message.edit_text(
        f"🧠 <b>{esc(item['q'])}</b>\n\n{result_text}",
        reply_markup=kb,
        parse_mode="HTML",
    )
    await call.answer()


@router.callback_query(F.data == "game_quote")
async def game_quote(call: CallbackQuery):
    if not await _ensure_allowed(call):
        return
    quote = random.choice(MOTIVATIONS)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔮 Yana maslahat", callback_data="game_quote")],
            [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="game_menu")],
        ]
    )
    await call.message.edit_text(
        f"🔮 <b>Kun maslahati:</b>\n\n{quote}",
        reply_markup=kb,
        parse_mode="HTML",
    )
    await call.answer()
