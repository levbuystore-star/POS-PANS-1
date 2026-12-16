from datetime import date, timedelta
from sqlalchemy.orm import Session

from backend.auth import hash_password
from backend.models import (
    Branch,
    BranchStock,
    Customer,
    NuskhaItem,
    NuskhaTemplate,
    Product,
    StoreSetting,
    Supplier,
    User,
)


def seed_database(db: Session) -> None:
    # 1. Seed Branches
    main_branch = db.query(Branch).filter(Branch.name == "Main Pansaar Store & Dawakhana").first()
    if not main_branch:
        main_branch = Branch(
            name="Main Pansaar Store & Dawakhana",
            address="Main Bazar, Near Ghanta Ghar, Lahore",
            phone="0300-1234567",
            tax_number="NTN-PANSAAR-001",
        )
        db.add(main_branch)

    godown_branch = db.query(Branch).filter(Branch.name == "Akbari Godown / Bulk Herbal Store").first()
    if not godown_branch:
        godown_branch = Branch(
            name="Akbari Godown / Bulk Herbal Store",
            address="Akbari Mandi Wholesale Herbs Market, Lahore",
            phone="0301-7654321",
            tax_number="NTN-PANSAAR-002",
        )
        db.add(godown_branch)
    db.commit()
    db.refresh(main_branch)
    db.refresh(godown_branch)

    # 2. Seed Users (admin/admin123, manager/mgr123, cashier/cash123)
    default_users = [
        ("admin", "Hakeem Admin Owner", "admin123", "admin", main_branch.id),
        ("manager", "Tariq Dawakhana Manager", "mgr123", "manager", main_branch.id),
        ("cashier", "Bilal Counter Cashier", "cash123", "cashier", main_branch.id),
    ]
    for username, full_name, pwd, role, b_id in default_users:
        if not db.query(User).filter(User.username == username).first():
            db.add(
                User(
                    username=username,
                    full_name=full_name,
                    password_hash=hash_password(pwd),
                    role=role,
                    branch_id=b_id,
                    is_active=True,
                )
            )
    db.commit()

    # 3. Seed 8 Realistic Pansaar Products across 7 Categories
    today = date.today()
    exp_soon = (today + timedelta(days=20)).isoformat()
    exp_mid = (today + timedelta(days=180)).isoformat()
    exp_long = (today + timedelta(days=365)).isoformat()
    exp_honey = (today + timedelta(days=700)).isoformat()

    if db.query(Product).count() == 0:
        seed_products = [
            {
                "sku": "PNS-KLJ-001",
                "barcode": "896100100101",
                "name": "Kalonji (Black Seed)",
                "urdu_name": "کلونجی",
                "alias_names": "kalonji,black seed,nigella sativa,kala dana,habbatul barakah",
                "category": "Seeds & Tukhm",
                "item_type": "loose_weight",
                "unit": "kg",
                "base_unit_factor": 1000.0,
                "rack_location": "Rack A-01",
                "brand_or_origin": "Desi / Multan",
                "batch_no": "BCH-KLJ-26A",
                "expiry_date": exp_long,
                "cost_price": 1250.0,
                "sale_price": 1800.0,
                "tax_rate": 0.0,
                "main_stock": 8.5,
                "godown_stock": 25.0,
                "low_stock_alert": 3.0,
            },
            {
                "sku": "PNS-ASG-002",
                "barcode": "896100100102",
                "name": "Asgandh Nagori (Ashwagandha)",
                "urdu_name": "اسگندھ ناگوری",
                "alias_names": "asgandh,ashwagandha,withania somnifera,nagori root,taqat booti",
                "category": "Jari Booti (Herbs)",
                "item_type": "loose_weight",
                "unit": "kg",
                "base_unit_factor": 1000.0,
                "rack_location": "Rack A-04",
                "brand_or_origin": "Nagor / Premium Root",
                "batch_no": "BCH-ASG-26B",
                "expiry_date": exp_mid,
                "cost_price": 1900.0,
                "sale_price": 2600.0,
                "tax_rate": 0.0,
                "main_stock": 4.25,
                "godown_stock": 12.0,
                "low_stock_alert": 2.0,
            },
            {
                "sku": "PNS-ZAF-003",
                "barcode": "896100100103",
                "name": "Irani Zafran (Saffron)",
                "urdu_name": "ایرانی زعفران",
                "alias_names": "zafran,saffron,kesar,irani zafran,super negin",
                "category": "Spices & Masalay",
                "item_type": "tola_precious",
                "unit": "tola",
                "base_unit_factor": 11.664,
                "rack_location": "Vault V-01",
                "brand_or_origin": "Mashhad, Iran (Super Negin)",
                "batch_no": "BCH-ZAF-26V",
                "expiry_date": exp_long,
                "cost_price": 7800.0,
                "sale_price": 9800.0,
                "tax_rate": 0.0,
                "main_stock": 6.5,
                "godown_stock": 15.0,
                "low_stock_alert": 2.0,
            },
            {
                "sku": "PNS-HNY-004",
                "barcode": "896100100104",
                "name": "Pure Sidr Honey (Beri Shehad)",
                "urdu_name": "بیری شہد",
                "alias_names": "shehad,shahad,beri honey,sidr honey,khalis shehad",
                "category": "Honey & Murabba",
                "item_type": "loose_weight",
                "unit": "kg",
                "base_unit_factor": 1000.0,
                "rack_location": "Shelf H-02",
                "brand_or_origin": "Karak / Chakwal Raw",
                "batch_no": "BCH-HNY-26H",
                "expiry_date": exp_honey,
                "cost_price": 2600.0,
                "sale_price": 3600.0,
                "tax_rate": 0.0,
                "main_stock": 10.0,
                "godown_stock": 20.0,
                "low_stock_alert": 3.0,
            },
            {
                "sku": "PNS-RBS-005",
                "barcode": "896100100105",
                "name": "Roghan Badam Shirin 120ml",
                "urdu_name": "روغن بادام شیریں",
                "alias_names": "roghan badam,almond oil,sweet almond oil,hamdard oil",
                "category": "Roghan & Oils",
                "item_type": "packed_unit",
                "unit": "bottle",
                "base_unit_factor": 1.0,
                "rack_location": "Shelf O-03",
                "brand_or_origin": "Hamdard",
                "batch_no": "HMD-RBS-882",
                "expiry_date": exp_mid,
                "cost_price": 620.0,
                "sale_price": 820.0,
                "tax_rate": 0.0,
                "main_stock": 18.0,
                "godown_stock": 30.0,
                "low_stock_alert": 6.0,
            },
            {
                "sku": "PNS-BDM-006",
                "barcode": "896100100106",
                "name": "Kagzi Badam Giri (Almond Kernels)",
                "urdu_name": "بادام گری",
                "alias_names": "badam,almond,badam giri,kagzi badam,dry fruit",
                "category": "Dry Fruits & Nuts",
                "item_type": "loose_weight",
                "unit": "kg",
                "base_unit_factor": 1000.0,
                "rack_location": "Rack D-01",
                "brand_or_origin": "Quetta / American Grade-A",
                "batch_no": "BCH-BDM-26D",
                "expiry_date": exp_mid,
                "cost_price": 2300.0,
                "sale_price": 2950.0,
                "tax_rate": 0.0,
                "main_stock": 7.5,
                "godown_stock": 18.0,
                "low_stock_alert": 3.0,
            },
            {
                "sku": "PNS-BZR-007",
                "barcode": "896100100107",
                "name": "Hamdard Sharbat Bazoori Motadil",
                "urdu_name": "شربت بزوری معتدل",
                "alias_names": "sharbat bazoori,bazoori,hamdard sharbat,jigar garmi,unani syrup",
                "category": "Unani Medicines",
                "item_type": "packed_unit",
                "unit": "bottle",
                "base_unit_factor": 1.0,
                "rack_location": "Shelf U-05",
                "brand_or_origin": "Hamdard",
                "batch_no": "HMD-BZR-410",
                "expiry_date": exp_soon,
                "cost_price": 340.0,
                "sale_price": 450.0,
                "tax_rate": 0.0,
                "main_stock": 14.0,
                "godown_stock": 24.0,
                "low_stock_alert": 5.0,
            },
            {
                "sku": "PNS-ISB-008",
                "barcode": "896100100108",
                "name": "Isabgol Husk",
                "urdu_name": "چھلکا اسپغول",
                "alias_names": "isabgol,ispaghol,psyllium husk,chilka ispaghol,hazma",
                "category": "Jari Booti (Herbs)",
                "item_type": "loose_weight",
                "unit": "kg",
                "base_unit_factor": 1000.0,
                "rack_location": "Rack B-02",
                "brand_or_origin": "Premium 98% White Husk",
                "batch_no": "BCH-ISB-26F",
                "expiry_date": exp_long,
                "cost_price": 2100.0,
                "sale_price": 2800.0,
                "tax_rate": 0.0,
                "main_stock": 5.0,
                "godown_stock": 15.0,
                "low_stock_alert": 2.0,
            },
        ]

        for pdata in seed_products:
            main_s = pdata.pop("main_stock")
            godown_s = pdata.pop("godown_stock")
            prod = Product(stock_qty=round(main_s + godown_s, 4), **pdata)
            db.add(prod)
            db.flush()
            db.add(BranchStock(branch_id=main_branch.id, product_id=prod.id, stock_qty=main_s))
            db.add(BranchStock(branch_id=godown_branch.id, product_id=prod.id, stock_qty=godown_s))
        db.commit()

    # 4. Seed 2 Sample Nuskha Templates
    if db.query(NuskhaTemplate).count() == 0:
        kalonji = db.query(Product).filter(Product.sku == "PNS-KLJ-001").first()
        asgandh = db.query(Product).filter(Product.sku == "PNS-ASG-002").first()
        zafran = db.query(Product).filter(Product.sku == "PNS-ZAF-003").first()
        honey = db.query(Product).filter(Product.sku == "PNS-HNY-004").first()
        badam = db.query(Product).filter(Product.sku == "PNS-BDM-006").first()
        isabgol = db.query(Product).filter(Product.sku == "PNS-ISB-008").first()

        if kalonji and isabgol:
            n1 = NuskhaTemplate(
                code="NSK-HZM-01",
                name="Hazma & Gas Safuf",
                urdu_name="ہاضمہ و گیس سفوف",
                category="Safuf",
                default_mixing_fee=100.0,
                instructions="1 chammach neem garam pani ke sath khane ke baad subah o shaam.",
                is_active=True,
            )
            db.add(n1)
            db.flush()
            db.add(
                NuskhaItem(
                    nuskha_id=n1.id,
                    product_id=kalonji.id,
                    product_name=kalonji.name,
                    qty_in_product_unit=0.100,
                    display_weight_label="100g",
                )
            )
            db.add(
                NuskhaItem(
                    nuskha_id=n1.id,
                    product_id=isabgol.id,
                    product_name=isabgol.name,
                    qty_in_product_unit=0.100,
                    display_weight_label="100g",
                )
            )

        if asgandh and honey and badam and zafran:
            n2 = NuskhaTemplate(
                code="NSK-TQT-02",
                name="Taqat & Immunity Herbal Mix",
                urdu_name="طاقت و قوت مدافعت ہربل مکس",
                category="Majoon",
                default_mixing_fee=250.0,
                instructions="1 chota chammach subah nahar munh neem garam doodh ke sath.",
                is_active=True,
            )
            db.add(n2)
            db.flush()
            db.add(
                NuskhaItem(
                    nuskha_id=n2.id,
                    product_id=asgandh.id,
                    product_name=asgandh.name,
                    qty_in_product_unit=0.100,
                    display_weight_label="100g",
                )
            )
            db.add(
                NuskhaItem(
                    nuskha_id=n2.id,
                    product_id=badam.id,
                    product_name=badam.name,
                    qty_in_product_unit=0.150,
                    display_weight_label="150g",
                )
            )
            db.add(
                NuskhaItem(
                    nuskha_id=n2.id,
                    product_id=honey.id,
                    product_name=honey.name,
                    qty_in_product_unit=0.250,
                    display_weight_label="250g",
                )
            )
            db.add(
                NuskhaItem(
                    nuskha_id=n2.id,
                    product_id=zafran.id,
                    product_name=zafran.name,
                    qty_in_product_unit=0.25,
                    display_weight_label="0.25 Tola",
                )
            )
        db.commit()

    # 5. Seed Customers
    if db.query(Customer).count() == 0:
        db.add_all(
            [
                Customer(
                    name="Walk-in Customer",
                    phone="",
                    address="Counter Sale",
                    customer_type="Walk-in",
                    credit_limit=0.0,
                    khata_balance=0.0,
                ),
                Customer(
                    name="Haji Muhammad Akram",
                    phone="0300-4455667",
                    address="Model Town, Lahore",
                    customer_type="Regular",
                    credit_limit=25000.0,
                    khata_balance=3200.0,
                ),
                Customer(
                    name="Hakeem Tariq Mahmood (Shifa Dawakhana)",
                    phone="0321-8899001",
                    address="Ichhra Bazar, Lahore",
                    customer_type="Hakeem_Wholesale",
                    credit_limit=150000.0,
                    khata_balance=14500.0,
                ),
            ]
        )
        db.commit()

    # 6. Seed Suppliers
    if db.query(Supplier).count() == 0:
        db.add_all(
            [
                Supplier(
                    name="Mian Rashid Herbal Traders",
                    company="Akbari Mandi Wholesale Herbs",
                    phone="0333-4123456",
                    specialty="Jari Booti, Seeds, Dry Fruits & Zafran",
                    payable_balance=42000.0,
                ),
                Supplier(
                    name="Salman Unani Agency",
                    company="Hamdard & Qarshi Distributor",
                    phone="0302-9988776",
                    specialty="Unani Medicines, Sharbat, Roghan & Majoon",
                    payable_balance=18500.0,
                ),
            ]
        )
        db.commit()

    # 7. Seed Store Settings
    if db.query(StoreSetting).count() == 0:
        db.add(
            StoreSetting(
                shop_name="Main Pansaar Store & Dawakhana",
                shop_urdu_name="پنسار سٹور اینڈ دواخانہ",
                shop_address="Main Bazar, Near Ghanta Ghar, Lahore",
                shop_phone="0300-1234567",
                receipt_footer="Shukriya! Allah aapko shifa ata farmaye.",
                slow_stock_days=30,
            )
        )
        db.commit()
