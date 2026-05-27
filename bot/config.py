import os
from dotenv import load_dotenv

load_dotenv()

# Bot credentials
TOKEN = os.getenv("BOT_TOKEN")  # Loaded from .env

# Dynamically parse Admin/Developer ID list from .env, falling back to 7088633429
admin_ids_str = os.getenv("ADMIN_IDS", os.getenv("DEVELOPER_ID", "7088633429"))
ADMIN_IDS = [int(x.strip()) for x in admin_ids_str.split(",") if x.strip().isdigit()]
PRIMARY_ADMIN_ID = ADMIN_IDS[0] if ADMIN_IDS else None

ADMIN_PHONE = os.getenv("ADMIN_PHONE", "").strip()
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "").strip().lstrip("@")
ADMIN_DISPLAY_NAME = os.getenv("ADMIN_DISPLAY_NAME", "Admin").strip()

if ADMIN_USERNAME:
    ADMIN_CHAT_LINK = f"https://t.me/{ADMIN_USERNAME}"
elif PRIMARY_ADMIN_ID:
    ADMIN_CHAT_LINK = f"tg://user?id={PRIMARY_ADMIN_ID}"
else:
    ADMIN_CHAT_LINK = None

# Database URL configuration
DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    db_user = os.getenv("DB_USER", "postgres")
    db_pass = os.getenv("DB_PASS", "12345")
    db_host = os.getenv("DB_HOST", "localhost")
    db_port = os.getenv("DB_PORT", "5432")
    db_name = os.getenv("DB_NAME", "postgres")
    DATABASE_URL = f"postgresql+asyncpg://{db_user}:{db_pass}@{db_host}:{db_port}/{db_name}"
