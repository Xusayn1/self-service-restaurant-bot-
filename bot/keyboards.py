from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


# Menu kategoriyalari uchun
def get_categories_keyboard(categories):
    buttons = []
    for cat in categories:
        buttons.append([InlineKeyboardButton(text=cat.name, callback_data=f"cat_{cat.id}")])
    buttons.append([InlineKeyboardButton(text="🛒 Savatcha", callback_data="show_cart")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


# Mahsulotlar uchun
def get_products_keyboard(products):
    buttons = []
    for p in products:
        buttons.append([
            InlineKeyboardButton(
                text=f"{p.name} - {p.price} so‘m",
                callback_data=f"prod_{p.id}"
            )
        ])
    buttons.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data="back_to_categories")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


# Savatcha va buyurtma tugmalari
def get_cart_keyboard(cart_items):
    buttons = []
    for item in cart_items:
        buttons.append([
            InlineKeyboardButton(text=f"➖", callback_data=f"dec_{item['product_id']}"),
            InlineKeyboardButton(text=f"{item['name']} x{item['quantity']}", callback_data="ignore"),
            InlineKeyboardButton(text=f"➕", callback_data=f"inc_{item['product_id']}")
        ])

    buttons.append([InlineKeyboardButton(text="✅ Buyurtma berish", callback_data="confirm_order")])
    buttons.append([InlineKeyboardButton(text="🗑 Savatchani tozalash", callback_data="clear_cart")])
    buttons.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data="back_to_menu")])

    return InlineKeyboardMarkup(inline_keyboard=buttons)
def get_phone_keyboard():
    """Telefon raqam so'rash tugmasi"""
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📱 Telefon raqamni yuborish", request_contact=True)]
        ],
        resize_keyboard=True,
        one_time_keyboard=True
    )
    return keyboard


def get_table_keyboard():
    """Stol raqamlarini tanlash inline keyboardi (1 dan 25 gacha)"""
    buttons = []
    # 5 ta ustunda joylashtiramiz
    row = []
    for i in range(1, 26):
        row.append(InlineKeyboardButton(text=str(i), callback_data=f"table_{i}"))
        if len(row) == 5:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_product_detail_keyboard(product_id, category_id):
    """Mahsulot tafsilotlari va savatchaga qo'shish tugmalari"""
    buttons = [
        [InlineKeyboardButton(text="📥 Savatchaga qo'shish", callback_data=f"add_to_cart_{product_id}")],
        [InlineKeyboardButton(text="⬅️ Orqaga", callback_data=f"cat_{category_id}")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_main_menu():
    """Asosiy menu"""
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📋 Menu"), KeyboardButton(text="🛒 Buyurtma berish")],
            [KeyboardButton(text="📊 Buyurtmalarim"), KeyboardButton(text="❌ Bekor qilish")]
        ],
        resize_keyboard=True
    )
    return keyboard