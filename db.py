"""
db.py
Small helper around mysql-connector-python so routes in app.py stay clean.
"""

import mysql.connector
from mysql.connector import Error
import config

def get_connection():
    return mysql.connector.connect(
        host=config.DB_HOST,
        user=config.DB_USER,
        password=config.DB_PASSWORD,
        database=config.DB_NAME
    )

def query(sql, params=None, fetch=True, fetchone=False, commit=False):
    """
    Run a query and return results as a list of dicts (or a single dict).
    Use fetch=False for INSERT/UPDATE/DELETE (set commit=True for those).
    Returns the last inserted row id when commit=True and fetch=False.
    """
    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(sql, params or ())
        if commit:
            conn.commit()
            last_id = cur.lastrowid
            return last_id
        if fetch:
            return cur.fetchone() if fetchone else cur.fetchall()
        return None
    finally:
        cur.close()
        conn.close()

def log_activity(admin_name, action):
    query(
        "INSERT INTO activity_log (admin_name, action) VALUES (%s, %s)",
        (admin_name, action),
        fetch=False,
        commit=True
    )
