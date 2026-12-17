import io
import os
import sys
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from backend.auth import (
    create_session,
    extract_bearer_token,
    get_current_user,
    hash_password,
    log_audit,
    require_roles,
    revoke_session,
    verify_password,
)
from backend.database import Base, SessionLocal, engine, get_db
from backend.models import (
    AuditLog,
    Branch,
    BranchStock,
    Customer,
    Expense,
    NuskhaItem,
    NuskhaTemplate,
    Product,
    PurchaseItem,
    PurchaseOrder,
    Sale,
    SaleItem,
    StockTransfer,
    StoreSetting,
    Supplier,
    User,
)
from backend.schemas import (
    BranchCreate,
    CustomerCreate,
    CustomerUpdate,
    ExpenseCreate,
    LoginRequest,
    NuskhaCreate,
    NuskhaUpdate,
    PaymentAmount,
    ProductCreate,
    ProductUpdate,
    PurchaseCreate,
    SaleCreate,
    StoreSettingUpdate,
    SupplierCreate,
    TransferCreate,
    UserCreate,
    UserUpdate,
)
from backend.seed import seed_database


def get_frontend_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "frontend"
    return Path(__file__).resolve().parent.parent / "frontend"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="Nexora POS — Herbal & Wellness Edition v2.6",
    version="2.6.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = get_frontend_dir()
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_index():
    index_file = FRONTEND_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="Frontend index.html not found.")
    return FileResponse(str(index_file))


@app.get("/api/health")
def health_check():
    return {"status": "ok", "app": "Nexora POS", "version": "2.6.0"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def parse_expiry_status(expiry_str: str) -> tuple[Optional[int], str]:
    if not expiry_str or not expiry_str.strip():
        return None, "none"
    try:
        exp_dt = date.fromisoformat(expiry_str.strip()[:10])
    except ValueError:
        return None, "none"
    days = (exp_dt - date.today()).days
    if days < 0:
        return days, "expired"
    if days <= 30:
        return days, "expiring_30"
    if days <= 60:
        return days, "expiring_60"
    return days, "ok"



def get_store_settings_row(db: Session) -> StoreSetting:
    row = db.query(StoreSetting).first()
    if not row:
        row = StoreSetting(
            shop_name="Main Herbal Store & Apothecary",
            shop_urdu_name="",
            shop_address="Main Bazar, Near Ghanta Ghar, Lahore",
            shop_phone="0300-1234567",
            receipt_footer="Thank you for your business! Wishing you good health.",
            slow_stock_days=30,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def get_last_sold_map(db: Session) -> dict[int, datetime]:
    rows = (
        db.query(SaleItem.product_id, func.max(Sale.created_at))
        .join(Sale, Sale.id == SaleItem.sale_id)
        .filter(Sale.status == "completed")
        .group_by(SaleItem.product_id)
        .all()
    )
    return {pid: dt for pid, dt in rows if dt is not None}


def get_or_create_branch_stock(db: Session, branch_id: int, product_id: int) -> BranchStock:
    bs = (
        db.query(BranchStock)
        .filter(BranchStock.branch_id == branch_id, BranchStock.product_id == product_id)
        .first()
    )
    if not bs:
        bs = BranchStock(branch_id=branch_id, product_id=product_id, stock_qty=0.0)
        db.add(bs)
        db.flush()
    return bs


def sync_product_total_stock(db: Session, product: Product) -> float:
    db.flush()
    total = (
        db.query(func.coalesce(func.sum(BranchStock.stock_qty), 0.0))
        .filter(BranchStock.product_id == product.id)
        .scalar()
    )
    product.stock_qty = round(float(total or 0.0), 4)
    return product.stock_qty


def serialize_product(p: Product, role: str, branch_stock: Optional[float] = None, last_sold_dt: Optional[datetime] = None, slow_days: int = 30) -> dict:
    days_left, exp_status = parse_expiry_status(p.expiry_date or "")
    days_since_sale = (datetime.utcnow() - last_sold_dt).days if last_sold_dt else None
    is_slow = float(p.stock_qty or 0.0) > 0 and (days_since_sale is None or days_since_sale >= slow_days)
    return {
        "id": p.id,
        "sku": p.sku,
        "barcode": p.barcode,
        "name": p.name,
        "urdu_name": p.urdu_name or "",
        "alias_names": p.alias_names or "",
        "category": p.category,
        "item_type": p.item_type,
        "unit": p.unit,
        "base_unit_factor": float(p.base_unit_factor or 1.0),
        "rack_location": p.rack_location or "",
        "brand_or_origin": p.brand_or_origin or "",
        "batch_no": p.batch_no or "",
        "expiry_date": p.expiry_date or "",
        "days_to_expiry": days_left,
        "expiry_status": exp_status,
        "cost_price": None if role == "cashier" else round(float(p.cost_price or 0.0), 2),
        "sale_price": round(float(p.sale_price or 0.0), 2),
        "tax_rate": round(float(p.tax_rate or 0.0), 2),
        "stock_qty": round(float(p.stock_qty or 0.0), 4),
        "branch_stock": round(float(branch_stock), 4) if branch_stock is not None else round(float(p.stock_qty or 0.0), 4),
        "low_stock_alert": round(float(p.low_stock_alert or 0.0), 4),
        "is_low_stock": float(p.stock_qty or 0.0) <= float(p.low_stock_alert or 0.0),
        "days_since_last_sale": days_since_sale,
        "last_sold_at": last_sold_dt.isoformat() if last_sold_dt else None,
        "is_slow_stock": is_slow,
        "is_active": bool(p.is_active),
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


def serialize_sale(sale: Sale, role: str) -> dict:
    return {
        "id": sale.id,
        "invoice_no": sale.invoice_no,
        "branch_id": sale.branch_id,
        "branch_name": sale.branch.name if sale.branch else "",
        "branch_address": sale.branch.address if sale.branch else "",
        "branch_phone": sale.branch.phone if sale.branch else "",
        "cashier_name": sale.cashier_name,
        "customer_id": sale.customer_id,
        "customer_name": sale.customer.name if sale.customer else "Walk-in Customer",
        "customer_phone": sale.customer.phone if sale.customer else "",
        "subtotal": round(float(sale.subtotal or 0.0), 2),
        "grinding_mixing_fee": round(float(sale.grinding_mixing_fee or 0.0), 2),
        "discount": round(float(sale.discount or 0.0), 2),
        "tax_total": round(float(sale.tax_total or 0.0), 2),
        "grand_total": round(float(sale.grand_total or 0.0), 2),
        "total_cost": None if role == "cashier" else round(float(sale.total_cost or 0.0), 2),
        "payment_method": sale.payment_method,
        "previous_balance": round(float(sale.previous_balance or 0.0), 2),
        "paid_amount": round(float(sale.paid_amount or 0.0), 2),
        "balance_due": round(float(sale.balance_due or 0.0), 2),
        "change_amount": round(float(sale.change_amount or 0.0), 2),
        "status": sale.status,
        "note": sale.note or "",
        "created_at": sale.created_at.isoformat() if sale.created_at else None,
        "items": [
            {
                "id": it.id,
                "product_id": it.product_id,
                "product_name": it.product_name,
                "urdu_name": it.product.urdu_name if it.product else "",
                "barcode": it.barcode or "",
                "qty": round(float(it.qty), 4),
                "unit_label": it.unit_label or (it.product.unit if it.product else ""),
                "unit_price": round(float(it.unit_price), 2),
                "cost_price": None if role == "cashier" else round(float(it.cost_price), 2),
                "tax_rate": round(float(it.tax_rate), 2),
                "line_total": round(float(it.line_total), 2),
                "is_nuskha_component": bool(it.is_nuskha_component),
            }
            for it in sale.items
        ],
    }


def serialize_nuskha(n: NuskhaTemplate, role: str) -> dict:
    total_cost = 0.0
    total_sale = 0.0
    items_out = []
    for it in n.items:
        p = it.product
        u_cost = float(p.cost_price) if p else 0.0
        u_sale = float(p.sale_price) if p else 0.0
        line_cost = round(it.qty_in_product_unit * u_cost, 2)
        line_sale = round(it.qty_in_product_unit * u_sale, 2)
        total_cost += line_cost
        total_sale += line_sale
        items_out.append(
            {
                "id": it.id,
                "product_id": it.product_id,
                "product_name": it.product_name,
                "urdu_name": p.urdu_name if p else "",
                "unit": p.unit if p else "",
                "item_type": p.item_type if p else "loose_weight",
                "qty_in_product_unit": round(float(it.qty_in_product_unit), 4),
                "display_weight_label": it.display_weight_label or f"{it.qty_in_product_unit} {p.unit if p else ''}",
                "unit_sale_price": round(u_sale, 2),
                "line_sale": line_sale,
                "line_cost": None if role == "cashier" else line_cost,
            }
        )
    mixing_fee = round(float(n.default_mixing_fee or 0.0), 2)
    suggested_price = round(total_sale + mixing_fee, 2)
    est_profit = round(suggested_price - total_cost, 2)
    return {
        "id": n.id,
        "code": n.code,
        "name": n.name,
        "urdu_name": n.urdu_name or "",
        "category": n.category,
        "default_mixing_fee": mixing_fee,
        "instructions": n.instructions or "",
        "is_active": bool(n.is_active),
        "ingredient_sale_total": round(total_sale, 2),
        "suggested_retail_price": suggested_price,
        "total_cost": None if role == "cashier" else round(total_cost, 2),
        "estimated_profit": None if role == "cashier" else est_profit,
        "created_at": n.created_at.isoformat() if n.created_at else None,
        "items": items_out,
    }


def make_code(prefix: str) -> str:
    now = datetime.utcnow()
    return f"{prefix}-{now.strftime('%Y%m%d-%H%M%S')}-{now.microsecond // 1000:03d}"


# ---------------------------------------------------------------------------
# 1. AUTHENTICATION
# ---------------------------------------------------------------------------
@app.post("/api/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == payload.username.strip()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password.")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled. Contact Admin.")
    token = create_session(user.id)
    log_audit(db, user.username, "LOGIN", f"User '{user.username}' ({user.role}) logged in.")
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "username": user.username,
            "full_name": user.full_name,
            "role": user.role,
            "branch_id": user.branch_id,
            "branch_name": user.branch.name if user.branch else "",
        },
    }


@app.post("/api/auth/logout")
def logout(
    authorization: Optional[str] = Header(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    token = extract_bearer_token(authorization)
    if token:
        revoke_session(token)
    log_audit(db, user.username, "LOGOUT", f"User '{user.username}' logged out.")
    return {"message": "Logged out successfully."}


@app.get("/api/auth/me")
def get_me(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role,
        "branch_id": user.branch_id,
        "branch_name": user.branch.name if user.branch else "",
    }




# ---------------------------------------------------------------------------
# 1B. STORE SETTINGS (CUSTOM SHOP NAME, RECEIPT FOOTER & SLOW STOCK THRESHOLD)
# ---------------------------------------------------------------------------
@app.get("/api/settings")
def get_settings(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_store_settings_row(db)
    return {
        "shop_name": s.shop_name,
        "shop_urdu_name": s.shop_urdu_name or "",
        "shop_address": s.shop_address or "",
        "shop_phone": s.shop_phone or "",
        "receipt_footer": s.receipt_footer or "",
        "slow_stock_days": int(s.slow_stock_days or 30),
        "sync_email": s.sync_email or "",
        "sync_cloud_url": s.sync_cloud_url or "",
        "last_synced_at": s.last_synced_at or "",
    }


@app.put("/api/settings")
def update_settings(
    payload: StoreSettingUpdate,
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    s = get_store_settings_row(db)
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(s, k, v.strip() if isinstance(v, str) else v)
    db.commit()
    db.refresh(s)
    log_audit(db, user.username, "UPDATE_SETTINGS", f"Updated store settings (Shop: '{s.shop_name}', Slow Stock Days: {s.slow_stock_days}).")
    return {
        "shop_name": s.shop_name,
        "shop_urdu_name": s.shop_urdu_name or "",
        "shop_address": s.shop_address or "",
        "shop_phone": s.shop_phone or "",
        "receipt_footer": s.receipt_footer or "",
        "slow_stock_days": int(s.slow_stock_days or 30),
        "sync_email": s.sync_email or "",
        "sync_cloud_url": s.sync_cloud_url or "",
        "last_synced_at": s.last_synced_at or "",
    }

# ---------------------------------------------------------------------------
# 2. BRANCHES & STOCK TRANSFERS
# ---------------------------------------------------------------------------
@app.get("/api/branches")
def list_branches(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    branches = db.query(Branch).order_by(Branch.id.asc()).all()
    return [
        {
            "id": b.id,
            "name": b.name,
            "address": b.address,
            "phone": b.phone,
            "tax_number": b.tax_number,
            "created_at": b.created_at.isoformat() if b.created_at else None,
        }
        for b in branches
    ]


@app.post("/api/branches", status_code=201)
def create_branch(
    payload: BranchCreate,
    user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    if db.query(Branch).filter(Branch.name == payload.name.strip()).first():
        raise HTTPException(status_code=400, detail="Branch name already exists.")
    branch = Branch(
        name=payload.name.strip(),
        address=payload.address.strip(),
        phone=payload.phone.strip(),
        tax_number=payload.tax_number.strip(),
    )
    db.add(branch)
    db.flush()
    for prod in db.query(Product).all():
        db.add(BranchStock(branch_id=branch.id, product_id=prod.id, stock_qty=0.0))
    db.commit()
    db.refresh(branch)
    log_audit(db, user.username, "CREATE_BRANCH", f"Created branch '{branch.name}'.")
    return {"id": branch.id, "name": branch.name, "address": branch.address, "phone": branch.phone}


@app.get("/api/branches/stock")
def branch_stock_matrix(
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    branches = db.query(Branch).order_by(Branch.id.asc()).all()
    products = db.query(Product).filter(Product.is_active == True).order_by(Product.name.asc()).all()
    stocks = db.query(BranchStock).all()
    stock_map = {(s.branch_id, s.product_id): round(float(s.stock_qty), 4) for s in stocks}

    rows = []
    for p in products:
        per_branch = {}
        total = 0.0
        for b in branches:
            qty = stock_map.get((b.id, p.id), 0.0)
            per_branch[str(b.id)] = qty
            total += qty
        rows.append(
            {
                "product_id": p.id,
                "sku": p.sku,
                "name": p.name,
                "urdu_name": p.urdu_name or "",
                "unit": p.unit,
                "rack_location": p.rack_location or "",
                "branch_stocks": per_branch,
                "total_stock": round(total, 4),
            }
        )
    return {
        "branches": [{"id": b.id, "name": b.name} for b in branches],
        "matrix": rows,
    }


@app.get("/api/transfers")
def list_transfers(
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    transfers = (
        db.query(StockTransfer)
        .options(joinedload(StockTransfer.from_branch), joinedload(StockTransfer.to_branch))
        .order_by(StockTransfer.id.desc())
        .limit(200)
        .all()
    )
    return [
        {
            "id": t.id,
            "transfer_no": t.transfer_no,
            "from_branch_id": t.from_branch_id,
            "from_branch_name": t.from_branch.name if t.from_branch else "",
            "to_branch_id": t.to_branch_id,
            "to_branch_name": t.to_branch.name if t.to_branch else "",
            "product_id": t.product_id,
            "product_name": t.product_name,
            "qty": round(float(t.qty), 4),
            "unit": t.unit,
            "transferred_by": t.transferred_by,
            "note": t.note or "",
            "created_at": t.created_at.isoformat() if t.created_at else None,
        }
        for t in transfers
    ]


@app.post("/api/transfers", status_code=201)
def create_transfer(
    payload: TransferCreate,
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    if payload.from_branch_id == payload.to_branch_id:
        raise HTTPException(status_code=400, detail="Source and destination branches must be distinct.")
    from_b = db.query(Branch).filter(Branch.id == payload.from_branch_id).first()
    to_b = db.query(Branch).filter(Branch.id == payload.to_branch_id).first()
    if not from_b or not to_b:
        raise HTTPException(status_code=404, detail="Branch not found.")
    prod = db.query(Product).filter(Product.id == payload.product_id, Product.is_active == True).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found.")

    src_stock = get_or_create_branch_stock(db, from_b.id, prod.id)
    dst_stock = get_or_create_branch_stock(db, to_b.id, prod.id)

    qty = round(float(payload.qty), 4)
    if round(float(src_stock.stock_qty), 4) + 1e-6 < qty:
        raise HTTPException(
            status_code=400,
            detail=f"Insufficient stock in {from_b.name}. Available: {round(src_stock.stock_qty, 4)} {prod.unit}.",
        )

    src_stock.stock_qty = round(float(src_stock.stock_qty) - qty, 4)
    dst_stock.stock_qty = round(float(dst_stock.stock_qty) + qty, 4)
    sync_product_total_stock(db, prod)

    transfer = StockTransfer(
        transfer_no=make_code("TRF"),
        from_branch_id=from_b.id,
        to_branch_id=to_b.id,
        product_id=prod.id,
        product_name=prod.name,
        qty=qty,
        unit=prod.unit,
        transferred_by=user.full_name,
        note=payload.note.strip(),
    )
    db.add(transfer)
    db.commit()
    db.refresh(transfer)
    log_audit(
        db,
        user.username,
        "STOCK_TRANSFER",
        f"{transfer.transfer_no}: Moved {qty} {prod.unit} of {prod.name} from {from_b.name} to {to_b.name}.",
    )
    return {
        "id": transfer.id,
        "transfer_no": transfer.transfer_no,
        "qty": qty,
        "unit": prod.unit,
        "from_branch_stock": src_stock.stock_qty,
        "to_branch_stock": dst_stock.stock_qty,
        "total_stock": prod.stock_qty,
    }


# ---------------------------------------------------------------------------
# 3. PRODUCTS & INVENTORY
# ---------------------------------------------------------------------------
@app.get("/api/products")
def list_products(
    branch_id: Optional[int] = Query(default=None),
    include_archived: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Product)
    if not include_archived:
        q = q.filter(Product.is_active == True)
    products = q.order_by(Product.name.asc()).all()

    bs_map = {}
    if branch_id:
        b_stocks = db.query(BranchStock).filter(BranchStock.branch_id == branch_id).all()
        bs_map = {bs.product_id: float(bs.stock_qty) for bs in b_stocks}

    settings = get_store_settings_row(db)
    slow_days = int(settings.slow_stock_days or 30)
    last_sold = get_last_sold_map(db)
    return [
        serialize_product(
            p,
            user.role,
            bs_map.get(p.id, 0.0) if branch_id else None,
            last_sold_dt=last_sold.get(p.id),
            slow_days=slow_days,
        )
        for p in products
    ]


@app.post("/api/products", status_code=201)
def create_product(
    payload: ProductCreate,
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    if db.query(Product).filter(Product.sku == payload.sku.strip()).first():
        raise HTTPException(status_code=400, detail="SKU already exists.")
    if db.query(Product).filter(Product.barcode == payload.barcode.strip()).first():
        raise HTTPException(status_code=400, detail="Barcode already exists.")

    prod = Product(
        sku=payload.sku.strip(),
        barcode=payload.barcode.strip(),
        name=payload.name.strip(),
        urdu_name=payload.urdu_name.strip(),
        alias_names=payload.alias_names.strip(),
        category=payload.category.strip(),
        item_type=payload.item_type.strip(),
        unit=payload.unit.strip(),
        base_unit_factor=float(payload.base_unit_factor or 1.0),
        rack_location=payload.rack_location.strip(),
        brand_or_origin=payload.brand_or_origin.strip(),
        batch_no=payload.batch_no.strip(),
        expiry_date=payload.expiry_date.strip(),
        cost_price=round(float(payload.cost_price), 2),
        sale_price=round(float(payload.sale_price), 2),
        tax_rate=round(float(payload.tax_rate), 2),
        stock_qty=round(float(payload.stock_qty), 4),
        low_stock_alert=round(float(payload.low_stock_alert), 4),
        is_active=True,
    )
    db.add(prod)
    db.flush()

    branches = db.query(Branch).order_by(Branch.id.asc()).all()
    target_branch_id = payload.branch_id or user.branch_id or (branches[0].id if branches else None)
    for b in branches:
        qty = round(float(payload.stock_qty), 4) if b.id == target_branch_id else 0.0
        db.add(BranchStock(branch_id=b.id, product_id=prod.id, stock_qty=qty))

    db.commit()
    db.refresh(prod)
    log_audit(db, user.username, "CREATE_PRODUCT", f"Added product '{prod.name}' (SKU: {prod.sku}).")
    return serialize_product(prod, user.role)


@app.put("/api/products/{product_id}")
def update_product(
    product_id: int,
    payload: ProductUpdate,
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    prod = db.query(Product).filter(Product.id == product_id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found.")

    data = payload.model_dump(exclude_unset=True)
    target_branch_id = data.pop("branch_id", None)
    new_stock_qty = data.pop("stock_qty", None)

    if "sku" in data and data["sku"] != prod.sku:
        if db.query(Product).filter(Product.sku == data["sku"], Product.id != product_id).first():
            raise HTTPException(status_code=400, detail="SKU already exists.")
    if "barcode" in data and data["barcode"] != prod.barcode:
        if db.query(Product).filter(Product.barcode == data["barcode"], Product.id != product_id).first():
            raise HTTPException(status_code=400, detail="Barcode already exists.")

    for k, v in data.items():
        setattr(prod, k, v.strip() if isinstance(v, str) else v)

    if new_stock_qty is not None:
        branch_id = target_branch_id or user.branch_id
        if not branch_id:
            first_b = db.query(Branch).order_by(Branch.id.asc()).first()
            branch_id = first_b.id if first_b else None
        if branch_id:
            bs = get_or_create_branch_stock(db, branch_id, prod.id)
            diff = round(float(new_stock_qty) - float(prod.stock_qty), 4)
            bs.stock_qty = max(0.0, round(float(bs.stock_qty) + diff, 4))
            sync_product_total_stock(db, prod)
        else:
            prod.stock_qty = round(float(new_stock_qty), 4)

    db.commit()
    db.refresh(prod)
    log_audit(db, user.username, "UPDATE_PRODUCT", f"Updated product '{prod.name}' (ID: {prod.id}).")
    return serialize_product(prod, user.role)


@app.delete("/api/products/{product_id}")
def archive_product(
    product_id: int,
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    prod = db.query(Product).filter(Product.id == product_id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found.")
    prod.is_active = False
    db.commit()
    log_audit(db, user.username, "ARCHIVE_PRODUCT", f"Archived product '{prod.name}' (SKU: {prod.sku}).")
    return {"message": f"Product '{prod.name}' archived."}


# ---------------------------------------------------------------------------
# 4. NUSKHA TEMPLATES / DAWAKHANA FORMULAS
# ---------------------------------------------------------------------------
@app.get("/api/nuskhas")
def list_nuskhas(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    nuskhas = (
        db.query(NuskhaTemplate)
        .options(joinedload(NuskhaTemplate.items).joinedload(NuskhaItem.product))
        .filter(NuskhaTemplate.is_active == True)
        .order_by(NuskhaTemplate.id.asc())
        .all()
    )
    return [serialize_nuskha(n, user.role) for n in nuskhas]


@app.post("/api/nuskhas", status_code=201)
def create_nuskha(
    payload: NuskhaCreate,
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    if db.query(NuskhaTemplate).filter(NuskhaTemplate.code == payload.code.strip()).first():
        raise HTTPException(status_code=400, detail="Nuskha code already exists.")
    if not payload.items:
        raise HTTPException(status_code=400, detail="Nuskha must contain at least one herb/ingredient.")

    nuskha = NuskhaTemplate(
        code=payload.code.strip(),
        name=payload.name.strip(),
        urdu_name=payload.urdu_name.strip(),
        category=payload.category.strip(),
        default_mixing_fee=round(float(payload.default_mixing_fee or 0.0), 2),
        instructions=payload.instructions.strip(),
        is_active=True,
    )
    db.add(nuskha)
    db.flush()

    for it in payload.items:
        prod = db.query(Product).filter(Product.id == it.product_id).first()
        if not prod:
            raise HTTPException(status_code=404, detail=f"Ingredient product ID {it.product_id} not found.")
        db.add(
            NuskhaItem(
                nuskha_id=nuskha.id,
                product_id=prod.id,
                product_name=prod.name,
                qty_in_product_unit=round(float(it.qty_in_product_unit), 4),
                display_weight_label=it.display_weight_label.strip() or f"{it.qty_in_product_unit} {prod.unit}",
            )
        )

    db.commit()
    nuskha = (
        db.query(NuskhaTemplate)
        .options(joinedload(NuskhaTemplate.items).joinedload(NuskhaItem.product))
        .filter(NuskhaTemplate.id == nuskha.id)
        .first()
    )
    log_audit(db, user.username, "CREATE_NUSKHA", f"Created Nuskha '{nuskha.name}' ({nuskha.code}).")
    return serialize_nuskha(nuskha, user.role)


@app.put("/api/nuskhas/{nuskha_id}")
def update_nuskha(
    nuskha_id: int,
    payload: NuskhaUpdate,
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    nuskha = db.query(NuskhaTemplate).filter(NuskhaTemplate.id == nuskha_id).first()
    if not nuskha:
        raise HTTPException(status_code=404, detail="Nuskha not found.")

    data = payload.model_dump(exclude_unset=True)
    items_data = data.pop("items", None)

    for k, v in data.items():
        setattr(nuskha, k, v.strip() if isinstance(v, str) else v)

    if items_data is not None:
        if not items_data:
            raise HTTPException(status_code=400, detail="Nuskha must contain at least one ingredient.")
        db.query(NuskhaItem).filter(NuskhaItem.nuskha_id == nuskha.id).delete()
        for it in items_data:
            prod = db.query(Product).filter(Product.id == it["product_id"]).first()
            if not prod:
                raise HTTPException(status_code=404, detail=f"Ingredient product ID {it['product_id']} not found.")
            db.add(
                NuskhaItem(
                    nuskha_id=nuskha.id,
                    product_id=prod.id,
                    product_name=prod.name,
                    qty_in_product_unit=round(float(it["qty_in_product_unit"]), 4),
                    display_weight_label=(it.get("display_weight_label") or "").strip()
                    or f"{it['qty_in_product_unit']} {prod.unit}",
                )
            )

    db.commit()
    nuskha = (
        db.query(NuskhaTemplate)
        .options(joinedload(NuskhaTemplate.items).joinedload(NuskhaItem.product))
        .filter(NuskhaTemplate.id == nuskha.id)
        .first()
    )
    log_audit(db, user.username, "UPDATE_NUSKHA", f"Updated Nuskha '{nuskha.name}' ({nuskha.code}).")
    return serialize_nuskha(nuskha, user.role)


@app.delete("/api/nuskhas/{nuskha_id}")
def delete_nuskha(
    nuskha_id: int,
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    nuskha = db.query(NuskhaTemplate).filter(NuskhaTemplate.id == nuskha_id).first()
    if not nuskha:
        raise HTTPException(status_code=404, detail="Nuskha not found.")
    nuskha.is_active = False
    db.commit()
    log_audit(db, user.username, "DELETE_NUSKHA", f"Archived Nuskha '{nuskha.name}' ({nuskha.code}).")
    return {"message": f"Nuskha '{nuskha.name}' removed."}


# ---------------------------------------------------------------------------
# 5. CUSTOMERS & KHATA LEDGER
# ---------------------------------------------------------------------------
@app.get("/api/customers")
def list_customers(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    customers = db.query(Customer).order_by(Customer.id.asc()).all()
    return [
        {
            "id": c.id,
            "name": c.name,
            "phone": c.phone or "",
            "address": c.address or "",
            "customer_type": c.customer_type,
            "credit_limit": round(float(c.credit_limit or 0.0), 2),
            "khata_balance": round(float(c.khata_balance or 0.0), 2),
            "created_at": c.created_at.isoformat() if c.created_at else None,
        }
        for c in customers
    ]


@app.post("/api/customers", status_code=201)
def create_customer(
    payload: CustomerCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    c = Customer(
        name=payload.name.strip(),
        phone=payload.phone.strip(),
        address=payload.address.strip(),
        customer_type=payload.customer_type.strip(),
        credit_limit=round(float(payload.credit_limit or 0.0), 2),
        khata_balance=round(float(payload.khata_balance or 0.0), 2),
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    log_audit(db, user.username, "CREATE_CUSTOMER", f"Added customer '{c.name}' ({c.customer_type}).")
    return {
        "id": c.id,
        "name": c.name,
        "phone": c.phone,
        "address": c.address,
        "customer_type": c.customer_type,
        "credit_limit": c.credit_limit,
        "khata_balance": c.khata_balance,
    }


@app.put("/api/customers/{customer_id}")
def update_customer(
    customer_id: int,
    payload: CustomerUpdate,
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    c = db.query(Customer).filter(Customer.id == customer_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(c, k, v.strip() if isinstance(v, str) else v)
    db.commit()
    db.refresh(c)
    log_audit(db, user.username, "UPDATE_CUSTOMER", f"Updated customer '{c.name}'.")
    return {"id": c.id, "name": c.name, "khata_balance": round(float(c.khata_balance), 2)}


@app.post("/api/customers/{customer_id}/payment")
def receive_customer_payment(
    customer_id: int,
    payload: PaymentAmount,
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    c = db.query(Customer).filter(Customer.id == customer_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found.")
    amt = round(float(payload.amount), 2)
    c.khata_balance = max(0.0, round(float(c.khata_balance) - amt, 2))
    db.commit()
    log_audit(
        db,
        user.username,
        "CUSTOMER_PAYMENT",
        f"Received Rs. {amt:.2f} from '{c.name}'. Remaining Khata: Rs. {c.khata_balance:.2f}. {payload.note}",
    )
    return {"id": c.id, "name": c.name, "khata_balance": c.khata_balance}


# ---------------------------------------------------------------------------
# 6. SUPPLIERS & PURCHASES (MANDI STOCK-IN)
# ---------------------------------------------------------------------------
@app.get("/api/suppliers")
def list_suppliers(
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    suppliers = db.query(Supplier).order_by(Supplier.id.asc()).all()
    return [
        {
            "id": s.id,
            "name": s.name,
            "company": s.company or "",
            "phone": s.phone or "",
            "specialty": s.specialty or "",
            "payable_balance": round(float(s.payable_balance or 0.0), 2),
            "created_at": s.created_at.isoformat() if s.created_at else None,
        }
        for s in suppliers
    ]


@app.post("/api/suppliers", status_code=201)
def create_supplier(
    payload: SupplierCreate,
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    s = Supplier(
        name=payload.name.strip(),
        company=payload.company.strip(),
        phone=payload.phone.strip(),
        specialty=payload.specialty.strip(),
        payable_balance=round(float(payload.payable_balance or 0.0), 2),
    )
    db.add(s)
    db.commit()
    db.refresh(s)
    log_audit(db, user.username, "CREATE_SUPPLIER", f"Added supplier '{s.name}' ({s.company}).")
    return {"id": s.id, "name": s.name, "company": s.company, "payable_balance": s.payable_balance}


@app.post("/api/suppliers/{supplier_id}/payment")
def pay_supplier(
    supplier_id: int,
    payload: PaymentAmount,
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    s = db.query(Supplier).filter(Supplier.id == supplier_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Supplier not found.")
    amt = round(float(payload.amount), 2)
    s.payable_balance = max(0.0, round(float(s.payable_balance) - amt, 2))
    db.commit()
    log_audit(
        db,
        user.username,
        "SUPPLIER_PAYMENT",
        f"Paid Rs. {amt:.2f} to supplier '{s.name}'. Remaining Payable: Rs. {s.payable_balance:.2f}. {payload.note}",
    )
    return {"id": s.id, "name": s.name, "payable_balance": s.payable_balance}


@app.get("/api/purchases")
def list_purchases(
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    orders = (
        db.query(PurchaseOrder)
        .options(joinedload(PurchaseOrder.supplier), joinedload(PurchaseOrder.branch), joinedload(PurchaseOrder.items))
        .order_by(PurchaseOrder.id.desc())
        .limit(200)
        .all()
    )
    return [
        {
            "id": po.id,
            "po_no": po.po_no,
            "supplier_id": po.supplier_id,
            "supplier_name": po.supplier.name if po.supplier else "",
            "branch_id": po.branch_id,
            "branch_name": po.branch.name if po.branch else "",
            "created_by": po.created_by,
            "total_amount": round(float(po.total_amount), 2),
            "paid_amount": round(float(po.paid_amount), 2),
            "due_amount": round(float(po.due_amount), 2),
            "status": po.status,
            "note": po.note or "",
            "created_at": po.created_at.isoformat() if po.created_at else None,
            "items": [
                {
                    "product_id": it.product_id,
                    "product_name": it.product_name,
                    "qty": round(float(it.qty), 4),
                    "unit": it.unit,
                    "unit_cost": round(float(it.unit_cost), 2),
                    "batch_no": it.batch_no or "",
                    "expiry_date": it.expiry_date or "",
                    "line_total": round(float(it.line_total), 2),
                }
                for it in po.items
            ],
        }
        for po in orders
    ]


@app.post("/api/purchases", status_code=201)
def create_purchase(
    payload: PurchaseCreate,
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    supplier = db.query(Supplier).filter(Supplier.id == payload.supplier_id).first()
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found.")
    branch = db.query(Branch).filter(Branch.id == payload.branch_id).first()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found.")
    if not payload.items:
        raise HTTPException(status_code=400, detail="Purchase order must include at least one item.")

    po = PurchaseOrder(
        po_no=make_code("PO"),
        supplier_id=supplier.id,
        branch_id=branch.id,
        created_by=user.full_name,
        note=payload.note.strip(),
        status="received",
    )
    db.add(po)
    db.flush()

    total_amount = 0.0
    for it in payload.items:
        prod = db.query(Product).filter(Product.id == it.product_id).first()
        if not prod:
            raise HTTPException(status_code=404, detail=f"Product ID {it.product_id} not found.")
        qty = round(float(it.qty), 4)
        unit_cost = round(float(it.unit_cost), 2)
        line_total = round(qty * unit_cost, 2)
        total_amount += line_total

        prod.cost_price = unit_cost
        if it.batch_no.strip():
            prod.batch_no = it.batch_no.strip()
        if it.expiry_date.strip():
            prod.expiry_date = it.expiry_date.strip()

        bs = get_or_create_branch_stock(db, branch.id, prod.id)
        bs.stock_qty = round(float(bs.stock_qty) + qty, 4)
        sync_product_total_stock(db, prod)

        db.add(
            PurchaseItem(
                purchase_id=po.id,
                product_id=prod.id,
                product_name=prod.name,
                qty=qty,
                unit=prod.unit,
                unit_cost=unit_cost,
                batch_no=it.batch_no.strip() or prod.batch_no,
                expiry_date=it.expiry_date.strip() or prod.expiry_date,
                line_total=line_total,
            )
        )

    total_amount = round(total_amount, 2)
    paid_amount = round(max(0.0, float(payload.paid_amount or 0.0)), 2)
    due_amount = round(max(0.0, total_amount - paid_amount), 2)

    po.total_amount = total_amount
    po.paid_amount = paid_amount
    po.due_amount = due_amount
    supplier.payable_balance = round(float(supplier.payable_balance) + due_amount, 2)

    db.commit()
    db.refresh(po)
    log_audit(
        db,
        user.username,
        "CREATE_PURCHASE",
        f"{po.po_no} from {supplier.name} into {branch.name}: Total Rs. {total_amount:.2f}, Paid Rs. {paid_amount:.2f}, Due Rs. {due_amount:.2f}.",
    )
    return {
        "id": po.id,
        "po_no": po.po_no,
        "total_amount": total_amount,
        "paid_amount": paid_amount,
        "due_amount": due_amount,
        "supplier_payable": supplier.payable_balance,
    }


# ---------------------------------------------------------------------------
# 7. SALES, ATOMIC CHECKOUT & RETURNS
# ---------------------------------------------------------------------------
@app.get("/api/sales")
def list_sales(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sales = (
        db.query(Sale)
        .options(
            joinedload(Sale.branch),
            joinedload(Sale.customer),
            joinedload(Sale.items).joinedload(SaleItem.product),
        )
        .order_by(Sale.id.desc())
        .limit(200)
        .all()
    )
    return [serialize_sale(s, user.role) for s in sales]


@app.get("/api/sales/{sale_id}")
def get_sale(sale_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sale = (
        db.query(Sale)
        .options(
            joinedload(Sale.branch),
            joinedload(Sale.customer),
            joinedload(Sale.items).joinedload(SaleItem.product),
        )
        .filter(Sale.id == sale_id)
        .first()
    )
    if not sale:
        raise HTTPException(status_code=404, detail="Sale invoice not found.")
    return serialize_sale(sale, user.role)


@app.post("/api/sales", status_code=201)
def create_sale(
    payload: SaleCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    branch = db.query(Branch).filter(Branch.id == payload.branch_id).first()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found.")
    if not payload.items:
        raise HTTPException(status_code=400, detail="Cart is empty.")

    customer = None
    if payload.customer_id:
        customer = db.query(Customer).filter(Customer.id == payload.customer_id).first()
    if not customer:
        customer = db.query(Customer).filter(Customer.name == "Walk-in Customer").first()

    # Validate stock availability across aggregated product quantities first
    qty_needed: dict[int, float] = {}
    for it in payload.items:
        qty_needed[it.product_id] = round(qty_needed.get(it.product_id, 0.0) + float(it.qty), 4)

    products_map: dict[int, Product] = {}
    bs_map: dict[int, BranchStock] = {}
    for pid, total_q in qty_needed.items():
        prod = db.query(Product).filter(Product.id == pid, Product.is_active == True).first()
        if not prod:
            raise HTTPException(status_code=404, detail=f"Product ID {pid} not found.")
        bs = get_or_create_branch_stock(db, branch.id, prod.id)
        if round(float(bs.stock_qty), 4) + 1e-6 < total_q:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient stock for {prod.name} in {branch.name}. Available: {round(bs.stock_qty, 4)} {prod.unit}.",
            )
        products_map[pid] = prod
        bs_map[pid] = bs

    sale = Sale(
        invoice_no=make_code("INV"),
        branch_id=branch.id,
        cashier_name=user.full_name,
        customer_id=customer.id if customer else None,
        grinding_mixing_fee=round(max(0.0, float(payload.grinding_mixing_fee or 0.0)), 2),
        discount=round(max(0.0, float(payload.discount or 0.0)), 2),
        payment_method=payload.payment_method.strip() or "Cash",
        status="completed",
        note=payload.note.strip(),
    )
    db.add(sale)
    db.flush()

    subtotal = 0.0
    tax_total = 0.0
    total_cost = 0.0

    for it in payload.items:
        prod = products_map[it.product_id]
        qty = round(float(it.qty), 4)
        unit_price = round(float(it.unit_price if it.unit_price is not None else prod.sale_price), 2)
        cost_price = round(float(prod.cost_price or 0.0), 2)
        tax_rate = round(float(prod.tax_rate or 0.0), 2)

        line_sub = round(qty * unit_price, 2)
        line_tax = round(line_sub * (tax_rate / 100.0), 2)
        line_total = round(line_sub + line_tax, 2)
        line_cost = round(qty * cost_price, 2)

        subtotal += line_sub
        tax_total += line_tax
        total_cost += line_cost

        db.add(
            SaleItem(
                sale_id=sale.id,
                product_id=prod.id,
                product_name=prod.name,
                barcode=prod.barcode,
                qty=qty,
                unit_label=it.unit_label.strip() or prod.unit,
                unit_price=unit_price,
                cost_price=cost_price,
                tax_rate=tax_rate,
                line_total=line_total,
                is_nuskha_component=bool(it.is_nuskha_component),
            )
        )

    # Atomic stock deduction
    for pid, total_q in qty_needed.items():
        bs = bs_map[pid]
        bs.stock_qty = max(0.0, round(float(bs.stock_qty) - total_q, 4))
        sync_product_total_stock(db, products_map[pid])

    subtotal = round(subtotal, 2)
    tax_total = round(tax_total, 2)
    grand_total = round(max(0.0, subtotal + sale.grinding_mixing_fee + tax_total - sale.discount), 2)
    paid_amount = round(max(0.0, float(payload.paid_amount or 0.0)), 2)

    prev_bal = 0.0
    if payload.include_previous_balance and customer and customer.name != "Walk-in Customer":
        prev_bal = round(max(0.0, float(customer.khata_balance or 0.0)), 2)

    total_payable = round(grand_total + prev_bal, 2)
    if payload.paid_amount == 0.0 and not sale.payment_method.lower().startswith(("khata", "credit")):
        # If user didn't type anything on a Cash/Card/Wallet bill, assume full payment
        paid_amount = total_payable

    new_balance_due = round(max(0.0, total_payable - paid_amount), 2)
    change_amount = round(max(0.0, paid_amount - total_payable), 2)

    if customer and customer.name != "Walk-in Customer":
        customer.khata_balance = new_balance_due

    sale.subtotal = subtotal
    sale.tax_total = tax_total
    sale.grand_total = grand_total
    sale.previous_balance = prev_bal
    sale.total_cost = round(total_cost, 2)
    sale.paid_amount = paid_amount
    sale.balance_due = new_balance_due
    sale.change_amount = change_amount

    db.commit()
    sale = (
        db.query(Sale)
        .options(
            joinedload(Sale.branch),
            joinedload(Sale.customer),
            joinedload(Sale.items).joinedload(SaleItem.product),
        )
        .filter(Sale.id == sale.id)
        .first()
    )
    log_audit(
        db,
        user.username,
        "CREATE_SALE",
        f"{sale.invoice_no}: Rs. {sale.grand_total:.2f} via {sale.payment_method} ({len(sale.items)} items).",
    )
    return serialize_sale(sale, user.role)


@app.post("/api/sales/{sale_id}/return")
def return_sale(
    sale_id: int,
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    sale = (
        db.query(Sale)
        .options(joinedload(Sale.items), joinedload(Sale.customer))
        .filter(Sale.id == sale_id)
        .first()
    )
    if not sale:
        raise HTTPException(status_code=404, detail="Sale invoice not found.")
    if sale.status == "returned":
        raise HTTPException(status_code=400, detail="Invoice is already returned.")

    for it in sale.items:
        prod = db.query(Product).filter(Product.id == it.product_id).first()
        if prod:
            bs = get_or_create_branch_stock(db, sale.branch_id, prod.id)
            bs.stock_qty = round(float(bs.stock_qty) + float(it.qty), 4)
            sync_product_total_stock(db, prod)

    if sale.customer and sale.paid_amount < sale.grand_total:
        unpaid = round(float(sale.grand_total) - float(sale.paid_amount), 2)
        sale.customer.khata_balance = max(0.0, round(float(sale.customer.khata_balance) - unpaid, 2))

    sale.status = "returned"
    db.commit()
    log_audit(db, user.username, "RETURN_SALE", f"Returned invoice {sale.invoice_no} and restored stock.")
    return {"message": f"Invoice {sale.invoice_no} returned and stock restored.", "status": "returned"}


# ---------------------------------------------------------------------------
# 8. EXPENSES
# ---------------------------------------------------------------------------
@app.get("/api/expenses")
def list_expenses(
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    expenses = db.query(Expense).order_by(Expense.id.desc()).limit(200).all()
    return [
        {
            "id": e.id,
            "category": e.category,
            "amount": round(float(e.amount), 2),
            "note": e.note or "",
            "created_at": e.created_at.isoformat() if e.created_at else None,
        }
        for e in expenses
    ]


@app.post("/api/expenses", status_code=201)
def create_expense(
    payload: ExpenseCreate,
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    e = Expense(category=payload.category.strip(), amount=round(float(payload.amount), 2), note=payload.note.strip())
    db.add(e)
    db.commit()
    db.refresh(e)
    log_audit(db, user.username, "ADD_EXPENSE", f"Recorded expense {e.category}: Rs. {e.amount:.2f} ({e.note}).")
    return {"id": e.id, "category": e.category, "amount": e.amount, "note": e.note}


@app.delete("/api/expenses/{expense_id}")
def delete_expense(
    expense_id: int,
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    e = db.query(Expense).filter(Expense.id == expense_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="Expense not found.")
    db.delete(e)
    db.commit()
    log_audit(db, user.username, "DELETE_EXPENSE", f"Deleted expense ID {expense_id} ({e.category}: Rs. {e.amount:.2f}).")
    return {"message": "Expense deleted."}


# ---------------------------------------------------------------------------
# 9. DASHBOARD, PRODUCT-WISE PROFIT CALCULATOR, EXCEL EXPORT & AUDIT LOGS
# ---------------------------------------------------------------------------
@app.get("/api/dashboard")
def get_dashboard(
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    completed_sales = db.query(Sale).filter(Sale.status == "completed").all()
    total_revenue = round(sum(float(s.grand_total or 0.0) for s in completed_sales), 2)
    total_cost = round(sum(float(s.total_cost or 0.0) for s in completed_sales), 2)
    total_expenses = round(float(db.query(func.coalesce(func.sum(Expense.amount), 0.0)).scalar() or 0.0), 2)
    net_profit = round(total_revenue - total_cost - total_expenses, 2)

    khata_receivable = round(
        float(db.query(func.coalesce(func.sum(Customer.khata_balance), 0.0)).scalar() or 0.0), 2
    )
    supplier_payable = round(
        float(db.query(func.coalesce(func.sum(Supplier.payable_balance), 0.0)).scalar() or 0.0), 2
    )

    active_products = db.query(Product).filter(Product.is_active == True).all()
    low_stock_items = [p for p in active_products if float(p.stock_qty) <= float(p.low_stock_alert)]

    expiry_alerts = []
    for p in active_products:
        days_left, exp_status = parse_expiry_status(p.expiry_date or "")
        if exp_status in ("expired", "expiring_30", "expiring_60"):
            expiry_alerts.append(
                {
                    "product_id": p.id,
                    "sku": p.sku,
                    "name": p.name,
                    "urdu_name": p.urdu_name or "",
                    "batch_no": p.batch_no or "",
                    "rack_location": p.rack_location or "",
                    "stock_qty": round(float(p.stock_qty), 4),
                    "unit": p.unit,
                    "expiry_date": p.expiry_date,
                    "days_to_expiry": days_left,
                    "status": exp_status,
                }
            )
    expiry_alerts.sort(key=lambda x: x["days_to_expiry"] if x["days_to_expiry"] is not None else 9999)

    today_start = datetime.combine(date.today(), datetime.min.time())
    today_sales = [s for s in completed_sales if s.created_at and s.created_at >= today_start]
    today_revenue = round(sum(float(s.grand_total or 0.0) for s in today_sales), 2)
    today_cost = round(sum(float(s.total_cost or 0.0) for s in today_sales), 2)
    today_expenses = round(
        float(
            db.query(func.coalesce(func.sum(Expense.amount), 0.0))
            .filter(Expense.created_at >= today_start)
            .scalar()
            or 0.0
        ),
        2,
    )

    settings = get_store_settings_row(db)
    slow_days = int(settings.slow_stock_days or 30)
    last_sold_map = get_last_sold_map(db)
    now_utc = datetime.utcnow()

    low_stock_alerts = [
        {
            "product_id": p.id,
            "sku": p.sku,
            "name": p.name,
            "urdu_name": p.urdu_name or "",
            "rack_location": p.rack_location or "",
            "stock_qty": round(float(p.stock_qty), 4),
            "low_stock_alert": round(float(p.low_stock_alert), 4),
            "unit": p.unit,
        }
        for p in low_stock_items
    ]

    slow_stock_alerts = []
    for p in active_products:
        if float(p.stock_qty or 0.0) <= 0:
            continue
        last_dt = last_sold_map.get(p.id)
        days_idle = (now_utc - last_dt).days if last_dt else None
        if days_idle is None or days_idle >= slow_days:
            slow_stock_alerts.append(
                {
                    "product_id": p.id,
                    "sku": p.sku,
                    "name": p.name,
                    "urdu_name": p.urdu_name or "",
                    "rack_location": p.rack_location or "",
                    "stock_qty": round(float(p.stock_qty), 4),
                    "unit": p.unit,
                    "stock_value": round(float(p.stock_qty) * float(p.cost_price or 0.0), 2),
                    "last_sold_at": last_dt.isoformat() if last_dt else None,
                    "days_since_last_sale": days_idle,
                }
            )
    slow_stock_alerts.sort(key=lambda x: x["days_since_last_sale"] if x["days_since_last_sale"] is not None else 99999, reverse=True)

    return {
        "total_revenue": total_revenue,
        "total_cost": total_cost,
        "total_expenses": total_expenses,
        "net_profit": net_profit,
        "customer_khata_receivable": khata_receivable,
        "supplier_payable": supplier_payable,
        "low_stock_count": len(low_stock_items),
        "slow_stock_count": len(slow_stock_alerts),
        "slow_stock_days": slow_days,
        "expiring_count": len(expiry_alerts),
        "sales_count": len(completed_sales),
        "today_revenue": today_revenue,
        "today_profit": round(today_revenue - today_cost - today_expenses, 2),
        "today_expenses": today_expenses,
        "today_bills": len(today_sales),
        "expiry_alerts": expiry_alerts,
        "low_stock_alerts": low_stock_alerts,
        "slow_stock_alerts": slow_stock_alerts,
    }


@app.get("/api/reports/product-sales")
def product_wise_sales_report(
    q: str = Query(default=""),
    category: str = Query(default=""),
    period: str = Query(default="30d"),  # today / 7d / 30d / all / custom
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    now = datetime.utcnow()
    dt_start: Optional[datetime] = None
    dt_end: Optional[datetime] = None

    if period == "today":
        dt_start = datetime.combine(date.today(), datetime.min.time())
    elif period == "7d":
        dt_start = now - timedelta(days=7)
    elif period == "30d":
        dt_start = now - timedelta(days=30)
    elif period == "custom":
        if start_date:
            try:
                dt_start = datetime.combine(date.fromisoformat(start_date[:10]), datetime.min.time())
            except ValueError:
                pass
        if end_date:
            try:
                dt_end = datetime.combine(date.fromisoformat(end_date[:10]), datetime.max.time())
            except ValueError:
                pass

    sale_q = (
        db.query(SaleItem)
        .join(Sale, Sale.id == SaleItem.sale_id)
        .join(Product, Product.id == SaleItem.product_id)
        .options(joinedload(SaleItem.product), joinedload(SaleItem.sale))
        .filter(Sale.status == "completed")
    )
    if dt_start:
        sale_q = sale_q.filter(Sale.created_at >= dt_start)
    if dt_end:
        sale_q = sale_q.filter(Sale.created_at <= dt_end)

    items = sale_q.all()
    q_low = q.strip().lower()
    cat_low = category.strip().lower()

    agg: dict[int, dict] = {}
    for it in items:
        p = it.product
        if not p:
            continue
        if cat_low and cat_low != "all" and (p.category or "").lower() != cat_low:
            continue
        if q_low:
            haystack = " ".join(
                [p.name or "", p.urdu_name or "", p.alias_names or "", p.barcode or "", p.sku or "", p.category or ""]
            ).lower()
            if q_low not in haystack:
                continue

        if p.id not in agg:
            agg[p.id] = {
                "product_id": p.id,
                "sku": p.sku,
                "barcode": p.barcode,
                "name": p.name,
                "urdu_name": p.urdu_name or "",
                "category": p.category,
                "unit": p.unit,
                "qty_sold": 0.0,
                "total_sales": 0.0,
                "total_cost": 0.0,
                "profit": 0.0,
                "margin_pct": 0.0,
                "bills_count": set(),
            }
        rec = agg[p.id]
        rec["qty_sold"] += float(it.qty or 0.0)
        rec["total_sales"] += float(it.line_total or 0.0)
        rec["total_cost"] += float(it.qty or 0.0) * float(it.cost_price or 0.0)
        rec["bills_count"].add(it.sale_id)

    rows = []
    tot_qty = 0.0
    tot_sales = 0.0
    tot_cost = 0.0

    for rec in agg.values():
        sales_val = round(rec["total_sales"], 2)
        cost_val = round(rec["total_cost"], 2)
        profit_val = round(sales_val - cost_val, 2)
        margin = round((profit_val / sales_val * 100.0), 2) if sales_val > 0 else 0.0
        qty_val = round(rec["qty_sold"], 4)

        tot_qty += qty_val
        tot_sales += sales_val
        tot_cost += cost_val

        rows.append(
            {
                "product_id": rec["product_id"],
                "sku": rec["sku"],
                "barcode": rec["barcode"],
                "name": rec["name"],
                "urdu_name": rec["urdu_name"],
                "category": rec["category"],
                "unit": rec["unit"],
                "qty_sold": qty_val,
                "bills_count": len(rec["bills_count"]),
                "total_sales": sales_val,
                "total_cost": cost_val,
                "profit": profit_val,
                "margin_pct": margin,
            }
        )

    rows.sort(key=lambda r: r["profit"], reverse=True)
    tot_sales = round(tot_sales, 2)
    tot_cost = round(tot_cost, 2)
    tot_profit = round(tot_sales - tot_cost, 2)
    tot_margin = round((tot_profit / tot_sales * 100.0), 2) if tot_sales > 0 else 0.0

    return {
        "period": period,
        "query": q,
        "category": category,
        "totals": {
            "qty_sold": round(tot_qty, 4),
            "total_sales": tot_sales,
            "total_cost": tot_cost,
            "total_profit": tot_profit,
            "margin_pct": tot_margin,
        },
        "products": rows,
    }


@app.get("/api/export/excel")
def export_excel(
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    wb = Workbook()
    header_fill = PatternFill(start_color="0F5132", end_color="0F5132", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    title_font = Font(bold=True, color="0F5132", size=14)

    def style_sheet(ws, headers):
        ws.append(headers)
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=ws.max_row, column=col_idx)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.freeze_panes = f"A{ws.max_row + 1}"

    def auto_width(ws):
        for col in ws.columns:
            max_len = 0
            col_letter = get_column_letter(col[0].column)
            for cell in col:
                val = str(cell.value or "")
                max_len = max(max_len, len(val))
            ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 42)

    # Sheet 1: Summary
    dash = get_dashboard(user=user, db=db)
    ws_sum = wb.active
    ws_sum.title = "Summary"
    store_cfg = get_store_settings_row(db)
    ws_sum.append([f"{store_cfg.shop_name} — Nexora POS v2.6 Report"])
    ws_sum["A1"].font = title_font
    ws_sum.append(["Generated At", datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"), "Generated By", user.full_name])
    ws_sum.append([])
    style_sheet(ws_sum, ["Metric", "Value"])
    summary_rows = [
        ("Total Revenue (Rs.)", dash["total_revenue"]),
        ("Total Cost of Goods (Rs.)", dash["total_cost"]),
        ("Total Expenses (Rs.)", dash["total_expenses"]),
        ("Net Profit (Rs.)", dash["net_profit"]),
        ("Total Balance Due Receivable (Rs.)", dash["customer_khata_receivable"]),
        ("Supplier Payable (Rs.)", dash["supplier_payable"]),
        ("Low Stock Items Count", dash["low_stock_count"]),
        ("Expiring / Expired Items Count", dash["expiring_count"]),
        ("Completed Bills Count", dash["sales_count"]),
    ]
    for r in summary_rows:
        ws_sum.append(list(r))
    auto_width(ws_sum)

    # Sheet 2: Sales
    ws_sales = wb.create_sheet("Sales")
    style_sheet(
        ws_sales,
        [
            "Invoice No",
            "Date",
            "Branch",
            "Cashier",
            "Customer",
            "Subtotal",
            "Grinding Fee",
            "Discount",
            "Tax",
            "Grand Total",
            "Cost",
            "Payment Method",
            "Status",
        ],
    )
    sales = (
        db.query(Sale)
        .options(joinedload(Sale.branch), joinedload(Sale.customer))
        .order_by(Sale.id.desc())
        .all()
    )
    for s in sales:
        ws_sales.append(
            [
                s.invoice_no,
                s.created_at.strftime("%Y-%m-%d %H:%M") if s.created_at else "",
                s.branch.name if s.branch else "",
                s.cashier_name,
                s.customer.name if s.customer else "Walk-in Customer",
                round(float(s.subtotal), 2),
                round(float(s.grinding_mixing_fee), 2),
                round(float(s.discount), 2),
                round(float(s.tax_total), 2),
                round(float(s.grand_total), 2),
                round(float(s.total_cost), 2),
                s.payment_method,
                s.status,
            ]
        )
    auto_width(ws_sales)

    # Sheet 3: Herbal_Inventory
    ws_inv = wb.create_sheet("Herbal_Inventory")
    style_sheet(
        ws_inv,
        [
            "SKU",
            "Barcode",
            "Name",
            "Urdu Name",
            "Category",
            "Type",
            "Unit",
            "Rack Location",
            "Brand/Origin",
            "Batch No",
            "Expiry Date",
            "Cost Price",
            "Sale Price",
            "Stock Qty",
            "Low Stock Alert",
        ],
    )
    for p in db.query(Product).filter(Product.is_active == True).order_by(Product.name.asc()).all():
        ws_inv.append(
            [
                p.sku,
                p.barcode,
                p.name,
                p.urdu_name or "",
                p.category,
                p.item_type,
                p.unit,
                p.rack_location or "",
                p.brand_or_origin or "",
                p.batch_no or "",
                p.expiry_date or "",
                round(float(p.cost_price), 2),
                round(float(p.sale_price), 2),
                round(float(p.stock_qty), 4),
                round(float(p.low_stock_alert), 4),
            ]
        )
    auto_width(ws_inv)

    # Sheet 4: Expiry_Alerts
    ws_exp = wb.create_sheet("Expiry_Alerts")
    style_sheet(
        ws_exp,
        ["SKU", "Product Name", "Urdu Name", "Batch No", "Rack Location", "Stock Qty", "Unit", "Expiry Date", "Days Left", "Status"],
    )
    for a in dash["expiry_alerts"]:
        ws_exp.append(
            [
                a["sku"],
                a["name"],
                a["urdu_name"],
                a["batch_no"],
                a["rack_location"],
                a["stock_qty"],
                a["unit"],
                a["expiry_date"],
                a["days_to_expiry"],
                a["status"],
            ]
        )
    auto_width(ws_exp)

    # Sheet 5: Customers_Khata
    ws_cust = wb.create_sheet("Balance_Due")
    style_sheet(ws_cust, ["Name", "Type", "Phone", "Address", "Credit Limit (Rs.)", "Balance Due (Rs.)"])
    for c in db.query(Customer).order_by(Customer.khata_balance.desc()).all():
        ws_cust.append(
            [c.name, c.customer_type, c.phone or "", c.address or "", round(float(c.credit_limit), 2), round(float(c.khata_balance), 2)]
        )
    auto_width(ws_cust)

    # Sheet 6: Suppliers_Payable
    ws_sup = wb.create_sheet("Suppliers_Payable")
    style_sheet(ws_sup, ["Supplier Name", "Company", "Phone", "Specialty", "Payable Balance (Rs.)"])
    for s in db.query(Supplier).order_by(Supplier.payable_balance.desc()).all():
        ws_sup.append([s.name, s.company or "", s.phone or "", s.specialty or "", round(float(s.payable_balance), 2)])
    auto_width(ws_sup)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    log_audit(db, user.username, "EXPORT_EXCEL", "Exported 6-sheet PansaarPOS Excel report.")
    filename = f"NexoraPOS_Report_{date.today().isoformat()}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )



# ---------------------------------------------------------------------------
# 9B. BULK EXCEL PRODUCT IMPORT & EXPORT
# ---------------------------------------------------------------------------
@app.get("/api/products/export/excel")
def export_products_excel(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wb = Workbook()
    ws = wb.active
    ws.title = "Products"
    header_fill = PatternFill(start_color="0F5132", end_color="0F5132", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    headers = [
        "SKU", "Barcode", "Name", "Botanical_Name", "Aliases", "Category",
        "Item_Type", "Unit", "Rack_Location", "Brand_Or_Origin", "Batch_No",
        "Expiry_Date", "Cost_Price", "Sale_Price", "Tax_Rate", "Stock_Qty", "Low_Stock_Alert",
    ]
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for p in db.query(Product).filter(Product.is_active == True).order_by(Product.name.asc()).all():
        ws.append([
            p.sku, p.barcode, p.name, p.urdu_name or "", p.alias_names or "", p.category,
            p.item_type, p.unit, p.rack_location or "", p.brand_or_origin or "", p.batch_no or "",
            p.expiry_date or "", round(float(p.cost_price), 2), round(float(p.sale_price), 2),
            round(float(p.tax_rate), 2), round(float(p.stock_qty), 4), round(float(p.low_stock_alert), 4),
        ])

    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = max((len(str(c.value or "")) for c in col), default=12)
        ws.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 36)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    log_audit(db, user.username, "EXPORT_PRODUCTS_EXCEL", "Exported products workbook for editing/import.")
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="NexoraPOS_Products_Template.xlsx"'},
    )


@app.post("/api/products/import/excel")
async def import_products_excel(
    file: UploadFile = File(...),
    branch_id: Optional[int] = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    content = await file.read()
    try:
        wb = load_workbook(io.BytesIO(content), data_only=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid Excel (.xlsx) file: {exc}")

    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if len(rows) < 2:
        raise HTTPException(status_code=400, detail="Excel file has no product rows.")

    headers = [str(h or "").strip().lower() for h in rows[0]]
    def col_val(r, key, default=""):
        if key in headers:
            idx = headers.index(key)
            if idx < len(r) and r[idx] is not None:
                return r[idx]
        return default

    branches = db.query(Branch).order_by(Branch.id.asc()).all()
    target_branch_id = branch_id or (branches[0].id if branches else None)

    imported = 0
    updated = 0
    errors = []

    for row_num, r in enumerate(rows[1:], start=2):
        name = str(col_val(r, "name", "")).strip()
        if not name:
            continue
        sku = str(col_val(r, "sku", f"SKU-{row_num}-{int(datetime.utcnow().timestamp()) % 10000}")).strip()
        barcode = str(col_val(r, "barcode", f"8961{row_num:04d}{int(datetime.utcnow().timestamp()) % 10000:04d}")).strip()

        try:
            cost_price = float(col_val(r, "cost_price", 0) or 0)
            sale_price = float(col_val(r, "sale_price", 0) or 0)
            tax_rate = float(col_val(r, "tax_rate", 0) or 0)
            stock_qty = float(col_val(r, "stock_qty", 0) or 0)
            low_alert = float(col_val(r, "low_stock_alert", 1) or 1)
        except ValueError as exc:
            errors.append(f"Row {row_num} ({name}): invalid numeric value ({exc}).")
            continue

        existing = db.query(Product).filter((Product.sku == sku) | (Product.barcode == barcode)).first()
        if existing:
            existing.name = name
            existing.urdu_name = str(col_val(r, "botanical_name", col_val(r, "urdu_name", existing.urdu_name or ""))).strip()
            existing.alias_names = str(col_val(r, "aliases", existing.alias_names or "")).strip()
            existing.category = str(col_val(r, "category", existing.category)).strip() or existing.category
            existing.item_type = str(col_val(r, "item_type", existing.item_type)).strip() or existing.item_type
            existing.unit = str(col_val(r, "unit", existing.unit)).strip() or existing.unit
            existing.rack_location = str(col_val(r, "rack_location", existing.rack_location or "")).strip()
            existing.brand_or_origin = str(col_val(r, "brand_or_origin", existing.brand_or_origin or "")).strip()
            existing.batch_no = str(col_val(r, "batch_no", existing.batch_no or "")).strip()
            existing.expiry_date = str(col_val(r, "expiry_date", existing.expiry_date or "")).strip()[:10]
            existing.cost_price = round(cost_price, 2)
            existing.sale_price = round(sale_price, 2)
            existing.tax_rate = round(tax_rate, 2)
            existing.low_stock_alert = round(low_alert, 4)
            existing.is_active = True
            if target_branch_id and stock_qty > 0:
                bs = get_or_create_branch_stock(db, target_branch_id, existing.id)
                bs.stock_qty = round(stock_qty, 4)
                sync_product_total_stock(db, existing)
            updated += 1
        else:
            prod = Product(
                sku=sku,
                barcode=barcode,
                name=name,
                urdu_name=str(col_val(r, "botanical_name", col_val(r, "urdu_name", ""))).strip(),
                alias_names=str(col_val(r, "aliases", "")).strip(),
                category=str(col_val(r, "category", "Jari Booti (Herbs)")).strip() or "Jari Booti (Herbs)",
                item_type=str(col_val(r, "item_type", "loose_weight")).strip() or "loose_weight",
                unit=str(col_val(r, "unit", "kg")).strip() or "kg",
                rack_location=str(col_val(r, "rack_location", "")).strip(),
                brand_or_origin=str(col_val(r, "brand_or_origin", "")).strip(),
                batch_no=str(col_val(r, "batch_no", "")).strip(),
                expiry_date=str(col_val(r, "expiry_date", "")).strip()[:10],
                cost_price=round(cost_price, 2),
                sale_price=round(sale_price, 2),
                tax_rate=round(tax_rate, 2),
                stock_qty=round(stock_qty, 4),
                low_stock_alert=round(low_alert, 4),
                is_active=True,
            )
            db.add(prod)
            db.flush()
            for b in branches:
                qty = round(stock_qty, 4) if b.id == target_branch_id else 0.0
                db.add(BranchStock(branch_id=b.id, product_id=prod.id, stock_qty=qty))
            imported += 1

    db.commit()
    log_audit(db, user.username, "IMPORT_PRODUCTS_EXCEL", f"Imported {imported} new, updated {updated} products from Excel.")
    return {"imported": imported, "updated": updated, "errors": errors}


# ---------------------------------------------------------------------------
# 9C. GMAIL / MULTI-DEVICE CLOUD SYNC SNAPSHOT (JSON EXPORT & RESTORE)
# ---------------------------------------------------------------------------
@app.get("/api/sync/export")
def export_sync_snapshot(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_store_settings_row(db)
    s.last_synced_at = datetime.utcnow().isoformat()
    db.commit()
    return {
        "app": "Nexora POS",
        "version": "3.0",
        "exported_at": s.last_synced_at,
        "sync_email": s.sync_email or "",
        "settings": {
            "shop_name": s.shop_name,
            "shop_urdu_name": s.shop_urdu_name or "",
            "shop_address": s.shop_address or "",
            "shop_phone": s.shop_phone or "",
            "receipt_footer": s.receipt_footer or "",
            "slow_stock_days": int(s.slow_stock_days or 30),
        },
        "products": [
            {
                "sku": p.sku, "barcode": p.barcode, "name": p.name, "urdu_name": p.urdu_name or "",
                "alias_names": p.alias_names or "", "category": p.category, "item_type": p.item_type,
                "unit": p.unit, "rack_location": p.rack_location or "", "brand_or_origin": p.brand_or_origin or "",
                "batch_no": p.batch_no or "", "expiry_date": p.expiry_date or "",
                "cost_price": float(p.cost_price or 0), "sale_price": float(p.sale_price or 0),
                "tax_rate": float(p.tax_rate or 0), "stock_qty": float(p.stock_qty or 0),
                "low_stock_alert": float(p.low_stock_alert or 0), "is_active": bool(p.is_active),
            }
            for p in db.query(Product).all()
        ],
        "customers": [
            {
                "name": c.name, "phone": c.phone or "", "address": c.address or "",
                "customer_type": c.customer_type, "credit_limit": float(c.credit_limit or 0),
                "khata_balance": float(c.khata_balance or 0),
            }
            for c in db.query(Customer).all()
        ],
        "suppliers": [
            {
                "name": sup.name, "company": sup.company or "", "phone": sup.phone or "",
                "specialty": sup.specialty or "", "payable_balance": float(sup.payable_balance or 0),
            }
            for sup in db.query(Supplier).all()
        ],
        "expenses": [
            {"category": e.category, "amount": float(e.amount or 0), "note": e.note or ""}
            for e in db.query(Expense).all()
        ],
    }


@app.post("/api/sync/import")
def import_sync_snapshot(payload: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_store_settings_row(db)
    if "settings" in payload and isinstance(payload["settings"], dict):
        st = payload["settings"]
        s.shop_name = st.get("shop_name", s.shop_name)
        s.shop_urdu_name = st.get("shop_urdu_name", s.shop_urdu_name)
        s.shop_address = st.get("shop_address", s.shop_address)
        s.shop_phone = st.get("shop_phone", s.shop_phone)
        s.receipt_footer = st.get("receipt_footer", s.receipt_footer)
        s.slow_stock_days = int(st.get("slow_stock_days", s.slow_stock_days or 30))

    branches = db.query(Branch).order_by(Branch.id.asc()).all()
    main_b = branches[0] if branches else None
    p_count = 0
    for pd in payload.get("products", []):
        sku = pd.get("sku")
        if not sku:
            continue
        existing = db.query(Product).filter(Product.sku == sku).first()
        if existing:
            for k in ("name", "urdu_name", "alias_names", "category", "item_type", "unit", "rack_location", "brand_or_origin", "batch_no", "expiry_date", "cost_price", "sale_price", "tax_rate", "stock_qty", "low_stock_alert", "is_active"):
                if k in pd:
                    setattr(existing, k, pd[k])
        else:
            np = Product(**{k: pd[k] for k in ("sku", "barcode", "name", "urdu_name", "alias_names", "category", "item_type", "unit", "rack_location", "brand_or_origin", "batch_no", "expiry_date", "cost_price", "sale_price", "tax_rate", "stock_qty", "low_stock_alert", "is_active") if k in pd})
            db.add(np)
            db.flush()
            if main_b:
                db.add(BranchStock(branch_id=main_b.id, product_id=np.id, stock_qty=float(pd.get("stock_qty", 0))))
        p_count += 1

    c_count = 0
    for cd in payload.get("customers", []):
        name = cd.get("name")
        if not name:
            continue
        existing = db.query(Customer).filter(Customer.name == name).first()
        if existing:
            existing.phone = cd.get("phone", existing.phone)
            existing.address = cd.get("address", existing.address)
            existing.credit_limit = float(cd.get("credit_limit", existing.credit_limit))
            existing.khata_balance = float(cd.get("khata_balance", existing.khata_balance))
        else:
            db.add(Customer(name=name, phone=cd.get("phone", ""), address=cd.get("address", ""), customer_type=cd.get("customer_type", "Regular"), credit_limit=float(cd.get("credit_limit", 0)), khata_balance=float(cd.get("khata_balance", 0))))
        c_count += 1

    s.last_synced_at = datetime.utcnow().isoformat()
    db.commit()
    log_audit(db, user.username, "CLOUD_SYNC_IMPORT", f"Synced {p_count} products & {c_count} customers from cloud snapshot.")
    return {"synced_products": p_count, "synced_customers": c_count, "last_synced_at": s.last_synced_at}


@app.get("/api/audit-logs")
def list_audit_logs(
    user: User = Depends(require_roles(["admin", "manager"])),
    db: Session = Depends(get_db),
):
    logs = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(250).all()
    return [
        {
            "id": l.id,
            "actor": l.actor,
            "action": l.action,
            "details": l.details,
            "created_at": l.created_at.isoformat() if l.created_at else None,
        }
        for l in logs
    ]


# ---------------------------------------------------------------------------
# 10. STAFF & ROLES (ADMIN ONLY)
# ---------------------------------------------------------------------------
@app.get("/api/users")
def list_users(
    user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    users = db.query(User).options(joinedload(User.branch)).order_by(User.id.asc()).all()
    return [
        {
            "id": u.id,
            "username": u.username,
            "full_name": u.full_name,
            "role": u.role,
            "branch_id": u.branch_id,
            "branch_name": u.branch.name if u.branch else "",
            "is_active": bool(u.is_active),
            "created_at": u.created_at.isoformat() if u.created_at else None,
        }
        for u in users
    ]


@app.post("/api/users", status_code=201)
def create_user(
    payload: UserCreate,
    user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    role = payload.role.strip().lower()
    if role not in ("admin", "manager", "cashier"):
        raise HTTPException(status_code=400, detail="Role must be admin, manager, or cashier.")
    if db.query(User).filter(User.username == payload.username.strip()).first():
        raise HTTPException(status_code=400, detail="Username already exists.")

    new_user = User(
        username=payload.username.strip(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=role,
        branch_id=payload.branch_id,
        is_active=True,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    log_audit(db, user.username, "CREATE_USER", f"Created staff '{new_user.username}' ({new_user.role}).")
    return {
        "id": new_user.id,
        "username": new_user.username,
        "full_name": new_user.full_name,
        "role": new_user.role,
        "is_active": new_user.is_active,
    }


@app.put("/api/users/{target_id}/toggle")
def toggle_user_active(
    target_id: int,
    user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    if target_id == user.id:
        raise HTTPException(status_code=400, detail="You cannot disable your own active admin account.")
    target = db.query(User).filter(User.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")
    target.is_active = not target.is_active
    db.commit()
    state = "enabled" if target.is_active else "disabled"
    log_audit(db, user.username, "TOGGLE_USER", f"Account '{target.username}' {state}.")
    return {"id": target.id, "username": target.username, "is_active": target.is_active}


@app.put("/api/users/{target_id}")
def update_user(
    target_id: int,
    payload: UserUpdate,
    user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    target = db.query(User).filter(User.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")
    data = payload.model_dump(exclude_unset=True)
    if "is_active" in data and target_id == user.id and not data["is_active"]:
        raise HTTPException(status_code=400, detail="You cannot disable your own active admin account.")
    if "password" in data and data["password"]:
        target.password_hash = hash_password(data.pop("password"))
    else:
        data.pop("password", None)
    if "role" in data:
        if data["role"] not in ("admin", "manager", "cashier"):
            raise HTTPException(status_code=400, detail="Invalid role.")
    for k, v in data.items():
        setattr(target, k, v.strip() if isinstance(v, str) else v)
    db.commit()
    log_audit(db, user.username, "UPDATE_USER", f"Updated staff '{target.username}'.")
    return {"id": target.id, "username": target.username, "role": target.role, "is_active": target.is_active}
