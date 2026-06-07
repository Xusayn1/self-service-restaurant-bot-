from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from .models import User, Table, Order, Product, Category, OrderStatus
from datetime import datetime

# ===================== USER =====================
async def get_user(session: AsyncSession, telegram_id: int):
    result = await session.execute(
        select(User).where(User.telegram_id == telegram_id)
    )
    return result.scalar_one_or_none()


async def create_user(session: AsyncSession, telegram_id: int, full_name: str,
                     phone_number: str = None, username: str = None, table_number: int = None):
    user = await get_user(session, telegram_id)
    if user:
        if table_number:
            user.table_number = table_number
            await occupy_table(session, table_number, user.id)
            await session.commit()
        return user

    new_user = User(
        telegram_id=telegram_id,
        full_name=full_name,
        phone_number=phone_number,
        username=username,
        table_number=table_number,
    )
    session.add(new_user)
    await session.commit()
    await session.refresh(new_user)

    # Stolni band qilish
    if table_number:
        await occupy_table(session, table_number, new_user.id)

    return new_user


# ===================== TABLE =====================
async def create_tables(session: AsyncSession):
    """25 ta stol yaratish (bir marta ishlatiladi)"""
    for i in range(1, 26):
        existing = await session.execute(select(Table).where(Table.table_number == i))
        if not existing.scalar_one_or_none():
            table = Table(table_number=i)
            session.add(table)
    await session.commit()
    print("✅ 25 ta stol yaratildi!")


async def get_table(session: AsyncSession, table_number: int):
    result = await session.execute(
        select(Table).where(Table.table_number == table_number)
    )
    return result.scalar_one_or_none()


async def occupy_table(session: AsyncSession, table_number: int, user_id: int):
    table = await get_table(session, table_number)
    if table:
        table.is_occupied = True
        # current_order_id ni keyinroq yangilaymiz
        await session.commit()


# ===================== PRODUCT & MENU =====================
async def get_categories(session: AsyncSession):
    result = await session.execute(select(Category).where(Category.is_active == True))
    return result.scalars().all()


async def get_products_by_category(session: AsyncSession, category_id: int):
    result = await session.execute(
        select(Product).where(Product.category_id == category_id, Product.is_available == True)
    )
    return result.scalars().all()


async def get_product(session: AsyncSession, product_id: int):
    result = await session.execute(select(Product).where(Product.id == product_id))
    return result.scalar_one_or_none()


# ===================== ORDER =====================
async def create_order(session: AsyncSession, user_id: int, table_id: int, notes: str = None):
    order = Order(
        user_id=user_id,
        table_id=table_id,
        status=OrderStatus.PENDING.value,
        notes=notes
    )
    session.add(order)
    await session.commit()
    await session.refresh(order)
    return order


async def get_user_orders(session: AsyncSession, telegram_id: int):
    result = await session.execute(
        select(Order).where(Order.user_id == telegram_id).order_by(Order.created_at.desc())
    )
    return result.scalars().all()


async def update_order_status(session: AsyncSession, order_id: int, new_status: OrderStatus):
    await session.execute(
        update(Order)
        .where(Order.id == order_id)
        .values(status=new_status.value, updated_at=datetime.utcnow())
    )
    await session.commit()


async def process_payment_and_free_table(session: AsyncSession, order_id: int):
    """Process payment: mark order as SERVED and free the table"""
    order = await session.get(Order, order_id)
    if not order:
        return False
    
    # Mark order as served
    order.status = OrderStatus.SERVED.value
    order.updated_at = datetime.utcnow()
    
    # Free the table
    if order.table_id:
        table = await session.get(Table, order.table_id)
        if table:
            table.is_occupied = False
            table.current_order_id = None
    
    await session.commit()
    return True


async def free_table(session: AsyncSession, table_id: int):
    """Manually free a table"""
    table = await session.get(Table, table_id)
    if table:
        table.is_occupied = False
        table.current_order_id = None
        await session.commit()
        return True
    return False


async def occupy_table_manual(session: AsyncSession, table_id: int):
    """Manually occupy a table"""
    table = await session.get(Table, table_id)
    if table:
        table.is_occupied = True
        await session.commit()
        return True
    return False


async def seed_data(session: AsyncSession):
    """Seed initial categories and products for restaurant menu if empty"""
    # Check if categories already exist
    categories_exist = await session.execute(select(Category))
    if categories_exist.first():
        return

    # Create Categories
    cats = [
        Category(name="🍔 Fast Food", description="Burgerlar, pitsalar va boshqa tez tayyor bo'ladigan taomlar"),
        Category(name="🍲 Milliy Taomlar", description="Osh, sho'rva va boshqa milliy lazzatlar"),
        Category(name="🍹 Ichimliklar", description="Issiq va sovuq ichimliklar, sharbatlar"),
        Category(name="🍰 Shirinliklar", description="Mazzali tortlar va desertlar")
    ]
    session.add_all(cats)
    await session.commit()

    # Refresh categories to get IDs
    for cat in cats:
        await session.refresh(cat)

    # Create Products
    products = [
        # Fast Food
        Product(
            name="Cheeseburger",
            description="Mol go'shti kotleti, pishloq, bodring va maxsus sous",
            price=25000.0,
            category_id=cats[0].id,
            image_url="https://images.unsplash.com/photo-1568901346375-23c9450c58cd?w=400"
        ),
        Product(
            name="Pepperoni Pizza",
            description="Pepperoni kolbasasi, motsarella pishlog'i va tomat sousi",
            price=65000.0,
            category_id=cats[0].id,
            image_url="https://images.unsplash.com/photo-1628840042765-356cda07504e?w=400"
        ),
        Product(
            name="Kartoshka Fri",
            description="Qarsillaydigan kartoshka fri",
            price=12000.0,
            category_id=cats[0].id,
            image_url="https://images.unsplash.com/photo-1573080496219-bb080dd4f877?w=400"
        ),

        # Milliy Taomlar
        Product(
            name="To'y Oshi",
            description="Toshkentcha maxsus osh, go'sht va qazi bilan",
            price=35000.0,
            category_id=cats[1].id,
            image_url="https://images.unsplash.com/photo-1633945274405-b6c8069047b0?w=400"
        ),
        Product(
            name="Qozon Kabob",
            description="Yumshoq qo'y go'shti va qovurilgan kartoshka",
            price=45000.0,
            category_id=cats[1].id,
            image_url="https://images.unsplash.com/photo-1603048588665-791ca8aea617?w=400"
        ),

        # Ichimliklar
        Product(
            name="Coca-Cola 0.5L",
            description="Salqin Coca-Cola",
            price=8000.0,
            category_id=cats[2].id,
            image_url="https://images.unsplash.com/photo-1622483767028-3f66f32aef97?w=400"
        ),
        Product(
            name="Ko'k Choy",
            description="Limonli issiq ko'k choy",
            price=5000.0,
            category_id=cats[2].id,
            image_url="https://images.unsplash.com/photo-1576092768241-dec231879fc3?w=400"
        ),

        # Shirinliklar
        Product(
            name="Medovik",
            description="Asalli klassik medovik torti",
            price=18000.0,
            category_id=cats[3].id,
            image_url="https://images.unsplash.com/photo-1606313564200-e75d5e30476c?w=400"
        ),
        Product(
            name="Muzqaymoq",
            description="Shokoladli va vanilli muzqaymoq",
            price=12000.0,
            category_id=cats[3].id,
            image_url="https://images.unsplash.com/photo-1501443762994-82bd5dace89a?w=400"
        )
    ]
    session.add_all(products)
    await session.commit()
    print("✅ Seed categories and products successfully!")