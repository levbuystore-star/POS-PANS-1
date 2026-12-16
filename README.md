# PansaarPOS — Herbal & Unani Dawakhana Edition v2.6

All-in-one Pansaar Store, Jari Booti, Dry Fruits & Unani Dawakhana Management System built with **FastAPI**, **SQLAlchemy** (offline SQLite default + multi-counter MySQL via `.env`), and **HTML5/CSS3/Vanilla JS**, packaged with GitHub Actions for **Windows `.exe` (PyInstaller)** and **Android `.apk` (Capacitor 6)**.

## Default Login Accounts
| Role | Username | Password | Access |
| :--- | :--- | :--- | :--- |
| **Admin** | `admin` | `admin123` | Full system access, Staff CRUD, Branches |
| **Manager** | `manager` | `mgr123` | Inventory, Nuskhas, Purchases, Transfers, Returns, Profit Reports, Excel |
| **Cashier** | `cashier` | `cash123` | POS Billing (Tolai Weight/Rupee Calculator & Nuskha Mix), Customers, Sales View (cost hidden) |

## Quick Start (Windows PC)
1. Install **Python 3.10+**.
2. Double-click `start_pos.bat` (auto-creates `.venv`, installs `requirements.txt`, seeds SQLite database, and opens `http://127.0.0.1:8000`).
3. Or run manually:
   ```bash
   pip install -r requirements.txt
   python desktop_launcher.py
   ```

## Connecting Android APK / Shop Wi-Fi Tablets (LAN Mode)
1. Start PansaarPOS on the main shop PC (`start_pos.bat` or `PansaarPOS_Dawakhana_Edition.exe`).
2. Note the **Android / LAN URL** printed in the console (e.g. `http://192.168.1.10:8000`).
3. Ensure Windows Firewall allows TCP port `8000` on Private networks.
4. Open the **PansaarPOS Dawakhana** Android APK (or phone browser), enter `http://192.168.1.10:8000` in the **Server URL** field on the login screen, and sign in.

## Multi-Counter MySQL Sync Setup
1. Copy `.env.example` to `.env`.
2. Create an empty UTF-8 MySQL database:
   ```sql
   CREATE DATABASE pansaarpos CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   ```
3. Uncomment and edit `DATABASE_URL` in `.env`:
   ```env
   DATABASE_URL=mysql+pymysql://root:yourpassword@127.0.0.1:3306/pansaarpos?charset=utf8mb4
   ```
4. Restart `desktop_launcher.py` — all 15 normalized tables and seed records are created automatically.

## Keyboard Shortcuts (POS Counter)
- `F2` — Focus Search / Barcode Scanner
- `F4` — Clear Current Bill
- `F6` — Open Nuskha / Custom Herbal Mix Selector
- `F8` — Complete Bill & Open 80mm Bilingual Receipt

## Building Standalone Windows `.exe` & Android `.apk`
- **Local Windows `.exe`:** Double-click `build_windows_exe.bat` → outputs `dist\PansaarPOS_Dawakhana_Edition.exe`.
- **GitHub Actions (Automated):** Push this repository to GitHub; the workflows in `.github/workflows/build-exe.yml` and `.github/workflows/build-android-apk.yml` automatically build and upload `PansaarPOS_Dawakhana_Edition.exe` and `PansaarPOS_Dawakhana_Edition.apk` as downloadable artifacts.
