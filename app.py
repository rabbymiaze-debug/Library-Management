"""
app.py
Knowledge Resource - Library Management System
Main Flask application: routes for the public site + admin panel.

Run with:
    python app.py
"""

import os
import io
import csv
import datetime
from functools import wraps

from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, send_from_directory, Response, send_file
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
import qrcode

import config
from db import query, log_activity, get_connection

app = Flask(__name__)
app.secret_key = config.SECRET_KEY
app.config["UPLOAD_FOLDER_COVERS"] = config.UPLOAD_FOLDER_COVERS
app.config["UPLOAD_FOLDER_QR"] = config.UPLOAD_FOLDER_QR

os.makedirs(config.UPLOAD_FOLDER_COVERS, exist_ok=True)
os.makedirs(config.UPLOAD_FOLDER_QR, exist_ok=True)


# ---------------------------------------------------------
# Helpers
# ---------------------------------------------------------

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in config.ALLOWED_EXTENSIONS


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin_id"):
            flash("Please log in to continue.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def member_login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("member_id"):
            flash("Please log in to your account to continue.", "error")
            return redirect(url_for("member_login"))
        return view(*args, **kwargs)
    return wrapped


def availability_label(available_qty):
    if available_qty <= 0:
        return "out", "Out of Stock"
    if available_qty <= 5:
        return "low", "Low Stock"
    return "available", "Available"


def next_book_code():
    row = query("SELECT id FROM books ORDER BY id DESC LIMIT 1", fetchone=True)
    next_num = (row["id"] + 1) if row else 1
    return f"B{next_num:04d}"


def generate_qr_for_book(book_code, isbn, name):
    payload = f"Book ID: {book_code}\nBook Name: {name}\nISBN: {isbn or 'N/A'}"
    img = qrcode.make(payload)
    filename = f"{book_code}.png"
    path = os.path.join(config.UPLOAD_FOLDER_QR, filename)
    img.save(path)
    return filename


def get_notifications():
    """Build the admin notification list: out-of-stock, low-stock, overdue books."""
    notifications = []

    out_of_stock = query("""
        SELECT name FROM books WHERE available_quantity = 0 ORDER BY name
    """)
    for b in out_of_stock:
        notifications.append({
            "type": "out",
            "message": f"\"{b['name']}\" is out of stock."
        })

    low_stock = query("""
        SELECT name, available_quantity FROM books
        WHERE available_quantity > 0 AND available_quantity <= 5
        ORDER BY available_quantity ASC
    """)
    for b in low_stock:
        notifications.append({
            "type": "low",
            "message": f"\"{b['name']}\" — only {b['available_quantity']} book(s) left."
        })

    overdue = query("""
        SELECT b.name AS book_name, m.name AS member_name, i.due_date
        FROM issues i
        JOIN books b ON b.id = i.book_id
        JOIN members m ON m.id = i.member_id
        WHERE i.status = 'issued' AND i.due_date < CURDATE()
        ORDER BY i.due_date ASC
    """)
    for i in overdue:
        notifications.append({
            "type": "overdue",
            "message": f"\"{i['book_name']}\" borrowed by {i['member_name']} is overdue (due {i['due_date']})."
        })

    return notifications


@app.context_processor
def inject_notifications():
    if session.get("admin_id"):
        notes = get_notifications()
        return {"notifications": notes, "notifications_count": len(notes)}
    return {"notifications": [], "notifications_count": 0}


# ---------------------------------------------------------
# Public pages
# ---------------------------------------------------------

@app.route("/")
def home():
    total_books = query("SELECT COALESCE(SUM(quantity),0) AS n FROM books", fetchone=True)["n"]
    total_members = query("SELECT COUNT(*) AS n FROM members", fetchone=True)["n"]
    issued = query("SELECT COUNT(*) AS n FROM issues WHERE status='issued'", fetchone=True)["n"]
    returned = query("SELECT COUNT(*) AS n FROM issues WHERE status='returned'", fetchone=True)["n"]

    featured = query("""
        SELECT b.*, a.name AS author_name, c.name AS category_name
        FROM books b
        LEFT JOIN authors a ON a.id = b.author_id
        LEFT JOIN categories c ON c.id = b.category_id
        ORDER BY b.created_at DESC LIMIT 8
    """)
    for b in featured:
        b["avail_class"], b["avail_text"] = availability_label(b["available_quantity"])

    stats = {"total_books": total_books, "total_members": total_members,
             "issued": issued, "returned": returned}
    return render_template("index.html", stats=stats, books=featured)


@app.route("/search")
def search_books():
    q = request.args.get("q", "").strip()
    category_id = request.args.get("category", "")
    author_id = request.args.get("author", "")
    availability = request.args.get("availability", "")
    sort = request.args.get("sort", "recent")

    sql = """
        SELECT b.*, a.name AS author_name, c.name AS category_name
        FROM books b
        LEFT JOIN authors a ON a.id = b.author_id
        LEFT JOIN categories c ON c.id = b.category_id
        WHERE 1=1
    """
    params = []
    if q:
        sql += """ AND (b.name LIKE %s OR b.isbn LIKE %s OR a.name LIKE %s
                        OR c.name LIKE %s)"""
        like = f"%{q}%"
        params += [like, like, like, like]
    if category_id:
        sql += " AND b.category_id = %s"
        params.append(category_id)
    if author_id:
        sql += " AND b.author_id = %s"
        params.append(author_id)
    if availability == "available":
        sql += " AND b.available_quantity > 0"

    if sort == "name":
        sql += " ORDER BY b.name ASC"
    else:
        sql += " ORDER BY b.created_at DESC"

    books_list = query(sql, params)
    for b in books_list:
        b["avail_class"], b["avail_text"] = availability_label(b["available_quantity"])

    categories = query("SELECT * FROM categories ORDER BY name")
    authors = query("SELECT * FROM authors ORDER BY name")

    return render_template("search.html", books=books_list, categories=categories,
                            authors=authors, q=q, selected_category=category_id,
                            selected_author=author_id, availability=availability, sort=sort)


@app.route("/book/<int:book_id>")
def book_details(book_id):
    book = query("""
        SELECT b.*, a.name AS author_name, p.name AS publisher_name, c.name AS category_name
        FROM books b
        LEFT JOIN authors a ON a.id = b.author_id
        LEFT JOIN publishers p ON p.id = b.publisher_id
        LEFT JOIN categories c ON c.id = b.category_id
        WHERE b.id = %s
    """, (book_id,), fetchone=True)
    if not book:
        flash("Book not found.", "error")
        return redirect(url_for("search_books"))
    book["avail_class"], book["avail_text"] = availability_label(book["available_quantity"])

    in_wishlist = False
    if session.get("member_id"):
        w = query("SELECT id FROM wishlist WHERE member_id=%s AND book_id=%s",
                   (session["member_id"], book_id), fetchone=True)
        in_wishlist = bool(w)

    similar = query("""
        SELECT b.*, a.name AS author_name FROM books b
        LEFT JOIN authors a ON a.id = b.author_id
        WHERE b.category_id = %s AND b.id != %s LIMIT 4
    """, (book["category_id"], book_id)) if book["category_id"] else []
    for s in similar:
        s["avail_class"], s["avail_text"] = availability_label(s["available_quantity"])

    return render_template("book_details.html", book=book, similar=similar, in_wishlist=in_wishlist)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        student_id = request.form["student_id"].strip()
        name = request.form["name"].strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        department = request.form.get("department", "")
        semester = request.form.get("semester", "")
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        if password != confirm:
            flash("Passwords do not match.", "error")
            return render_template("register.html")

        existing = query("SELECT id FROM members WHERE student_id=%s OR email=%s",
                          (student_id, email), fetchone=True)
        if existing:
            flash("An account with this Student ID or email already exists.", "error")
            return render_template("register.html")

        hashed = generate_password_hash(password)
        query("""
            INSERT INTO members (student_id, name, department, semester, phone, email, password)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
        """, (student_id, name, department, semester, phone, email, hashed),
            fetch=False, commit=True)

        flash("Account created! You can now log in.", "success")
        return redirect(url_for("member_login"))

    return render_template("register.html")


@app.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        subject = request.form.get("subject", "").strip()
        message = request.form.get("message", "").strip()
        if name and email and message:
            query("""
                INSERT INTO contact_messages (name, email, subject, message)
                VALUES (%s,%s,%s,%s)
            """, (name, email, subject, message), fetch=False, commit=True)
            flash("Thanks for reaching out — we'll get back to you soon.", "success")
            return redirect(url_for("contact"))
        flash("Please fill in your name, email and message.", "error")
    return render_template("contact.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        admin = query("SELECT * FROM admins WHERE email = %s", (email,), fetchone=True)
        if admin and check_password_hash(admin["password"], password):
            session["admin_id"] = admin["id"]
            session["admin_name"] = admin["name"]
            log_activity(admin["name"], "Logged in")
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    if session.get("admin_name"):
        log_activity(session["admin_name"], "Logged out")
    session.clear()
    return redirect(url_for("home"))


# ---------------------------------------------------------
# Member (student) authentication
# ---------------------------------------------------------

@app.route("/member/login", methods=["GET", "POST"])
def member_login():
    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")
        member = query("""
            SELECT * FROM members WHERE (email = %s OR student_id = %s)
        """, (identifier, identifier), fetchone=True)

        if not member or not member["password"]:
            flash("No account found, or this account has no password set yet.", "error")
        elif member["status"] == "suspended":
            flash("Your membership is suspended. Please contact the library.", "error")
        elif check_password_hash(member["password"], password):
            session["member_id"] = member["id"]
            session["member_name"] = member["name"]
            return redirect(url_for("member_dashboard"))
        else:
            flash("Incorrect password.", "error")
    return render_template("member_login.html")


@app.route("/member/logout")
def member_logout():
    session.pop("member_id", None)
    session.pop("member_name", None)
    return redirect(url_for("home"))


# ---------------------------------------------------------
# Member panel helpers
# ---------------------------------------------------------

def get_member_notifications(member_id):
    notes = []

    approved = query("""
        SELECT b.name FROM borrow_requests r JOIN books b ON b.id = r.book_id
        WHERE r.member_id=%s AND r.status='approved'
        ORDER BY r.created_at DESC LIMIT 5
    """, (member_id,))
    for a in approved:
        notes.append({"type": "available", "message": f'Your request for "{a["name"]}" was approved.'})

    rejected = query("""
        SELECT b.name FROM borrow_requests r JOIN books b ON b.id = r.book_id
        WHERE r.member_id=%s AND r.status='rejected'
        ORDER BY r.created_at DESC LIMIT 5
    """, (member_id,))
    for r in rejected:
        notes.append({"type": "out", "message": f'Your request for "{r["name"]}" was declined.'})

    ready = query("""
        SELECT b.name FROM reservations res JOIN books b ON b.id = res.book_id
        WHERE res.member_id=%s AND res.status='ready'
    """, (member_id,))
    for rd in ready:
        notes.append({"type": "available", "message": f'Reserved book "{rd["name"]}" is now ready for pickup!'})

    overdue = query("""
        SELECT b.name, i.due_date FROM issues i JOIN books b ON b.id = i.book_id
        WHERE i.member_id=%s AND i.status='issued' AND i.due_date < CURDATE()
    """, (member_id,))
    for o in overdue:
        notes.append({"type": "overdue", "message": f'"{o["name"]}" is overdue (was due {o["due_date"]}).'})

    soon = query("""
        SELECT b.name, i.due_date FROM issues i JOIN books b ON b.id = i.book_id
        WHERE i.member_id=%s AND i.status='issued'
              AND i.due_date >= CURDATE() AND i.due_date <= DATE_ADD(CURDATE(), INTERVAL 2 DAY)
    """, (member_id,))
    for s in soon:
        notes.append({"type": "low", "message": f'"{s["name"]}" is due soon ({s["due_date"]}).'})

    fine_row = query("SELECT fine FROM members WHERE id=%s", (member_id,), fetchone=True)
    if fine_row and float(fine_row["fine"]) > 0:
        notes.append({"type": "overdue", "message": f'You have an outstanding fine of ৳{fine_row["fine"]}.'})

    return notes


@app.context_processor
def inject_member_notifications():
    if session.get("member_id"):
        notes = get_member_notifications(session["member_id"])
        return {"member_notifications": notes, "member_notifications_count": len(notes)}
    return {"member_notifications": [], "member_notifications_count": 0}


# ---------------------------------------------------------
# Member panel
# ---------------------------------------------------------

@app.route("/member/dashboard")
@member_login_required
def member_dashboard():
    mid = session["member_id"]
    member = query("SELECT * FROM members WHERE id=%s", (mid,), fetchone=True)

    borrowed_count = query("SELECT COUNT(*) AS n FROM issues WHERE member_id=%s AND status='issued'",
                            (mid,), fetchone=True)["n"]
    reserved_count = query("SELECT COUNT(*) AS n FROM reservations WHERE member_id=%s AND status IN ('pending','ready')",
                            (mid,), fetchone=True)["n"]
    wishlist_count = query("SELECT COUNT(*) AS n FROM wishlist WHERE member_id=%s",
                            (mid,), fetchone=True)["n"]
    pending_count = query("SELECT COUNT(*) AS n FROM borrow_requests WHERE member_id=%s AND status='pending'",
                           (mid,), fetchone=True)["n"]

    current_books = query("""
        SELECT i.*, b.name AS book_name FROM issues i
        JOIN books b ON b.id = i.book_id
        WHERE i.member_id=%s AND i.status='issued'
        ORDER BY i.due_date ASC
    """, (mid,))
    today = datetime.date.today()
    for c in current_books:
        c["days_left"] = (c["due_date"] - today).days

    # Build the last 6 months of borrowing activity (fills in zero-count months)
    activity_rows = query("""
        SELECT DATE_FORMAT(issue_date, '%%Y-%%m') AS month, COUNT(*) AS n
        FROM issues
        WHERE member_id=%s AND issue_date >= DATE_SUB(CURDATE(), INTERVAL 6 MONTH)
        GROUP BY month
    """, (mid,))
    activity_map = {r["month"]: r["n"] for r in activity_rows}

    chart_labels = []
    chart_values = []
    cursor_date = today.replace(day=1)
    months_back = []
    for i in range(5, -1, -1):
        y = cursor_date.year
        m = cursor_date.month - i
        while m <= 0:
            m += 12
            y -= 1
        months_back.append((y, m))
    for y, m in months_back:
        key = f"{y:04d}-{m:02d}"
        chart_labels.append(datetime.date(y, m, 1).strftime("%b"))
        chart_values.append(activity_map.get(key, 0))

    return render_template("member_dashboard.html", member=member,
                            borrowed_count=borrowed_count, reserved_count=reserved_count,
                            wishlist_count=wishlist_count, pending_count=pending_count,
                            current_books=current_books, fine=member["fine"],
                            chart_labels=chart_labels, chart_values=chart_values)


@app.route("/member/borrow/<int:book_id>", methods=["POST"])
@member_login_required
def member_borrow(book_id):
    book = query("SELECT * FROM books WHERE id=%s", (book_id,), fetchone=True)
    if not book or book["available_quantity"] <= 0:
        flash("This book is not available to borrow right now — try reserving it instead.", "error")
        return redirect(url_for("book_details", book_id=book_id))

    existing = query("""
        SELECT id FROM borrow_requests WHERE book_id=%s AND member_id=%s AND status='pending'
    """, (book_id, session["member_id"]), fetchone=True)
    if existing:
        flash("You already have a pending request for this book.", "error")
        return redirect(url_for("book_details", book_id=book_id))

    query("""
        INSERT INTO borrow_requests (book_id, member_id, request_date, status)
        VALUES (%s,%s,%s,'pending')
    """, (book_id, session["member_id"], datetime.date.today().isoformat()), fetch=False, commit=True)

    flash("Borrow request sent! The librarian will review it shortly.", "success")
    return redirect(url_for("book_details", book_id=book_id))


@app.route("/member/reserve/<int:book_id>", methods=["POST"])
@member_login_required
def member_reserve(book_id):
    already = query("""
        SELECT id FROM reservations WHERE book_id=%s AND member_id=%s AND status IN ('pending','ready')
    """, (book_id, session["member_id"]), fetchone=True)
    if already:
        flash("You already have an active reservation for this book.", "error")
        return redirect(url_for("book_details", book_id=book_id))

    queue_count = query("SELECT COUNT(*) AS n FROM reservations WHERE book_id=%s AND status='pending'",
                         (book_id,), fetchone=True)["n"]
    query("""
        INSERT INTO reservations (book_id, member_id, queue_position, status)
        VALUES (%s,%s,%s,'pending')
    """, (book_id, session["member_id"], queue_count + 1), fetch=False, commit=True)

    flash(f"Book reserved! You are #{queue_count + 1} in the queue.", "success")
    return redirect(url_for("book_details", book_id=book_id))


@app.route("/member/wishlist")
@member_login_required
def member_wishlist():
    items = query("""
        SELECT w.id AS wish_id, b.* FROM wishlist w
        JOIN books b ON b.id = w.book_id
        WHERE w.member_id = %s ORDER BY w.created_at DESC
    """, (session["member_id"],))
    for b in items:
        b["avail_class"], b["avail_text"] = availability_label(b["available_quantity"])
    return render_template("member_wishlist.html", items=items)


@app.route("/member/wishlist/add/<int:book_id>", methods=["POST"])
@member_login_required
def member_wishlist_add(book_id):
    try:
        query("INSERT INTO wishlist (member_id, book_id) VALUES (%s,%s)",
              (session["member_id"], book_id), fetch=False, commit=True)
        flash("Added to your wishlist.", "success")
    except Exception:
        flash("This book is already on your wishlist.", "error")
    return redirect(url_for("book_details", book_id=book_id))


@app.route("/member/wishlist/remove/<int:wish_id>", methods=["POST"])
@member_login_required
def member_wishlist_remove(wish_id):
    query("DELETE FROM wishlist WHERE id=%s AND member_id=%s",
          (wish_id, session["member_id"]), fetch=False, commit=True)
    flash("Removed from wishlist.", "success")
    return redirect(url_for("member_wishlist"))


@app.route("/member/history")
@member_login_required
def member_history():
    rows = query("""
        SELECT i.*, b.name AS book_name FROM issues i
        JOIN books b ON b.id = i.book_id
        WHERE i.member_id=%s ORDER BY i.issue_date DESC
    """, (session["member_id"],))
    today = datetime.date.today()
    for r in rows:
        if r["status"] == "issued":
            r["days_left"] = (r["due_date"] - today).days
    return render_template("member_history.html", issues=rows)


@app.route("/member/renew/<int:issue_id>", methods=["POST"])
@member_login_required
def member_renew(issue_id):
    issue = query("SELECT * FROM issues WHERE id=%s AND member_id=%s",
                  (issue_id, session["member_id"]), fetchone=True)
    if not issue or issue["status"] != "issued":
        flash("This book can't be renewed.", "error")
        return redirect(url_for("member_history"))
    if issue["renewed"]:
        flash("You've already renewed this book once — please return it on time.", "error")
        return redirect(url_for("member_history"))

    queued = query("SELECT id FROM reservations WHERE book_id=%s AND status='pending'",
                    (issue["book_id"],), fetchone=True)
    if queued:
        flash("This book has been reserved by another member and can't be renewed.", "error")
        return redirect(url_for("member_history"))

    settings = query("SELECT * FROM settings LIMIT 1", fetchone=True)
    extra_days = int(settings["max_borrow_days"]) if settings else 14
    new_due = issue["due_date"] + datetime.timedelta(days=extra_days)

    query("UPDATE issues SET due_date=%s, renewed=1 WHERE id=%s", (new_due.isoformat(), issue_id),
          fetch=False, commit=True)
    flash(f"Book renewed! New due date: {new_due}.", "success")
    return redirect(url_for("member_history"))


@app.route("/member/return-request/<int:issue_id>", methods=["POST"])
@member_login_required
def member_return_request(issue_id):
    query("UPDATE issues SET return_requested=1 WHERE id=%s AND member_id=%s",
          (issue_id, session["member_id"]), fetch=False, commit=True)
    flash("Return request sent to the librarian.", "success")
    return redirect(url_for("member_history"))


@app.route("/member/notifications")
@member_login_required
def member_notifications_page():
    notes = get_member_notifications(session["member_id"])
    return render_template("member_notifications.html", notes=notes)


@app.route("/member/membership")
@member_login_required
def member_membership():
    member = query("SELECT * FROM members WHERE id=%s", (session["member_id"],), fetchone=True)
    return render_template("member_membership.html", member=member)


@app.route("/member/profile", methods=["GET", "POST"])
@member_login_required
def member_profile():
    member = query("SELECT * FROM members WHERE id=%s", (session["member_id"],), fetchone=True)

    if request.method == "POST":
        form_type = request.form.get("form_type")

        if form_type == "profile":
            name = request.form["name"].strip()
            phone = request.form.get("phone", "")
            department = request.form.get("department", "")
            semester = request.form.get("semester", "")

            photo_filename = member["photo"]
            file = request.files.get("photo")
            if file and file.filename and allowed_file(file.filename):
                photo_filename = secure_filename(f"{member['student_id']}_{file.filename}")
                file.save(os.path.join(config.UPLOAD_FOLDER_COVERS, photo_filename))

            query("""
                UPDATE members SET name=%s, phone=%s, department=%s, semester=%s, photo=%s
                WHERE id=%s
            """, (name, phone, department, semester, photo_filename, session["member_id"]),
                fetch=False, commit=True)
            session["member_name"] = name
            flash("Profile updated.", "success")

        elif form_type == "password":
            current_pw = request.form.get("current_password", "")
            new_pw = request.form.get("new_password", "")
            if not member["password"] or not check_password_hash(member["password"], current_pw):
                flash("Current password is incorrect.", "error")
            else:
                query("UPDATE members SET password=%s WHERE id=%s",
                      (generate_password_hash(new_pw), session["member_id"]), fetch=False, commit=True)
                flash("Password changed successfully.", "success")

        return redirect(url_for("member_profile"))

    return render_template("member_profile.html", member=member)


@app.route("/member/requests", methods=["GET", "POST"])
@member_login_required
def member_requests():
    if request.method == "POST":
        book_name = request.form["book_name"].strip()
        author_name = request.form.get("author_name", "").strip()
        reason = request.form.get("reason", "")
        query("""
            INSERT INTO book_requests (member_id, book_name, author_name, reason)
            VALUES (%s,%s,%s,%s)
        """, (session["member_id"], book_name, author_name, reason), fetch=False, commit=True)
        flash("Book request submitted — the librarian will review it.", "success")
        return redirect(url_for("member_requests"))

    rows = query("""
        SELECT * FROM book_requests WHERE member_id=%s ORDER BY created_at DESC
    """, (session["member_id"],))
    return render_template("member_requests.html", requests=rows)


# ---------------------------------------------------------
# Dashboard
# ---------------------------------------------------------

@app.route("/dashboard")
@login_required
def dashboard():
    total_books = query("SELECT COALESCE(SUM(quantity),0) AS n FROM books", fetchone=True)["n"]
    total_members = query("SELECT COUNT(*) AS n FROM members", fetchone=True)["n"]
    issued = query("SELECT COUNT(*) AS n FROM issues WHERE status='issued'", fetchone=True)["n"]
    returned = query("SELECT COUNT(*) AS n FROM issues WHERE status='returned'", fetchone=True)["n"]
    overdue = query("""
        SELECT COUNT(*) AS n FROM issues
        WHERE status='issued' AND due_date < CURDATE()
    """, fetchone=True)["n"]
    total_fine = query("SELECT COALESCE(SUM(fine_total),0) AS n FROM issues", fetchone=True)["n"]

    recent = query("SELECT * FROM activity_log ORDER BY created_at DESC LIMIT 10")

    stats = {
        "total_books": total_books, "total_members": total_members,
        "issued": issued, "returned": returned,
        "overdue": overdue, "total_fine": total_fine
    }
    return render_template("dashboard.html", stats=stats, activities=recent)


# ---------------------------------------------------------
# Book management
# ---------------------------------------------------------

@app.route("/books")
@login_required
def books():
    search = request.args.get("q", "").strip()
    category_id = request.args.get("category", "")

    sql = """
        SELECT b.*, a.name AS author_name, c.name AS category_name
        FROM books b
        LEFT JOIN authors a ON a.id = b.author_id
        LEFT JOIN categories c ON c.id = b.category_id
        WHERE 1=1
    """
    params = []
    if search:
        sql += " AND (b.name LIKE %s OR b.isbn LIKE %s OR b.book_code LIKE %s)"
        like = f"%{search}%"
        params += [like, like, like]
    if category_id:
        sql += " AND b.category_id = %s"
        params.append(category_id)
    sql += " ORDER BY b.created_at DESC"

    rows = query(sql, params)
    for b in rows:
        b["avail_class"], b["avail_text"] = availability_label(b["available_quantity"])

    categories = query("SELECT * FROM categories ORDER BY name")
    return render_template("books.html", books=rows, categories=categories,
                            search=search, selected_category=category_id)


@app.route("/books/add", methods=["GET", "POST"])
@login_required
def add_book():
    categories = query("SELECT * FROM categories ORDER BY name")
    authors = query("SELECT * FROM authors ORDER BY name")
    publishers = query("SELECT * FROM publishers ORDER BY name")

    if request.method == "POST":
        name = request.form["name"].strip()
        isbn = request.form.get("isbn", "").strip()
        author_id = request.form.get("author_id") or None
        publisher_id = request.form.get("publisher_id") or None
        category_id = request.form.get("category_id") or None
        edition = request.form.get("edition", "")
        language = request.form.get("language", "")
        pages = request.form.get("pages") or None
        quantity = int(request.form.get("quantity") or 1)
        shelf_number = request.form.get("shelf_number", "")
        description = request.form.get("description", "")

        book_code = next_book_code()

        cover_filename = None
        file = request.files.get("cover_image")
        if file and file.filename and allowed_file(file.filename):
            cover_filename = secure_filename(f"{book_code}_{file.filename}")
            file.save(os.path.join(config.UPLOAD_FOLDER_COVERS, cover_filename))

        qr_filename = generate_qr_for_book(book_code, isbn, name)

        query("""
            INSERT INTO books
            (book_code, name, isbn, author_id, publisher_id, category_id, edition,
             language, pages, quantity, available_quantity, shelf_number,
             description, cover_image, qr_code)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, (book_code, name, isbn, author_id, publisher_id, category_id, edition,
              language, pages, quantity, quantity, shelf_number, description,
              cover_filename, qr_filename), fetch=False, commit=True)

        log_activity(session["admin_name"], f"Added book '{name}' ({book_code})")
        flash(f"Book '{name}' added successfully with code {book_code}.", "success")
        return redirect(url_for("books"))

    return render_template("add_book.html", categories=categories,
                            authors=authors, publishers=publishers)


@app.route("/books/view/<int:book_id>")
@login_required
def view_book(book_id):
    book = query("""
        SELECT b.*, a.name AS author_name, p.name AS publisher_name, c.name AS category_name
        FROM books b
        LEFT JOIN authors a ON a.id = b.author_id
        LEFT JOIN publishers p ON p.id = b.publisher_id
        LEFT JOIN categories c ON c.id = b.category_id
        WHERE b.id = %s
    """, (book_id,), fetchone=True)
    if not book:
        flash("Book not found.", "error")
        return redirect(url_for("books"))
    book["avail_class"], book["avail_text"] = availability_label(book["available_quantity"])

    history = query("""
        SELECT i.*, m.name AS member_name FROM issues i
        JOIN members m ON m.id = i.member_id
        WHERE i.book_id = %s ORDER BY i.issue_date DESC
    """, (book_id,))
    return render_template("view_book.html", book=book, history=history)


@app.route("/books/edit/<int:book_id>", methods=["GET", "POST"])
@login_required
def edit_book(book_id):
    book = query("SELECT * FROM books WHERE id = %s", (book_id,), fetchone=True)
    if not book:
        flash("Book not found.", "error")
        return redirect(url_for("books"))

    categories = query("SELECT * FROM categories ORDER BY name")
    authors = query("SELECT * FROM authors ORDER BY name")
    publishers = query("SELECT * FROM publishers ORDER BY name")

    if request.method == "POST":
        name = request.form["name"].strip()
        isbn = request.form.get("isbn", "").strip()
        author_id = request.form.get("author_id") or None
        publisher_id = request.form.get("publisher_id") or None
        category_id = request.form.get("category_id") or None
        edition = request.form.get("edition", "")
        language = request.form.get("language", "")
        pages = request.form.get("pages") or None
        new_quantity = int(request.form.get("quantity") or 1)
        shelf_number = request.form.get("shelf_number", "")
        description = request.form.get("description", "")

        # Keep "available" in sync with any change made to total quantity
        qty_diff = new_quantity - book["quantity"]
        new_available = max(book["available_quantity"] + qty_diff, 0)

        cover_filename = book["cover_image"]
        file = request.files.get("cover_image")
        if file and file.filename and allowed_file(file.filename):
            cover_filename = secure_filename(f"{book['book_code']}_{file.filename}")
            file.save(os.path.join(config.UPLOAD_FOLDER_COVERS, cover_filename))

        query("""
            UPDATE books SET
                name=%s, isbn=%s, author_id=%s, publisher_id=%s, category_id=%s,
                edition=%s, language=%s, pages=%s, quantity=%s, available_quantity=%s,
                shelf_number=%s, description=%s, cover_image=%s
            WHERE id=%s
        """, (name, isbn, author_id, publisher_id, category_id, edition, language,
              pages, new_quantity, new_available, shelf_number, description,
              cover_filename, book_id), fetch=False, commit=True)

        log_activity(session["admin_name"], f"Updated book '{name}' ({book['book_code']})")
        flash(f"Book '{name}' updated successfully.", "success")
        return redirect(url_for("view_book", book_id=book_id))

    return render_template("edit_book.html", book=book, categories=categories,
                            authors=authors, publishers=publishers)


@app.route("/books/delete/<int:book_id>", methods=["POST"])
@login_required
def delete_book(book_id):
    book = query("SELECT name FROM books WHERE id=%s", (book_id,), fetchone=True)
    query("DELETE FROM books WHERE id = %s", (book_id,), fetch=False, commit=True)
    if book:
        log_activity(session["admin_name"], f"Deleted book '{book['name']}'")
    flash("Book deleted.", "success")
    return redirect(url_for("books"))


# ---------------------------------------------------------
# Category management
# ---------------------------------------------------------

@app.route("/categories", methods=["GET", "POST"])
@login_required
def categories():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if name:
            query("INSERT INTO categories (name) VALUES (%s)", (name,), fetch=False, commit=True)
            log_activity(session["admin_name"], f"Added category '{name}'")
            flash("Category added.", "success")
        return redirect(url_for("categories"))

    rows = query("""
        SELECT c.*, COUNT(b.id) AS book_count
        FROM categories c LEFT JOIN books b ON b.category_id = c.id
        GROUP BY c.id ORDER BY c.name
    """)
    return render_template("categories.html", categories=rows)


@app.route("/categories/delete/<int:cat_id>", methods=["POST"])
@login_required
def delete_category(cat_id):
    query("DELETE FROM categories WHERE id = %s", (cat_id,), fetch=False, commit=True)
    flash("Category deleted.", "success")
    return redirect(url_for("categories"))


# ---------------------------------------------------------
# Author management
# ---------------------------------------------------------

@app.route("/authors", methods=["GET", "POST"])
@login_required
def authors():
    if request.method == "POST":
        name = request.form["name"].strip()
        country = request.form.get("country", "")
        biography = request.form.get("biography", "")

        photo_filename = None
        file = request.files.get("photo")
        if file and file.filename and allowed_file(file.filename):
            photo_filename = secure_filename(f"author_{name}_{file.filename}")
            file.save(os.path.join(config.UPLOAD_FOLDER_COVERS, photo_filename))

        query("""
            INSERT INTO authors (name, country, biography, photo) VALUES (%s,%s,%s,%s)
        """, (name, country, biography, photo_filename), fetch=False, commit=True)
        log_activity(session["admin_name"], f"Added author '{name}'")
        flash("Author added.", "success")
        return redirect(url_for("authors"))

    rows = query("""
        SELECT a.*, COUNT(b.id) AS book_count FROM authors a
        LEFT JOIN books b ON b.author_id = a.id
        GROUP BY a.id ORDER BY a.name
    """)
    return render_template("authors.html", authors=rows)


@app.route("/authors/delete/<int:author_id>", methods=["POST"])
@login_required
def delete_author(author_id):
    query("DELETE FROM authors WHERE id = %s", (author_id,), fetch=False, commit=True)
    flash("Author deleted.", "success")
    return redirect(url_for("authors"))


# ---------------------------------------------------------
# Publisher management
# ---------------------------------------------------------

@app.route("/publishers", methods=["GET", "POST"])
@login_required
def publishers():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form.get("email", "")
        phone = request.form.get("phone", "")
        website = request.form.get("website", "")
        query("""
            INSERT INTO publishers (name, email, phone, website) VALUES (%s,%s,%s,%s)
        """, (name, email, phone, website), fetch=False, commit=True)
        log_activity(session["admin_name"], f"Added publisher '{name}'")
        flash("Publisher added.", "success")
        return redirect(url_for("publishers"))

    rows = query("""
        SELECT p.*, COUNT(b.id) AS book_count FROM publishers p
        LEFT JOIN books b ON b.publisher_id = p.id
        GROUP BY p.id ORDER BY p.name
    """)
    return render_template("publishers.html", publishers=rows)


@app.route("/publishers/delete/<int:publisher_id>", methods=["POST"])
@login_required
def delete_publisher(publisher_id):
    query("DELETE FROM publishers WHERE id = %s", (publisher_id,), fetch=False, commit=True)
    flash("Publisher deleted.", "success")
    return redirect(url_for("publishers"))


# ---------------------------------------------------------
# Member management
# ---------------------------------------------------------

@app.route("/members", methods=["GET", "POST"])
@login_required
def members():
    if request.method == "POST":
        student_id = request.form["student_id"].strip()
        name = request.form["name"].strip()
        department = request.form.get("department", "")
        semester = request.form.get("semester", "")
        phone = request.form.get("phone", "")
        email = request.form.get("email", "")

        photo_filename = None
        file = request.files.get("photo")
        if file and file.filename and allowed_file(file.filename):
            photo_filename = secure_filename(f"{student_id}_{file.filename}")
            file.save(os.path.join(config.UPLOAD_FOLDER_COVERS, photo_filename))

        query("""
            INSERT INTO members (student_id, name, department, semester, phone, email, photo)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
        """, (student_id, name, department, semester, phone, email, photo_filename),
            fetch=False, commit=True)
        log_activity(session["admin_name"], f"Registered new member '{name}'")
        flash("Member added.", "success")
        return redirect(url_for("members"))

    rows = query("SELECT * FROM members ORDER BY created_at DESC")
    return render_template("members.html", members=rows)


@app.route("/members/suspend/<int:member_id>", methods=["POST"])
@login_required
def suspend_member(member_id):
    member = query("SELECT status, name FROM members WHERE id=%s", (member_id,), fetchone=True)
    new_status = "active" if member["status"] == "suspended" else "suspended"
    query("UPDATE members SET status=%s WHERE id=%s", (new_status, member_id), fetch=False, commit=True)
    log_activity(session["admin_name"], f"Set member '{member['name']}' to {new_status}")
    flash(f"Member {new_status}.", "success")
    return redirect(url_for("members"))


@app.route("/members/delete/<int:member_id>", methods=["POST"])
@login_required
def delete_member(member_id):
    query("DELETE FROM members WHERE id = %s", (member_id,), fetch=False, commit=True)
    flash("Member deleted.", "success")
    return redirect(url_for("members"))


# ---------------------------------------------------------
# Issue / Return books
# ---------------------------------------------------------

@app.route("/issue", methods=["GET", "POST"])
@login_required
def issue_book():
    members_list = query("SELECT * FROM members WHERE status='active' ORDER BY name")
    books_list = query("SELECT * FROM books WHERE available_quantity > 0 ORDER BY name")
    settings = query("SELECT * FROM settings LIMIT 1", fetchone=True)

    if request.method == "POST":
        member_id = request.form["member_id"]
        book_id = request.form["book_id"]
        issue_date = request.form.get("issue_date") or datetime.date.today().isoformat()
        borrow_days = int(settings["max_borrow_days"]) if settings else 14

        book = query("SELECT * FROM books WHERE id=%s", (book_id,), fetchone=True)
        if not book or book["available_quantity"] <= 0:
            flash("This book is out of stock and cannot be issued.", "error")
            return redirect(url_for("issue_book"))

        due_date = (datetime.date.fromisoformat(issue_date) +
                    datetime.timedelta(days=borrow_days)).isoformat()

        query("""
            INSERT INTO issues (book_id, member_id, issue_date, due_date, fine_per_day, status)
            VALUES (%s,%s,%s,%s,%s,'issued')
        """, (book_id, member_id, issue_date, due_date,
              settings["fine_per_day"] if settings else 5.00), fetch=False, commit=True)

        query("UPDATE books SET available_quantity = available_quantity - 1 WHERE id=%s",
              (book_id,), fetch=False, commit=True)

        log_activity(session["admin_name"], f"Issued book '{book['name']}'")
        flash("Book issued successfully.", "success")
        return redirect(url_for("issue_book"))

    return render_template("issue_book.html", members=members_list, books=books_list)


@app.route("/return", methods=["GET", "POST"])
@login_required
def return_book():
    active_issues = query("""
        SELECT i.*, b.name AS book_name, m.name AS member_name
        FROM issues i
        JOIN books b ON b.id = i.book_id
        JOIN members m ON m.id = i.member_id
        WHERE i.status = 'issued'
        ORDER BY i.due_date ASC
    """)
    today = datetime.date.today()
    for row in active_issues:
        late_days = (today - row["due_date"]).days
        row["late_days"] = max(late_days, 0)
        row["estimated_fine"] = row["late_days"] * float(row["fine_per_day"])

    if request.method == "POST":
        issue_id = request.form["issue_id"]
        rec = query("SELECT * FROM issues WHERE id=%s", (issue_id,), fetchone=True)
        return_date = datetime.date.today()
        late_days = max((return_date - rec["due_date"]).days, 0)
        fine_total = round(late_days * float(rec["fine_per_day"]), 2)

        query("""
            UPDATE issues SET return_date=%s, fine_total=%s, status='returned'
            WHERE id=%s
        """, (return_date.isoformat(), fine_total, issue_id), fetch=False, commit=True)

        query("UPDATE books SET available_quantity = available_quantity + 1 WHERE id=%s",
              (rec["book_id"],), fetch=False, commit=True)

        if fine_total > 0:
            query("UPDATE members SET fine = fine + %s WHERE id=%s",
                  (fine_total, rec["member_id"]), fetch=False, commit=True)

        book = query("SELECT name FROM books WHERE id=%s", (rec["book_id"],), fetchone=True)
        log_activity(session["admin_name"], f"Returned book '{book['name']}'")
        flash(f"Book returned. Fine: {fine_total}", "success")
        return redirect(url_for("return_book"))

    return render_template("return_book.html", issues=active_issues)


# ---------------------------------------------------------
# Borrow requests (member asked to borrow -> admin approves)
# ---------------------------------------------------------

@app.route("/admin/borrow-requests")
@login_required
def admin_borrow_requests():
    rows = query("""
        SELECT r.*, b.name AS book_name, b.available_quantity, m.name AS member_name
        FROM borrow_requests r
        JOIN books b ON b.id = r.book_id
        JOIN members m ON m.id = r.member_id
        ORDER BY r.status = 'pending' DESC, r.created_at DESC
    """)
    return render_template("borrow_requests_admin.html", requests=rows)


@app.route("/admin/borrow-requests/approve/<int:request_id>", methods=["POST"])
@login_required
def approve_borrow_request(request_id):
    req = query("SELECT * FROM borrow_requests WHERE id=%s", (request_id,), fetchone=True)
    if not req or req["status"] != "pending":
        flash("This request has already been handled.", "error")
        return redirect(url_for("admin_borrow_requests"))

    book = query("SELECT * FROM books WHERE id=%s", (req["book_id"],), fetchone=True)
    if not book or book["available_quantity"] <= 0:
        flash("This book is no longer available — please reject the request instead.", "error")
        return redirect(url_for("admin_borrow_requests"))

    settings = query("SELECT * FROM settings LIMIT 1", fetchone=True)
    borrow_days = int(settings["max_borrow_days"]) if settings else 14
    issue_date = datetime.date.today()
    due_date = issue_date + datetime.timedelta(days=borrow_days)

    query("""
        INSERT INTO issues (book_id, member_id, issue_date, due_date, fine_per_day, status)
        VALUES (%s,%s,%s,%s,%s,'issued')
    """, (req["book_id"], req["member_id"], issue_date.isoformat(), due_date.isoformat(),
          settings["fine_per_day"] if settings else 5.00), fetch=False, commit=True)

    query("UPDATE books SET available_quantity = available_quantity - 1 WHERE id=%s",
          (req["book_id"],), fetch=False, commit=True)
    query("UPDATE borrow_requests SET status='approved' WHERE id=%s", (request_id,),
          fetch=False, commit=True)

    log_activity(session["admin_name"], f"Approved borrow request for '{book['name']}'")
    flash("Request approved and book issued.", "success")
    return redirect(url_for("admin_borrow_requests"))


@app.route("/admin/borrow-requests/reject/<int:request_id>", methods=["POST"])
@login_required
def reject_borrow_request(request_id):
    query("UPDATE borrow_requests SET status='rejected' WHERE id=%s", (request_id,),
          fetch=False, commit=True)
    flash("Request rejected.", "success")
    return redirect(url_for("admin_borrow_requests"))


# ---------------------------------------------------------
# Reservations
# ---------------------------------------------------------

@app.route("/admin/reservations")
@login_required
def admin_reservations():
    rows = query("""
        SELECT r.*, b.name AS book_name, b.available_quantity, m.name AS member_name
        FROM reservations r
        JOIN books b ON b.id = r.book_id
        JOIN members m ON m.id = r.member_id
        ORDER BY r.status = 'pending' DESC, r.queue_position ASC
    """)
    return render_template("reservations_admin.html", reservations=rows)


@app.route("/admin/reservations/ready/<int:res_id>", methods=["POST"])
@login_required
def mark_reservation_ready(res_id):
    query("UPDATE reservations SET status='ready' WHERE id=%s", (res_id,), fetch=False, commit=True)
    flash("Reservation marked ready for pickup.", "success")
    return redirect(url_for("admin_reservations"))


@app.route("/admin/reservations/cancel/<int:res_id>", methods=["POST"])
@login_required
def cancel_reservation(res_id):
    query("UPDATE reservations SET status='cancelled' WHERE id=%s", (res_id,), fetch=False, commit=True)
    flash("Reservation cancelled.", "success")
    return redirect(url_for("admin_reservations"))


# ---------------------------------------------------------
# Book requests (member asked library to buy a new book)
# ---------------------------------------------------------

@app.route("/admin/book-requests")
@login_required
def admin_book_requests():
    rows = query("""
        SELECT br.*, m.name AS member_name FROM book_requests br
        JOIN members m ON m.id = br.member_id
        ORDER BY br.status = 'pending' DESC, br.created_at DESC
    """)
    return render_template("book_requests_admin.html", requests=rows)


@app.route("/admin/book-requests/update/<int:request_id>/<status>", methods=["POST"])
@login_required
def update_book_request(request_id, status):
    if status not in ("purchased", "rejected"):
        flash("Invalid status.", "error")
        return redirect(url_for("admin_book_requests"))
    query("UPDATE book_requests SET status=%s WHERE id=%s", (status, request_id),
          fetch=False, commit=True)
    flash("Book request updated.", "success")
    return redirect(url_for("admin_book_requests"))


# ---------------------------------------------------------
# Activity log (full page with date filter)
# ---------------------------------------------------------

@app.route("/activity-logs")
@login_required
def activity_logs():
    period = request.args.get("period", "all")
    sql = "SELECT * FROM activity_log"
    if period == "today":
        sql += " WHERE DATE(created_at) = CURDATE()"
    elif period == "week":
        sql += " WHERE created_at >= DATE_SUB(CURDATE(), INTERVAL 7 DAY)"
    elif period == "month":
        sql += " WHERE created_at >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)"
    sql += " ORDER BY created_at DESC LIMIT 300"
    rows = query(sql)
    return render_template("activity_logs.html", activities=rows, period=period)


# ---------------------------------------------------------
# Reports
# ---------------------------------------------------------

@app.route("/reports")
@login_required
def reports():
    period = request.args.get("period", "monthly")
    days_map = {"today": 1, "weekly": 7, "monthly": 30, "yearly": 365}
    days = days_map.get(period, 30)

    books_issued = query(
        "SELECT COUNT(*) AS n FROM issues WHERE issue_date >= DATE_SUB(CURDATE(), INTERVAL %s DAY)",
        (days,), fetchone=True)["n"]
    books_returned = query(
        "SELECT COUNT(*) AS n FROM issues WHERE return_date >= DATE_SUB(CURDATE(), INTERVAL %s DAY)",
        (days,), fetchone=True)["n"]
    new_members = query(
        "SELECT COUNT(*) AS n FROM members WHERE created_at >= DATE_SUB(CURDATE(), INTERVAL %s DAY)",
        (days,), fetchone=True)["n"]
    fines_collected = query(
        "SELECT COALESCE(SUM(fine_total),0) AS n FROM issues WHERE return_date >= DATE_SUB(CURDATE(), INTERVAL %s DAY)",
        (days,), fetchone=True)["n"]

    popular_categories = query("""
        SELECT c.name, COUNT(i.id) AS borrow_count
        FROM issues i
        JOIN books b ON b.id = i.book_id
        JOIN categories c ON c.id = b.category_id
        WHERE i.issue_date >= DATE_SUB(CURDATE(), INTERVAL %s DAY)
        GROUP BY c.id ORDER BY borrow_count DESC LIMIT 5
    """, (days,))

    most_borrowed = query("""
        SELECT b.name, COUNT(i.id) AS borrow_count
        FROM issues i JOIN books b ON b.id = i.book_id
        WHERE i.issue_date >= DATE_SUB(CURDATE(), INTERVAL %s DAY)
        GROUP BY b.id ORDER BY borrow_count DESC LIMIT 5
    """, (days,))

    summary = {
        "books_issued": books_issued, "books_returned": books_returned,
        "new_members": new_members, "fines_collected": fines_collected
    }
    return render_template("reports.html", summary=summary, period=period,
                            popular_categories=popular_categories, most_borrowed=most_borrowed)


@app.route("/reports/export")
@login_required
def reports_export():
    period = request.args.get("period", "monthly")
    days_map = {"today": 1, "weekly": 7, "monthly": 30, "yearly": 365}
    days = days_map.get(period, 30)

    rows = query("""
        SELECT i.id, b.name AS book_name, m.name AS member_name, i.issue_date,
               i.due_date, i.return_date, i.status, i.fine_total
        FROM issues i
        JOIN books b ON b.id = i.book_id
        JOIN members m ON m.id = i.member_id
        WHERE i.issue_date >= DATE_SUB(CURDATE(), INTERVAL %s DAY)
        ORDER BY i.issue_date DESC
    """, (days,))

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Issue ID", "Book", "Member", "Issue Date", "Due Date",
                      "Return Date", "Status", "Fine"])
    for r in rows:
        writer.writerow([r["id"], r["book_name"], r["member_name"], r["issue_date"],
                          r["due_date"], r["return_date"] or "", r["status"], r["fine_total"]])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=knowledgehub_report_{period}.csv"}
    )


# ---------------------------------------------------------
# Settings
# ---------------------------------------------------------

@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings_page():
    current = query("SELECT * FROM settings LIMIT 1", fetchone=True)

    if request.method == "POST":
        library_name = request.form.get("library_name", "")
        address = request.form.get("address", "")
        phone = request.form.get("phone", "")
        email = request.form.get("email", "")
        fine_per_day = request.form.get("fine_per_day") or 0
        borrow_limit = request.form.get("borrow_limit") or 3
        max_borrow_days = request.form.get("max_borrow_days") or 14

        logo_filename = current["logo"] if current else None
        file = request.files.get("logo")
        if file and file.filename and allowed_file(file.filename):
            logo_filename = secure_filename(f"logo_{file.filename}")
            file.save(os.path.join(config.UPLOAD_FOLDER_COVERS, logo_filename))

        if current:
            query("""
                UPDATE settings SET library_name=%s, address=%s, phone=%s, email=%s,
                    fine_per_day=%s, borrow_limit=%s, max_borrow_days=%s, logo=%s
                WHERE id=%s
            """, (library_name, address, phone, email, fine_per_day, borrow_limit,
                  max_borrow_days, logo_filename, current["id"]), fetch=False, commit=True)
        else:
            query("""
                INSERT INTO settings (library_name, address, phone, email, fine_per_day,
                    borrow_limit, max_borrow_days, logo)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
            """, (library_name, address, phone, email, fine_per_day, borrow_limit,
                  max_borrow_days, logo_filename), fetch=False, commit=True)

        log_activity(session["admin_name"], "Updated library settings")
        flash("Settings saved.", "success")
        return redirect(url_for("settings_page"))

    return render_template("settings.html", settings=current)


# ---------------------------------------------------------
# Backup & Restore
# ---------------------------------------------------------

BACKUP_TABLES = ["categories", "authors", "publishers", "books", "members",
                  "issues", "reservations", "wishlist", "borrow_requests",
                  "book_requests", "contact_messages", "settings"]


@app.route("/backup")
@login_required
def backup_page():
    return render_template("backup.html")


@app.route("/backup/download")
@login_required
def backup_download():
    conn = get_connection()
    cur = conn.cursor()
    lines = [f"-- Knowledge Resource backup — {datetime.datetime.now().isoformat()}\n",
             "SET FOREIGN_KEY_CHECKS=0;\n"]

    for table in BACKUP_TABLES:
        cur.execute(f"SELECT * FROM {table}")
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
        lines.append(f"\n-- Table: {table}\n")
        lines.append(f"DELETE FROM {table};\n")
        for row in rows:
            values = []
            for v in row:
                if v is None:
                    values.append("NULL")
                elif isinstance(v, (int, float)):
                    values.append(str(v))
                else:
                    escaped = str(v).replace("\\", "\\\\").replace("'", "\\'")
                    values.append(f"'{escaped}'")
            col_list = ", ".join(cols)
            val_list = ", ".join(values)
            lines.append(f"INSERT INTO {table} ({col_list}) VALUES ({val_list});\n")

    lines.append("\nSET FOREIGN_KEY_CHECKS=1;\n")
    cur.close()
    conn.close()

    log_activity(session["admin_name"], "Downloaded a database backup")
    content = "".join(lines)
    return Response(
        content,
        mimetype="application/sql",
        headers={"Content-Disposition": "attachment; filename=knowledgehub_backup.sql"}
    )


@app.route("/backup/restore", methods=["POST"])
@login_required
def backup_restore():
    file = request.files.get("backup_file")
    if not file or not file.filename.endswith(".sql"):
        flash("Please choose a valid .sql backup file.", "error")
        return redirect(url_for("backup_page"))

    sql_content = file.read().decode("utf-8", errors="ignore")
    statements = [s.strip() for s in sql_content.split(";") if s.strip() and not s.strip().startswith("--")]

    conn = get_connection()
    cur = conn.cursor()
    try:
        for stmt in statements:
            cur.execute(stmt)
        conn.commit()
        log_activity(session["admin_name"], "Restored database from backup")
        flash("Database restored successfully.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Restore failed: {e}", "error")
    finally:
        cur.close()
        conn.close()

    return redirect(url_for("backup_page"))


if __name__ == "__main__":
    app.run(debug=True)
