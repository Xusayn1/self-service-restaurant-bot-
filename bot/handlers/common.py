from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, ReplyKeyboardRemove
from sqlalchemy import select

from config import ADMIN_PHONE, ADMIN_CHAT_LINK, ADMIN_DISPLAY_NAME
from database.database import async_session
from database.models import User, Table, Order, OrderStatus
from keyboards import get_support_keyboard

router = Router()

ACTIVE_ORDER_STATUSES = (
    OrderStatus.PENDING.value,
    OrderStatus.COOKING.value,
    OrderStatus.READY.value,
)


async def get_user_by_telegram(session, telegram_id: int):
    result = await session.execute(
        select(User).where(User.telegram_id == telegram_id)
    )
    return result.scalar_one_or_none()


async def refresh_table_state(session, table: Table, excluded_user_id: int = None):
    active_order_result = await session.execute(
        select(Order.id)
        .where(
            Order.table_id == table.id,
            Order.status.in_(ACTIVE_ORDER_STATUSES),
        )
        .order_by(Order.created_at.desc())
    )
    active_order_ids = active_order_result.scalars().all()

    user_query = select(User.id).where(User.table_number == table.table_number)
    if excluded_user_id is not None:
        user_query = user_query.where(User.id != excluded_user_id)

    table_user_result = await session.execute(user_query.limit(1))
    has_user = table_user_result.scalar_one_or_none() is not None

    table.current_order_id = active_order_ids[0] if active_order_ids else None
    table.is_occupied = bool(active_order_ids or has_user)


async def clear_user_table_assignment(session, user: User):
    if not user.table_number:
        return

    old_table_result = await session.execute(
        select(Table).where(Table.table_number == user.table_number)
    )
    old_table = old_table_result.scalar_one_or_none()
    user.table_number = None

    if old_table:
        await refresh_table_state(session, old_table, excluded_user_id=user.id)


def build_help_text() -> str:
    return (
        "<b>Botdan foydalanish tartibi</b>\n\n"
        "1. <code>/start</code> ni bosing va rolni tanlang.\n"
        "2. Mijoz bo'lsangiz, stolni tanlang va menyudan mahsulot qo'shing.\n"
        "3. Menyuda mahsulot sonini <b>➖</b> va <b>➕</b> bilan boshqarishingiz mumkin.\n"
        "4. <code>/buy</code> yoki <code>/menu</code> orqali menyuni oching.\n"
        "5. <code>/support</code> orqali admin bilan bog'laning.\n"
        "6. <code>/logout</code> orqali hisobdan chiqing.\n\n"
        "Admin bo'lsangiz, <code>/admin</code> yoki <b>🛠 Admin panel</b> orqali boshqaruv paneliga o'ting."
    )


def build_support_text() -> str:
    phone_text = ADMIN_PHONE if ADMIN_PHONE else "Telefon raqami sozlanmagan"
    chat_text = "Admin chat havolasi pastdagi tugmada mavjud." if ADMIN_CHAT_LINK else "Admin chat havolasi sozlanmagan."

    return (
        f"<b>{ADMIN_DISPLAY_NAME} bilan bog'lanish</b>\n\n"
        f"Telefon: {phone_text}\n"
        f"{chat_text}"
    )


@router.message(Command("help"))
@router.message(F.text == "❓ Yordam")
async def cmd_help(message: Message):
    await message.answer(build_help_text())


@router.message(Command("support"))
@router.message(F.text == "📞 Support")
async def cmd_support(message: Message):
    await message.answer(
        build_support_text(),
        reply_markup=get_support_keyboard(ADMIN_CHAT_LINK),
    )


@router.message(Command("logout"))
@router.message(F.text == "🔓 Logout")
async def cmd_logout(message: Message, state: FSMContext):
    await state.clear()

    async with async_session() as session:
        user = await get_user_by_telegram(session, message.from_user.id)
        if user:
            await clear_user_table_assignment(session, user)
            user.role = ""
            await session.commit()

    await message.answer(
        "Hisobdan chiqdingiz. Qayta kirish uchun /start ni yuboring.",
        reply_markup=ReplyKeyboardRemove(),
    )
