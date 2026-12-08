"""
seed_admin.py
Run this ONCE after creating the database (database.sql) to create your
first admin login. It safely hashes the password before storing it.

    python seed_admin.py
"""

import mysql.connector
from werkzeug.security import generate_password_hash
import config

def main():
    name = input("Admin name [Library Admin]: ") or "Library Admin"
    email = input("Admin email [admin@knowledgehub.com]: ") or "admin@knowledgehub.com"
    password = input("Admin password [admin123]: ") or "admin123"
    phone = input("Admin phone [01700000000]: ") or "01700000000"

    hashed = generate_password_hash(password)

    conn = mysql.connector.connect(
        host=config.DB_HOST,
        user=config.DB_USER,
        password=config.DB_PASSWORD,
        database=config.DB_NAME
    )
    cur = conn.cursor()
    cur.execute("SELECT id FROM admins WHERE email = %s", (email,))
    if cur.fetchone():
        print(f"An admin with email {email} already exists. Nothing changed.")
    else:
        cur.execute(
            "INSERT INTO admins (name, email, password, phone) VALUES (%s, %s, %s, %s)",
            (name, email, hashed, phone)
        )
        conn.commit()
        print(f"Admin account created!\n  Email: {email}\n  Password: {password}")
    cur.close()
    conn.close()

if __name__ == "__main__":
    main()
