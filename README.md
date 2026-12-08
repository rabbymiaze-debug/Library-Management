# KnowledgeHub — Library Management System

Frontend: HTML + CSS (+ small JS) · Backend: Python (Flask) · Database: MySQL

## 📁 Project structure (this is exactly what to create/name in VS Code)

Open VS Code → **File → Open Folder** → create an empty folder named **`KnowledgeHub`** → open it,
then create these files/folders inside with these **exact names**:

```
KnowledgeHub/                  ← the folder you open in VS Code
├── app.py                     ← main Flask app (run this file)
├── db.py                      ← database helper functions
├── config.py                  ← your MySQL settings go here
├── seed_admin.py              ← run once to create your admin login
├── database.sql               ← import this into MySQL first
├── requirements.txt           ← Python packages to install
├── templates/                 ← HTML files (Flask looks here automatically)
│   ├── base.html
│   ├── index.html
│   ├── login.html
│   ├── dashboard.html
│   ├── books.html
│   ├── add_book.html
│   ├── view_book.html
│   ├── categories.html
│   ├── members.html
│   ├── issue_book.html
│   └── return_book.html
└── static/                    ← CSS/JS/images (Flask looks here automatically)
    ├── css/
    │   └── style.css
    ├── js/
    │   └── script.js
    ├── uploads/
    │   └── covers/             ← book cover & member photo uploads land here
    └── qrcodes/                ← auto-generated QR codes land here
```

**Important:** the `templates` and `static` folder names, and the `app.py` filename, must stay exactly
as written — Flask expects those names by default.

## 🚀 Setup steps

1. **Install MySQL** if you don't have it, and open a MySQL client (MySQL Workbench, phpMyAdmin, or the terminal).

2. **Import the database**
   ```
   mysql -u root -p < database.sql
   ```
   (or open `database.sql` in MySQL Workbench and run it)

3. **Edit `config.py`** — put your real MySQL username/password:
   ```python
   DB_PASSWORD = "your_mysql_password"
   ```

4. **Open a terminal inside the `KnowledgeHub` folder in VS Code** and install Python packages:
   ```
   pip install -r requirements.txt
   ```

5. **Create your first admin login:**
   ```
   python seed_admin.py
   ```
   Follow the prompts (or press Enter to accept the defaults: `admin@knowledgehub.com` / `admin123`).

6. **Run the app:**
   ```
   python app.py
   ```
   Then open **http://127.0.0.1:5000** in your browser.
   - Public home page → `/`
   - Admin login → `/login`

## ✅ What's included

- Public home page (navbar, hero, live stats, featured books)
- Admin login (show/hide password, remember me, forgot password link)
- Admin dashboard (stat cards, recent activity log)
- Book management — add book (with cover upload), auto-generated QR code, list with search/filter, view with borrow history, delete
- Category management (add/delete)
- Member management (add with photo, suspend/unsuspend, delete)
- Issue Book — blocks out-of-stock books automatically
- Return Book — auto-calculates late days & fine, restocks the book
- Availability auto-updates: 🟢 Available / 🟡 Low Stock (≤5) / 🔴 Out of Stock
- Every action is written to the Activity Log

## 🔜 Not yet built (roadmap items you can ask me to add next)

Author/Publisher management screens, bulk QR generation, PDF/Excel reports, notifications,
backup & restore, settings page, profile page, and dark mode. The database schema already has
`authors` and `publishers` tables ready for when you want those screens.

## 🔑 Default login (after running seed_admin.py with defaults)

- Email: `admin@knowledgehub.com`
- Password: `admin123`
