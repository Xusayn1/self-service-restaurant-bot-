# 🪑 Table Management - Quick Reference & Callback Flow

## 📱 Callback Data Structure

### Main Menu Callbacks
```
adm_table_manage       → Main table management menu
adm_table_list         → Show list of all tables
adm_table_add          → Start add table FSM
adm_back_main          → Return to admin main menu
```

### Table View & Action Callbacks
```
adm_table_view_{id}    → View specific table (table_id)
adm_table_busy_{id}    → Mark table as occupied (table_id)
adm_table_free_{id}    → Mark table as free (table_id)
adm_table_edit_{id}    → Start edit table FSM (table_id)
adm_table_delete_{id}  → Delete table (table_id)
```

---

## 🔄 Callback Flow Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│ ADMIN MAIN PANEL                                                │
│ 🛠 Stol boshqaruvi                                              │
└─────────────────────────────────────────────────────────────────┘
                          │
                          ▼
        ┌─────────────────────────────────────┐
        │ TABLE MANAGEMENT MENU                │
        │ adm_table_manage                     │
        │ ➕ Stol qo'shish                    │
        │ 📋 Stollar ro'yxati                │
        │ ⬅️ Bosh menyu                      │
        └─────────────────────────────────────┘
                    │          │
         ┌──────────┘          └──────────┐
         │                                 │
         ▼                                 ▼
┌──────────────────────┐    ┌──────────────────────────────┐
│ ADD TABLE            │    │ TABLE LIST                   │
│ adm_table_add        │    │ adm_table_list               │
│ (FSM State)          │    │ [Status | Table N]           │
│                      │    │ [Status | Table M]           │
│ User input:          │    │ [Status | Table K]           │
│ Table Number         │    │ ➕ Stol qo'shish            │
│ ✅ → Save DB         │    │ ⬅️ Orqaga                  │
│ ❌ → Error & Retry   │    └──────────────────────────────┘
└──────────────────────┘              │
         │                            │
         │                            ▼
         │              ┌──────────────────────────────┐
         │              │ TABLE DETAILS                │
         │              │ adm_table_view_{id}          │
         │              │                              │
         │              │ Status: [🟢 BO'SH / 🔴 BAND]│
         │              │                              │
         │              │ Actions:                     │
         │              │ - Band/Free toggle           │
         │              │ - Edit raqami                │
         │              │ - Delete                     │
         │              └──────────────────────────────┘
         │                    │         │         │
         │       ┌────────────┼────────┼────────┤
         │       │            │        │        │
         │       ▼            ▼        ▼        ▼
         │   [BUSY]        [FREE]   [EDIT]  [DELETE]
         │   toggle        toggle   FSM     action
         │       │            │        │        │
         └───────┴────────────┴────────┴────────┘
                             │
                             ▼
                  [Return to List/Menu]
```

---

## 📊 Database Query Operations

### Get All Tables (Sorted)
```python
# Handler: callback_table_list()
result = await session.execute(
    select(Table).order_by(Table.table_number.asc())
)
tables = result.scalars().all()
```

### Get Single Table
```python
# Handler: callback_table_view(), callback_table_busy(), etc.
table = await session.get(Table, table_id)
```

### Create Table
```python
# Handler: process_add_table()
new_table = Table(table_number=table_number, is_occupied=False)
session.add(new_table)
await session.commit()
```

### Update Table Status
```python
# Handler: callback_table_busy(), callback_table_free()
table.is_occupied = True  # or False
await session.commit()
```

### Delete Table
```python
# Handler: callback_table_delete()
await session.delete(table)
await session.commit()
```

---

## 🎮 FSM State Machine for Add/Edit Table

```
START
  │
  ├─ callback_table_add() 
  │   │ Set State: TableStates.add_table_number
  │   └─ Ask user: "📝 Stol raqamini kiriting..."
  │
  ├─ process_add_table() [Message Handler]
  │   │
  │   ├─ Validate: Is numeric? (1-1000)
  │   │   │
  │   │   ├─ ❌ Invalid → Error message, stay in state
  │   │   │
  │   │   └─ ✅ Valid → Check duplicate
  │   │       │
  │   │       ├─ ❌ Duplicate → Warning, clear state, return menu
  │   │       │
  │   │       └─ ✅ Unique → Save to DB
  │   │           │
  │   │           └─ Clear state
  │   │               │
  │   │               └─ Success message
  │   │                   │
  │   │                   └─ Buttons: [📋 List] [⬅️ Menu]
  │   │
  │   └─ Process complete
  │
  └─ END

SIMILAR FLOW FOR EDIT:
  callback_table_edit() → State: edit_table_number
  process_edit_table() → Validate → Check duplicate (excluding self)
```

---

## 🎨 Keyboard Templates

### Main Menu Keyboard
```
[➕ Stol qo'shish]
[📋 Stollar ro'yxati]
[⬅️ Bosh menyu]
```

### Table List Item (Dynamic Button)
```
[🟢 BO'SH | Stol 1] → adm_table_view_1
[🟢 BO'SH | Stol 2] → adm_table_view_2
[🔴 BAND | Stol 3] → adm_table_view_3
...
[➕ Yangi stol qo'shish] → adm_table_add
[⬅️ Orqaga] → adm_table_manage
```

### Table Details Keyboard (If Free)
```
[🔴 Band qilish (Busy)] → adm_table_busy_{id}
[✏️ Raqamini o'zgartirish] → adm_table_edit_{id}
[🗑 O'chirish] → adm_table_delete_{id}
[⬅️ Orqaga] → adm_table_list
```

### Table Details Keyboard (If Occupied)
```
[🟢 Bo'sh qilish (Free)] → adm_table_free_{id}
[✏️ Raqamini o'zgartirish] → adm_table_edit_{id}
[🗑 O'chirish] → adm_table_delete_{id}
[⬅️ Orqaga] → adm_table_list
```

---

## 🔧 Status Values

```
Table.is_occupied = False  →  Status: ⬜ Bo'sh (Free)      →  Button: 🔴 Band qilish
Table.is_occupied = True   →  Status: ✅ Band (Occupied)  →  Button: 🟢 Bo'sh qilish
```

---

## 📤 Message Operations

### edit_message_text() Usage
Used when:
- Changing table status
- Returning to list after action
- Refreshing list after delete

```python
await callback.message.edit_text(
    "🪑 *Barcha stollar:*\n\n🟢 BO'SH - Erkin | 🔴 BAND - Egallangan",
    parse_mode="Markdown",
    reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
)
```

### show_alert=True Usage
Used for:
- Success confirmations: "✅ Stol #5 band qilindi!"
- Error alerts: "Stol topilmadi!"
- Info popups

```python
await callback.answer("✅ Stol #5 band qilindi!", show_alert=True)
```

### answer() Usage (Toast)
Used for:
- Quick acknowledgments
- Background notifications

```python
await callback.answer()  # Silent acknowledge
await callback.answer("Status updated!", show_alert=False)  # Toast
```

---

## ⚡ Performance Optimizations

### Session Usage
```python
# ✅ CORRECT - Fresh session per operation
async with async_session() as session:
    table = await session.get(Table, table_id)
    # ...
    await session.commit()

# ❌ WRONG - Session reuse can cause issues
session = async_session()
# ...
# (no proper cleanup)
```

### Query Optimization
```python
# All tables at once, not in loop
tables = (await session.execute(
    select(Table).order_by(Table.table_number.asc())
)).scalars().all()

# Then iterate for display
for table in tables:
    # Build buttons
```

---

## 🐛 Common Issues & Solutions

### Issue: State not clearing after add
**Solution:** Ensure `await state.clear()` is called in handler

### Issue: Duplicate tables allowed
**Solution:** Check validation logic with `.where(Table.table_number == table_number)`

### Issue: Message not updating
**Solution:** Use `edit_message_text()` instead of `send_message()`

### Issue: Callback data parsing fails
**Solution:** Ensure callback_data format matches split logic:
```python
table_id = int(callback.data.split("_")[3])  # adm_table_view_5 → 5
```

### Issue: Session errors
**Solution:** Use `async with async_session() as session:` pattern

---

## 📋 File Structure

```
bot/
├── handlers/
│   ├── admin.py              # Entry point: 🛠 Admin panel
│   ├── client.py             # Customer functions
│   ├── common.py             # Shared handlers
│   └── table_crud.py         # ✅ Table management module
│
├── main.py                   # Router registration
│
database/
├── models.py                 # Table model definition
├── crud.py                   # Database helpers
└── database.py               # Session factory

config.py                      # Config (TOKEN, ADMIN_IDS, etc.)
```

---

## 🚀 Deployment Checklist

- [ ] All table_crud.py handlers tested
- [ ] Database migrations run (tables created)
- [ ] Admin access verified (ADMIN_IDS in config)
- [ ] FSM states isolated (no conflicts)
- [ ] Session management proper
- [ ] Error messages user-friendly
- [ ] Status indicators consistent
- [ ] Callback data formats correct
- [ ] Message refresh working
- [ ] No broken references to deleted tables

