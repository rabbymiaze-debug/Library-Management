"""
regenerate_qr.py
Run this ONCE to regenerate QR code images for every book already in the
database. Useful if the static/qrcodes folder was accidentally cleared.

    python regenerate_qr.py
"""

import os
import qrcode
import mysql.connector
import config

def main():
    os.makedirs(config.UPLOAD_FOLDER_QR, exist_ok=True)

    conn = mysql.connector.connect(
        host=config.DB_HOST,
        user=config.DB_USER,
        password=config.DB_PASSWORD,
        database=config.DB_NAME
    )
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, book_code, name, isbn, qr_code FROM books")
    books = cur.fetchall()

    updated = 0
    for book in books:
        payload = f"Book ID: {book['book_code']}\nBook Name: {book['name']}\nISBN: {book['isbn'] or 'N/A'}"
        filename = f"{book['book_code']}.png"
        path = os.path.join(config.UPLOAD_FOLDER_QR, filename)

        img = qrcode.make(payload)
        img.save(path)

        if book["qr_code"] != filename:
            update_cur = conn.cursor()
            update_cur.execute("UPDATE books SET qr_code=%s WHERE id=%s", (filename, book["id"]))
            update_cur.close()

        updated += 1
        print(f"  Regenerated QR for {book['book_code']} — {book['name']}")

    conn.commit()
    cur.close()
    conn.close()
    print(f"\nDone! Regenerated {updated} QR code(s) in {config.UPLOAD_FOLDER_QR}/")

if __name__ == "__main__":
    main()
