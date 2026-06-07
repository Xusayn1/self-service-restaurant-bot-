from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, ReplyKeyboardRemove
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select

from config import ADMIN_IDS
from database.database import async_session
from database.models import (
    User,
    Table,
    Category,
    Product,
    Order,
    OrderItem,
    OrderStatus,
    UserRole,
)
from handlers.admin import get_admin_main_keyboard, is_admin
from keyboards import (
    get_phone_keyboard,
    get_table_keyboard,
    get_categories_keyboard,
    get_products_keyboard,
    get_product_detail_keyboard,
    get_cart_keyboard,
    get_main_menu,
    get_settings_menu,
    get_profile_settings_menu,
    get_role_keyboard,
    get_admin_reply_menu,
)

router = Router()


class Registration(StatesGroup):
    role = State()
    name = State()
    phone = State()
    table = State()


class SettingsEdit(StatesGroup):
    full_name = State()
    phone = State()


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


async def get_occupied_tables_set(session) -> set[int]:
    result = await session.execute(
        select(Table.table_number).where(Table.is_occupied == True)
    )
    return set(result.scalars().all())


async def is_table_occupied_by_others(session, table_number: int, user: User | None) -> bool:
    result = await session.execute(
        select(Table).where(Table.table_number == table_number).with_for_update()
    )
    table = result.scalar_one_or_none()
    if not table:
        return False
    
    if not table.is_occupied:
        return False
        
    # Check for active orders by others
    active_order_result = await session.execute(
        select(Order)
        .where(
            Order.table_id == table.id,
            Order.status.in_(ACTIVE_ORDER_STATUSES)
        )
    )
    active_orders = active_order_result.scalars().all()
    if active_orders:
        if not user:
            return True
        for order in active_orders:
            if order.user_id != user.id:
                return True
                
    # Check if another user is assigned to this table
    if user:
        other_user_result = await session.execute(
            select(User).where(User.table_number == table_number, User.id != user.id)
        )
        if other_user_result.scalars().first():
            return True
            
        # If no other user and no active orders, but table is occupied (e.g. manually by admin)
        # then it is occupied for anyone who is not already assigned to it
        if user.table_number != table_number:
            return True
    else:
        return True
        
    return False


async def get_or_create_table(session, table_number: int):
    result = await session.execute(
        select(Table).where(Table.table_number == table_number).with_for_update()
    )
    table = result.scalar_one_or_none()
    if table:
        return table

    table = Table(table_number=table_number, is_occupied=True)
    session.add(table)
    await session.flush()
    return table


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


async def assign_user_to_table(session, user: User, table_number: int):
    old_table = None
    if user.table_number:
        old_table_result = await session.execute(
            select(Table).where(Table.table_number == user.table_number)
        )
        old_table = old_table_result.scalar_one_or_none()

    new_table = await get_or_create_table(session, table_number)
    user.table_number = table_number

    active_orders_result = await session.execute(
        select(Order)
        .where(
            Order.user_id == user.id,
            Order.status.in_(ACTIVE_ORDER_STATUSES),
        )
        .order_by(Order.created_at.desc())
    )
    active_orders = active_orders_result.scalars().all()

    for order in active_orders:
        order.table_id = new_table.id

    await refresh_table_state(session, new_table)
    if old_table and old_table.id != new_table.id:
        await refresh_table_state(session, old_table, excluded_user_id=user.id)

    return len(active_orders)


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


async def upsert_user_profile(session, telegram_user, full_name: str, phone_number: str, role: str):
    user = await get_user_by_telegram(session, telegram_user.id)
    if not user:
        user = User(
            telegram_id=telegram_user.id,
            username=telegram_user.username,
            full_name=full_name,
            phone_number=phone_number,
            role=role,
        )
        session.add(user)
        await session.flush()
        return user

    user.username = telegram_user.username
    user.full_name = full_name
    user.phone_number = phone_number
    user.role = role
    return user


def build_settings_text(user: User) -> str:
    return (
        "⚙️ *Sizning sozlamalaringiz*\n\n"
        f"👤 *Ism:* {user.full_name}\n"
        f"📱 *Telefon:* {user.phone_number or 'Kiritilmagan'}\n"
        f"🪑 *Stol raqami:* {user.table_number or 'Belgilanmagan'}\n\n"
        "Quyida kerakli sozlamani tanlang:"
    )


def build_profile_text(user: User) -> str:
    created_at = user.created_at.strftime("%Y-%m-%d %H:%M") if user.created_at else "-"
    username = f"@{user.username}" if user.username else "Kiritilmagan"
    return (
        "👤 *Shaxsiy ma'lumotlar*\n\n"
        f"📝 *Foydalanuvchi nomi:* {username}\n"
        f"✏️ *To'liq ism:* {user.full_name}\n"
        f"📱 *Telefon raqami:* {user.phone_number or 'Kiritilmagan'}\n"
        f"🆔 *Telegram ID:* {user.telegram_id}\n"
        f"🕐 *Ro'yxatdan o'tgan vaqti:* {created_at}\n\n"
        "Kerakli amalni tanlang:"
    )


async def ensure_customer_user(telegram_id: int):
    async with async_session() as session:
        user = await get_user_by_telegram(session, telegram_id)
        if not user or user.role != UserRole.CLIENT.value:
            return None
        return user


async def get_cart_data(state: FSMContext):
    state_data = await state.get_data()
    return state_data.get("cart", {})


async def update_cart_quantity(state: FSMContext, product_id: int, delta: int) -> int:
    state_data = await state.get_data()
    cart = state_data.get("cart", {})
    key = str(product_id)
    new_quantity = cart.get(key, 0) + delta

    if new_quantity <= 0:
        cart.pop(key, None)
        new_quantity = 0
    else:
        cart[key] = new_quantity

    await state.update_data(cart=cart)
    return new_quantity


async def open_admin_dashboard(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "🛠 Admin rejimi faollashtirildi.",
        reply_markup=get_admin_reply_menu(),
    )
    await message.answer(
        "🤖 *RESTOBOT Admin boshqaruv paneliga xush kelibsiz!*",
        parse_mode="Markdown",
        reply_markup=get_admin_main_keyboard(),
    )


async def prompt_role_selection(message: Message, state: FSMContext, deep_link_table: int | None = None):
    await state.clear()
    if deep_link_table:
        await state.update_data(table_number=deep_link_table)

    await state.set_state(Registration.role)
    await message.answer(
        "Assalomu alaykum! Tizimga kirish uchun rolingizni tanlang:",
        reply_markup=ReplyKeyboardRemove(),
    )
    await message.answer(
        "Quyidagilardan birini tanlang:",
        reply_markup=get_role_keyboard(),
    )


async def prompt_table_selection(message: Message, state: FSMContext):
    await state.set_state(Registration.table)
    async with async_session() as session:
        occupied = await get_occupied_tables_set(session)
    await message.answer(
        "Iltimos, hozir o'tirgan stol raqamingizni tanlang:",
        reply_markup=get_table_keyboard(occupied_table_numbers=occupied),
    )


async def render_category_view(target_message, state: FSMContext, category_id: int):
    cart = await get_cart_data(state)

    async with async_session() as session:
        category = await session.get(Category, category_id)
        products = (await session.execute(
            select(Product).where(Product.category_id == category_id, Product.is_available == True)
        )).scalars().all()

        if not products:
            categories = (await session.execute(
                select(Category).where(Category.is_active == True)
            )).scalars().all()
            text = f"ℹ️ {category.name if category else 'Bu bo‘lim'} bo'limida hozircha mahsulotlar yo'q."
            reply_markup = get_categories_keyboard(categories)
        else:
            text = (
                f"🛒 *{category.name}* ruknidagi mahsulotlar:\n\n"
                "Kerakli mahsulot sonini `➖` va `➕` bilan boshqaring yoki nomini bosib batafsil ko'ring."
            )
            reply_markup = get_products_keyboard(products, cart)

        if target_message.photo:
            await target_message.delete()
            await target_message.answer(
                text,
                parse_mode="Markdown",
                reply_markup=reply_markup,
            )
        else:
            await target_message.edit_text(
                text,
                parse_mode="Markdown",
                reply_markup=reply_markup,
            )


async def render_product_detail_view(target_message, state: FSMContext, product_id: int):
    cart = await get_cart_data(state)

    async with async_session() as session:
        product = await session.get(Product, product_id)
        if not product:
            return False

        quantity = cart.get(str(product.id), 0)
        text = (
            f"🔸 *{product.name}*\n\n"
            f"📝 Ta'rif: {product.description or 'Kiritilmagan'}\n"
            f"💰 Narxi: {product.price:,.0f} so'm\n"
            f"🛒 Savatchada: {quantity} ta"
        )
        reply_markup = get_product_detail_keyboard(product.id, product.category_id, quantity)

        if product.image_url:
            if target_message.photo:
                await target_message.edit_caption(
                    caption=text,
                    parse_mode="Markdown",
                    reply_markup=reply_markup,
                )
            else:
                await target_message.delete()
                await target_message.answer_photo(
                    photo=product.image_url,
                    caption=text,
                    parse_mode="Markdown",
                    reply_markup=reply_markup,
                )
        else:
            if target_message.photo:
                await target_message.delete()
                await target_message.answer(
                    text,
                    parse_mode="Markdown",
                    reply_markup=reply_markup,
                )
            else:
                await target_message.edit_text(
                    text,
                    parse_mode="Markdown",
                    reply_markup=reply_markup,
                )
        return True


def build_registration_success_text(user: User, table_number: int, updated_orders_count: int = 0) -> str:
    updated_orders_text = ""
    if updated_orders_count:
        updated_orders_text = f"\nFaol buyurtmalaringiz ham {table_number}-stolga o'tkazildi."

    return (
        "✅ Ro'yxatdan o'tish muvaffaqiyatli yakunlandi!\n\n"
        f"👤 Ism: {user.full_name}\n"
        f"📱 Telefon: {user.phone_number or 'Kiritilmagan'}\n"
        f"🪑 Stol: {table_number}\n\n"
        f"Endi menyuni ko'rish uchun 📋 Menu tugmasini bosing.{updated_orders_text}"
    )


@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext, command: CommandObject = None):
    deep_link_table = None
    if command and command.args and command.args.startswith("table_"):
        try:
            deep_link_table = int(command.args.split("_")[1])
        except (ValueError, IndexError):
            deep_link_table = None

    async with async_session() as session:
        user = await get_user_by_telegram(session, message.from_user.id)

        if user and user.role == UserRole.ADMIN.value:
            await open_admin_dashboard(message, state)
            return

        if user and user.role == UserRole.CLIENT.value and user.full_name and user.phone_number:
            if deep_link_table:
                if await is_table_occupied_by_others(session, deep_link_table, user):
                    await message.answer(
                        f"⚠️ Kechirasiz, {deep_link_table}-stol hozirda band! Iltimos, boshqa stolni tanlang."
                    )
                    await state.clear()
                    await state.update_data(existing_user=True, role=UserRole.CLIENT.value)
                    await prompt_table_selection(message, state)
                    return

                await assign_user_to_table(session, user, deep_link_table)
                await session.commit()
                await state.clear()
                await message.answer(
                    f"🪑 Siz {deep_link_table}-sonli stolni tanladingiz. Marhamat, buyurtmani davom ettiring.",
                    reply_markup=get_main_menu(),
                )
            else:
                await state.clear()
                await state.update_data(existing_user=True, role=UserRole.CLIENT.value)
                await prompt_table_selection(message, state)
            return

    await prompt_role_selection(message, state, deep_link_table)


@router.callback_query(Registration.role, F.data == "choose_role_client")
async def callback_choose_role_client(callback: CallbackQuery, state: FSMContext):
    await state.update_data(role=UserRole.CLIENT.value)
    await state.set_state(Registration.name)
    await callback.message.edit_text(
        "👤 Mijoz rejimi tanlandi.\n\nIsm va familiyangizni kiriting:"
    )
    await callback.answer()


@router.callback_query(Registration.role, F.data == "choose_role_admin")
async def callback_choose_role_admin(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("Admin rejimi faqat ruxsat berilgan foydalanuvchilar uchun.", show_alert=True)
        return

    async with async_session() as session:
        user = await get_user_by_telegram(session, callback.from_user.id)
        if not user:
            user = User(
                telegram_id=callback.from_user.id,
                username=callback.from_user.username,
                full_name=callback.from_user.full_name,
                phone_number=None,
                role=UserRole.ADMIN.value,
            )
            session.add(user)
            await session.flush()
        else:
            user.username = callback.from_user.username
            user.full_name = user.full_name or callback.from_user.full_name
            user.role = UserRole.ADMIN.value
            await clear_user_table_assignment(session, user)

        await session.commit()

    await callback.answer("Admin rejimi tanlandi!", show_alert=True)
    await callback.message.delete()
    await open_admin_dashboard(callback.message, state)


@router.message(Registration.name)
async def process_name(message: Message, state: FSMContext):
    if not message.text or len(message.text.strip()) < 2:
        await message.answer("Iltimos, haqiqiy ism va familiyangizni kiriting:")
        return

    await state.update_data(name=message.text.strip())
    await state.set_state(Registration.phone)
    await message.answer(
        "Rahmat! Telefon raqamingizni yuboring:",
        reply_markup=get_phone_keyboard(),
    )


@router.message(Registration.phone, F.contact)
async def process_phone_contact(message: Message, state: FSMContext):
    await state.update_data(phone=message.contact.phone_number)
    await proceed_to_table_or_finish(message, state)


@router.message(Registration.phone)
async def process_phone_text(message: Message, state: FSMContext):
    phone = message.text.strip() if message.text else ""
    if not phone:
        await message.answer("Iltimos, telefon raqamingizni yuboring yoki yozing:")
        return

    await state.update_data(phone=phone)
    await proceed_to_table_or_finish(message, state)


async def proceed_to_table_or_finish(message: Message, state: FSMContext):
    data = await state.get_data()
    if "table_number" in data:
        table_number = data["table_number"]
        async with async_session() as session:
            user = await get_user_by_telegram(session, message.from_user.id)
            if await is_table_occupied_by_others(session, table_number, user):
                await message.answer(
                    f"⚠️ Kechirasiz, {table_number}-stol hozirda band! Iltimos, boshqa stolni tanlang."
                )
                await state.update_data(table_number=None)
                await prompt_table_selection(message, state)
                return

            user = await upsert_user_profile(
                session,
                message.from_user,
                data["name"],
                data["phone"],
                UserRole.CLIENT.value,
            )
            await assign_user_to_table(session, user, table_number)
            await session.commit()
            await session.refresh(user)

        await state.clear()
        await message.answer(
            build_registration_success_text(user, table_number),
            reply_markup=get_main_menu(),
        )
    else:
        await prompt_table_selection(message, state)


@router.callback_query(Registration.table, F.data.startswith("table_"))
async def process_table(callback: CallbackQuery, state: FSMContext):
    table_number = int(callback.data.split("_")[1])
    data = await state.get_data()

    async with async_session() as session:
        user = await get_user_by_telegram(session, callback.from_user.id)
        if await is_table_occupied_by_others(session, table_number, user):
            await callback.answer(f"⚠️ Kechirasiz, {table_number}-stol hozirda band!", show_alert=True)
            occupied = await get_occupied_tables_set(session)
            await callback.message.edit_reply_markup(
                reply_markup=get_table_keyboard(occupied_table_numbers=occupied)
            )
            return

        if data.get("name") and data.get("phone"):
            user = await upsert_user_profile(
                session,
                callback.from_user,
                data["name"],
                data["phone"],
                UserRole.CLIENT.value,
            )
        else:
            if not user:
                await callback.answer("Avval /start orqali tizimga kiring.", show_alert=True)
                return
            user.role = UserRole.CLIENT.value
            user.username = callback.from_user.username

        updated_orders_count = await assign_user_to_table(session, user, table_number)
        await session.commit()
        await session.refresh(user)

    await state.clear()
    await callback.message.delete()
    await callback.message.answer(
        build_registration_success_text(user, table_number, updated_orders_count),
        reply_markup=get_main_menu(),
    )
    await callback.answer()


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    await state.clear()
    async with async_session() as session:
        user = await get_user_by_telegram(session, message.from_user.id)

    if user and user.role == UserRole.ADMIN.value:
        await message.answer("Amal bekor qilindi.", reply_markup=get_admin_reply_menu())
        return

    await message.answer("Amal bekor qilindi.", reply_markup=get_main_menu())


@router.message(Command("menu"))
@router.message(Command("buy"))
@router.message(F.text == "📋 Menu")
async def cmd_menu(message: Message, state: FSMContext):
    user = await ensure_customer_user(message.from_user.id)
    if not user:
        await message.answer("Avval /start orqali mijoz sifatida tizimga kiring.")
        return

    await state.update_data(last_menu_user=user.id)

    async with async_session() as session:
        categories = (await session.execute(
            select(Category).where(Category.is_active == True)
        )).scalars().all()

        if not categories:
            await message.answer("Hozircha menyu bo'sh.")
            return

        await message.answer(
            "📋 Taomlar va ichimliklar menyusi. Kerakli ruknni tanlang:",
            reply_markup=get_categories_keyboard(categories),
        )


@router.callback_query(F.data == "back_to_categories")
@router.callback_query(F.data == "back_to_menu")
async def callback_menu(callback: CallbackQuery):
    async with async_session() as session:
        categories = (await session.execute(
            select(Category).where(Category.is_active == True)
        )).scalars().all()

        await callback.message.edit_text(
            "📋 Taomlar va ichimliklar menyusi. Kerakli ruknni tanlang:",
            reply_markup=get_categories_keyboard(categories),
        )
    await callback.answer()


@router.callback_query(F.data == "ignore")
async def callback_ignore(callback: CallbackQuery):
    await callback.answer()


@router.callback_query(F.data.startswith("cat_"))
async def callback_category(callback: CallbackQuery, state: FSMContext):
    cat_id = int(callback.data.split("_")[1])
    await render_category_view(callback.message, state, cat_id)
    await callback.answer()


@router.callback_query(F.data.startswith("prod_"))
async def callback_product_detail(callback: CallbackQuery, state: FSMContext):
    product_id = int(callback.data.split("_")[1])
    success = await render_product_detail_view(callback.message, state, product_id)
    if not success:
        await callback.answer("Mahsulot topilmadi!", show_alert=True)
        return
    await callback.answer()


@router.callback_query(F.data.startswith("menu_inc_"))
async def callback_menu_increment(callback: CallbackQuery, state: FSMContext):
    _, _, product_id, category_id = callback.data.split("_")
    await update_cart_quantity(state, int(product_id), 1)
    await render_category_view(callback.message, state, int(category_id))
    await callback.answer("Mahsulot savatga qo'shildi.")


@router.callback_query(F.data.startswith("menu_dec_"))
async def callback_menu_decrement(callback: CallbackQuery, state: FSMContext):
    _, _, product_id, category_id = callback.data.split("_")
    await update_cart_quantity(state, int(product_id), -1)
    await render_category_view(callback.message, state, int(category_id))
    await callback.answer()


@router.callback_query(F.data.startswith("detail_inc_"))
async def callback_detail_increment(callback: CallbackQuery, state: FSMContext):
    product_id = int(callback.data.split("_")[2])
    await update_cart_quantity(state, product_id, 1)
    await render_product_detail_view(callback.message, state, product_id)
    await callback.answer("Mahsulot savatga qo'shildi.")


@router.callback_query(F.data.startswith("detail_dec_"))
async def callback_detail_decrement(callback: CallbackQuery, state: FSMContext):
    product_id = int(callback.data.split("_")[2])
    await update_cart_quantity(state, product_id, -1)
    await render_product_detail_view(callback.message, state, product_id)
    await callback.answer()


@router.callback_query(F.data.startswith("add_to_cart_"))
async def callback_add_to_cart(callback: CallbackQuery, state: FSMContext):
    product_id = int(callback.data.split("_")[3])
    await update_cart_quantity(state, product_id, 1)
    await render_product_detail_view(callback.message, state, product_id)
    await callback.answer("Mahsulot savatga qo'shildi.")


@router.message(F.text.in_(["🛒 Savatcha", "🛒 Buyurtma berish"]))
@router.message(Command("cart"))
@router.callback_query(F.data == "show_cart")
async def show_cart_handler(event, state: FSMContext):
    cart = await get_cart_data(state)
    is_callback = isinstance(event, CallbackQuery)
    message = event.message if is_callback else event

    if not cart:
        text = "🛒 Savatchangiz bo'sh. Marhamat, menyudan taomlar tanlang."
        if is_callback:
            await event.answer("Savat bo'sh!", show_alert=True)
        else:
            await message.answer(text, reply_markup=get_main_menu())
        return

    cart_items = []
    total_amount = 0.0

    async with async_session() as session:
        for prod_id_str, qty in list(cart.items()):
            product = await session.get(Product, int(prod_id_str))
            if not product:
                cart.pop(prod_id_str, None)
                await state.update_data(cart=cart)
                continue

            item_total = product.price * qty
            total_amount += item_total
            cart_items.append({
                "product_id": product.id,
                "name": product.name,
                "quantity": qty,
                "price": product.price,
                "total": item_total,
            })

    if not cart_items:
        if is_callback:
            await event.answer("Savat bo'sh!", show_alert=True)
        else:
            await message.answer("🛒 Savatchangiz bo'sh.")
        return

    text = "🛒 *Savatchangiz tarkibi:*\n\n"
    for index, item in enumerate(cart_items, 1):
        text += (
            f"{index}. *{item['name']}*\n"
            f"   {item['quantity']} dona x {item['price']:,.0f} so'm = {item['total']:,.0f} so'm\n"
        )
    text += f"\n💵 *Jami summa: {total_amount:,.0f} so'm*"

    if is_callback:
        if event.message.photo:
            await event.message.delete()
            await event.message.answer(
                text,
                parse_mode="Markdown",
                reply_markup=get_cart_keyboard(cart_items),
            )
        else:
            await event.message.edit_text(
                text,
                parse_mode="Markdown",
                reply_markup=get_cart_keyboard(cart_items),
            )
        await event.answer()
    else:
        await message.answer(
            text,
            parse_mode="Markdown",
            reply_markup=get_cart_keyboard(cart_items),
        )


@router.callback_query(F.data.startswith("inc_"))
async def cart_increment(callback: CallbackQuery, state: FSMContext):
    product_id = int(callback.data.split("_")[1])
    await update_cart_quantity(state, product_id, 1)
    await show_cart_handler(callback, state)


@router.callback_query(F.data.startswith("dec_"))
async def cart_decrement(callback: CallbackQuery, state: FSMContext):
    product_id = int(callback.data.split("_")[1])
    await update_cart_quantity(state, product_id, -1)
    await show_cart_handler(callback, state)


@router.callback_query(F.data == "clear_cart")
async def callback_clear_cart(callback: CallbackQuery, state: FSMContext):
    await state.update_data(cart={})
    await callback.message.edit_text("🗑 Savatchangiz tozalandi!", reply_markup=None)
    await callback.answer("Savat tozalandi!", show_alert=True)


@router.callback_query(F.data == "confirm_order")
async def callback_confirm_order(callback: CallbackQuery, state: FSMContext):
    cart = await get_cart_data(state)
    if not cart:
        await callback.answer("Savatchangiz bo'sh!", show_alert=True)
        return

    async with async_session() as session:
        user = await get_user_by_telegram(session, callback.from_user.id)
        if not user or user.role != UserRole.CLIENT.value or not user.table_number:
            await callback.answer("Iltimos, avval stolni tanlang.", show_alert=True)
            return

        table_number = user.table_number
        if await is_table_occupied_by_others(session, table_number, user):
            await callback.answer(
                f"⚠️ Kechirasiz, {table_number}-stol hozirda band! Iltimos, boshqa stolni tanlang.",
                show_alert=True
            )
            user.table_number = None
            await session.commit()
            return

        table = await get_or_create_table(session, table_number)

        order = Order(
            user_id=user.id,
            table_id=table.id,
            status=OrderStatus.PENDING.value,
            total_amount=0.0,
        )
        session.add(order)
        await session.commit()
        await session.refresh(order)

        total_amount = 0.0
        order_details_text = ""

        for prod_id_str, qty in cart.items():
            product = await session.get(Product, int(prod_id_str))
            if not product:
                continue

            item_total = product.price * qty
            total_amount += item_total

            session.add(OrderItem(
                order_id=order.id,
                product_id=product.id,
                quantity=qty,
                price_at_order=product.price,
            ))

            order_details_text += f"• {product.name} x{qty} ({item_total:,.0f} so'm)\n"

        order.total_amount = total_amount
        table.is_occupied = True
        table.current_order_id = order.id
        await session.commit()
        await session.refresh(order)

    await state.update_data(cart={})

    order_time_str = order.created_at.strftime("%H:%M") if order.created_at else datetime.now().strftime("%H:%M")

    success_text = (
        "🎉 *Buyurtmangiz qabul qilindi!*\n\n"
        f"🆔 *Buyurtma raqami:* #{order.id}\n"
        f"⏱ *Buyurtma vaqti:* {order_time_str}\n"
        f"🪑 *Stol raqami:* {table_number}\n\n"
        f"*Tarkibi:*\n{order_details_text}\n"
        f"💵 *Jami summa: {total_amount:,.0f} so'm*\n\n"
        "⏳ Oshxonamiz buyurtmani tayyorlashni boshladi. Yoqimli ishtaha!"
    )
    await callback.message.edit_text(success_text, parse_mode="Markdown")
    await callback.answer("Buyurtmangiz qabul qilindi!", show_alert=True)

    print(f"🔔 [NEW ORDER #{order.id}] Table {table_number}: Total {total_amount:,.0f} so'm. Details:\n{order_details_text}")

    admin_alert_text = (
        f"🔔 *YANGI BUYURTMA #{order.id}*\n\n"
        f"⏱ *Buyurtma vaqti:* {order_time_str}\n"
        f"🪑 *Stol raqami:* {table_number}-stol\n"
        f"👤 *Mijoz:* {user.full_name} ({user.phone_number or 'kiritilmagan'})\n\n"
        f"*Tarkibi:*\n{order_details_text}\n"
        f"💵 *Jami summa: {total_amount:,.0f} so'm*\n\n"
        "Buyurtmani boshqarish uchun /admin buyrug'ini yuboring."
    )

    for admin_id in ADMIN_IDS:
        if str(admin_id) == str(callback.from_user.id):
            continue
        try:
            await callback.bot.send_message(
                chat_id=admin_id,
                text=admin_alert_text,
                parse_mode="Markdown",
            )
        except Exception as exc:
            print(f"⚠️ Failed to send order notification to admin {admin_id}: {exc}")


@router.message(Command("orders"))
@router.message(F.text == "📊 Buyurtmalarim")
async def cmd_orders(message: Message):
    async with async_session() as session:
        user = await get_user_by_telegram(session, message.from_user.id)
        if not user or user.role != UserRole.CLIENT.value:
            await message.answer("Avval /start orqali mijoz sifatida tizimga kiring.")
            return

        orders = (await session.execute(
            select(Order)
            .where(Order.user_id == user.id)
            .order_by(Order.created_at.desc())
            .limit(10)
        )).scalars().all()

        if not orders:
            await message.answer("Sizda hali hech qanday buyurtma mavjud emas.")
            return

        status_map = {
            OrderStatus.PENDING.value: "🟡 Kutish jarayonida",
            OrderStatus.COOKING.value: "👩‍🍳 Tayyorlanmoqda",
            OrderStatus.READY.value: "🟢 Tayyor",
            OrderStatus.SERVED.value: "🍽 Yetkazilgan",
            OrderStatus.CANCELLED.value: "🔴 Bekor qilingan",
        }

        text = "📊 *Sizning oxirgi buyurtmalaringiz:*\n\n"
        for order in orders:
            created_str = order.created_at.strftime("%Y-%m-%d %H:%M")
            status_desc = status_map.get(order.status, order.status)
            text += (
                f"🆔 *Buyurtma #{order.id}* ({created_str})\n"
                f"💵 Summa: {order.total_amount:,.0f} so'm\n"
                f"⚙️ Status: *{status_desc}*\n"
                "----------------------------------\n"
            )

        await message.answer(text, parse_mode="Markdown")


@router.message(F.text == "⚙️ Sozlamalar")
@router.message(Command("settings"))
async def cmd_settings(message: Message, state: FSMContext):
    await state.clear()
    async with async_session() as session:
        user = await get_user_by_telegram(session, message.from_user.id)
        if not user or user.role != UserRole.CLIENT.value:
            await message.answer("Sozlamalar bo'limi faqat mijozlar uchun.")
            return

        await message.answer(
            build_settings_text(user),
            parse_mode="Markdown",
            reply_markup=get_settings_menu(),
        )


@router.callback_query(F.data == "settings_profile")
async def callback_settings_profile(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    async with async_session() as session:
        user = await get_user_by_telegram(session, callback.from_user.id)
        if not user or user.role != UserRole.CLIENT.value:
            await callback.answer("Sozlamalar bo'limi faqat mijozlar uchun.", show_alert=True)
            return

        await callback.message.edit_text(
            build_profile_text(user),
            parse_mode="Markdown",
            reply_markup=get_profile_settings_menu(),
        )
    await callback.answer()


@router.callback_query(F.data == "settings_edit_name")
async def callback_settings_edit_name(callback: CallbackQuery, state: FSMContext):
    await state.set_state(SettingsEdit.full_name)
    await callback.answer()
    await callback.message.answer("Yangi ism va familiyangizni yuboring.")


@router.message(SettingsEdit.full_name)
async def process_settings_full_name(message: Message, state: FSMContext):
    if not message.text or len(message.text.strip()) < 2:
        await message.answer("Iltimos, ism va familiyangizni to'liq kiriting.")
        return

    async with async_session() as session:
        user = await get_user_by_telegram(session, message.from_user.id)
        if not user or user.role != UserRole.CLIENT.value:
            await message.answer("Foydalanuvchi ma'lumotlari topilmadi.")
            await state.clear()
            return

        user.full_name = message.text.strip()
        await session.commit()
        await session.refresh(user)

    await state.clear()
    await message.answer(
        f"Ism va familiya yangilandi.\n\n{build_profile_text(user)}",
        parse_mode="Markdown",
        reply_markup=get_profile_settings_menu(),
    )


@router.callback_query(F.data == "settings_edit_phone")
async def callback_settings_edit_phone(callback: CallbackQuery, state: FSMContext):
    await state.set_state(SettingsEdit.phone)
    await callback.answer()
    await callback.message.answer(
        "Yangi telefon raqamingizni yuboring yoki kontakt sifatida jo'nating.",
        reply_markup=get_phone_keyboard(),
    )


@router.message(SettingsEdit.phone, F.contact)
async def process_settings_phone_contact(message: Message, state: FSMContext):
    await save_updated_phone(message, state, message.contact.phone_number)


@router.message(SettingsEdit.phone)
async def process_settings_phone_text(message: Message, state: FSMContext):
    phone_number = message.text.strip() if message.text else ""
    if not phone_number:
        await message.answer("Iltimos, telefon raqamingizni yuboring.")
        return

    await save_updated_phone(message, state, phone_number)


async def save_updated_phone(message: Message, state: FSMContext, phone_number: str):
    async with async_session() as session:
        user = await get_user_by_telegram(session, message.from_user.id)
        if not user or user.role != UserRole.CLIENT.value:
            await message.answer("Foydalanuvchi ma'lumotlari topilmadi.")
            await state.clear()
            return

        user.phone_number = phone_number
        await session.commit()
        await session.refresh(user)

    await state.clear()
    await message.answer(
        f"Telefon raqami yangilandi.\n\n{build_profile_text(user)}",
        parse_mode="Markdown",
        reply_markup=get_profile_settings_menu(),
    )


@router.callback_query(F.data == "back_to_settings")
async def callback_back_to_settings(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    async with async_session() as session:
        user = await get_user_by_telegram(session, callback.from_user.id)
        if not user or user.role != UserRole.CLIENT.value:
            await callback.answer("Foydalanuvchi ma'lumotlari topilmadi.", show_alert=True)
            return

        await callback.message.edit_text(
            build_settings_text(user),
            parse_mode="Markdown",
            reply_markup=get_settings_menu(),
        )
    await callback.answer()


@router.callback_query(F.data == "settings_table")
async def callback_settings_table(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    async with async_session() as session:
        user = await get_user_by_telegram(session, callback.from_user.id)
        if not user or user.role != UserRole.CLIENT.value:
            await callback.answer("Sozlamalar bo'limi faqat mijozlar uchun.", show_alert=True)
            return

        occupied = await get_occupied_tables_set(session)

        await callback.message.edit_text(
            (
                "🪑 *Stol raqamini o'zgartirish*\n\n"
                f"Hozirgi stol: {user.table_number or 'Belgilanmagan'}\n\n"
                "Yangi stol raqamini tanlang:"
            ),
            parse_mode="Markdown",
            reply_markup=get_table_keyboard(include_back=True, occupied_table_numbers=occupied),
        )
    await callback.answer()
 
 
@router.callback_query(F.data.startswith("table_"))
async def callback_change_table(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    table_number = int(callback.data.split("_")[1])
 
    async with async_session() as session:
        user = await get_user_by_telegram(session, callback.from_user.id)
        if not user or user.role != UserRole.CLIENT.value:
            await callback.answer("Sozlamalar bo'limi faqat mijozlar uchun.", show_alert=True)
            return
 
        if await is_table_occupied_by_others(session, table_number, user):
            await callback.answer(f"⚠️ Kechirasiz, {table_number}-stol hozirda band!", show_alert=True)
            occupied = await get_occupied_tables_set(session)
            await callback.message.edit_reply_markup(
                reply_markup=get_table_keyboard(include_back=True, occupied_table_numbers=occupied)
            )
            return

        updated_orders_count = await assign_user_to_table(session, user, table_number)
        await session.commit()
 
        updated_orders_text = ""
        if updated_orders_count:
            updated_orders_text = (
                f"\n\n{updated_orders_count} ta faol buyurtmangiz uchun ham stol raqami yangilandi."
            )
 
        await callback.message.edit_text(
            f"✅ *Stol raqami o'zgartirildi!*\n\nYangi stol: {table_number}-sonli stol{updated_orders_text}",
            parse_mode="Markdown",
            reply_markup=get_settings_menu(),
        )
    await callback.answer("Stol raqami o'zgartirildi!", show_alert=True)


@router.callback_query(F.data == "settings_notifications")
async def callback_settings_notifications(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        (
            "🔔 *Bildirishnomalar*\n\n"
            "Hozircha barcha bildirishnomalar yoqilgan holda.\n\n"
            "Bildirishnomalarni boshqarish imkoniyati tez orada qo'shiladi!"
        ),
        parse_mode="Markdown",
        reply_markup=get_settings_menu(),
    )
    await callback.answer()


@router.callback_query(F.data == "back_to_main")
async def callback_back_to_main(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.delete()
    await callback.answer()
