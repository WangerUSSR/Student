from functools import wraps
import re
from flask import flash, redirect, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from database import get_connection

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,50}$")


def ensure_login_table():
    """Create or migrate the authentication table."""
    connection = None
    cursor = None
    try:
        connection = get_connection()
        cursor = connection.cursor()
        cursor.execute("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = DATABASE()
              AND table_name IN ('users', 'login')
        """)
        existing_tables = {row[0] for row in cursor.fetchall()}

        if "users" in existing_tables and "login" not in existing_tables:
            cursor.execute("RENAME TABLE users TO login")

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS login (
                id INT AUTO_INCREMENT PRIMARY KEY,
                username VARCHAR(50) NOT NULL UNIQUE,
                email VARCHAR(100) NOT NULL UNIQUE,
                password_hash VARCHAR(255) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        connection.commit()
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def register_user(username, email, password, confirm_password):
    """Validate and save a new account in the login table."""
    username = (username or "").strip()
    email = (email or "").strip().lower()
    password = password or ""
    confirm_password = confirm_password or ""

    if not USERNAME_PATTERN.match(username):
        raise ValueError(
            "Username must be 3-50 characters using letters, numbers, '.', '-', or '_'."
        )
    if not EMAIL_PATTERN.match(email) or len(email) > 100:
        raise ValueError("Please enter a valid email address.")
    if len(password) < 6:
        raise ValueError("Password must be at least 6 characters long.")
    if password != confirm_password:
        raise ValueError("Passwords do not match.")

    ensure_login_table()
    connection = None
    cursor = None
    try:
        connection = get_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT username, email FROM login WHERE username = %s OR email = %s",
            (username, email),
        )
        existing = cursor.fetchone()
        if existing:
            if existing["username"].lower() == username.lower():
                raise ValueError("That username is already taken.")
            raise ValueError("An account with that email already exists.")

        password_hash = generate_password_hash(password)
        cursor.execute(
            "INSERT INTO login (username, email, password_hash) VALUES (%s, %s, %s)",
            (username, email, password_hash),
        )
        connection.commit()
        return {
            "id": cursor.lastrowid,
            "username": username,
            "email": email,
        }
    except Exception:
        if connection:
            connection.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def authenticate_user(identifier, password):
    """Verify a user's username or email and password against the database."""
    identifier = (identifier or "").strip()
    password = password or ""
    if not identifier or not password:
        return None

    ensure_login_table()
    connection = None
    cursor = None
    try:
        connection = get_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id, username, email, password_hash
            FROM login
            WHERE username = %s OR email = %s
            LIMIT 1
            """,
            (identifier, identifier.lower()),
        )
        user = cursor.fetchone()
        if not user or not check_password_hash(user["password_hash"], password):
            return None
        return {
            "id": user["id"],
            "username": user["username"],
            "email": user["email"],
        }
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def login_required(view):
    """Redirect unauthenticated visitors to the login page."""
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not session.get("user_id"):
            msg = "Please log in or sign up first to access this page."
            flashes = session.get("_flashes", [])
            if ("error", msg) not in flashes:
                flash(msg, "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped_view
