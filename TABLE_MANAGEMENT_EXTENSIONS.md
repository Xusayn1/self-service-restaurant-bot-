# 🪑 Table Management - Integration Examples & Extension Guide

## 🔌 How Table Management Integrates with Your Bot

### 1. Router Registration (Already Done ✅)

**File:** `bot/main.py`

```python
# ✅ ALREADY INTEGRATED
from handlers.table_crud import router as table_crud_router

dp = Dispatcher(storage=storage)
dp.include_router(client_router)
dp.include_router(admin_router)
dp.include_router(table_crud_router)      # ← Table management router
dp.include_router(common_router)
```

**Why this matters:**
- Registers all table handlers with dispatcher
- Ensures callbacks like `adm_table_list` are recognized
- No conflicts because each router handles specific patterns

---

### 2. Admin Panel Integration (Already Done ✅)

**File:** `bot/handlers/admin.py`

```python
def get_admin_main_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📋 Faol buyurtmalar", callback_data="adm_orders_list")],
            [InlineKeyboardButton(text="🍽 Menyu boshqaruvi", callback_data="adm_menu_manage")],
            [InlineKeyboardButton(text="📦 Xomashyo ombori", callback_data="adm_stock_manage")],
            [InlineKeyboardButton(text="🪑 Stol boshqaruvi", callback_data="adm_table_manage")],  # ← Entry point
            [InlineKeyboardButton(text="❌ Yopish", callback_data="adm_close_panel")],
        ]
    )
```

**Access Flow:**
```
/admin command
  ↓
cmd_admin() in admin.py
  ↓
get_admin_main_keyboard()
  ↓
User clicks "🪑 Stol boshqaruvi"
  ↓
callback_table_manage() in table_crud.py
  ↓
Table management menu
```

---

### 3. Database Integration (Already Done ✅)

**File:** `database/models.py`

```python
class Table(Base):
    __tablename__ = "tables"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    table_number = Column(Integer, unique=True, nullable=False)
    qr_code = Column(String(255), unique=True, nullable=True)
    is_occupied = Column(Boolean, default=False)
    current_order_id = Column(Integer, ForeignKey("orders.id"), nullable=True)
    
    current_order = relationship("Order", foreign_keys=[current_order_id], post_update=True)
```

**Session Usage in table_crud.py:**
```python
from database.database import async_session
from database.models import Table

async with async_session() as session:
    tables = (await session.execute(
        select(Table).order_by(Table.table_number.asc())
    )).scalars().all()
```

---

## 🎯 Real-World Usage Scenarios

### Scenario 1: Customer Sits at Table
**Who:** Waiter/Admin
**Action:** Band a table
**Flow:**
```
1. Admin: 🛠 Admin → 🪑 Stol boshqaruvi → 📋 Stollar ro'yxati
2. Sees: "🟢 BO'SH | Stol 5"
3. Clicks: "🟢 BO'SH | Stol 5"
4. Sees: Table #5 details with "🔴 Band qilish" button
5. Clicks: "🔴 Band qilish"
6. Result:
   - Database: Table.is_occupied = True
   - Display: "✅ Band (Egallangan)" + "🟢 Bo'sh qilish" button
   - Notification: "✅ Stol #5 band qilindi!"
```

### Scenario 2: Customer Finishes & Leaves
**Who:** Admin (or automatic when payment marked)
**Action:** Free a table
**Flow:**
```
1. Admin: 🛠 Admin → 🪑 Stol boshqaruvi → 📋 Stollar ro'yxati
2. Sees: "🔴 BAND | Stol 5"
3. Clicks: "🔴 BAND | Stol 5"
4. Sees: Table #5 details with "🟢 Bo'sh qilish" button
5. Clicks: "🟢 Bo'sh qilish"
6. Result:
   - Database: Table.is_occupied = False, current_order_id = NULL
   - Display: "⬜ Bo'sh (Free)" + "🔴 Band qilish" button
   - Notification: "✅ Stol #5 bo'sh qilindi!"
```

### Scenario 3: Add New Table During Restaurant Expansion
**Who:** Admin/Owner
**Action:** Add table
**Flow:**
```
1. Admin: 🛠 Admin → 🪑 Stol boshqaruvi → ➕ Stol qo'shish
2. Bot: "📝 Stol raqamini kiriting. Masalan: 1, 5, 10"
3. Admin types: "26"
4. Validation:
   - Is numeric? ✅
   - In range 1-1000? ✅
   - Unique? ✅
5. Result:
   - Database: New row inserted (26, false, NULL)
   - Notification: "✅ Stol #26 qo'shildi!"
   - Menu: [📋 Stollar ro'yxati] [⬅️ Bosh menyu]
```

---

## 🔧 How to Extend: Common Modifications

### Extension 1: Add Table Capacity (Seats)

**Step 1: Update Model**
```python
# database/models.py
class Table(Base):
    __tablename__ = "tables"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    table_number = Column(Integer, unique=True, nullable=False)
    capacity = Column(Integer, default=4)  # ← NEW: Number of seats
    qr_code = Column(String(255), unique=True, nullable=True)
    is_occupied = Column(Boolean, default=False)
    current_order_id = Column(Integer, ForeignKey("orders.id"), nullable=True)
```

**Step 2: Update Add Table FSM (Add 2nd State)**
```python
# bot/handlers/table_crud.py
class TableStates(StatesGroup):
    add_table_number = State()
    add_table_capacity = State()  # ← NEW STATE
    edit_table_number = State()


@router.message(TableStates.add_table_number)
async def process_add_table(message: Message, state: FSMContext):
    """Process table number"""
    try:
        table_number = int(message.text.strip())
        # ... validation ...
    except ValueError:
        await message.answer("❌ Raqam kiriting.")
        return

    # Validation passed
    await state.update_data(table_number=table_number)
    await state.set_state(TableStates.add_table_capacity)  # ← NEXT STATE
    await message.answer("🪑 Stol sig'imi (o'rinlar soni) kiriting.\nMasalan: 2, 4, 6, 8")


@router.message(TableStates.add_table_capacity)  # ← NEW HANDLER
async def process_add_table_capacity(message: Message, state: FSMContext):
    """Process table capacity"""
    try:
        capacity = int(message.text.strip())
        if capacity < 1 or capacity > 100:
            await message.answer("❌ Sig'im 1 dan 100 gacha bo'lishi kerak.")
            return
    except ValueError:
        await message.answer("❌ Raqam kiriting. Masalan: 4")
        return

    # Get saved data
    data = await state.get_data()
    table_number = data.get("table_number")

    async with async_session() as session:
        new_table = Table(
            table_number=table_number,
            capacity=capacity,  # ← SAVE CAPACITY
            is_occupied=False
        )
        session.add(new_table)
        await session.commit()

    await state.clear()
    await message.answer(
        f"✅ Stol #{table_number} ({capacity} o'rin) qo'shildi!",
        # ... rest of message
    )
```

**Step 3: Update Display**
```python
# Show capacity in list
status = "🔴 BAND" if table.is_occupied else "🟢 BO'SH"
buttons.append([
    InlineKeyboardButton(
        text=f"{status} | Stol {table.table_number} ({table.capacity} o'rin)",
        callback_data=f"adm_table_view_{table.id}",
    )
])

# Show capacity in details
text = (
    f"🪑 *Stol #{table.table_number}*\n\n"
    f"Sig'im: *{table.capacity} o'rin*\n"
    f"Holati: *{status_text}*\n"
    f"ID: {table.id}"
)
```

---

### Extension 2: Add Table Zones/Sections

**Step 1: Update Model**
```python
# database/models.py
class TableZone(Base):
    __tablename__ = "table_zones"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), nullable=False)  # "Hall 1", "Terrace", etc.
    description = Column(Text, nullable=True)
    
    tables = relationship("Table", back_populates="zone")


class Table(Base):
    __tablename__ = "tables"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    table_number = Column(Integer, nullable=False)
    zone_id = Column(Integer, ForeignKey("table_zones.id"), nullable=True)  # ← NEW
    qr_code = Column(String(255), unique=True, nullable=True)
    is_occupied = Column(Boolean, default=False)
    current_order_id = Column(Integer, ForeignKey("orders.id"), nullable=True)
    
    zone = relationship("TableZone", back_populates="tables")  # ← NEW
```

**Step 2: Add Zone Selection in Add Table**
```python
@router.callback_query(F.data == "adm_table_add")
async def callback_table_add(callback: CallbackQuery, state: FSMContext):
    """Ask user to select zone first"""
    async with async_session() as session:
        zones = (await session.execute(
            select(TableZone)
        )).scalars().all()
    
    if not zones:
        await callback.answer("Zonalar mavjud emas!", show_alert=True)
        return
    
    buttons = []
    for zone in zones:
        buttons.append([InlineKeyboardButton(text=zone.name, callback_data=f"select_zone_{zone.id}")])
    
    await callback.message.edit_text(
        "Zonani tanlang:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
    )
```

**Step 3: Display Tables by Zone**
```python
@router.callback_query(F.data == "adm_table_list")
async def callback_table_list(callback: CallbackQuery):
    async with async_session() as session:
        zones = (await session.execute(select(TableZone))).scalars().all()
        
        text = "🪑 *Barcha stollar:*\n\n"
        buttons = []
        
        for zone in zones:
            tables = (await session.execute(
                select(Table).where(Table.zone_id == zone.id).order_by(Table.table_number.asc())
            )).scalars().all()
            
            text += f"**{zone.name}:**\n"
            for table in tables:
                status = "🔴 BAND" if table.is_occupied else "🟢 BO'SH"
                buttons.append([
                    InlineKeyboardButton(
                        text=f"{status} | Stol {table.table_number}",
                        callback_data=f"adm_table_view_{table.id}",
                    )
                ])
            text += "\n"
```

---

### Extension 3: Automatic Table Freeing on Payment

**Location:** `bot/handlers/admin.py` (in order status change)

```python
from database.crud import process_payment_and_free_table

@router.callback_query(F.data.startswith("adm_status_"))
async def callback_adm_status(callback: CallbackQuery):
    # ... existing code ...
    
    if new_status == OrderStatus.SERVED.value:
        # Auto-free table when order marked as SERVED
        success = await process_payment_and_free_table(session, order_id)
        if success:
            await callback.answer("✅ Buyurtma yopildi! 🟢 Stol bo'sh qilindi!", show_alert=True)
```

**Helper function (Already in database/crud.py):**
```python
async def process_payment_and_free_table(session: AsyncSession, order_id: int):
    """Process payment: mark order as SERVED and free the table"""
    order = await session.get(Order, order_id)
    if not order:
        return False
    
    order.status = OrderStatus.SERVED.value
    order.updated_at = datetime.utcnow()
    
    if order.table_id:
        table = await session.get(Table, order.table_id)
        if table:
            table.is_occupied = False
            table.current_order_id = None
    
    await session.commit()
    return True
```

---

## 🔐 Security Considerations

### 1. Admin Access Control
```python
from config import ADMIN_IDS

@router.callback_query(F.data == "adm_table_manage")
async def callback_table_manage(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Ruxsat berilmagan!", show_alert=True)
        return
    
    # ... rest of handler
```

### 2. Input Validation
```python
# Always validate user input
try:
    table_number = int(message.text.strip())
    if table_number < 1 or table_number > 1000:
        await message.answer("❌ Raqam 1 dan 1000 gacha bo'lishi kerak.")
        return
except ValueError:
    await message.answer("❌ Raqam kiriting.")
    return
```

### 3. Prevent SQL Injection
```python
# ✅ SAFE - Using SQLAlchemy ORM
table = await session.get(Table, table_id)

# ❌ UNSAFE - Raw SQL (never do this!)
result = await session.execute(f"SELECT * FROM tables WHERE id = {table_id}")
```

---

## 📈 Performance Tips

### 1. Batch Fetch Tables
```python
# ✅ GOOD - Fetch all at once
tables = (await session.execute(
    select(Table).order_by(Table.table_number.asc())
)).scalars().all()

for table in tables:
    # Build buttons from loaded data
    pass
```

### 2. Index on Common Queries
```python
# In models.py
class Table(Base):
    __tablename__ = "tables"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    table_number = Column(Integer, unique=True, nullable=False, index=True)  # ← INDEX
    is_occupied = Column(Boolean, default=False, index=True)  # ← INDEX for filtering
```

### 3. Use Lazy Loading Wisely
```python
# ✅ For eager loading of relationships
current_order = relationship("Order", lazy="selectin")

# Prevents N+1 queries in loops
for table in tables:
    print(table.current_order)  # No extra query
```

---

## 🐛 Debugging & Testing

### Test Add Table with Invalid Input
```
Admin: "abc"
Bot:   "❌ Raqam kiriting. Masalan: 5"
State: Still in add_table_number

Admin: "1001"
Bot:   "❌ Raqam 1 dan 1000 gacha bo'lishi kerak."
State: Still in add_table_number

Admin: "5" (already exists)
Bot:   "⚠️ Stol 5 allaqachon mavjud!"
State: Cleared, return menu
```

### Test Table Status Toggle
```
1. View free table: Button is "🔴 Band qilish"
2. Click "🔴 Band qilish": Table becomes occupied
3. Reload table view: Button is now "🟢 Bo'sh qilish"
4. Click "🟢 Bo'sh qilish": Table becomes free
5. Reload table view: Button is back to "🔴 Band qilish"
```

### Database Verification
```python
# Check table in database
async with async_session() as session:
    table = await session.get(Table, 5)
    print(f"Table 5: is_occupied={table.is_occupied}")
```

---

## 📚 File Reference

| File | Purpose |
|------|---------|
| `bot/handlers/table_crud.py` | All table management handlers |
| `database/models.py` | Table & TableZone models |
| `database/crud.py` | CRUD helper functions |
| `bot/handlers/admin.py` | Admin panel entry point |
| `bot/main.py` | Router registration |
| `STOLLAR_BOSHQARUVI_GUIDE.md` | Comprehensive documentation |
| `TABLE_MANAGEMENT_QUICK_REFERENCE.md` | Quick lookup reference |

---

## 🚀 Next Steps

1. **Test the current implementation** with all scenarios
2. **Monitor performance** with multiple concurrent admin users
3. **Gather feedback** from restaurant staff
4. **Implement extensions** based on actual needs (capacity, zones, etc.)
5. **Add metrics/analytics** for table usage patterns

Your table management system is **production-ready**! ✅

