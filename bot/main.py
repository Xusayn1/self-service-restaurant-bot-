import sys
from pathlib import Path
import asyncio

# Setup robust system paths for importing modules from root and bot directories
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(PROJECT_ROOT))
sys.path.append(str(PROJECT_ROOT / "bot"))

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand
from config import TOKEN
from database.database import init_db

# Initialize Bot and Dispatcher
bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

# Register Routers
from handlers.client import router as client_router
from handlers.admin import router as admin_router
from handlers.common import router as common_router
from handlers.table_crud import router as table_crud_router

dp.include_router(client_router)
dp.include_router(admin_router)
dp.include_router(table_crud_router)
dp.include_router(common_router)


async def setup_bot_commands(current_bot: Bot):
    await current_bot.set_my_commands([
        BotCommand(command="start", description="Botni boshlash"),
        BotCommand(command="buy", description="Buyurtma berish"),
        BotCommand(command="menu", description="Menyu"),
        BotCommand(command="help", description="Qanday ishlatish"),
        BotCommand(command="support", description="Aloqa"),
        BotCommand(command="logout", description="Hisobdan chiqish"),
        BotCommand(command="admin", description="Admin panel"),
    ])

async def main():
    # 1. Initialize and seed the database tables
    print("🗄 Ma'lumotlar bazasi yuklanmoqda...")
    await init_db()
    await setup_bot_commands(bot)
    
    # 2. Start Bot Polling
    print("🤖 WaitressBot ishga tushdi va buyurtmalarni qabul qilishga tayyor...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
