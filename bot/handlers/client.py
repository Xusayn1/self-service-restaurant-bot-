from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, ReplyKeyboardRemove
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select
from database.models import User, Table, Category, Product, Order, OrderItem, OrderStatus, StockHistory
from database.database import async_session
from keyboards import (
    get_phone_keyboard,
    get_table_keyboard,
    get_categories_keyboard,
    get_products_keyboard,
    get_product_detail_keyboard,
    get_cart_keyboard,
    get_main_menu
)

router = Router()

class Registration(StatesGroup):
    name = State()
    phone = State()
    table = State()

# ==================== START ====================
@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext, command: CommandObject = None):
    # Check for deep link table parameter (e.g., /start table_5)
    deep_link_table = None
    if command and command.args:
        if command.args.startswith("table_"):
            try:
                deep_link_table = int(command.args.split("_")[1])
            except (ValueError, IndexError):
                pass

    # Check if user already exists
    async with async_session() as session:
        result = await session.execute(
            select(User).where(User.telegram_id == message.from_user.id)
        )
        user = result.scalar_one_or_none()

        if user:
            # User is registered, update table number if deep linked
            if deep_link_table:
                user.table_number = deep_link_table
                
                # Mark new table occupied
                table_result = await session.execute(
                    select(Table).where(Table.table_number == deep_link_table)
                )
                table = table_result.scalar_one_or_none()
                if not table:
                    table = Table(table_number=deep_link_table, is_occupied=True)
                    session.add(table)
                else:
                    table.is_occupied = True
                
                await session.commit()
                await message.answer(
                    f"🛎 Siz {deep_link_table}-sonli stolga o'tirdingiz. Xush kelibsiz!",
                    reply_markup=get_main_menu()
                )
            else:
                table_str = f"{user.table_number}-sonli stol" if user.table_number else "belgilanmagan"
                await message.answer(
                    f"👋 Qaytib kelganingizdan xursandmiz, {user.full_name}!\n"
                    f"🪑 Hozirgi stolingiz: {table_str}",
                    reply_markup=get_main_menu()
                )
            await state.clear()
            return

    # If new user, start FSM registration
    await state.clear()
    if deep_link_table:
        await state.update_data(table_number=deep_link_table)
        await message.answer(
            f"👋 Assalomu alaykum! Restoranimizga xush kelibsiz.\n"
            f"Siz {deep_link_table}-sonli stolda o'tiribsiz.\n\n"
            f"Buyurtma berish uchun ro'yxatdan o'ting. Ismingizni yozing:",
            reply_markup=ReplyKeyboardRemove()
        )
    else:
        await message.answer(
            "👋 Assalomu alaykum! Restoranimizga xush kelibsiz.\n\n"
            "Buyurtma berish uchun ro'yxatdan o'ting. Ismingizni yozing:",
            reply_markup=ReplyKeyboardRemove()
        )
    await state.set_state(Registration.name)

# ==================== ISM ====================
@router.message(Registration.name)
async def process_name(message: Message, state: FSMContext):
    if not message.text or len(message.text.strip()) < 2:
        await message.answer("Iltimos, haqiqiy ismingizni kiriting:")
        return

    await state.update_data(name=message.text.strip())
    await state.set_state(Registration.phone)
    await message.answer(
        "Rahmat! Telefon raqamingizni yuboring (tugmani bosing yoki kiriting):",
        reply_markup=get_phone_keyboard()
    )

# ==================== TELEFON ====================
@router.message(Registration.phone, F.contact)
async def process_phone_contact(message: Message, state: FSMContext):
    await state.update_data(phone=message.contact.phone_number)
    await proceed_to_table_or_finish(message, state)

@router.message(Registration.phone)
async def process_phone_text(message: Message, state: FSMContext):
    phone = message.text.strip()
    if not phone:
        await message.answer("Iltimos, telefon raqamingizni yozing yoki tugma orqali yuboring:")
        return
    await state.update_data(phone=phone)
    await proceed_to_table_or_finish(message, state)

async def proceed_to_table_or_finish(message: Message, state: FSMContext):
    data = await state.get_data()
    # Check if table number was already provided via deep link
    if 'table_number' in data:
        table_number = data['table_number']
        async with async_session() as session:
            # Create user
            user = User(
                telegram_id=message.from_user.id,
                username=message.from_user.username,
                full_name=data['name'],
                phone_number=data['phone'],
                table_number=table_number
            )
            session.add(user)

            # Mark table occupied
            table_result = await session.execute(
                select(Table).where(Table.table_number == table_number)
            )
            table = table_result.scalar_one_or_none()
            if not table:
                table = Table(table_number=table_number, is_occupied=True)
                session.add(table)
            else:
                table.is_occupied = True

            await session.commit()

        await state.clear()
        await message.answer(
            f"✅ Ro'yxatdan o'tish muvaffaqiyatli yakunlandi!\n\n"
            f"👤 Ism: {data['name']}\n"
            f"📱 Telefon: {data['phone']}\n"
            f"🪑 Stol: {table_number}\n\n"
            f"Endi menyuni ko'rish uchun 📋 Menu tugmasini yoki /menu buyrug'ini bosing.",
            reply_markup=get_main_menu()
        )
    else:
        await state.set_state(Registration.table)
        await message.answer(
            "Iltimos, o'tirgan stol raqamingizni tanlang:",
            reply_markup=get_table_keyboard()
        )

# ==================== STOL TANLASH ====================
@router.callback_query(Registration.table, F.data.startswith("table_"))
async def process_table(callback: CallbackQuery, state: FSMContext):
    table_number = int(callback.data.split("_")[1])
    data = await state.get_data()

    async with async_session() as session:
        user = User(
            telegram_id=callback.from_user.id,
            username=callback.from_user.username,
            full_name=data['name'],
            phone_number=data['phone'],
            table_number=table_number
        )
        session.add(user)

        table_result = await session.execute(
            select(Table).where(Table.table_number == table_number)
        )
        table = table_result.scalar_one_or_none()
        if not table:
            table = Table(table_number=table_number, is_occupied=True)
            session.add(table)
        else:
            table.is_occupied = True

        await session.commit()

    await state.clear()
    await callback.message.delete()
    await callback.message.answer(
        f"✅ Ro'yxatdan o'tish muvaffaqiyatli yakunlandi!\n\n"
        f"👤 Ism: {data['name']}\n"
        f"📱 Telefon: {data['phone']}\n"
        f"🪑 Stol: {table_number}\n\n"
        f"Endi menyuni ko'rish uchun 📋 Menu tugmasini bosing.",
        reply_markup=get_main_menu()
    )
    await callback.answer()

# ==================== CANCEL / EXIT ====================
@router.message(Command("cancel"))
@router.message(F.text == "❌ Bekor qilish")
async def cmd_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Amal bekor qilindi.", reply_markup=get_main_menu())

# ==================== MENU SYSTEM ====================
@router.message(Command("menu"))
@router.message(F.text == "📋 Menu")
async def cmd_menu(message: Message):
    async with async_session() as session:
        categories = (await session.execute(
            select(Category).where(Category.is_active == True)
        )).scalars().all()

        if not categories:
            await message.answer("Sizga xizmat ko'rsatishdan xursandmiz. Hozircha menyu bo'sh.")
            return

        await message.answer(
            "📋 Taomlar va ichimliklar menyusi. Kerakli ruknni tanlang:",
            reply_markup=get_categories_keyboard(categories)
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
            reply_markup=get_categories_keyboard(categories)
        )
        await callback.answer()

@router.callback_query(F.data.startswith("cat_"))
async def callback_category(callback: CallbackQuery):
    cat_id = int(callback.data.split("_")[1])

    async with async_session() as session:
        category = await session.get(Category, cat_id)
        products = (await session.execute(
            select(Product).where(Product.category_id == cat_id, Product.is_available == True)
        )).scalars().all()

        if not products:
            await callback.message.edit_text(
                f"ℹ️ {category.name} bo'limida hozircha mahsulotlar yo'q.",
                reply_markup=get_categories_keyboard((await session.execute(
                    select(Category).where(Category.is_active == True)
                )).scalars().all())
            )
            await callback.answer()
            return

        await callback.message.edit_text(
            f"🛒 *{category.name}* ruknidagi mahsulotlar:\n\nBatafsil ma'lumot olish va savatga qo'shish uchun mahsulot ustiga bosing.",
            parse_mode="Markdown",
            reply_markup=get_products_keyboard(products)
        )
        await callback.answer()

@router.callback_query(F.data.startswith("prod_"))
async def callback_product_detail(callback: CallbackQuery):
    prod_id = int(callback.data.split("_")[1])

    async with async_session() as session:
        product = await session.get(Product, prod_id)
        if not product:
            await callback.answer("Mahsulot topilmadi!", show_alert=True)
            return

        text = (
            f"🔸 *{product.name}*\n\n"
            f"📝 Ta'rif: {product.description or 'Kiritilmagan'}\n"
            f"💰 Narxi: {product.price:,.0f} so'm\n"
        )
        
        await callback.message.edit_text(
            text,
            parse_mode="Markdown",
            reply_markup=get_product_detail_keyboard(product.id, product.category_id)
        )
        await callback.answer()

# ==================== CART ACTIONS ====================
@router.callback_query(F.data.startswith("add_to_cart_"))
async def callback_add_to_cart(callback: CallbackQuery, state: FSMContext):
    prod_id = int(callback.data.split("_")[3])
    
    state_data = await state.get_data()
    cart = state_data.get("cart", {})
    
    # Add product quantity
    cart[str(prod_id)] = cart.get(str(prod_id), 0) + 1
    await state.update_data(cart=cart)
    
    async with async_session() as session:
        product = await session.get(Product, prod_id)
        await callback.answer(f"✅ {product.name} savatchaga qo'shildi!", show_alert=True)

@router.message(F.text == "🛒 Buyurtma berish")
@router.message(Command("cart"))
@router.callback_query(F.data == "show_cart")
async def show_cart_handler(event, state: FSMContext):
    state_data = await state.get_data()
    cart = state_data.get("cart", {})

    is_callback = isinstance(event, CallbackQuery)
    message = event.message if is_callback else event

    if not cart:
        text = "🛒 Savatchangiz bo'sh. Marhamat, menyudan taomlar tanlang!"
        if is_callback:
            await event.answer("Savat bo'sh!", show_alert=True)
            return
        else:
            await message.answer(text, reply_markup=get_main_menu())
            return

    # Load products details from DB
    cart_items = []
    total_amount = 0.0

    async with async_session() as session:
        for prod_id_str, qty in list(cart.items()):
            prod_id = int(prod_id_str)
            product = await session.get(Product, prod_id)
            if product:
                item_total = product.price * qty
                total_amount += item_total
                cart_items.append({
                    "product_id": prod_id,
                    "name": product.name,
                    "quantity": qty,
                    "price": product.price,
                    "total": item_total
                })
            else:
                # Remove invalid product
                cart.pop(prod_id_str)
                await state.update_data(cart=cart)

    if not cart_items:
        if is_callback:
            await event.message.edit_text("🛒 Savatchangiz bo'sh.")
        else:
            await message.answer("🛒 Savatchangiz bo'sh.")
        return

    text = "🛒 *Savatchangiz tarkibi:*\n\n"
    for i, item in enumerate(cart_items, 1):
        text += f"{i}. *{item['name']}*\n   {item['quantity']} dona × {item['price']:,.0f} so'm = {item['total']:,.0f} so'm\n"
    text += f"\n💵 *Jami summa: {total_amount:,.0f} so'm*"

    if is_callback:
        await event.message.edit_text(text, parse_mode="Markdown", reply_markup=get_cart_keyboard(cart_items))
        await event.answer()
    else:
        await message.answer(text, parse_mode="Markdown", reply_markup=get_cart_keyboard(cart_items))

@router.callback_query(F.data.startswith("inc_"))
async def cart_increment(callback: CallbackQuery, state: FSMContext):
    prod_id = callback.data.split("_")[1]
    state_data = await state.get_data()
    cart = state_data.get("cart", {})
    
    if prod_id in cart:
        cart[prod_id] = cart[prod_id] + 1
        await state.update_data(cart=cart)
    
    await show_cart_handler(callback, state)

@router.callback_query(F.data.startswith("dec_"))
async def cart_decrement(callback: CallbackQuery, state: FSMContext):
    prod_id = callback.data.split("_")[1]
    state_data = await state.get_data()
    cart = state_data.get("cart", {})
    
    if prod_id in cart:
        cart[prod_id] = cart[prod_id] - 1
        if cart[prod_id] <= 0:
            cart.pop(prod_id)
        await state.update_data(cart=cart)
    
    await show_cart_handler(callback, state)

@router.callback_query(F.data == "clear_cart")
async def callback_clear_cart(callback: CallbackQuery, state: FSMContext):
    await state.update_data(cart={})
    await callback.message.edit_text("🗑 Savatchangiz tozalandi!", reply_markup=None)
    await callback.answer("Savat tozalandi!", show_alert=True)

# ==================== CHECKOUT ====================
@router.callback_query(F.data == "confirm_order")
async def callback_confirm_order(callback: CallbackQuery, state: FSMContext):
    state_data = await state.get_data()
    cart = state_data.get("cart", {})

    if not cart:
        await callback.answer("Savatchangiz bo'sh!", show_alert=True)
        return

    async with async_session() as session:
        # Get user details
        user_result = await session.execute(
            select(User).where(User.telegram_id == callback.from_user.id)
        )
        user = user_result.scalar_one_or_none()

        if not user or not user.table_number:
            await callback.answer("Iltimos, oldin stolingizni tanlang!", show_alert=True)
            return

        table_number = user.table_number
        table_result = await session.execute(
            select(Table).where(Table.table_number == table_number)
        )
        table = table_result.scalar_one_or_none()
        if not table:
            table = Table(table_number=table_number, is_occupied=True)
            session.add(table)
            await session.commit()
            await session.refresh(table)

        # Create Order
        order = Order(
            user_id=user.telegram_id,
            table_id=table.id,
            status=OrderStatus.PENDING.value,
            total_amount=0.0
        )
        session.add(order)
        await session.commit()
        await session.refresh(order)

        # Create items and compute total amount
        total_amount = 0.0
        order_details_text = ""
        
        for prod_id_str, qty in cart.items():
            prod_id = int(prod_id_str)
            product = await session.get(Product, prod_id)
            if product:
                item_price = product.price
                item_total = item_price * qty
                total_amount += item_total
                
                # Deduct stock and log stock history
                old_stock = product.stock_quantity
                product.stock_quantity = max(0, product.stock_quantity - qty)
                
                stock_log = StockHistory(
                    product_id=product.id,
                    old_quantity=old_stock,
                    new_quantity=product.stock_quantity,
                    change_reason="order_checkout"
                )
                session.add(stock_log)
                
                order_item = OrderItem(
                    order_id=order.id,
                    product_id=product.id,
                    quantity=qty,
                    price_at_order=item_price
                )
                session.add(order_item)
                order_details_text += f"• {product.name} x{qty} ({item_total:,.0f} so'm)\n"

        order.total_amount = total_amount
        table.is_occupied = True
        table.current_order_id = order.id
        
        await session.commit()

    # Clear FSM cart state
    await state.update_data(cart={})

    # Message user
    success_text = (
        f"🎉 *Buyurtmangiz qabul qilindi!*\n\n"
        f"🆔 *Buyurtma raqami:* #{order.id}\n"
        f"🪑 *Stol raqami:* {table_number}\n\n"
        f"*Tarkibi:*\n{order_details_text}\n"
        f"💵 *Jami summa: {total_amount:,.0f} so'm*\n\n"
        f"⏳ Oshxonamiz buyurtmani tayyorlashni boshladi. Yoqimli ishtaha!"
    )
    await callback.message.edit_text(success_text, parse_mode="Markdown")
    await callback.answer("Buyurtmangiz qabul qilindi!", show_alert=True)

    # Print to console for server logs
    print(f"🔔 [NEW ORDER #{order.id}] Table {table_number}: Total {total_amount:,.0f} so'm. Details:\n{order_details_text}")

    # Send notification to admins (staff members)
    from config import ADMIN_IDS
    admin_alert_text = (
        f"🔔 *YANGI BUYURTMA #{order.id}*\n\n"
        f"🪑 *Stol raqami:* {table_number}-stol\n"
        f"👤 *Mijoz:* {user.full_name} ({user.phone_number or 'kiritilmagan'})\n\n"
        f"*Tarkibi:*\n{order_details_text}\n"
        f"💵 *Jami summa: {total_amount:,.0f} so'm*\n\n"
        f"Buyurtmani boshqarish uchun /admin buyrug'ini yuboring."
    )
    for admin_id in ADMIN_IDS:
        try:
            await callback.bot.send_message(
                chat_id=admin_id,
                text=admin_alert_text,
                parse_mode="Markdown"
            )
        except Exception as e:
            print(f"⚠️ Failed to send order notification to admin {admin_id}: {e}")

# ==================== ORDER HISTORY ====================
@router.message(Command("orders"))
@router.message(F.text == "📊 Buyurtmalarim")
async def cmd_orders(message: Message):
    async with async_session() as session:
        orders_result = await session.execute(
            select(Order)
            .where(Order.user_id == message.from_user.id)
            .order_by(Order.created_at.desc())
            .limit(10)
        )
        orders = orders_result.scalars().all()

        if not orders:
            await message.answer("Sizda hali hech qanday buyurtma mavjud emas.")
            return

        text = "📊 *Sizning oxirgi buyurtmalaringiz:*\n\n"
        for o in orders:
            created_str = o.created_at.strftime("%Y-%m-%d %H:%M")
            
            # Map status to Uzbek readable terms
            status_map = {
                OrderStatus.PENDING.value: "🟡 Kutish jarayonida",
                OrderStatus.COOKING.value: "👩‍🍳 Tayyorlanmoqda",
                OrderStatus.READY.value: "🟢 Tayyor",
                OrderStatus.SERVED.value: "🍽 Yetkazilgan",
                OrderStatus.CANCELLED.value: "🔴 Bekor qilingan"
            }
            status_desc = status_map.get(o.status, o.status)

            text += (
                f"🆔 *Buyurtma #{o.id}* ({created_str})\n"
                f"💵 Summa: {o.total_amount:,.0f} so'm\n"
                f"⚙️ Status: *{status_desc}*\n"
                f"----------------------------------\n"
            )

        await message.answer(text, parse_mode="Markdown")