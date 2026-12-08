"""
config.py
Central configuration for KnowledgeHub.
Edit the DB_* values to match your local MySQL setup.
"""

import os

# ---- MySQL connection settings ----
DB_HOST = os.environ.get("DB_HOST", "localhost")
DB_USER = os.environ.get("DB_USER", "root")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "")        # <-- put your MySQL password here
DB_NAME = os.environ.get("DB_NAME", "knowledgehub")

# ---- Flask settings ----
SECRET_KEY = os.environ.get("SECRET_KEY", "change-this-to-a-random-secret-key")

# ---- Upload settings ----
UPLOAD_FOLDER_COVERS = "static/uploads/covers"
UPLOAD_FOLDER_QR = "static/qrcodes"
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
