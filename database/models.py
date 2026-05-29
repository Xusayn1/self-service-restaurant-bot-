from sqlalchemy import Column, Integer, String, Float, Boolean, ForeignKey, Text, DateTime, Enum, BigInteger
from sqlalchemy.orm import relationship, declarative_base
from sqlalchemy.sql import func
import enum
from datetime import datetime

Base = declarative_base()

# ===================== ENUMS =====================
class OrderStatus(str, enum.Enum):
    PENDING = "pending"      # yangi buyurtma
    COOKING = "cooking"      # oshxonada tayyorlanmoqda
    READY = "ready"          # tayyor
    SERVED = "served"        # yetkazilgan
    CANCELLED = "cancelled"  # bekor qilingan

class UserRole(str, enum.Enum):
    CLIENT = "client"
    WAITER = "waiter"
    ADMIN = "admin"
    KITCHEN = "kitchen"

# ===================== MODELS =====================

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    telegram_id = Column(BigInteger, unique=True, nullable=False, index=True)
    username = Column(String(100), nullable=True)
    full_name = Column(String(150), nullable=False)
    phone_number = Column(String(20), nullable=True)
    role = Column(String(20), default=UserRole.CLIENT.value)
    table_number = Column(Integer, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    last_active = Column(DateTime, server_default=func.now(), onupdate=func.now())

    # Relationships
    orders = relationship("Order", back_populates="user", lazy="selectin")


class Table(Base):
    __tablename__ = "tables"

    id = Column(Integer, primary_key=True, autoincrement=True)
    table_number = Column(Integer, unique=True, nullable=False)  # 1 dan 25 gacha
    qr_code = Column(String(255), unique=True, nullable=True)    # QR kod fayl yo'li yoki base64
    is_occupied = Column(Boolean, default=False)
    current_order_id = Column(Integer, ForeignKey("orders.id"), nullable=True)

    # Relationship
    current_order = relationship("Order", foreign_keys=[current_order_id], post_update=True)


class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False, unique=True)
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())

    products = relationship("Product", back_populates="category", lazy="selectin")


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(150), nullable=False)
    description = Column(Text, nullable=True)
    price = Column(Float, nullable=False)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=False)
    image_url = Column(String(255), nullable=True)          # rasm yo'li
    is_available = Column(Boolean, default=True)
    stock_quantity = Column(Integer, default=100)           # legacy: tayyor mahsulot sanog'i
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    category = relationship("Category", back_populates="products")


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    table_id = Column(Integer, ForeignKey("tables.id"), nullable=False)
    status = Column(String(20), default=OrderStatus.PENDING.value)
    total_amount = Column(Float, default=0.0)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    notes = Column(Text, nullable=True)  # qo'shimcha izoh

    user = relationship("User", back_populates="orders", lazy="selectin")
    table = relationship("Table", foreign_keys=[table_id], lazy="selectin")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan", lazy="selectin")


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    quantity = Column(Integer, nullable=False, default=1)
    price_at_order = Column(Float, nullable=False)  # buyurtma bergan paytdagi narx
    notes = Column(Text, nullable=True)

    order = relationship("Order", back_populates="items")
    product = relationship("Product", lazy="selectin")


class Ingredient(Base):
    __tablename__ = "ingredients"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(150), nullable=False, unique=True)
    quantity = Column(Float, default=0.0, nullable=False)
    unit = Column(String(20), default="kg", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    history = relationship("IngredientHistory", back_populates="ingredient", cascade="all, delete-orphan", lazy="selectin")


# ===================== Admin / Kitchen Log (ixtiyoriy) =====================
class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    action = Column(String(100), nullable=False)   # "order_created", "status_changed" va h.k.
    details = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())


# ===================== Stock History (Zaxira tarixi) =====================
class StockHistory(Base):
    __tablename__ = "stock_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    old_quantity = Column(Integer, nullable=False)
    new_quantity = Column(Integer, nullable=False)
    change_reason = Column(String(100), nullable=True)  # "manual_edit", "order_checkout", etc.
    created_at = Column(DateTime, server_default=func.now())

    product = relationship("Product", lazy="selectin")


class IngredientHistory(Base):
    __tablename__ = "ingredient_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ingredient_id = Column(Integer, ForeignKey("ingredients.id"), nullable=False)
    old_quantity = Column(Float, nullable=False)
    new_quantity = Column(Float, nullable=False)
    change_reason = Column(String(100), nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    ingredient = relationship("Ingredient", back_populates="history")
