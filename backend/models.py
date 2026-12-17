from datetime import datetime
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from backend.database import Base


class Branch(Base):
    __tablename__ = "branches"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(160), unique=True, nullable=False)
    address = Column(String(255), default="")
    phone = Column(String(40), default="")
    tax_number = Column(String(80), default="")
    created_at = Column(DateTime, default=datetime.utcnow)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, index=True, nullable=False)
    full_name = Column(String(120), nullable=False)
    password_hash = Column(String(128), nullable=False)
    role = Column(String(24), nullable=False, default="cashier")  # admin / manager / cashier
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    branch = relationship("Branch")


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    sku = Column(String(64), unique=True, index=True, nullable=False)
    barcode = Column(String(64), unique=True, index=True, nullable=False)
    name = Column(String(180), index=True, nullable=False)
    urdu_name = Column(String(180), default="")
    alias_names = Column(String(255), default="")
    category = Column(String(80), index=True, default="Jari Booti (Herbs)")
    item_type = Column(String(32), default="loose_weight")  # loose_weight/packed_unit/liquid_ml/tola_precious
    unit = Column(String(24), default="kg")  # kg/g/tola/ml/liter/bottle/pack/piece
    base_unit_factor = Column(Float, default=1000.0)  # e.g. 1000g per kg, 11.664g per tola, 1 for packed
    rack_location = Column(String(64), default="")
    brand_or_origin = Column(String(120), default="")
    batch_no = Column(String(64), default="")
    expiry_date = Column(String(20), default="")  # YYYY-MM-DD
    cost_price = Column(Float, default=0.0)
    sale_price = Column(Float, default=0.0)
    tax_rate = Column(Float, default=0.0)
    stock_qty = Column(Float, default=0.0)
    low_stock_alert = Column(Float, default=1.0)
    is_active = Column(Boolean, default=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class BranchStock(Base):
    __tablename__ = "branch_stocks"
    __table_args__ = (UniqueConstraint("branch_id", "product_id", name="uq_branch_product"),)

    id = Column(Integer, primary_key=True, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False, index=True)
    stock_qty = Column(Float, default=0.0)

    branch = relationship("Branch")
    product = relationship("Product")


class StockTransfer(Base):
    __tablename__ = "stock_transfers"

    id = Column(Integer, primary_key=True, index=True)
    transfer_no = Column(String(64), unique=True, index=True, nullable=False)
    from_branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    to_branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    product_name = Column(String(180), nullable=False)
    qty = Column(Float, nullable=False)
    unit = Column(String(24), default="kg")
    transferred_by = Column(String(120), nullable=False)
    note = Column(String(255), default="")
    created_at = Column(DateTime, default=datetime.utcnow)

    from_branch = relationship("Branch", foreign_keys=[from_branch_id])
    to_branch = relationship("Branch", foreign_keys=[to_branch_id])


class NuskhaTemplate(Base):
    __tablename__ = "nuskha_templates"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(40), unique=True, index=True, nullable=False)
    name = Column(String(180), nullable=False)
    urdu_name = Column(String(180), default="")
    category = Column(String(40), default="Safuf")  # Safuf/Majoon/Kahwa/Oil_Mix/Custom
    default_mixing_fee = Column(Float, default=0.0)
    instructions = Column(Text, default="")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    items = relationship("NuskhaItem", back_populates="nuskha", cascade="all, delete-orphan")


class NuskhaItem(Base):
    __tablename__ = "nuskha_items"

    id = Column(Integer, primary_key=True, index=True)
    nuskha_id = Column(Integer, ForeignKey("nuskha_templates.id"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    product_name = Column(String(180), nullable=False)
    qty_in_product_unit = Column(Float, nullable=False)
    display_weight_label = Column(String(64), default="")

    nuskha = relationship("NuskhaTemplate", back_populates="items")
    product = relationship("Product")


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(160), nullable=False)
    phone = Column(String(40), default="")
    address = Column(String(255), default="")
    customer_type = Column(String(40), default="Walk-in")  # Walk-in/Regular/Hakeem_Wholesale
    credit_limit = Column(Float, default=0.0)
    khata_balance = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)


class Supplier(Base):
    __tablename__ = "suppliers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(160), nullable=False)
    company = Column(String(180), default="")
    phone = Column(String(40), default="")
    specialty = Column(String(160), default="")
    payable_balance = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    id = Column(Integer, primary_key=True, index=True)
    po_no = Column(String(64), unique=True, index=True, nullable=False)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=False)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    created_by = Column(String(120), nullable=False)
    total_amount = Column(Float, default=0.0)
    paid_amount = Column(Float, default=0.0)
    due_amount = Column(Float, default=0.0)
    status = Column(String(32), default="received")
    note = Column(String(255), default="")
    created_at = Column(DateTime, default=datetime.utcnow)

    supplier = relationship("Supplier")
    branch = relationship("Branch")
    items = relationship("PurchaseItem", back_populates="purchase", cascade="all, delete-orphan")


class PurchaseItem(Base):
    __tablename__ = "purchase_items"

    id = Column(Integer, primary_key=True, index=True)
    purchase_id = Column(Integer, ForeignKey("purchase_orders.id"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    product_name = Column(String(180), nullable=False)
    qty = Column(Float, nullable=False)
    unit = Column(String(24), default="kg")
    unit_cost = Column(Float, default=0.0)
    batch_no = Column(String(64), default="")
    expiry_date = Column(String(20), default="")
    line_total = Column(Float, default=0.0)

    purchase = relationship("PurchaseOrder", back_populates="items")


class Sale(Base):
    __tablename__ = "sales"

    id = Column(Integer, primary_key=True, index=True)
    invoice_no = Column(String(64), unique=True, index=True, nullable=False)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    cashier_name = Column(String(120), nullable=False)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True)
    subtotal = Column(Float, default=0.0)
    grinding_mixing_fee = Column(Float, default=0.0)
    discount = Column(Float, default=0.0)
    tax_total = Column(Float, default=0.0)
    grand_total = Column(Float, default=0.0)
    total_cost = Column(Float, default=0.0)
    payment_method = Column(String(40), default="Cash")
    previous_balance = Column(Float, default=0.0)
    paid_amount = Column(Float, default=0.0)
    balance_due = Column(Float, default=0.0)
    change_amount = Column(Float, default=0.0)
    status = Column(String(24), default="completed")  # completed / returned
    note = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)

    branch = relationship("Branch")
    customer = relationship("Customer")
    items = relationship("SaleItem", back_populates="sale", cascade="all, delete-orphan")


class SaleItem(Base):
    __tablename__ = "sale_items"

    id = Column(Integer, primary_key=True, index=True)
    sale_id = Column(Integer, ForeignKey("sales.id"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    product_name = Column(String(180), nullable=False)
    barcode = Column(String(64), default="")
    qty = Column(Float, nullable=False)
    unit_label = Column(String(64), default="")
    unit_price = Column(Float, default=0.0)
    cost_price = Column(Float, default=0.0)
    tax_rate = Column(Float, default=0.0)
    line_total = Column(Float, default=0.0)
    is_nuskha_component = Column(Boolean, default=False)

    sale = relationship("Sale", back_populates="items")
    product = relationship("Product")


class Expense(Base):
    __tablename__ = "expenses"

    id = Column(Integer, primary_key=True, index=True)
    category = Column(String(80), nullable=False)
    amount = Column(Float, nullable=False)
    note = Column(String(255), default="")
    created_at = Column(DateTime, default=datetime.utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    actor = Column(String(120), nullable=False)
    action = Column(String(80), nullable=False)
    details = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)


class StoreSetting(Base):
    __tablename__ = "store_settings"

    id = Column(Integer, primary_key=True, index=True)
    shop_name = Column(String(180), nullable=False, default="Main Pansaar Store & Dawakhana")
    shop_urdu_name = Column(String(180), default="")
    shop_address = Column(String(255), default="")
    shop_phone = Column(String(60), default="")
    receipt_footer = Column(String(255), default="Shukriya! Allah aapko shifa ata farmaye.")
    slow_stock_days = Column(Integer, default=30)
    sync_email = Column(String(160), default="")
    sync_cloud_url = Column(String(500), default="")
    last_synced_at = Column(String(40), default="")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
