from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select, delete
from database.models import Order, OrderStatus, User, Table, Product, OrderItem, Category, StockHistory
from database.database import async_session
from config import ADMIN_IDS

router = Router()

class AdminStates(StatesGroup):
    # Category adding wizard
    add_category_name = State()
    add_category_desc = State()
    
    # Product adding wizard
    add_product_name = State()
    add_product_desc = State()
    add_product_price = State()
    add_product_stock = State()
    
    # Stock editing wizard
    edit_stock_value = State()

def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS

# ==================== KEYBOARDS ====================

def get_admin_main_keyboard():
    buttons = [
        [InlineKeyboardButton(text="📋 Faol buyurtmalar", callback_data="adm_orders_list")],
        [InlineKeyboardButton(text="🍔 Menyu Boshqaruvi", callback_data="adm_menu_manage")],
        [InlineKeyboardButton(text="📦 Ombor Qoldig'i", callback_data="adm_stock_manage")],
        [InlineKeyboardButton(text="❌ Yopish", callback_data="adm_close_panel")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_admin_orders_keyboard(orders):
    buttons = []
    status_emoji = {
        OrderStatus.PENDING.value: "🟡",
        OrderStatus.COOKING.value: "👩‍🍳",
        OrderStatus.READY.value: "🟢"
    }
    
    for o in orders:
        emoji = status_emoji.get(o.status, "❓")
        buttons.append([
            InlineKeyboardButton(
                text=f"{emoji} #{o.id} | Stol {o.table_id} | {o.total_amount:,.0f} so'm",
                callback_data=f"adm_ord_{o.id}"
            )
        ])
        
    buttons.append([InlineKeyboardButton(text="🔄 Yangilash", callback_data="adm_orders_list")])
    buttons.append([InlineKeyboardButton(text="⬅️ Bosh Menyu", callback_data="adm_back_main")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_order_manage_keyboard(order_id, current_status):
    buttons = []
    
    if current_status == OrderStatus.PENDING.value:
        buttons.append([InlineKeyboardButton(text="👩‍🍳 Tayyorlashni boshlash", callback_data=f"adm_status_{order_id}_cooking")])
    elif current_status == OrderStatus.COOKING.value:
        buttons.append([InlineKeyboardButton(text="🟢 Tayyor deb belgilash", callback_data=f"adm_status_{order_id}_ready")])
    elif current_status == OrderStatus.READY.value:
        buttons.append([InlineKeyboardButton(text="🍽 Topshirildi (Arxivlash)", callback_data=f"adm_status_{order_id}_served")])
        
    buttons.append([InlineKeyboardButton(text="🔴 Bekor qilish", callback_data=f"adm_status_{order_id}_cancelled")])
    buttons.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data="adm_orders_list")])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_menu_manage_keyboard(categories):
    buttons = []
    for cat in categories:
        buttons.append([InlineKeyboardButton(text=f"📁 {cat.name}", callback_data=f"adm_view_cat_{cat.id}")])
    
    buttons.append([InlineKeyboardButton(text="➕ Yangi rukn qo'shish", callback_data="adm_add_category")])
    buttons.append([InlineKeyboardButton(text="⬅️ Bosh Menyu", callback_data="adm_back_main")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_category_detail_keyboard(category_id, products):
    buttons = []
    for p in products:
        buttons.append([InlineKeyboardButton(text=f"• {p.name}", callback_data=f"adm_view_prod_{p.id}")])
    
    buttons.append([InlineKeyboardButton(text="➕ Mahsulot qo'shish", callback_data=f"adm_add_product_{category_id}")])
    buttons.append([InlineKeyboardButton(text="🗑 Ruknni o'chirish", callback_data=f"adm_del_category_{category_id}")])
    buttons.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data="adm_menu_manage")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_product_manage_keyboard(product_id, category_id):
    buttons = [
        [InlineKeyboardButton(text="🗑 Mahsulotni o'chirish", callback_data=f"adm_del_prod_{product_id}")],
        [InlineKeyboardButton(text="⬅️ Orqaga", callback_data=f"adm_view_cat_{category_id}")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_stock_list_keyboard(products):
    buttons = []
    for p in products:
        buttons.append([
            InlineKeyboardButton(
                text=f"{p.name} | {p.stock_quantity} dona",
                callback_data=f"adm_edit_stock_{p.id}"
            )
        ])
    buttons.append([InlineKeyboardButton(text="⬅️ Bosh Menyu", callback_data="adm_back_main")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


# ==================== MAIN DASHBOARD ====================
@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await message.answer("⚠️ Kechirasiz, siz ushbu bo'limga kirish huquqiga ega emassiz.")
        return
        
    await state.clear()
    await message.answer(
        "🤖 *RESTOBOT Admin boshqaruv paneliga xush kelibsiz!*",
        parse_mode="Markdown",
        reply_markup=get_admin_main_keyboard()
    )

@router.callback_query(F.data == "adm_back_main")
async def callback_back_main(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("Ruxsat berilmagan!", show_alert=True)
        return
        
    await state.clear()
    await callback.message.edit_text(
        "🤖 *RESTOBOT Admin boshqaruv paneliga xush kelibsiz!*",
        parse_mode="Markdown",
        reply_markup=get_admin_main_keyboard()
    )
    await callback.answer()

@router.callback_query(F.data == "adm_close_panel")
async def callback_close_panel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.delete()
    await callback.answer("Admin panel yopildi.")


# ==================== ACTIVE ORDERS ====================
@router.callback_query(F.data == "adm_orders_list")
async def callback_adm_orders_list(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Ruxsat berilmagan!", show_alert=True)
        return

    async with async_session() as session:
        orders_result = await session.execute(
            select(Order)
            .where(Order.status.in_([OrderStatus.PENDING.value, OrderStatus.COOKING.value, OrderStatus.READY.value]))
            .order_by(Order.created_at.asc())
        )
        orders = orders_result.scalars().all()

        if not orders:
            await callback.message.edit_text(
                "📋 Hozirda faol buyurtmalar yo'q.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔄 Yangilash", callback_data="adm_orders_list")],
                    [InlineKeyboardButton(text="⬅️ Bosh Menyu", callback_data="adm_back_main")]
                ])
            )
            await callback.answer()
            return

        await callback.message.edit_text(
            "📋 *Tizimdagi faol buyurtmalar ro'yxati:*",
            parse_mode="Markdown",
            reply_markup=get_admin_orders_keyboard(orders)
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

        # Fetch items
        items_result = await session.execute(
            select(OrderItem).where(OrderItem.order_id == order_id)
        )
        items = items_result.scalars().all()

        order_details_text = ""
        for item in items:
            product = await session.get(Product, item.product_id)
            name = product.name if product else "Noma'lum"
            order_details_text += f"• {name} x{item.quantity} ({item.price_at_order * item.quantity:,.0f} so'm)\n"

        status_map = {
            OrderStatus.PENDING.value: "🟡 Kutish jarayonida",
            OrderStatus.COOKING.value: "👩‍🍳 Tayyorlanmoqda",
            OrderStatus.READY.value: "🟢 Tayyor",
            OrderStatus.SERVED.value: "🍽 Topshirilgan/Yakunlangan",
            OrderStatus.CANCELLED.value: "🔴 Bekor qilingan"
        }
        status_desc = status_map.get(order.status, order.status)

        # Get table number
        table = await session.get(Table, order.table_id)
        table_num = table.table_number if table else "Noma'lum"

        # Get client details
        user_result = await session.execute(
            select(User).where(User.telegram_id == order.user_id)
        )
        user = user_result.scalar_one_or_none()
        client_name = user.full_name if user else "Noma'lum"
        client_phone = user.phone_number if user else "Noma'lum"

        text = (
            f"🆔 *Buyurtma #{order.id}*\n"
            f"👤 *Mijoz:* {client_name} ({client_phone})\n"
            f"🪑 *Stol raqami:* {table_num}-stol\n"
            f"⚙️ *Hozirgi status:* {status_desc}\n\n"
            f"*Tarkibi:*\n{order_details_text}\n"
            f"💵 *Jami summa: {order.total_amount:,.0f} so'm*\n"
        )

        await callback.message.edit_text(
            text,
            parse_mode="Markdown",
            reply_markup=get_order_manage_keyboard(order.id, order.status)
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
        
        # Free table if served or cancelled
        if new_status in [OrderStatus.SERVED.value, OrderStatus.CANCELLED.value]:
            table = await session.get(Table, order.table_id)
            if table:
                table.is_occupied = False
                table.current_order_id = None

        await session.commit()

        # Notify the client about their order progress
        try:
            status_notifs = {
                OrderStatus.COOKING.value: "👩‍🍳 Buyurtmangiz oshxonada tayyorlana boshladi!",
                OrderStatus.READY.value: "🟢 Buyurtmangiz tayyor bo'ldi! Hozir sizga yetkaziladi.",
                OrderStatus.SERVED.value: "🍽 Buyurtma topshirildi. Yoqimli ishtaha!",
                OrderStatus.CANCELLED.value: "🔴 Kechirasiz, buyurtmangiz bekor qilindi."
            }
            if new_status in status_notifs:
                await callback.bot.send_message(
                    chat_id=order.user_id,
                    text=f"🔔 *Buyurtma #{order.id} bo'yicha yangi xabar:*\n\n{status_notifs[new_status]}",
                    parse_mode="Markdown"
                )
        except Exception as e:
            print(f"⚠️ Failed to notify user {order.user_id}: {e}")

    await callback.answer("Status muvaffaqiyatli o'zgartirildi!", show_alert=True)
    await callback_adm_orders_list(callback)


# ==================== MENU CRUD MANAGEMENT ====================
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
            "🍔 *Menyu boshqaruv bo'limi:*\nTuzilmani ko'rish uchun ruknlardan birini tanlang:",
            parse_mode="Markdown",
            reply_markup=get_menu_manage_keyboard(categories)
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
            f"📁 *Rukn:* {category.name}\n💬 *Tavsif:* {category.description or '—'}\n\n*Mahsulotlar ro'yxati:*",
            parse_mode="Markdown",
            reply_markup=get_category_detail_keyboard(cat_id, products)
        )
        await callback.answer()

@router.callback_query(F.data.startswith("adm_view_prod_"))
async def callback_view_prod(callback: CallbackQuery):
    prod_id = int(callback.data.split("_")[3])

    async with async_session() as session:
        product = await session.get(Product, prod_id)
        
        text = (
            f"🔸 *Mahsulot:* {product.name}\n"
            f"📝 *Tavsif:* {product.description or '—'}\n"
            f"💰 *Narx:* {product.price:,.0f} so'm\n"
            f"📦 *Zaxira qoldig'i:* {product.stock_quantity} dona"
        )
        await callback.message.edit_text(
            text,
            parse_mode="Markdown",
            reply_markup=get_product_manage_keyboard(product.id, product.category_id)
        )
        await callback.answer()

# CATEGORY ADD FLOW (FSM)
@router.callback_query(F.data == "adm_add_category")
async def callback_add_category(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.add_category_name)
    await callback.message.edit_text(
        "📝 *Yangi rukn qo'shish:*\nYangi kategoriya nomini yozib yuboring (masalan, Pitsalar):",
        parse_mode="Markdown"
    )
    await callback.answer()

@router.message(AdminStates.add_category_name)
async def process_add_cat_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if len(name) < 2:
        await message.answer("Nom juda qisqa. Iltimos, qayta kiriting:")
        return
        
    await state.update_data(name=name)
    await state.set_state(AdminStates.add_category_desc)
    await message.answer("Kategoriya tavsifini yozing (agar tavsif bo'lmasa shunchaki '.' yuboring):")

@router.message(AdminStates.add_category_desc)
async def process_add_cat_desc(message: Message, state: FSMContext):
    desc = message.text.strip()
    if desc == ".":
        desc = None
        
    data = await state.get_data()
    
    async with async_session() as session:
        category = Category(name=data['name'], description=desc)
        session.add(category)
        await session.commit()
        
    await state.clear()
    await message.answer(
        f"✅ Yangi '{data['name']}' rukni muvaffaqiyatli qo'shildi!",
        reply_markup=get_admin_main_keyboard()
    )

# CATEGORY DELETE FLOW
@router.callback_query(F.data.startswith("adm_del_category_"))
async def callback_del_cat(callback: CallbackQuery):
    cat_id = int(callback.data.split("_")[3])
    
    async with async_session() as session:
        # Mark categories and sub-products inactive
        category = await session.get(Category, cat_id)
        if category:
            category.is_active = False
            # Deactivate all products belonging to it
            products_result = await session.execute(
                select(Product).where(Product.category_id == cat_id)
            )
            for p in products_result.scalars().all():
                p.is_available = False
            
            await session.commit()
            await callback.answer(f"🗑 {category.name} rukni o'chirildi!", show_alert=True)
            
    await callback_menu_manage(callback)

# PRODUCT ADD FLOW (FSM)
@router.callback_query(F.data.startswith("adm_add_product_"))
async def callback_add_product(callback: CallbackQuery, state: FSMContext):
    cat_id = int(callback.data.split("_")[3])
    await state.update_data(category_id=cat_id)
    await state.set_state(AdminStates.add_product_name)
    
    await callback.message.edit_text("📝 Yangi mahsulot nomini yozing:")
    await callback.answer()

@router.message(AdminStates.add_product_name)
async def process_add_prod_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if len(name) < 2:
        await message.answer("Nom juda qisqa, iltimos qaytadan yozing:")
        return
        
    await state.update_data(name=name)
    await state.set_state(AdminStates.add_product_desc)
    await message.answer("Mahsulot tavsifini yozing (ta'rif bo'lmasa '.' yuboring):")

@router.message(AdminStates.add_product_desc)
async def process_add_prod_desc(message: Message, state: FSMContext):
    desc = message.text.strip()
    if desc == ".":
        desc = None
        
    await state.update_data(desc=desc)
    await state.set_state(AdminStates.add_product_price)
    await message.answer("Mahsulot narxini kiriting (masalan, 24000):")

@router.message(AdminStates.add_product_price)
async def process_add_prod_price(message: Message, state: FSMContext):
    price_str = message.text.strip()
    try:
        price = float(price_str)
        if price <= 0:
            raise ValueError
    except ValueError:
        await message.answer("Noto'g'ri narx formatda kiritildi, iltimos faqat musbat son kiriting:")
        return
        
    await state.update_data(price=price)
    await state.set_state(AdminStates.add_product_stock)
    await message.answer("Dastlabki ombor zaxirasini kiriting (default: 100):")

@router.message(AdminStates.add_product_stock)
async def process_add_prod_stock(message: Message, state: FSMContext):
    stock_str = message.text.strip()
    try:
        stock = int(stock_str)
        if stock < 0:
            raise ValueError
    except ValueError:
        stock = 100
        
    data = await state.get_data()
    
    async with async_session() as session:
        product = Product(
            name=data['name'],
            description=data['desc'],
            price=data['price'],
            stock_quantity=stock,
            category_id=data['category_id'],
            is_available=True
        )
        session.add(product)
        await session.commit()
        
    await state.clear()
    await message.answer(
        f"✅ Mahsulot '{data['name']}' muvaffaqiyatli yaratildi!",
        reply_markup=get_admin_main_keyboard()
    )

# PRODUCT DELETE FLOW
@router.callback_query(F.data.startswith("adm_del_prod_"))
async def callback_del_prod(callback: CallbackQuery):
    prod_id = int(callback.data.split("_")[3])
    
    async with async_session() as session:
        product = await session.get(Product, prod_id)
        if product:
            product.is_available = False
            cat_id = product.category_id
            await session.commit()
            await callback.answer(f"🗑 {product.name} menyudan o'chirildi!", show_alert=True)
            
            # Go back to category detail
            callback.data = f"adm_view_cat_{cat_id}"
            await callback_view_cat(callback)


# ==================== STOCK MANAGEMENT ====================
@router.callback_query(F.data == "adm_stock_manage")
async def callback_stock_manage(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Ruxsat berilmagan!", show_alert=True)
        return

    async with async_session() as session:
        products = (await session.execute(
            select(Product).where(Product.is_available == True).order_by(Product.name.asc())
        )).scalars().all()

        if not products:
            await callback.message.edit_text(
                "📦 Omborda biron-bir mahsulot topilmadi.",
                reply_markup=get_admin_main_keyboard()
            )
            await callback.answer()
            return

        await callback.message.edit_text(
            "📦 *Ombordagi mahsulot qoldiqlari:*\nQoldiqni tahrirlash uchun mahsulotni tanlang:",
            parse_mode="Markdown",
            reply_markup=get_stock_list_keyboard(products)
        )
        await callback.answer()

@router.callback_query(F.data.startswith("adm_edit_stock_"))
async def callback_edit_stock(callback: CallbackQuery, state: FSMContext):
    prod_id = int(callback.data.split("_")[3])
    
    async with async_session() as session:
        product = await session.get(Product, prod_id)
        if not product:
            await callback.answer("Mahsulot topilmadi!", show_alert=True)
            return

        await state.update_data(product_id=prod_id)
        await state.set_state(AdminStates.edit_stock_value)
        
        await callback.message.edit_text(
            f"📦 *{product.name}* mahsuloti zaxirasini tahrirlash.\n"
            f"Hozirgi qoldiq: *{product.stock_quantity} dona*\n\n"
            f"Yangi zaxira miqdorini yozib yuboring (masalan, 150):",
            parse_mode="Markdown"
        )
        await callback.answer()

@router.message(AdminStates.edit_stock_value)
async def process_edit_stock_value(message: Message, state: FSMContext):
    stock_str = message.text.strip()
    try:
        new_stock = int(stock_str)
        if new_stock < 0:
            raise ValueError
    except ValueError:
        await message.answer("Noto'g'ri qiymat. Iltimos, musbat butun son kiriting (masalan, 45):")
        return
        
    data = await state.get_data()
    
    async with async_session() as session:
        product = await session.get(Product, data['product_id'])
        if product:
            old_qty = product.stock_quantity
            product.stock_quantity = new_stock
            
            # Log stock update history
            stock_log = StockHistory(
                product_id=product.id,
                old_quantity=old_qty,
                new_quantity=new_stock,
                change_reason="manual_edit"
            )
            session.add(stock_log)
            await session.commit()
            name = product.name
            
    await state.clear()
    await message.answer(
        f"✅ *{name}* mahsuloti zaxira miqdori muvaffaqiyatli ravishda *{new_stock} dona* qilib o'zgartirildi!",
        parse_mode="Markdown",
        reply_markup=get_admin_main_keyboard()
    )
