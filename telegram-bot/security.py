import html
import re
import time
from collections import defaultdict, deque

from config import RATE_LIMIT_COUNT, RATE_LIMIT_WINDOW


def esc(value: object) -> str:
    """Safely escape text for Telegram HTML parse_mode."""
    if value is None:
        return ""
    return html.escape(str(value), quote=False)


def format_user_link(user_id: int, name: str, username: str | None = None) -> str:
    safe_name = esc(name or "Foydalanuvchi")
    link = f'<a href="tg://user?id={user_id}">{safe_name}</a>'
    if username:
        link += f" (@{esc(username)})"
    return link


def compute_level(xp: int) -> tuple[int, str, int]:
    """Return (level, rank_title, next_level_xp)."""
    ranks = [
        (0, "🌱 Yangi"),
        (50, "🌿 Faol"),
        (150, "⭐ Ishtirokchi"),
        (300, "🔥 Ekspert"),
        (600, "💎 Master"),
        (1000, "👑 Afsona"),
    ]
    level = 1
    title = ranks[0][1]
    next_xp = 50
    for idx, (threshold, rank_name) in enumerate(ranks):
        if xp >= threshold:
            level = idx + 1
            title = rank_name
            next_xp = ranks[idx + 1][0] if idx + 1 < len(ranks) else threshold + 500
    return level, title, next_xp


class RateLimiter:
    """In-memory sliding-window rate limiter to protect against spam/flood."""

    def __init__(
        self,
        max_calls: int = RATE_LIMIT_COUNT,
        window_seconds: int = RATE_LIMIT_WINDOW,
    ) -> None:
        self.max_calls = max_calls
        self.window_seconds = window_seconds
        self._hits: dict[int, deque[float]] = defaultdict(deque)
        self._flood_strikes: dict[int, int] = defaultdict(int)
        self._last_notice: dict[int, float] = {}

    def check(self, user_id: int) -> tuple[bool, int, bool]:
        """
        Check if user is allowed to send a request.
        Returns (allowed, retry_after_seconds, should_notify_user).
        """
        now = time.monotonic()
        q = self._hits[user_id]
        cutoff = now - self.window_seconds
        while q and q[0] < cutoff:
            q.popleft()

        if len(q) >= self.max_calls:
            retry_after = max(1, int(self.window_seconds - (now - q[0])))
            self._flood_strikes[user_id] += 1
            last_n = self._last_notice.get(user_id, 0.0)
            should_notify = (now - last_n) >= 5.0
            if should_notify:
                self._last_notice[user_id] = now
            return False, retry_after, should_notify

        q.append(now)
        return True, 0, False

    def get_strikes(self, user_id: int) -> int:
        return self._flood_strikes.get(user_id, 0)

    def reset(self, user_id: int) -> None:
        self._hits.pop(user_id, None)
        self._flood_strikes.pop(user_id, None)
        self._last_notice.pop(user_id, None)


rate_limiter = RateLimiter()

_URL_PATTERN = re.compile(r"https?://\S+|t\.me/\S+", re.IGNORECASE)


def check_text_safety(text: str, max_len: int = 3500) -> tuple[bool, str | None]:
    """Validate text length and basic anti-spam link flood."""
    if not text or not text.strip():
        return False, "Bo'sh xabar yuborib bo'lmaydi."
    if len(text) > max_len:
        return (
            False,
            f"Xabar juda uzun ({len(text)} belgi). Maksimal ruxsat: {max_len} belgi.",
        )
    urls = _URL_PATTERN.findall(text)
    if len(urls) > 4:
        return False, "Xabarda juda ko'p havola (link) bor. Spamga qarshi cheklov."
    return True, None
