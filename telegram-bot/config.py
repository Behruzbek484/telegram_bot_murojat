import os

MONGO_URI = os.getenv(
    "MONGO_URI",
    os.getenv(
        "MONGO_URL",
        "mongodb+srv://behruzbekbekturdiyev011_db_user:mqgj9gB9aazGFcfK@cluster0.6l0vtsr.mongodb.net/",
    ),
)
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "7225516678"))

_extra_admins = os.getenv("ADMIN_IDS", "")
ADMIN_IDS: set[int] = {ADMIN_ID}
for _part in _extra_admins.split(","):
    _part = _part.strip()
    if _part.isdigit():
        ADMIN_IDS.add(int(_part))

BOT_NAME = os.getenv("BOT_NAME", "Murojaat & Yordam Bot")

# Security & Rate-limiting defaults
RATE_LIMIT_COUNT = int(os.getenv("RATE_LIMIT_COUNT", "6"))
RATE_LIMIT_WINDOW = int(os.getenv("RATE_LIMIT_WINDOW", "30"))  # seconds
MAX_APPEAL_LENGTH = int(os.getenv("MAX_APPEAL_LENGTH", "3500"))
AUTO_BLOCK_WARNINGS = int(os.getenv("AUTO_BLOCK_WARNINGS", "5"))
