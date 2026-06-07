from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import select, func
from datetime import datetime

from config import ADMIN_IDS
from database.database import async_session
from database.models import (
    Category,
    Ingredient,
    IngredientHistory,
    Order,
    OrderItem,
    OrderStatus,
    Product,
    Table,
    User,
    UserRole,
)

router = Router()


class AdminStates(StatesGroup):
    add_category_name = State()
    add_category_desc = State()

    add_product_name = State()
    add_product_desc = State()
    add_product_price = State()
    add_product_image = State()

    add_ingredient_name = State()
    add_ingredient_unit = State()
    add_ingredient_quantity = State()
    edit_ingredient_quantity = State()

    # Table CRUD states
    add_table_number = State()
    edit_table_number = State()


class SettingsStates(StatesGroup):
    add_admin_input = State()


async def is_admin(user_id: int) -> bool:
    if user_id in ADMIN_IDS:
        return True
    async with async_session() as session:
        result = await session.execute(
            select(User).where(User.telegram_id == user_id)
        )
        user = result.scalar_one_or_none()
        return user is not None and user.role == UserRole.ADMIN.value


def is_super_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def format_quantity(value: float) -> str:
    if value == int(value):
        return str(int(value))
    return f"{value:.2f}".rstrip("0").rstrip(".")


def parse_quantity(text: str) -> float | None:
    try:
        value = float(text.replace(",", "."))
    except ValueError:
        return None
    if value < 0:
        return None
    return value


def ingredient_status_text(ingredient: Ingredient) -> str:
    if ingredient.quantity <= 0:
        return f"0 {ingredient.unit} | olib kelish kerak"
    return f"{format_quantity(ingredient.quantity)} {ingredient.unit}"


def get_admin_main_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📦 Faol buyurtmalar", callback_data="adm_orders_list")],
            [InlineKeyboardButton(text="📜 Buyurtmalar tarixi", callback_data="adm_orders_history")],
            [InlineKeyboardButton(text="👥 Foydalanuvchilar", callback_data="adm_users_list")],
            [InlineKeyboardButton(text="🍽 Menyu boshqaruvi", callback_data="adm_menu_manage")],
            [InlineKeyboardButton(text="📦 Xomashyo ombori", callback_data="adm_stock_manage")],
            [InlineKeyboardButton(text="🪑 Stol boshqaruvi", callback_data="adm_table_manage")],
            [InlineKeyboardButton(text="⚙️ Sozlamalar", callback_data="adm_settings")],
            [InlineKeyboardButton(text="❌ Yopish", callback_data="adm_close_panel")],
        ]
    )


def get_admin_orders_keyboard(orders, is_history: bool = False):
    buttons = []
    status_emoji = {
        OrderStatus.PENDING.value: "🟡",
        OrderStatus.COOKING.value: "👩‍🍳",
        OrderStatus.READY.value: "🟢",
        OrderStatus.SERVED.value: "✅",
        OrderStatus.CANCELLED.value: "🔴",
    }

    for order in orders:
        emoji = status_emoji.get(order.status, "✅")
        table_number = order.table.table_number if order.table else order.table_id
        
        if is_history:
            time_str = order.created_at.strftime("%d.%m.%Y %H:%M") if order.created_at else "Noma'lum"
            text = f"{emoji} #{order.id} | Stol {table_number} | {time_str} | {order.total_amount:,.0f} so'm"
        else:
            time_hm = order.created_at.strftime("%H:%M") if order.created_at else "Noma'lum"
            text = f"{emoji} #{order.id} | Stol {table_number} | {time_hm} | {order.total_amount:,.0f} so'm"

        buttons.append([
            InlineKeyboardButton(
                text=text,
                callback_data=f"adm_ord_{order.id}_{'hist' if is_history else 'act'}",
            )
        ])

    refresh_callback = "adm_orders_history" if is_history else "adm_orders_list"
    buttons.append([InlineKeyboardButton(text="🔄 Yangilash", callback_data=refresh_callback)])
    buttons.append([InlineKeyboardButton(text="⬅️ Bosh menyu", callback_data="adm_back_main")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_order_manage_keyboard(order_id, current_status, is_history: bool = False):
    buttons = []

    if current_status == OrderStatus.PENDING.value:
        buttons.append([InlineKeyboardButton(text="👩‍🍳 Tayyorlashni boshlash", callback_data=f"adm_status_{order_id}_cooking")])
    elif current_status == OrderStatus.COOKING.value:
        buttons.append([InlineKeyboardButton(text="🟢 Tayyor deb belgilash", callback_data=f"adm_status_{order_id}_ready")])
    elif current_status == OrderStatus.READY.value:
        buttons.append([InlineKeyboardButton(text="🍽 Topshirildi", callback_data=f"adm_status_{order_id}_served")])

    if current_status in [OrderStatus.PENDING.value, OrderStatus.COOKING.value]:
        buttons.append([InlineKeyboardButton(text="🔴 Bekor qilish", callback_data=f"adm_status_{order_id}_cancelled")])

    back_callback = "adm_orders_history" if is_history else "adm_orders_list"
    buttons.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data=back_callback)])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_menu_manage_keyboard(categories):
    buttons = []
    for category in categories:
        buttons.append([InlineKeyboardButton(text=f"📁 {category.name}", callback_data=f"adm_view_cat_{category.id}")])

    buttons.append([InlineKeyboardButton(text="➕ Yangi rukn qo'shish", callback_data="adm_add_category")])
    buttons.append([InlineKeyboardButton(text="⬅️ Bosh menyu", callback_data="adm_back_main")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_category_detail_keyboard(category_id, products):
    buttons = []
    for product in products:
        buttons.append([InlineKeyboardButton(text=f"• {product.name}", callback_data=f"adm_view_prod_{product.id}")])

    buttons.append([InlineKeyboardButton(text="➕ Mahsulot qo'shish", callback_data=f"adm_add_product_{category_id}")])
    buttons.append([InlineKeyboardButton(text="🗑 Ruknni o'chirish", callback_data=f"adm_del_category_{category_id}")])
    buttons.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data="adm_menu_manage")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_product_manage_keyboard(product_id, category_id):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🗑 Mahsulotni o'chirish", callback_data=f"adm_del_prod_{product_id}")],
            [InlineKeyboardButton(text="⬅️ Orqaga", callback_data=f"adm_view_cat_{category_id}")],
        ]
    )


def get_ingredient_list_keyboard(ingredients):
    buttons = []
    for ingredient in ingredients:
        status_icon = "⚠️" if ingredient.quantity <= 0 else "📦"
        buttons.append([
            InlineKeyboardButton(
                text=f"{status_icon} {ingredient.name} | {ingredient_status_text(ingredient)}",
                callback_data=f"adm_ing_view_{ingredient.id}",
            )
        ])

    buttons.append([InlineKeyboardButton(text="➕ Yangi xomashyo qo'shish", callback_data="adm_add_ingredient")])
    buttons.append([InlineKeyboardButton(text="🔄 Yangilash", callback_data="adm_stock_manage")])
    buttons.append([InlineKeyboardButton(text="⬅️ Bosh menyu", callback_data="adm_back_main")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_ingredient_manage_keyboard(ingredient_id):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✏️ Miqdorni o'zgartirish", callback_data=f"adm_ing_edit_{ingredient_id}")],
            [InlineKeyboardButton(text="🗑 O'chirish", callback_data=f"adm_ing_del_{ingredient_id}")],
            [InlineKeyboardButton(text="⬅️ Omborga qaytish", callback_data="adm_stock_manage")],
        ]
    )


@router.message(Command("admin"))
@router.message(F.text == "🛠 Admin panel")
async def cmd_admin(message: Message, state: FSMContext):
    if not await is_admin(message.from_user.id):
        await message.answer("⚠️ Kechirasiz, siz bu bo'limga kira olmaysiz.")
        return

    await state.clear()
    await message.answer(
        "🤖 *RESTOBOT admin paneliga xush kelibsiz!*",
        parse_mode="Markdown",
        reply_markup=get_admin_main_keyboard(),
    )


@router.callback_query(F.data == "adm_back_main")
async def callback_back_main(callback: CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Ruxsat berilmagan!", show_alert=True)
        return

    await state.clear()
    await callback.message.edit_text(
        "🤖 *RESTOBOT admin paneliga xush kelibsiz!*",
        parse_mode="Markdown",
        reply_markup=get_admin_main_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "adm_close_panel")
async def callback_close_panel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.delete()
    await callback.answer("Admin panel yopildi.")


@router.callback_query(F.data == "adm_orders_list")
async def callback_adm_orders_list(callback: CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Ruxsat berilmagan!", show_alert=True)
        return

    async with async_session() as session:
        orders = (await session.execute(
            select(Order)
            .where(Order.status.in_([
                OrderStatus.PENDING.value,
                OrderStatus.COOKING.value,
            ]))
            .order_by(Order.created_at.asc())
        )).scalars().all()

        if not orders:
            await callback.message.edit_text(
                "📋 Hozirda faol buyurtmalar yo'q.",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [InlineKeyboardButton(text="🔄 Yangilash", callback_data="adm_orders_list")],
                        [InlineKeyboardButton(text="⬅️ Bosh menyu", callback_data="adm_back_main")],
                    ]
                ),
            )
            await callback.answer()
            return

        await callback.message.edit_text(
            "📋 *Faol buyurtmalar ro'yxati:*",
            parse_mode="Markdown",
            reply_markup=get_admin_orders_keyboard(orders, is_history=False),
        )
    await callback.answer()


@router.callback_query(F.data == "adm_orders_history")
async def callback_adm_orders_history(callback: CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Ruxsat berilmagan!", show_alert=True)
        return

    async with async_session() as session:
        orders = (await session.execute(
            select(Order)
            .where(Order.status.in_([
                OrderStatus.READY.value,
                OrderStatus.SERVED.value,
                OrderStatus.CANCELLED.value,
            ]))
            .order_by(Order.created_at.desc())
        )).scalars().all()

        if not orders:
            await callback.message.edit_text(
                "📜 Hozirda buyurtmalar tarixi bo'sh.",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [InlineKeyboardButton(text="🔄 Yangilash", callback_data="adm_orders_history")],
                        [InlineKeyboardButton(text="⬅️ Bosh menyu", callback_data="adm_back_main")],
                    ]
                ),
            )
            await callback.answer()
            return

        await callback.message.edit_text(
            "📜 *Buyurtmalar tarixi:*",
            parse_mode="Markdown",
            reply_markup=get_admin_orders_keyboard(orders, is_history=True),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_ord_"))
async def callback_adm_order_detail(callback: CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Ruxsat berilmagan!", show_alert=True)
        return

    parts = callback.data.split("_")
    order_id = int(parts[2])

    async with async_session() as session:
        order = await session.get(Order, order_id)
        if not order:
            await callback.answer("Buyurtma topilmadi!", show_alert=True)
            return

        items = (await session.execute(
            select(OrderItem).where(OrderItem.order_id == order_id)
        )).scalars().all()

        order_details_text = ""
        for item in items:
            product = await session.get(Product, item.product_id)
            name = product.name if product else "Noma'lum"
            order_details_text += f"• {name} x{item.quantity} ({item.price_at_order * item.quantity:,.0f} so'm)\n"

        status_map = {
            OrderStatus.PENDING.value: "🟡 Kutish jarayonida",
            OrderStatus.COOKING.value: "👩‍🍳 Tayyorlanmoqda",
            OrderStatus.READY.value: "🟢 Tayyor",
            OrderStatus.SERVED.value: "🍽 Topshirilgan",
            OrderStatus.CANCELLED.value: "🔴 Bekor qilingan",
        }
        status_desc = status_map.get(order.status, order.status)
        table_num = order.table.table_number if order.table else "Noma'lum"
        user = order.user if order.user else None
        client_name = user.full_name if user else "Noma'lum"
        client_phone = user.phone_number if user else "Noma'lum"
        formatted_time = order.created_at.strftime("%d.%m.%Y %H:%M") if order.created_at else "Noma'lum"
        
        is_history = order.status in [OrderStatus.READY.value, OrderStatus.SERVED.value, OrderStatus.CANCELLED.value]

        text = (
            f"🆔 *Buyurtma #{order.id}*\n"
            f"⏱ *Buyurtma vaqti:* {formatted_time}\n"
            f"👤 *Mijoz:* {client_name} ({client_phone})\n"
            f"🪑 *Stol:* {table_num}\n"
            f"⚙️ *Status:* {status_desc}\n\n"
            f"*Tarkibi:*\n{order_details_text}\n"
            f"💵 *Jami:* {order.total_amount:,.0f} so'm"
        )

        await callback.message.edit_text(
            text,
            parse_mode="Markdown",
            reply_markup=get_order_manage_keyboard(order.id, order.status, is_history),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_status_"))
async def callback_adm_status(callback: CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Ruxsat berilmagan!", show_alert=True)
        return

    parts = callback.data.split("_")
    order_id = int(parts[2])
    new_status = parts[3]

    async with async_session() as session:
        order = await session.get(Order, order_id)
        if not order:
            await callback.answer("Buyurtma topilmadi!", show_alert=True)
            return

        order.status = new_status
        table_freed = False

        if new_status in [OrderStatus.READY.value, OrderStatus.SERVED.value, OrderStatus.CANCELLED.value]:
            table = await session.get(Table, order.table_id)
            if table:
                table.is_occupied = False
                table.current_order_id = None
                table_freed = True

        await session.commit()

        try:
            user = order.user
            if user:
                status_notifs = {
                    OrderStatus.COOKING.value: "👩‍🍳 Buyurtmangiz oshxonada tayyorlana boshladi!",
                    OrderStatus.READY.value: "🟢 Buyurtmangiz tayyor bo'ldi! Hozir sizga yetkaziladi.",
                    OrderStatus.SERVED.value: "🍽 Buyurtma topshirildi. Yoqimli ishtaha!",
                    OrderStatus.CANCELLED.value: "🔴 Kechirasiz, buyurtmangiz bekor qilindi.",
                }
                if new_status in status_notifs:
                    await callback.bot.send_message(
                        chat_id=user.telegram_id,
                        text=f"🔔 *Buyurtma #{order.id} bo'yicha yangi xabar:*\n\n{status_notifs[new_status]}",
                        parse_mode="Markdown",
                    )
        except Exception as exc:
            user_id = order.user.telegram_id if order.user else "unknown"
            print(f"⚠️ Failed to notify user {user_id}: {exc}")

    # Provide feedback to admin
    confirmation_msg = "✅ Status o'zgartirildi!"
    if table_freed:
        confirmation_msg += " 🟢 Stol bo'sh qilindi!"
    
    await callback.answer(confirmation_msg, show_alert=True)
    if new_status == OrderStatus.SERVED.value:
        await callback_adm_orders_history(callback)
    else:
        await callback_adm_orders_list(callback)


@router.callback_query(F.data == "adm_menu_manage")
async def callback_menu_manage(callback: CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Ruxsat berilmagan!", show_alert=True)
        return

    async with async_session() as session:
        categories = (await session.execute(
            select(Category).where(Category.is_active == True)
        )).scalars().all()

        await callback.message.edit_text(
            "🍽 *Menyu boshqaruvi*\nKerakli ruknni tanlang:",
            parse_mode="Markdown",
            reply_markup=get_menu_manage_keyboard(categories),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_view_cat_"))
async def callback_view_cat(callback: CallbackQuery):
    cat_id = int(callback.data.split("_")[3])

    async with async_session() as session:
        category = await session.get(Category, cat_id)
        products = (await session.execute(
            select(Product).where(Product.category_id == cat_id, Product.is_available == True)
        )).scalars().all()

        await callback.message.edit_text(
            f"📁 *Rukn:* {category.name}\n💬 *Tavsif:* {category.description or '—'}\n\n*Mahsulotlar:*",
            parse_mode="Markdown",
            reply_markup=get_category_detail_keyboard(cat_id, products),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_view_prod_"))
async def callback_view_prod(callback: CallbackQuery):
    prod_id = int(callback.data.split("_")[3])

    async with async_session() as session:
        product = await session.get(Product, prod_id)
        if not product:
            await callback.answer("Mahsulot topilmadi!", show_alert=True)
            return

        text = (
            f"🔸 *Mahsulot:* {product.name}\n"
            f"📝 *Tavsif:* {product.description or '—'}\n"
            f"💰 *Narx:* {product.price:,.0f} so'm\n"
            f"✅ *Holati:* {'faol' if product.is_available else 'nofaol'}"
        )
        await callback.message.edit_text(
            text,
            parse_mode="Markdown",
            reply_markup=get_product_manage_keyboard(product.id, product.category_id),
        )
    await callback.answer()


@router.callback_query(F.data == "adm_add_category")
async def callback_add_category(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.add_category_name)
    await callback.message.edit_text(
        "📝 *Yangi rukn qo'shish*\nKategoriya nomini yuboring:",
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(AdminStates.add_category_name)
async def process_add_cat_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if len(name) < 2:
        await message.answer("Nom juda qisqa. Qayta yuboring:")
        return

    await state.update_data(name=name)
    await state.set_state(AdminStates.add_category_desc)
    await message.answer("Kategoriya tavsifini yuboring yoki '.' yuboring:")


@router.message(AdminStates.add_category_desc)
async def process_add_cat_desc(message: Message, state: FSMContext):
    desc = message.text.strip()
    if desc == ".":
        desc = None

    data = await state.get_data()
    async with async_session() as session:
        session.add(Category(name=data["name"], description=desc))
        await session.commit()

    await state.clear()
    await message.answer(
        f"✅ '{data['name']}' rukni qo'shildi!",
        reply_markup=get_admin_main_keyboard(),
    )


@router.callback_query(F.data.startswith("adm_del_category_"))
async def callback_del_cat(callback: CallbackQuery):
    cat_id = int(callback.data.split("_")[3])

    async with async_session() as session:
        category = await session.get(Category, cat_id)
        if category:
            category.is_active = False
            products = (await session.execute(
                select(Product).where(Product.category_id == cat_id)
            )).scalars().all()
            for product in products:
                product.is_available = False
            await session.commit()
            await callback.answer(f"{category.name} rukni o'chirildi!", show_alert=True)

    await callback_menu_manage(callback)


@router.callback_query(F.data.startswith("adm_add_product_"))
async def callback_add_product(callback: CallbackQuery, state: FSMContext):
    cat_id = int(callback.data.split("_")[3])
    await state.update_data(category_id=cat_id)
    await state.set_state(AdminStates.add_product_name)
    await callback.message.edit_text("📝 Yangi mahsulot nomini yuboring:")
    await callback.answer()


@router.message(AdminStates.add_product_name)
async def process_add_prod_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if len(name) < 2:
        await message.answer("Nom juda qisqa, qayta yozing:")
        return

    await state.update_data(name=name)
    await state.set_state(AdminStates.add_product_desc)
    await message.answer("Mahsulot tavsifini yuboring yoki '.' yuboring:")


@router.message(AdminStates.add_product_desc)
async def process_add_prod_desc(message: Message, state: FSMContext):
    desc = message.text.strip()
    if desc == ".":
        desc = None

    await state.update_data(desc=desc)
    await state.set_state(AdminStates.add_product_price)
    await message.answer("Mahsulot narxini kiriting:")


@router.message(AdminStates.add_product_price)
async def process_add_prod_price(message: Message, state: FSMContext):
    try:
        price = float(message.text.strip().replace(",", "."))
        if price <= 0:
            raise ValueError
    except ValueError:
        await message.answer("Noto'g'ri narx. Musbat son kiriting:")
        return

    await state.update_data(price=price)
    await state.set_state(AdminStates.add_product_image)
    await message.answer("📸 Iltimos, mahsulot rasmini yuboring (rasm yuborish majburiy):")


@router.message(AdminStates.add_product_image)
async def process_add_prod_image(message: Message, state: FSMContext):
    if not message.photo:
        await message.answer("⚠️ Rasm yuborish majburiy. Iltimos, mahsulot rasmini yuboring:")
        return

    photo_file_id = message.photo[-1].file_id

    data = await state.get_data()
    async with async_session() as session:
        session.add(Product(
            name=data["name"],
            description=data["desc"],
            price=data["price"],
            image_url=photo_file_id,
            stock_quantity=0,
            category_id=data["category_id"],
            is_available=True,
        ))
        await session.commit()

    await state.clear()
    await message.answer(
        f"✅ '{data['name']}' mahsuloti qo'shildi!",
        reply_markup=get_admin_main_keyboard(),
    )


@router.callback_query(F.data.startswith("adm_del_prod_"))
async def callback_del_prod(callback: CallbackQuery):
    prod_id = int(callback.data.split("_")[3])

    async with async_session() as session:
        product = await session.get(Product, prod_id)
        if product:
            product.is_available = False
            cat_id = product.category_id
            await session.commit()
            await callback.answer(f"{product.name} menyudan o'chirildi!", show_alert=True)
            callback.data = f"adm_view_cat_{cat_id}"
            await callback_view_cat(callback)


@router.callback_query(F.data == "adm_stock_manage")
async def callback_stock_manage(callback: CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Ruxsat berilmagan!", show_alert=True)
        return

    async with async_session() as session:
        ingredients = (await session.execute(
            select(Ingredient)
            .where(Ingredient.is_active == True)
            .order_by(Ingredient.name.asc())
        )).scalars().all()

        if not ingredients:
            await callback.message.edit_text(
                "📦 Ombor bo'sh. Yangi xomashyo qo'shing.",
                reply_markup=get_ingredient_list_keyboard([]),
            )
            await callback.answer()
            return

        await callback.message.edit_text(
            "📦 *Xomashyo ombori*\nMiqdorni ko'rish yoki o'zgartirish uchun xomashyodan birini tanlang.\n0 bo'lganlar ham ro'yxatda qoladi.",
            parse_mode="Markdown",
            reply_markup=get_ingredient_list_keyboard(ingredients),
        )
    await callback.answer()


@router.callback_query(F.data == "adm_add_ingredient")
async def callback_add_ingredient(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.add_ingredient_name)
    await callback.message.edit_text(
        "📝 *Yangi xomashyo qo'shish*\n\nXomashyo nomini yuboring.\nMasalan: `Mol go'shti`, `Bodring`, `Pomidor`",
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(AdminStates.add_ingredient_name)
async def process_add_ingredient_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if len(name) < 2:
        await message.answer("❌ Nom juda qisqa. Qayta yuboring:")
        return

    await state.update_data(ingredient_name=name)
    await state.set_state(AdminStates.add_ingredient_unit)
    await message.answer("📏 Birligini yuboring.\nMasalan: kg, l, dona, pcs")


@router.message(AdminStates.add_ingredient_unit)
async def process_add_ingredient_unit(message: Message, state: FSMContext):
    unit = message.text.strip()
    if len(unit) < 1 or len(unit) > 20:
        await message.answer("❌ Birlik noto'g'ri. Masalan: kg, l, dona")
        return

    await state.update_data(ingredient_unit=unit)
    await state.set_state(AdminStates.add_ingredient_quantity)
    await message.answer("📦 Boshlang'ich miqdorni yuboring.\nMasalan: 3 yoki 4.5")


@router.message(AdminStates.add_ingredient_quantity)
async def process_add_ingredient_quantity(message: Message, state: FSMContext):
    quantity = parse_quantity(message.text.strip())
    if quantity is None:
        await message.answer("❌ Miqdor noto'g'ri. Musbat son kiriting. Masalan: 3 yoki 4.5")
        return

    data = await state.get_data()
    name = data.get("ingredient_name")
    unit = data.get("ingredient_unit")
    
    async with async_session() as session:
        existing = (await session.execute(
            select(Ingredient).where(Ingredient.name == name)
        )).scalar_one_or_none()

        if existing:
            old_quantity = existing.quantity
            was_inactive = not existing.is_active
            existing.unit = unit
            existing.quantity = quantity
            existing.is_active = True
            ingredient = existing
            reason = "reactivated" if was_inactive else "manual_edit"
            session.add(IngredientHistory(
                ingredient_id=existing.id,
                old_quantity=old_quantity,
                new_quantity=quantity,
                change_reason=reason,
            ))
        else:
            ingredient = Ingredient(
                name=name,
                unit=unit,
                quantity=quantity,
                is_active=True,
            )
            session.add(ingredient)
            await session.flush()
            session.add(IngredientHistory(
                ingredient_id=ingredient.id,
                old_quantity=0.0,
                new_quantity=quantity,
                change_reason="created",
            ))

        await session.commit()

    await state.clear()
    await message.answer(
        f"✅ *{ingredient.name}* omborga qo'shildi: {format_quantity(quantity)} {unit}",
        parse_mode="Markdown",
        reply_markup=get_admin_main_keyboard(),
    )


@router.callback_query(F.data.startswith("adm_ing_view_"))
async def callback_ingredient_detail(callback: CallbackQuery):
    ingredient_id = int(callback.data.split("_")[3])
    async with async_session() as session:
        ingredient = await session.get(Ingredient, ingredient_id)
        if not ingredient or not ingredient.is_active:
            await callback.answer("Xomashyo topilmadi.", show_alert=True)
            return

        restock_text = "⚠️ Olib kelish kerak" if ingredient.quantity <= 0 else "✅ Yetarli"
        text = (
            f"📦 *{ingredient.name}*\n\n"
            f"Miqdor: *{format_quantity(ingredient.quantity)} {ingredient.unit}*\n"
            f"Holat: *{restock_text}*\n\n"
            "Kerakli amalni tanlang:"
        )
        await callback.message.edit_text(
            text,
            parse_mode="Markdown",
            reply_markup=get_ingredient_manage_keyboard(ingredient.id),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_ing_edit_"))
async def callback_edit_ingredient(callback: CallbackQuery, state: FSMContext):
    ingredient_id = int(callback.data.split("_")[3])

    async with async_session() as session:
        ingredient = await session.get(Ingredient, ingredient_id)
        if not ingredient or not ingredient.is_active:
            await callback.answer("Xomashyo topilmadi.", show_alert=True)
            return

        await state.update_data(ingredient_id=ingredient_id)
        await state.set_state(AdminStates.edit_ingredient_quantity)
        await callback.message.edit_text(
            (
                f"✏️ *{ingredient.name}* miqdorini o'zgartirish\n"
                f"Hozirgi miqdor: *{format_quantity(ingredient.quantity)} {ingredient.unit}*\n\n"
                "Yangi miqdorni yuboring. Masalan: 0, 1, 2.5"
            ),
            parse_mode="Markdown",
        )
    await callback.answer()


@router.message(AdminStates.edit_ingredient_quantity)
async def process_edit_ingredient_quantity(message: Message, state: FSMContext):
    quantity = parse_quantity(message.text.strip())
    if quantity is None:
        await message.answer("Miqdor noto'g'ri. Masalan: 0, 1 yoki 2.5")
        return

    data = await state.get_data()
    async with async_session() as session:
        ingredient = await session.get(Ingredient, data["ingredient_id"])
        if not ingredient or not ingredient.is_active:
            await message.answer("Xomashyo topilmadi.")
            await state.clear()
            return

        old_quantity = ingredient.quantity
        ingredient.quantity = quantity
        session.add(IngredientHistory(
            ingredient_id=ingredient.id,
            old_quantity=old_quantity,
            new_quantity=quantity,
            change_reason="manual_edit",
        ))
        await session.commit()
        name = ingredient.name
        unit = ingredient.unit

    await state.clear()
    suffix = " Omborga olib kelish kerak." if quantity <= 0 else ""
    await message.answer(
        f"✅ {name} miqdori yangilandi: {format_quantity(quantity)} {unit}.{suffix}",
        reply_markup=get_admin_main_keyboard(),
    )


@router.callback_query(F.data.startswith("adm_ing_del_"))
async def callback_delete_ingredient(callback: CallbackQuery):
    ingredient_id = int(callback.data.split("_")[3])

    async with async_session() as session:
        ingredient = await session.get(Ingredient, ingredient_id)
        if not ingredient or not ingredient.is_active:
            await callback.answer("Xomashyo topilmadi.", show_alert=True)
            return

        ingredient.is_active = False
        session.add(IngredientHistory(
            ingredient_id=ingredient.id,
            old_quantity=ingredient.quantity,
            new_quantity=ingredient.quantity,
            change_reason="deleted",
        ))
        await session.commit()
        name = ingredient.name

    await callback.answer(f"{name} ombordan o'chirildi.", show_alert=True)
    await callback_stock_manage(callback)


@router.callback_query(F.data == "adm_settings")
async def callback_adm_settings(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    if not is_super_admin(callback.from_user.id):
        await callback.answer("⚠️ Bu bo'limga faqat Katta admin (Super Admin) kira oladi!", show_alert=True)
        return

    async with async_session() as session:
        assistant_admins = (await session.execute(
            select(User).where(User.role == UserRole.ADMIN.value, User.telegram_id.notin_(ADMIN_IDS))
        )).scalars().all()

        text = (
            "⚙️ *Tizim sozlamalari va Adminlarni boshqarish*\n\n"
            f"👑 *Katta admin (Super Admin):* Siz\n\n"
            "🛠 *Yordamchi adminlar (Assistant Admins):*\n"
        )
        if assistant_admins:
            for idx, adm in enumerate(assistant_admins, 1):
                text += f"{idx}. {adm.full_name} (@{adm.username or '—'}) | ID: `{adm.telegram_id}`\n"
        else:
            text += "_Yordamchi adminlar yo'q._\n"

        buttons = [
            [
                InlineKeyboardButton(text="➕ Admin qo'shish", callback_data="adm_add_admin_start"),
                InlineKeyboardButton(text="❌ Adminlikdan olish", callback_data="adm_remove_admin_list")
            ],
            [InlineKeyboardButton(text="⬅️ Bosh menyu", callback_data="adm_back_main")]
        ]

        await callback.message.edit_text(
            text,
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
        )
    await callback.answer()


@router.callback_query(F.data == "adm_add_admin_start")
async def callback_add_admin_start(callback: CallbackQuery, state: FSMContext):
    if not is_super_admin(callback.from_user.id):
        await callback.answer("Ruxsat berilmagan!", show_alert=True)
        return

    await state.set_state(SettingsStates.add_admin_input)
    await callback.message.edit_text(
        "➕ *Yangi yordamchi admin qo'shish*\n\n"
        "Iltimos, foydalanuvchining **Telegram User ID** sini (masalan: `12345678`) "
        "yoki **Username**ini (masalan: `username` yoki `@username`) yuboring:\n\n"
        "⚠️ Eslatma: Foydalanuvchi avval botdan ro'yxatdan o'tgan bo'lishi shart.",
        parse_mode="Markdown"
    )
    await callback.answer()


@router.message(SettingsStates.add_admin_input)
async def process_add_admin_input(message: Message, state: FSMContext):
    if not is_super_admin(message.from_user.id):
        await message.answer("⚠️ Bu amal faqat Katta admin uchun ruxsat etilgan.")
        await state.clear()
        return

    input_text = message.text.strip()
    query_by_id = None
    query_by_username = None

    if input_text.isdigit():
        query_by_id = int(input_text)
    else:
        query_by_username = input_text.lstrip("@").lower()

    async with async_session() as session:
        if query_by_id:
            result = await session.execute(
                select(User).where(User.telegram_id == query_by_id)
            )
        else:
            result = await session.execute(
                select(User).where(func.lower(User.username) == query_by_username)
            )
        
        target_user = result.scalar_one_or_none()

        if not target_user:
            await message.answer(
                f"❌ Afsuski, {input_text} topilmadi yoki adminlikka tayinlab bo'lmadi. U avval botdan ro'yxatdan o'tgan bo'lishi shart.",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[[InlineKeyboardButton(text="⬅️ Sozlamalarga qaytish", callback_data="adm_settings")]]
                )
            )
            await state.clear()
            return

        if target_user.telegram_id in ADMIN_IDS:
            await message.answer("⚠️ Ushbu foydalanuvchi allaqachon Katta admin (Super Admin) hisoblanadi.")
            await state.clear()
            return

        target_user.role = UserRole.ADMIN.value
        await session.commit()
        
        try:
            await message.bot.send_message(
                chat_id=target_user.telegram_id,
                text="🎉 Tabriklaymiz! Siz ushbu botga **Yordamchi admin** (Assistant Admin) etib tayinlandingiz.",
                parse_mode="Markdown"
            )
        except Exception:
            pass

        username_str = f"@{target_user.username}" if target_user.username else f"ID: {target_user.telegram_id}"
        await message.answer(
            f"✅ {username_str} (ID: {target_user.telegram_id}) muvaffaqiyatli adminlikka tayinlandi!",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="⚙️ Sozlamalarga qaytish", callback_data="adm_settings")]]
            )
        )
    await state.clear()


@router.callback_query(F.data == "adm_remove_admin_list")
async def callback_remove_admin_list(callback: CallbackQuery):
    if not is_super_admin(callback.from_user.id):
        await callback.answer("Ruxsat berilmagan!", show_alert=True)
        return

    async with async_session() as session:
        assistant_admins = (await session.execute(
            select(User).where(User.role == UserRole.ADMIN.value, User.telegram_id.notin_(ADMIN_IDS))
        )).scalars().all()

        if not assistant_admins:
            await callback.message.edit_text(
                "❌ Hozirda yordamchi adminlar yo'q.",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[[InlineKeyboardButton(text="⚙️ Sozlamalarga qaytish", callback_data="adm_settings")]]
                )
            )
            await callback.answer()
            return

        buttons = []
        for adm in assistant_admins:
            buttons.append([
                InlineKeyboardButton(
                    text=f"❌ {adm.full_name} (@{adm.username or '—'})",
                    callback_data=f"adm_demote_{adm.id}"
                )
            ])
        
        buttons.append([InlineKeyboardButton(text="⬅️ Sozlamalarga qaytish", callback_data="adm_settings")])

        await callback.message.edit_text(
            "❌ *Adminlikdan olmoqchi bo'lgan yordamchini tanlang:*",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
        )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_demote_"))
async def callback_demote_admin(callback: CallbackQuery, state: FSMContext):
    if not is_super_admin(callback.from_user.id):
        await callback.answer("Ruxsat berilmagan!", show_alert=True)
        return

    target_id = int(callback.data.split("_")[2])

    async with async_session() as session:
        target_user = await session.get(User, target_id)
        if not target_user:
            await callback.answer("Foydalanuvchi topilmadi!", show_alert=True)
            return

        target_user.role = UserRole.CLIENT.value
        await session.commit()

        try:
            await callback.bot.send_message(
                chat_id=target_user.telegram_id,
                text="⚠️ Sizning adminlik huquqlaringiz bekor qilindi.",
                parse_mode="Markdown"
            )
        except Exception:
            pass

        await callback.answer(f"{target_user.full_name} adminlikdan olindi!", show_alert=True)
        await callback_adm_settings(callback, state)


@router.callback_query(F.data == "adm_users_list")
async def callback_adm_users_list(callback: CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Ruxsat berilmagan!", show_alert=True)
        return

    async with async_session() as session:
        users = (await session.execute(
            select(User)
            .where(User.role == UserRole.CLIENT.value)
            .order_by(User.created_at.desc())
        )).scalars().all()

        if not users:
            await callback.message.edit_text(
                "👥 Hozirda ro'yxatdan o'tgan foydalanuvchilar yo'q.",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[[InlineKeyboardButton(text="⬅️ Bosh menyu", callback_data="adm_back_main")]]
                ),
            )
            await callback.answer()
            return

        buttons = []
        for user in users:
            role_indicator = " [Admin]" if user.role == UserRole.ADMIN.value else ""
            buttons.append([
                InlineKeyboardButton(
                    text=f"{user.full_name} | @{user.username or '—'}{role_indicator}",
                    callback_data=f"adm_user_view_{user.id}"
                )
            ])
        
        buttons.append([InlineKeyboardButton(text="⬅️ Bosh menyu", callback_data="adm_back_main")])
        
        await callback.message.edit_text(
            "👥 *Mijozlar ro'yxati:*",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
        )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_user_view_"))
async def callback_adm_user_view(callback: CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Ruxsat berilmagan!", show_alert=True)
        return

    user_id = int(callback.data.split("_")[3])

    async with async_session() as session:
        user = await session.get(User, user_id)
        if not user:
            await callback.answer("Foydalanuvchi topilmadi!", show_alert=True)
            return

        orders_count_result = await session.execute(
            select(func.count(Order.id)).where(Order.user_id == user.id)
        )
        orders_count = orders_count_result.scalar() or 0

        reg_date = user.created_at.strftime("%d.%m.%Y %H:%M") if user.created_at else "Noma'lum"

        text = (
            f"👥 *Foydalanuvchi ma'lumotlari:*\n\n"
            f"👤 *Foydalanuvchi ismi:* {user.full_name}\n"
            f"🆔 *Telegram User ID:* `{user.telegram_id}`\n"
            f"🌐 *Username:* @{user.username or '—'}\n"
            f"📱 *Telefon raqami:* {user.phone_number or '—'}\n"
            f"📅 *Ro'yxatdan o'tgan sana:* {reg_date}\n"
            f"🛍 *Jami buyurtmalar soni:* {orders_count} ta\n"
            f"🪑 *Joriy band qilgan stoli:* {user.table_number or 'Yo\'q'}\n"
            f"🔑 *Roli:* {user.role}"
        )

        await callback.message.edit_text(
            text,
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="adm_users_list")]
                ]
            )
        )
    await callback.answer()
