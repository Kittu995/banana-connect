# Banana Connect – Farmer to Export Market

A responsive, multilingual (**English, Telugu, Hindi**) web application built with **HTML, CSS, JavaScript, Bootstrap 5, Python Flask, MySQL, and Google Maps API** that connects banana farmers directly with export dealers and GPS-tracked transport drivers.

> **Data Integrity Policy:** No simulated GPS coordinates, simulated market prices, or fake payment records are seeded or treated as real data. Market prices come from Admin-verified entries in MySQL, vehicle GPS coordinates come directly from the driver's device Geolocation API, and payments are computed from actual agreed orders.

---

## Folder Structure

```text
KBB/
├── .env.example
├── .gitignore
├── .vscode/
│   ├── launch.json
│   └── settings.json
├── README.md
├── requirements.txt
├── run.py
├── scripts/
│   └── init_db.py
├── database/
│   └── schema.sql
└── app/
    ├── __init__.py
    ├── auth.py
    ├── config.py
    ├── db.py
    ├── utils.py
    ├── routes/
    │   ├── __init__.py
    │   ├── admin_routes.py
    │   ├── auth_routes.py
    │   ├── dealer_routes.py
    │   ├── driver_routes.py
    │   ├── farmer_routes.py
    │   ├── main.py
    │   ├── payment_routes.py
    │   └── tracking_routes.py
    ├── static/
    │   ├── css/style.css
    │   ├── js/
    │   │   ├── calculator.js
    │   │   ├── i18n.js
    │   │   ├── main.js
    │   │   └── tracking.js
    │   └── uploads/bananas/.gitkeep
    └── templates/
        ├── base.html
        ├── index.html
        ├── login.html
        ├── register.html
        ├── admin_setup.html
        ├── calculator.html
        ├── tracking.html
        ├── receipt.html
        ├── error.html
        ├── farmer/dashboard.html
        ├── dealer/dashboard.html
        ├── driver/dashboard.html
        └── admin/dashboard.html
```

---

## Step-by-Step Instructions to Run in VS Code (Windows)

### 1. Prerequisites
1. **Python 3.11+**: Install from [python.org](https://www.python.org/downloads/) (check **"Add python.exe to PATH"** during installation).
2. **MySQL Server 8.0**: Ensure MySQL Server is running locally (`localhost:3306`).
3. **VS Code Extensions**: Install **Python** (`ms-python.python`) and **Python Debugger** (`ms-python.debugpy`) in VS Code.

### 2. Open the Project in VS Code
1. Open VS Code.
2. Go to **File > Open Folder...** and select `c:\Users\Karthik Reddy\Downloads\KBB`.
3. Open the VS Code Integrated Terminal (`Ctrl + ~`).

### 3. Create Virtual Environment & Install Dependencies
Run in the VS Code PowerShell terminal:
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
*(If PowerShell blocks script activation, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.)*

### 4. Configure Environment Variables (`.env`)
Copy `.env.example` to `.env`:
```powershell
Copy-Item .env.example .env
```
Edit `.env` with your real MySQL credentials, Flask secret key, and Google Maps JavaScript API key:
```ini
SECRET_KEY=replace-with-a-strong-random-string
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=your_mysql_password
MYSQL_DATABASE=banana_connect
GOOGLE_MAPS_API_KEY=your_google_maps_javascript_api_key
```

### 5. Initialize the MySQL Database
Run either the Python initializer:
```powershell
python -m scripts.init_db
```
Or execute `database/schema.sql` directly in MySQL:
```powershell
& "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" -u root -p < database\schema.sql
```

### 6. Run the Application in VS Code
- **Option A (Debugger):** Press **`F5`** (uses `.vscode/launch.json` configuration **Banana Connect (Flask)**).
- **Option B (Terminal):**
  ```powershell
  python run.py
  ```
Open **http://127.0.0.1:5000** in your browser.

---

## GitHub Pages Static Preview

This repository includes a static informational preview in `pages/`. A GitHub Actions workflow deploys it to GitHub Pages when changes are pushed to `main` or the workflow is run manually.

To enable deployment, open the repository's **Settings > Pages** and select **GitHub Actions** as the build and deployment source. The deployed preview does not run Flask or MySQL. Registration, login, listings, live prices, tracking, uploads, and payments require the Flask backend to be hosted separately.

---

## First-Time Workflow Walkthrough
1. **Create Admin Account:** On first launch when no admin exists, open **http://127.0.0.1:5000/admin-setup** (also linked on the home page) to create your Admin account.
2. **Publish Verified Market Prices:** Log in as Admin and publish daily banana prices with verified market source & date.
3. **Register Farmer, Dealer, and Driver:** Register accounts at `/register` (each with a mobile number).
4. **Farmer Flow:** Upload banana photos (phone camera or gallery), enter variety/grade/quantity/price/harvest date/farm location (+ optional GPS), view market prices, and accept/reject dealer offers.
5. **Dealer Flow:** Search/filter listings, contact farmers via Call/WhatsApp, make price offers, and confirm purchase & arrange a van/truck after farmer acceptance.
6. **Admin & Driver Flow:** Admin assigns a driver (or Driver accepts an open pickup request), Driver shares live mobile GPS (`Start Live GPS Sharing`) and updates all 6 transport stages up to `Delivery completed`.
7. **Payments & PDF Receipts:** Admin updates transport charges/deductions and marks payment `Completed`. Farmer and Dealer can view and download official PDF receipts.
