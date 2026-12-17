from typing import List, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class BranchCreate(BaseModel):
    name: str
    address: str = ""
    phone: str = ""
    tax_number: str = ""


class UserCreate(BaseModel):
    username: str
    full_name: str
    password: str
    role: str = "cashier"
    branch_id: Optional[int] = None


class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    password: Optional[str] = None
    role: Optional[str] = None
    branch_id: Optional[int] = None
    is_active: Optional[bool] = None


class ProductCreate(BaseModel):
    sku: str
    barcode: str
    name: str
    urdu_name: str = ""
    alias_names: str = ""
    category: str = "Jari Booti (Herbs)"
    item_type: str = "loose_weight"
    unit: str = "kg"
    base_unit_factor: float = 1000.0
    rack_location: str = ""
    brand_or_origin: str = ""
    batch_no: str = ""
    expiry_date: str = ""
    cost_price: float = 0.0
    sale_price: float = 0.0
    tax_rate: float = 0.0
    stock_qty: float = 0.0
    low_stock_alert: float = 1.0
    branch_id: Optional[int] = None


class ProductUpdate(BaseModel):
    sku: Optional[str] = None
    barcode: Optional[str] = None
    name: Optional[str] = None
    urdu_name: Optional[str] = None
    alias_names: Optional[str] = None
    category: Optional[str] = None
    item_type: Optional[str] = None
    unit: Optional[str] = None
    base_unit_factor: Optional[float] = None
    rack_location: Optional[str] = None
    brand_or_origin: Optional[str] = None
    batch_no: Optional[str] = None
    expiry_date: Optional[str] = None
    cost_price: Optional[float] = None
    sale_price: Optional[float] = None
    tax_rate: Optional[float] = None
    stock_qty: Optional[float] = None
    low_stock_alert: Optional[float] = None
    is_active: Optional[bool] = None
    branch_id: Optional[int] = None


class TransferCreate(BaseModel):
    from_branch_id: int
    to_branch_id: int
    product_id: int
    qty: float = Field(..., gt=0)
    note: str = ""


class NuskhaItemIn(BaseModel):
    product_id: int
    qty_in_product_unit: float = Field(..., gt=0)
    display_weight_label: str = ""


class NuskhaCreate(BaseModel):
    code: str
    name: str
    urdu_name: str = ""
    category: str = "Safuf"
    default_mixing_fee: float = 0.0
    instructions: str = ""
    items: List[NuskhaItemIn]


class NuskhaUpdate(BaseModel):
    code: Optional[str] = None
    name: Optional[str] = None
    urdu_name: Optional[str] = None
    category: Optional[str] = None
    default_mixing_fee: Optional[float] = None
    instructions: Optional[str] = None
    items: Optional[List[NuskhaItemIn]] = None


class CustomerCreate(BaseModel):
    name: str
    phone: str = ""
    address: str = ""
    customer_type: str = "Regular"
    credit_limit: float = 0.0
    khata_balance: float = 0.0


class CustomerUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    customer_type: Optional[str] = None
    credit_limit: Optional[float] = None


class PaymentAmount(BaseModel):
    amount: float = Field(..., gt=0)
    note: str = ""


class SupplierCreate(BaseModel):
    name: str
    company: str = ""
    phone: str = ""
    specialty: str = ""
    payable_balance: float = 0.0


class PurchaseItemIn(BaseModel):
    product_id: int
    qty: float = Field(..., gt=0)
    unit_cost: float = Field(..., ge=0)
    batch_no: str = ""
    expiry_date: str = ""


class PurchaseCreate(BaseModel):
    supplier_id: int
    branch_id: int
    paid_amount: float = 0.0
    include_previous_balance: bool = True
    note: str = ""
    items: List[PurchaseItemIn]


class SaleItemIn(BaseModel):
    product_id: int
    qty: float = Field(..., gt=0)
    unit_label: str = ""
    unit_price: Optional[float] = None
    is_nuskha_component: bool = False


class SaleCreate(BaseModel):
    branch_id: int
    customer_id: Optional[int] = None
    grinding_mixing_fee: float = 0.0
    discount: float = 0.0
    payment_method: str = "Cash"
    paid_amount: float = 0.0
    include_previous_balance: bool = True
    note: str = ""
    items: List[SaleItemIn]


class ExpenseCreate(BaseModel):
    category: str
    amount: float = Field(..., gt=0)
    note: str = ""


class StoreSettingUpdate(BaseModel):
    shop_name: Optional[str] = None
    shop_urdu_name: Optional[str] = None
    shop_address: Optional[str] = None
    shop_phone: Optional[str] = None
    receipt_footer: Optional[str] = None
    slow_stock_days: Optional[int] = Field(default=None, ge=1, le=365)
    sync_email: Optional[str] = None
    sync_cloud_url: Optional[str] = None
