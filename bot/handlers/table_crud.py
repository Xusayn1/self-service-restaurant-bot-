"""Table CRUD management handlers for Admin panel"""

from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import select

from database.database import async_session
from database.models import Table

router = Router()


class TableStates(StatesGroup):
    add_table_number = State()
    edit_table_number = State()


def get_table_list_keyboard():
    """Get keyboard for table management"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➕ Stol qo'shish", callback_data="adm_table_add")],
            [InlineKeyboardButton(text="📋 Stollar ro'yxati", callback_data="adm_table_list")],
            [InlineKeyboardButton(text="⬅️ Bosh menyu", callback_data="adm_back_main")],
        ]
    )


@router.callback_query(F.data == "adm_table_manage")
async def callback_table_manage(callback: CallbackQuery):
    """Main table management menu"""
    text = "🪑 *Stol boshqaruvi*\n\nKerakli amalni tanlang:"
    await callback.message.edit_text(
        text,
        parse_mode="Markdown",
        reply_markup=get_table_list_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "adm_table_list")
async def callback_table_list(callback: CallbackQuery):
    """Show list of all tables"""
    async with async_session() as session:
        tables = (await session.execute(
            select(Table).order_by(Table.table_number.asc())
        )).scalars().all()

        if not tables:
            await callback.message.edit_text(
                "🪑 Hali stollar mavjud emas.",
                reply_markup=get_table_list_keyboard(),
            )
            await callback.answer()
            return

        buttons = []
        for table in tables:
            # Show clear status: ✅ Band or ⬜ Bo'sh
            status = "🔴 BAND" if table.is_occupied else "🟢 BO'SH"
            buttons.append([
                InlineKeyboardButton(
                    text=f"{status} | Stol {table.table_number}",
                    callback_data=f"adm_table_view_{table.id}",
                )
            ])

        buttons.append([InlineKeyboardButton(text="➕ Yangi stol qo'shish", callback_data="adm_table_add")])
        buttons.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data="adm_table_manage")])

        await callback.message.edit_text(
            "🪑 *Barcha stollar:*\n\n🟢 BO'SH - Erkin | 🔴 BAND - Egallangan",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_table_view_"))
async def callback_table_view(callback: CallbackQuery):
    """View and manage specific table"""
    table_id = int(callback.data.split("_")[3])

    async with async_session() as session:
        table = await session.get(Table, table_id)
        if not table:
            await callback.answer("Stol topilmadi!", show_alert=True)
            return

        status_text = "✅ Band (Egallangan)" if table.is_occupied else "⬜ Bo'sh (Free)"
        text = (
            f"🪑 *Stol #{table.table_number}*\n\n"
            f"Holati: *{status_text}*\n"
            f"ID: {table.id}"
        )

        buttons = []
        
        # Status toggle buttons
        if table.is_occupied:
            buttons.append([InlineKeyboardButton(text="🟢 Bo'sh qilish (Free)", callback_data=f"adm_table_free_{table.id}")])
        else:
            buttons.append([InlineKeyboardButton(text="🔴 Band qilish (Busy)", callback_data=f"adm_table_busy_{table.id}")])
        
        buttons.extend([
            [InlineKeyboardButton(text="✏️ Raqamini o'zgartirish", callback_data=f"adm_table_edit_{table.id}")],
            [InlineKeyboardButton(text="🗑 O'chirish", callback_data=f"adm_table_delete_{table.id}")],
            [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="adm_table_list")],
        ])

        await callback.message.edit_text(
            text,
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_table_free_"))
async def callback_table_free(callback: CallbackQuery):
    """Mark table as free"""
    table_id = int(callback.data.split("_")[3])

    async with async_session() as session:
        table = await session.get(Table, table_id)
        if not table:
            await callback.answer("Stol topilmadi!", show_alert=True)
            return

        table.is_occupied = False
        table.current_order_id = None
        await session.commit()

    await callback.answer(f"✅ Stol #{table.table_number} bo'sh qilindi!", show_alert=True)
    
    # Refresh table view
    async with async_session() as session:
        table = await session.get(Table, table_id)
        status_text = "✅ Band (Egallangan)" if table.is_occupied else "⬜ Bo'sh (Free)"
        text = (
            f"🪑 *Stol #{table.table_number}*\n\n"
            f"Holati: *{status_text}*\n"
            f"ID: {table.id}"
        )

        buttons = []
        
        if table.is_occupied:
            buttons.append([InlineKeyboardButton(text="🟢 Bo'sh qilish (Free)", callback_data=f"adm_table_free_{table.id}")])
        else:
            buttons.append([InlineKeyboardButton(text="🔴 Band qilish (Busy)", callback_data=f"adm_table_busy_{table.id}")])
        
        buttons.extend([
            [InlineKeyboardButton(text="✏️ Raqamini o'zgartirish", callback_data=f"adm_table_edit_{table.id}")],
            [InlineKeyboardButton(text="🗑 O'chirish", callback_data=f"adm_table_delete_{table.id}")],
            [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="adm_table_list")],
        ])

        await callback.message.edit_text(
            text,
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        )


@router.callback_query(F.data.startswith("adm_table_busy_"))
async def callback_table_busy(callback: CallbackQuery):
    """Mark table as busy"""
    table_id = int(callback.data.split("_")[3])

    async with async_session() as session:
        table = await session.get(Table, table_id)
        if not table:
            await callback.answer("Stol topilmadi!", show_alert=True)
            return

        table.is_occupied = True
        await session.commit()

    await callback.answer(f"✅ Stol #{table.table_number} band qilindi!", show_alert=True)
    
    # Refresh table view
    async with async_session() as session:
        table = await session.get(Table, table_id)
        status_text = "✅ Band (Egallangan)" if table.is_occupied else "⬜ Bo'sh (Free)"
        text = (
            f"🪑 *Stol #{table.table_number}*\n\n"
            f"Holati: *{status_text}*\n"
            f"ID: {table.id}"
        )

        buttons = []
        
        if table.is_occupied:
            buttons.append([InlineKeyboardButton(text="🟢 Bo'sh qilish (Free)", callback_data=f"adm_table_free_{table.id}")])
        else:
            buttons.append([InlineKeyboardButton(text="🔴 Band qilish (Busy)", callback_data=f"adm_table_busy_{table.id}")])
        
        buttons.extend([
            [InlineKeyboardButton(text="✏️ Raqamini o'zgartirish", callback_data=f"adm_table_edit_{table.id}")],
            [InlineKeyboardButton(text="🗑 O'chirish", callback_data=f"adm_table_delete_{table.id}")],
            [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="adm_table_list")],
        ])

        await callback.message.edit_text(
            text,
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        )


@router.callback_query(F.data == "adm_table_add")
async def callback_table_add(callback: CallbackQuery, state: FSMContext):
    """Add new table"""
    await state.set_state(TableStates.add_table_number)
    await callback.message.edit_text(
        "📝 Stol raqamini kiriting.\n\nMasalan: 1, 5, 10",
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(TableStates.add_table_number)
async def process_add_table(message: Message, state: FSMContext):
    """Process adding new table"""
    try:
        table_number = int(message.text.strip())
        if table_number < 1 or table_number > 1000:
            await message.answer("❌ Raqam 1 dan 1000 gacha bo'lishi kerak.")
            return
    except ValueError:
        await message.answer("❌ Raqam kiriting. Masalan: 5")
        return

    async with async_session() as session:
        existing = (await session.execute(
            select(Table).where(Table.table_number == table_number)
        )).scalar_one_or_none()

        if existing:
            await message.answer(f"⚠️ Stol {table_number} allaqachon mavjud!")
            await state.clear()
            return

        new_table = Table(table_number=table_number, is_occupied=False)
        session.add(new_table)
        await session.commit()

    await state.clear()
    await message.answer(
        f"✅ Stol #{table_number} qo'shildi!",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="📋 Stollar ro'yxati", callback_data="adm_table_list")],
                [InlineKeyboardButton(text="⬅️ Bosh menyu", callback_data="adm_back_main")],
            ]
        ),
    )


@router.callback_query(F.data.startswith("adm_table_edit_"))
async def callback_table_edit(callback: CallbackQuery, state: FSMContext):
    """Edit table number"""
    table_id = int(callback.data.split("_")[3])

    async with async_session() as session:
        table = await session.get(Table, table_id)
        if not table:
            await callback.answer("Stol topilmadi!", show_alert=True)
            return

        await state.update_data(table_id=table_id, old_table_number=table.table_number)
        await state.set_state(TableStates.edit_table_number)
        await callback.message.edit_text(
            f"✏️ *Stol {table.table_number} uchun yangi raqamni kiriting:*",
            parse_mode="Markdown",
        )
    await callback.answer()


@router.message(TableStates.edit_table_number)
async def process_edit_table(message: Message, state: FSMContext):
    """Process editing table number"""
    try:
        new_number = int(message.text.strip())
        if new_number < 1 or new_number > 1000:
            await message.answer("❌ Raqam 1 dan 1000 gacha bo'lishi kerak.")
            return
    except ValueError:
        await message.answer("❌ Raqam kiriting. Masalan: 5")
        return

    data = await state.get_data()
    table_id = data.get("table_id")
    old_number = data.get("old_table_number")

    async with async_session() as session:
        # Check if new number already exists
        existing = (await session.execute(
            select(Table).where(
                Table.table_number == new_number,
                Table.id != table_id
            )
        )).scalar_one_or_none()

        if existing:
            await message.answer(f"⚠️ Stol {new_number} allaqachon mavjud!")
            await state.clear()
            return

        table = await session.get(Table, table_id)
        if table:
            table.table_number = new_number
            await session.commit()

    await state.clear()
    await message.answer(
        f"✅ Stol #{old_number} → #{new_number} o'zgartirildi!",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="📋 Stollar ro'yxati", callback_data="adm_table_list")],
                [InlineKeyboardButton(text="⬅️ Bosh menyu", callback_data="adm_back_main")],
            ]
        ),
    )


@router.callback_query(F.data.startswith("adm_table_delete_"))
async def callback_table_delete(callback: CallbackQuery):
    """Delete table"""
    table_id = int(callback.data.split("_")[3])

    async with async_session() as session:
        table = await session.get(Table, table_id)
        if not table:
            await callback.answer("Stol topilmadi!", show_alert=True)
            return

        table_number = table.table_number
        await session.delete(table)
        await session.commit()

    await callback.answer(f"✅ Stol #{table_number} o'chirildi!", show_alert=True)
    
    # Refresh table list
    async with async_session() as session:
        tables = (await session.execute(
            select(Table).order_by(Table.table_number.asc())
        )).scalars().all()

        buttons = []
        for t in tables:
            status = "🔴 BAND" if t.is_occupied else "🟢 BO'SH"
            buttons.append([
                InlineKeyboardButton(
                    text=f"{status} | Stol {t.table_number}",
                    callback_data=f"adm_table_view_{t.id}",
                )
            ])

        buttons.append([InlineKeyboardButton(text="➕ Yangi stol qo'shish", callback_data="adm_table_add")])
        buttons.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data="adm_table_manage")])

        await callback.message.edit_text(
            "🪑 *Barcha stollar:*\n\n🟢 BO'SH - Erkin | 🔴 BAND - Egallangan",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        )
