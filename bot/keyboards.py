from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton


def get_categories_keyboard(categories):
    buttons = []
    for cat in categories:
        buttons.append([InlineKeyboardButton(text=cat.name, callback_data=f"cat_{cat.id}")])
    buttons.append([InlineKeyboardButton(text="🛒 Savatcha", callback_data="show_cart")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_products_keyboard(products, cart=None):
    cart = cart or {}
    buttons = []
    for product in products:
        quantity = cart.get(str(product.id), 0)
        buttons.append([
            InlineKeyboardButton(text="➖", callback_data=f"menu_dec_{product.id}_{product.category_id}"),
            InlineKeyboardButton(
                text=f"{product.name} • {quantity} ta",
                callback_data=f"prod_{product.id}"
            ),
            InlineKeyboardButton(text="➕", callback_data=f"menu_inc_{product.id}_{product.category_id}")
        ])

    cart_count = sum(cart.values())
    buttons.append([InlineKeyboardButton(text=f"🛒 Savatcha ({cart_count})", callback_data="show_cart")])
    buttons.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data="back_to_categories")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_cart_keyboard(cart_items):
    buttons = []
    for item in cart_items:
        buttons.append([
            InlineKeyboardButton(text="➖", callback_data=f"dec_{item['product_id']}"),
            InlineKeyboardButton(text=f"{item['name']} x{item['quantity']}", callback_data="ignore"),
            InlineKeyboardButton(text="➕", callback_data=f"inc_{item['product_id']}")
        ])

    buttons.append([InlineKeyboardButton(text="✅ Buyurtma berish", callback_data="confirm_order")])
    buttons.append([InlineKeyboardButton(text="🗑 Savatchani tozalash", callback_data="clear_cart")])
    buttons.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data="back_to_menu")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_phone_keyboard():
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📱 Telefon raqamni yuborish", request_contact=True)]
        ],
        resize_keyboard=True,
        one_time_keyboard=True
    )
    return keyboard


def get_table_keyboard(include_back: bool = False, back_callback: str = "back_to_settings", occupied_table_numbers=None):
    occupied_table_numbers = occupied_table_numbers or set()
    buttons = []
    row = []
    for table_number in range(1, 26):
        text = f"🔴 {table_number}" if table_number in occupied_table_numbers else str(table_number)
        row.append(InlineKeyboardButton(text=text, callback_data=f"table_{table_number}"))
        if len(row) == 5:
            buttons.append(row)
            row = []

    if row:
        buttons.append(row)

    if include_back:
        buttons.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data=back_callback)])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_product_detail_keyboard(product_id, category_id, quantity=0):
    buttons = [
        [
            InlineKeyboardButton(text="➖", callback_data=f"detail_dec_{product_id}"),
            InlineKeyboardButton(text=f"Savatda: {quantity} ta", callback_data="ignore"),
            InlineKeyboardButton(text="➕", callback_data=f"detail_inc_{product_id}")
        ],
        [InlineKeyboardButton(text="🛒 Savatchani ko'rish", callback_data="show_cart")],
        [InlineKeyboardButton(text="⬅️ Orqaga", callback_data=f"cat_{category_id}")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_main_menu():
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📋 Menu"), KeyboardButton(text="🛒 Savatcha")],
            [KeyboardButton(text="📊 Buyurtmalarim"), KeyboardButton(text="⚙️ Sozlamalar")],
            [KeyboardButton(text="❓ Yordam"), KeyboardButton(text="📞 Support")],
            [KeyboardButton(text="🔓 Logout")]
        ],
        resize_keyboard=True
    )
    return keyboard


def get_admin_reply_menu():
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🛠 Admin panel")],
            [KeyboardButton(text="❓ Yordam"), KeyboardButton(text="📞 Support")],
            [KeyboardButton(text="🔓 Logout")]
        ],
        resize_keyboard=True
    )
    return keyboard


def get_role_keyboard():
    buttons = [
        [InlineKeyboardButton(text="👤 Mijoz", callback_data="choose_role_client")],
        [InlineKeyboardButton(text="🛠 Admin", callback_data="choose_role_admin")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_settings_menu():
    buttons = [
        [InlineKeyboardButton(text="👤 Shaxsiy Ma'lumot", callback_data="settings_profile")],
        [InlineKeyboardButton(text="📍 Stol Raqamini O'zgartirish", callback_data="settings_table")],
        [InlineKeyboardButton(text="🔔 Bildirishnomalar", callback_data="settings_notifications")],
        [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="back_to_main")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_profile_settings_menu():
    buttons = [
        [InlineKeyboardButton(text="✏️ Ism va familiyani o'zgartirish", callback_data="settings_edit_name")],
        [InlineKeyboardButton(text="📱 Telefon raqamini o'zgartirish", callback_data="settings_edit_phone")],
        [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="back_to_settings")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_support_keyboard(chat_link: str | None):
    if not chat_link:
        return None

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💬 Admin bilan bog'lanish", url=chat_link)]
        ]
    )
