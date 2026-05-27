from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import select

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
)

router = Router()


class AdminStates(StatesGroup):
    add_category_name = State()
    add_category_desc = State()

    add_product_name = State()
    add_product_desc = State()
    add_product_price = State()

    add_ingredient_name = State()
    add_ingredient_unit = State()
    add_ingredient_quantity = State()
    edit_ingredient_quantity = State()


def is_admin(user_id: int) -> bool:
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
            [InlineKeyboardButton(text="📋 Faol buyurtmalar", callback_data="adm_orders_list")],
            [InlineKeyboardButton(text="🍽 Menyu boshqaruvi", callback_data="adm_menu_manage")],
            [InlineKeyboardButton(text="📦 Xomashyo ombori", callback_data="adm_stock_manage")],
            [InlineKeyboardButton(text="❌ Yopish", callback_data="adm_close_panel")],
        ]
    )


def get_admin_orders_keyboard(orders):
    buttons = []
    status_emoji = {
        OrderStatus.PENDING.value: "🟡",
        OrderStatus.COOKING.value: "👩‍🍳",
        OrderStatus.READY.value: "🟢",
    }

    for order in orders:
        emoji = status_emoji.get(order.status, "✅")
        table_number = order.table.table_number if order.table else order.table_id
        buttons.append([
            InlineKeyboardButton(
                text=f"{emoji} #{order.id} | Stol {table_number} | {order.total_amount:,.0f} so'm",
                callback_data=f"adm_ord_{order.id}",
            )
        ])

    buttons.append([InlineKeyboardButton(text="🔄 Yangilash", callback_data="adm_orders_list")])
    buttons.append([InlineKeyboardButton(text="⬅️ Bosh menyu", callback_data="adm_back_main")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_order_manage_keyboard(order_id, current_status):
    buttons = []

    if current_status == OrderStatus.PENDING.value:
        buttons.append([InlineKeyboardButton(text="👩‍🍳 Tayyorlashni boshlash", callback_data=f"adm_status_{order_id}_cooking")])
    elif current_status == OrderStatus.COOKING.value:
        buttons.append([InlineKeyboardButton(text="🟢 Tayyor deb belgilash", callback_data=f"adm_status_{order_id}_ready")])
    elif current_status == OrderStatus.READY.value:
        buttons.append([InlineKeyboardButton(text="🍽 Topshirildi", callback_data=f"adm_status_{order_id}_served")])

    buttons.append([InlineKeyboardButton(text="🔴 Bekor qilish", callback_data=f"adm_status_{order_id}_cancelled")])
    buttons.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data="adm_orders_list")])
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
    if not is_admin(message.from_user.id):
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
    if not is_admin(callback.from_user.id):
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
    if not is_admin(callback.from_user.id):
        await callback.answer("Ruxsat berilmagan!", show_alert=True)
        return

    async with async_session() as session:
        orders = (await session.execute(
            select(Order)
            .where(Order.status.in_([
                OrderStatus.PENDING.value,
                OrderStatus.COOKING.value,
                OrderStatus.READY.value,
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
            reply_markup=get_admin_orders_keyboard(orders),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_ord_"))
async def callback_adm_order_detail(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Ruxsat berilmagan!", show_alert=True)
        return

    order_id = int(callback.data.split("_")[2])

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

        text = (
            f"🆔 *Buyurtma #{order.id}*\n"
            f"👤 *Mijoz:* {client_name} ({client_phone})\n"
            f"🪑 *Stol:* {table_num}\n"
            f"⚙️ *Status:* {status_desc}\n\n"
            f"*Tarkibi:*\n{order_details_text}\n"
            f"💵 *Jami:* {order.total_amount:,.0f} so'm"
        )

        await callback.message.edit_text(
            text,
            parse_mode="Markdown",
            reply_markup=get_order_manage_keyboard(order.id, order.status),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_status_"))
async def callback_adm_status(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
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

        if new_status in [OrderStatus.SERVED.value, OrderStatus.CANCELLED.value]:
            table = await session.get(Table, order.table_id)
            if table:
                table.is_occupied = False
                table.current_order_id = None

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

    await callback.answer("Status o'zgartirildi!", show_alert=True)
    await callback_adm_orders_list(callback)


@router.callback_query(F.data == "adm_menu_manage")
async def callback_menu_manage(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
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

    data = await state.get_data()
    async with async_session() as session:
        session.add(Product(
            name=data["name"],
            description=data["desc"],
            price=price,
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
    if not is_admin(callback.from_user.id):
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
        "📝 *Yangi xomashyo qo'shish*\nMasalan: `Mol go'shti`, `Bodring`, `Pomidor`",
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(AdminStates.add_ingredient_name)
async def process_add_ingredient_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if len(name) < 2:
        await message.answer("Nom juda qisqa. Qayta yuboring:")
        return

    await state.update_data(ingredient_name=name)
    await state.set_state(AdminStates.add_ingredient_unit)
    await message.answer("Birligini yuboring. Masalan: kg, l, dona")


@router.message(AdminStates.add_ingredient_unit)
async def process_add_ingredient_unit(message: Message, state: FSMContext):
    unit = message.text.strip()
    if len(unit) < 1 or len(unit) > 20:
        await message.answer("Birlik noto'g'ri. Masalan: kg, l, dona")
        return

    await state.update_data(ingredient_unit=unit)
    await state.set_state(AdminStates.add_ingredient_quantity)
    await message.answer("Boshlang'ich miqdorni yuboring. Masalan: 3 yoki 4.5")


@router.message(AdminStates.add_ingredient_quantity)
async def process_add_ingredient_quantity(message: Message, state: FSMContext):
    quantity = parse_quantity(message.text.strip())
    if quantity is None:
        await message.answer("Miqdor noto'g'ri. Musbat son kiriting. Masalan: 3 yoki 4.5")
        return

    data = await state.get_data()
    async with async_session() as session:
        existing = (await session.execute(
            select(Ingredient).where(Ingredient.name == data["ingredient_name"])
        )).scalar_one_or_none()

        if existing:
            old_quantity = existing.quantity
            was_inactive = not existing.is_active
            existing.unit = data["ingredient_unit"]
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
                name=data["ingredient_name"],
                unit=data["ingredient_unit"],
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
        f"✅ {ingredient.name} omborga qo'shildi: {format_quantity(quantity)} {ingredient.unit}",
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
