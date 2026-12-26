from datetime import datetime, timezone
from typing import Any

from pymongo import AsyncMongoClient, ReturnDocument

from config import MONGO_URI

client = AsyncMongoClient(MONGO_URI)
db = client["murojaat_bot"]

users = db["users"]
messages = db["messages"]
appeals = db["appeals"]
counters = db["counters"]
settings = db["settings"]
faqs = db["faqs"]


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def ping_db() -> bool:
    try:
        await client.admin.command("ping")
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------

async def get_user(user_id: int) -> dict[str, Any] | None:
    return await users.find_one({"_id": user_id})


async def add_user(
    user_id: int,
    name: str,
    phone: str,
    username: str | None,
    referred_by: int | None = None,
) -> None:
    now = _now()
    existing = await get_user(user_id)
    if existing:
        await users.update_one(
            {"_id": user_id},
            {
                "$set": {
                    "name": name,
                    "phone": phone,
                    "username": username,
                    "last_active": now,
                }
            },
        )
        return

    doc: dict[str, Any] = {
        "_id": user_id,
        "name": name,
        "phone": phone,
        "username": username,
        "created_at": now,
        "last_active": now,
        "is_blocked": False,
        "block_reason": None,
        "blocked_at": None,
        "warnings": 0,
        "appeals_count": 0,
        "xp": 20,  # welcome bonus
        "streak_days": 0,
        "last_checkin": None,
        "badges": ["🆕 Yangi a'zo"],
        "bio": "",
        "referred_by": referred_by,
        "referrals_count": 0,
    }
    await users.insert_one(doc)
    if referred_by and referred_by != user_id:
        await users.update_one(
            {"_id": referred_by},
            {"$inc": {"xp": 50, "referrals_count": 1}},
        )


async def touch_user(user_id: int, username: str | None = None) -> None:
    update: dict[str, Any] = {"$set": {"last_active": _now()}}
    if username is not None:
        update["$set"]["username"] = username
    await users.update_one({"_id": user_id}, update)


async def update_user_field(user_id: int, field: str, value: Any) -> None:
    await users.update_one({"_id": user_id}, {"$set": {field: value}})


async def get_all_users() -> list[dict[str, Any]]:
    return await users.find().sort("created_at", -1).to_list(length=None)


async def get_active_users() -> list[dict[str, Any]]:
    return await users.find({"is_blocked": {"$ne": True}}).to_list(length=None)


async def get_blocked_users() -> list[dict[str, Any]]:
    return await users.find({"is_blocked": True}).sort("blocked_at", -1).to_list(length=None)


async def search_users(query: str, limit: int = 20) -> list[dict[str, Any]]:
    q = query.strip()
    if q.isdigit():
        user = await get_user(int(q))
        if user:
            return [user]
    regex = {"$regex": q, "$options": "i"}
    return (
        await users.find(
            {"$or": [{"name": regex}, {"phone": regex}, {"username": regex}]}
        )
        .limit(limit)
        .to_list(length=limit)
    )


# ---------------------------------------------------------------------------
# Blocking & Warnings
# ---------------------------------------------------------------------------

async def block_user(user_id: int, reason: str | None = None) -> bool:
    result = await users.update_one(
        {"_id": user_id},
        {
            "$set": {
                "is_blocked": True,
                "block_reason": reason or "Admin tomonidan bloklandi",
                "blocked_at": _now(),
            }
        },
    )
    return result.matched_count > 0


async def unblock_user(user_id: int) -> bool:
    result = await users.update_one(
        {"_id": user_id},
        {
            "$set": {
                "is_blocked": False,
                "block_reason": None,
                "blocked_at": None,
                "warnings": 0,
            }
        },
    )
    return result.matched_count > 0


async def is_user_blocked(user_id: int) -> tuple[bool, str | None]:
    user = await get_user(user_id)
    if not user:
        return False, None
    return bool(user.get("is_blocked", False)), user.get("block_reason")


async def add_warning(user_id: int) -> int:
    doc = await users.find_one_and_update(
        {"_id": user_id},
        {"$inc": {"warnings": 1}},
        return_document=ReturnDocument.AFTER,
    )
    return int(doc.get("warnings", 0)) if doc else 0


async def reset_warnings(user_id: int) -> None:
    await users.update_one({"_id": user_id}, {"$set": {"warnings": 0}})


# ---------------------------------------------------------------------------
# XP, Badges & Leaderboard
# ---------------------------------------------------------------------------

async def add_xp(user_id: int, amount: int) -> int:
    doc = await users.find_one_and_update(
        {"_id": user_id},
        {"$inc": {"xp": amount}},
        return_document=ReturnDocument.AFTER,
    )
    return int(doc.get("xp", 0)) if doc else 0


async def add_badge(user_id: int, badge: str) -> None:
    await users.update_one({"_id": user_id}, {"$addToSet": {"badges": badge}})


async def claim_daily_checkin(user_id: int) -> tuple[bool, int, int]:
    """Returns (claimed_now, streak_days, xp_earned)."""
    user = await get_user(user_id)
    if not user:
        return False, 0, 0

    now = _now()
    today = now.date()
    last = user.get("last_checkin")
    if last is not None:
        last_date = last.date() if hasattr(last, "date") else None
        if last_date == today:
            return False, int(user.get("streak_days", 0)), 0
        if last_date and (today - last_date).days == 1:
            streak = int(user.get("streak_days", 0)) + 1
        else:
            streak = 1
    else:
        streak = 1

    xp_earned = min(15 + streak * 5, 60)
    await users.update_one(
        {"_id": user_id},
        {
            "$set": {"last_checkin": now, "streak_days": streak},
            "$inc": {"xp": xp_earned},
        },
    )
    if streak >= 5:
        await add_badge(user_id, "🔥 5 kunlik seriya")
    return True, streak, xp_earned


async def get_leaderboard(limit: int = 10) -> list[dict[str, Any]]:
    return (
        await users.find({"is_blocked": {"$ne": True}})
        .sort("xp", -1)
        .limit(limit)
        .to_list(length=limit)
    )


# ---------------------------------------------------------------------------
# Appeals / Tickets & Message Mapping
# ---------------------------------------------------------------------------

async def _next_ticket_number() -> int:
    doc = await counters.find_one_and_update(
        {"_id": "ticket_seq"},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    return 1000 + int(doc["seq"])


async def create_appeal(
    user_id: int,
    category: str,
    preview_text: str,
    media_type: str = "text",
) -> dict[str, Any]:
    num = await _next_ticket_number()
    ticket_id = f"M-{num}"
    now = _now()
    doc = {
        "_id": ticket_id,
        "user_id": user_id,
        "category": category,
        "status": "open",  # open | in_progress | resolved
        "preview": preview_text[:300],
        "media_type": media_type,
        "admin_msg_id": None,
        "admin_reply": None,
        "rating": None,
        "created_at": now,
        "updated_at": now,
    }
    await appeals.insert_one(doc)
    await users.update_one({"_id": user_id}, {"$inc": {"appeals_count": 1, "xp": 10}})
    await add_badge(user_id, "✉️ Faol murojaatchi")
    return doc


async def attach_admin_msg_to_appeal(ticket_id: str, admin_msg_id: int) -> None:
    await appeals.update_one(
        {"_id": ticket_id},
        {"$set": {"admin_msg_id": admin_msg_id, "updated_at": _now()}},
    )


async def get_appeal(ticket_id: str) -> dict[str, Any] | None:
    return await appeals.find_one({"_id": ticket_id})


async def get_appeal_by_admin_msg(admin_msg_id: int) -> dict[str, Any] | None:
    return await appeals.find_one({"admin_msg_id": admin_msg_id})


async def update_appeal_status(
    ticket_id: str,
    status: str,
    admin_reply: str | None = None,
) -> dict[str, Any] | None:
    update: dict[str, Any] = {"status": status, "updated_at": _now()}
    if admin_reply:
        update["admin_reply"] = admin_reply[:300]
    return await appeals.find_one_and_update(
        {"_id": ticket_id},
        {"$set": update},
        return_document=ReturnDocument.AFTER,
    )


async def rate_appeal(ticket_id: str, rating: int) -> None:
    await appeals.update_one(
        {"_id": ticket_id},
        {"$set": {"rating": rating, "updated_at": _now()}},
    )


async def get_user_appeals(user_id: int, limit: int = 10) -> list[dict[str, Any]]:
    return (
        await appeals.find({"user_id": user_id})
        .sort("created_at", -1)
        .limit(limit)
        .to_list(length=limit)
    )


async def get_open_appeals(limit: int = 20) -> list[dict[str, Any]]:
    return (
        await appeals.find({"status": {"$in": ["open", "in_progress"]}})
        .sort("created_at", -1)
        .limit(limit)
        .to_list(length=limit)
    )


async def save_message(
    admin_msg_id: int,
    user_id: int,
    ticket_id: str | None = None,
) -> None:
    await messages.insert_one(
        {
            "_id": admin_msg_id,
            "user_id": user_id,
            "ticket_id": ticket_id,
            "created_at": _now(),
        }
    )


async def get_message_owner(admin_msg_id: int) -> int | None:
    message = await messages.find_one({"_id": admin_msg_id})
    if message:
        return message["user_id"]
    return None


async def get_message_record(admin_msg_id: int) -> dict[str, Any] | None:
    return await messages.find_one({"_id": admin_msg_id})


# ---------------------------------------------------------------------------
# Global Settings & FAQ
# ---------------------------------------------------------------------------

DEFAULT_SETTINGS: dict[str, Any] = {
    "maintenance_mode": False,
    "anti_spam": True,
    "auto_reply": True,
}


async def get_settings() -> dict[str, Any]:
    doc = await settings.find_one({"_id": "global"})
    merged = dict(DEFAULT_SETTINGS)
    if doc:
        merged.update({k: v for k, v in doc.items() if k != "_id"})
    return merged


async def toggle_setting(key: str) -> bool:
    current = await get_settings()
    new_val = not bool(current.get(key, False))
    await settings.update_one(
        {"_id": "global"},
        {"$set": {key: new_val}},
        upsert=True,
    )
    return new_val


DEFAULT_FAQS = [
    {
        "question": "Murojaatim qancha vaqtda ko'rib chiqiladi?",
        "answer": "Odatda murojaatlar 15 daqiqadan 24 soatgacha bo'lgan muddatda ko'rib chiqiladi va javob bot orqali yuboriladi.",
    },
    {
        "question": "Rasm, video yoki hujjat yuborsam bo'ladimi?",
        "answer": "Ha! Murojaat bo'limida matn, rasm, video, ovozli xabar yoki hujjat yuborishingiz mumkin.",
    },
    {
        "question": "XP va darajalar nima uchun kerak?",
        "answer": "Bu botdan foydalanishni yanada qiziqarli qilish uchun! Kunlik bonus, murojaatlar va viktorinalar orqali XP to'plab, liderlar jadvalida yuqoriga chiqasiz.",
    },
]


async def get_faqs() -> list[dict[str, Any]]:
    items = await faqs.find().sort("_id", 1).to_list(length=None)
    if not items:
        return DEFAULT_FAQS
    return items


async def add_faq(question: str, answer: str) -> None:
    await faqs.insert_one({"question": question, "answer": answer, "created_at": _now()})


async def delete_faq_by_index(index: int) -> bool:
    items = await faqs.find().sort("_id", 1).to_list(length=None)
    if 0 <= index < len(items):
        await faqs.delete_one({"_id": items[index]["_id"]})
        return True
    return False


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------

async def get_stats() -> dict[str, Any]:
    total_users = await users.count_documents({})
    blocked_users = await users.count_documents({"is_blocked": True})
    total_appeals = await appeals.count_documents({})
    open_appeals = await appeals.count_documents({"status": "open"})
    in_progress_appeals = await appeals.count_documents({"status": "in_progress"})
    resolved_appeals = await appeals.count_documents({"status": "resolved"})

    rated = await appeals.find({"rating": {"$ne": None}}).to_list(length=None)
    avg_rating = (
        round(sum(a["rating"] for a in rated) / len(rated), 2) if rated else 0.0
    )

    return {
        "total_users": total_users,
        "blocked_users": blocked_users,
        "active_users": total_users - blocked_users,
        "total_appeals": total_appeals,
        "open_appeals": open_appeals,
        "in_progress_appeals": in_progress_appeals,
        "resolved_appeals": resolved_appeals,
        "avg_rating": avg_rating,
        "rated_count": len(rated),
    }
