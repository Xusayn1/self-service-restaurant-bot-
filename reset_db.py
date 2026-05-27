import asyncio
import sys
from pathlib import Path

# Tizim yo'llarini sozlash
PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.append(str(PROJECT_ROOT))
sys.path.append(str(PROJECT_ROOT / "bot"))

from sqlalchemy import create_engine, text
import os
from dotenv import load_dotenv

load_dotenv()

# Load DATABASE_URL or build it
DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    db_user = os.getenv("DB_USER", "postgres")
    db_pass = os.getenv("DB_PASS", "12345")
    db_host = os.getenv("DB_HOST", "localhost")
    db_port = os.getenv("DB_PORT", "5432")
    db_name = os.getenv("DB_NAME", "postgres")
    DATABASE_URL = f"postgresql+asyncpg://{db_user}:{db_pass}@{db_host}:{db_port}/{db_name}"

# Convert async URL to sync for reset
SYNC_DATABASE_URL = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")

async def reset_database_async():
    from database.database import engine
    print("[WARNING] Eski ma'lumotlar bazasi jadvallarini tozalash boshlandi...")
    try:
        async with engine.begin() as conn:
            from sqlalchemy import text
            # Drop all tables with CASCADE
            await conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
            await conn.execute(text("CREATE SCHEMA public"))
        print("[SUCCESS] Barcha eski jadvallar muvaffaqiyatli o'chirildi!")
    except Exception as e:
        print(f"[ERROR] {e}")
        print("Sync yordamida qayta urinib ko'raylik...")
        reset_database_sync()

def reset_database_sync():
    """Sync version using raw SQL"""
    try:
        engine = create_engine(SYNC_DATABASE_URL)
        with engine.connect() as conn:
            conn.connection.autocommit = True
            conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
            conn.execute(text("CREATE SCHEMA public"))
        print("[SUCCESS] Barcha eski jadvallar muvaffaqiyatli o'chirildi!")
    except Exception as e:
        print(f"[ERROR] {e}")

if __name__ == "__main__":
    try:
        asyncio.run(reset_database_async())
    except Exception as e:
        print(f"Async failed: {e}")
        reset_database_sync()
