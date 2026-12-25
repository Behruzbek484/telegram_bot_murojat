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
