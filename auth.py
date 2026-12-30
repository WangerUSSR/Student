from functools import wraps
import hashlib
import hmac
import os
import re
from flask import flash, redirect, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from database import get_connection

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,50}$")
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD") or "admin123"
LOGIN_FAILURES_BEFORE_LOCK = 5
LOGIN_LOCKOUT_SECONDS = (3 * 60, 10 * 60, 60 * 60)


def _login_identifier_key(identifier):
    normalized_identifier = (identifier or "").strip().casefold()
    if not normalized_identifier:
        return ""
    return hashlib.sha256(normalized_identifier.encode("utf-8")).hexdigest()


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
                profile_photo VARCHAR(255) NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("""
            SELECT COUNT(*)
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = 'login'
              AND COLUMN_NAME = 'profile_photo'
        """)
        if cursor.fetchone()[0] == 0:
            cursor.execute(
                "ALTER TABLE login ADD COLUMN profile_photo VARCHAR(255) NULL"
            )
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS login_attempts (
                identifier_hash CHAR(64) NOT NULL PRIMARY KEY,
                failed_attempts INT UNSIGNED NOT NULL DEFAULT 0,
                lock_level TINYINT UNSIGNED NOT NULL DEFAULT 0,
                locked_until DATETIME NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP
            ) ENGINE=InnoDB
        """)
        connection.commit()
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def get_login_lockout_remaining(identifier):
    """Return the number of seconds an identifier remains locked, or zero."""
    identifier_hash = _login_identifier_key(identifier)
    if not identifier_hash:
        return 0

    ensure_login_table()
    connection = None
    cursor = None
    try:
        connection = get_connection()
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT GREATEST(TIMESTAMPDIFF(SECOND, NOW(), locked_until), 0)
            FROM login_attempts
            WHERE identifier_hash = %s
            """,
            (identifier_hash,),
        )
        row = cursor.fetchone()
        return int(row[0] or 0) if row else 0
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def record_failed_login(identifier):
    """Record a failed login and return lockout seconds if a lock starts."""
    identifier_hash = _login_identifier_key(identifier)
    if not identifier_hash:
        return 0

    ensure_login_table()
    connection = None
    cursor = None
    try:
        connection = get_connection()
        cursor = connection.cursor()
        cursor.execute(
            """
            INSERT IGNORE INTO login_attempts (identifier_hash)
            VALUES (%s)
            """,
            (identifier_hash,),
        )
        cursor.execute(
            """
            SELECT failed_attempts, lock_level,
                   GREATEST(TIMESTAMPDIFF(SECOND, NOW(), locked_until), 0)
            FROM login_attempts
            WHERE identifier_hash = %s
            FOR UPDATE
            """,
            (identifier_hash,),
        )
        failed_attempts, lock_level, remaining = cursor.fetchone()
        if remaining:
            connection.commit()
            return int(remaining)

        failed_attempts += 1
        if failed_attempts >= LOGIN_FAILURES_BEFORE_LOCK:
            lock_level = min(lock_level, len(LOGIN_LOCKOUT_SECONDS) - 1)
            lock_seconds = LOGIN_LOCKOUT_SECONDS[lock_level]
            cursor.execute(
                """
                UPDATE login_attempts
                SET failed_attempts = 0,
                    lock_level = LEAST(lock_level + 1, %s),
                    locked_until = DATE_ADD(NOW(), INTERVAL %s SECOND)
                WHERE identifier_hash = %s
                """,
                (len(LOGIN_LOCKOUT_SECONDS), lock_seconds, identifier_hash),
            )
            connection.commit()
            return lock_seconds

        cursor.execute(
            """
            UPDATE login_attempts
            SET failed_attempts = %s, locked_until = NULL
            WHERE identifier_hash = %s
            """,
            (failed_attempts, identifier_hash),
        )
        connection.commit()
        return 0
    except Exception:
        if connection:
            connection.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def clear_login_failures(identifier):
    """Clear the failure history after a successful login."""
    identifier_hash = _login_identifier_key(identifier)
    if not identifier_hash:
        return

    ensure_login_table()
    connection = None
    cursor = None
    try:
        connection = get_connection()
        cursor = connection.cursor()
        cursor.execute(
            "DELETE FROM login_attempts WHERE identifier_hash = %s",
            (identifier_hash,),
        )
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
    if username.casefold() == ADMIN_USERNAME:
        raise ValueError("That username is reserved.")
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
            SELECT id, username, email, password_hash, profile_photo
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
            "profile_photo": user.get("profile_photo"),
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


def admin_required(view):
    """Restrict a view to the administrator account."""
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not session.get("user_id"):
            msg = "Please log in first to access the admin panel."
            flashes = session.get("_flashes", [])
            if ("error", msg) not in flashes:
                flash(msg, "error")
            return redirect(url_for("login"))
        if not session.get("is_admin"):
            flash("Administrator access is required.", "error")
            return redirect(url_for("index"))
        return view(*args, **kwargs)
    return wrapped_view


def authenticate_admin(username, password):
    """Check the configured administrator credentials."""
    return (
        (username or "").strip().casefold() == ADMIN_USERNAME
        and hmac.compare_digest(
            (password or "").encode("utf-8"),
            ADMIN_PASSWORD.encode("utf-8"),
        )
    )


def get_user_by_id(user_id):
    """Return non-sensitive account profile details for a regular user."""
    ensure_login_table()
    connection = None
    cursor = None
    try:
        connection = get_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id, username, email, profile_photo, created_at
            FROM login
            WHERE id = %s
            LIMIT 1
            """,
            (user_id,),
        )
        return cursor.fetchone()
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def update_user_profile_name(user_id, new_username):
    """Validate and update the user's account username."""
    new_username = (new_username or "").strip()
    if not USERNAME_PATTERN.match(new_username):
        raise ValueError(
            "Account name must be 3-50 characters using letters, numbers, '.', '-', or '_'."
        )
    if new_username.casefold() == ADMIN_USERNAME:
        raise ValueError("That account name is reserved.")

    ensure_login_table()
    connection = None
    cursor = None
    try:
        connection = get_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT id FROM login WHERE LOWER(username) = LOWER(%s) AND id <> %s LIMIT 1",
            (new_username, user_id),
        )
        if cursor.fetchone():
            raise ValueError("That account name is already taken.")

        cursor.execute(
            "UPDATE login SET username = %s WHERE id = %s",
            (new_username, user_id),
        )
        if cursor.rowcount == 0:
            cursor.execute("SELECT 1 FROM login WHERE id = %s", (user_id,))
            if not cursor.fetchone():
                raise LookupError("Account not found.")
        connection.commit()
        return new_username
    except Exception:
        if connection:
            connection.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def update_user_email(user_id, new_email):
    """Validate and update the user's email address."""
    new_email = (new_email or "").strip().lower()
    if not EMAIL_PATTERN.match(new_email) or len(new_email) > 100:
        raise ValueError("Please enter a valid email address.")

    ensure_login_table()
    connection = None
    cursor = None
    try:
        connection = get_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT id FROM login WHERE LOWER(email) = LOWER(%s) AND id <> %s LIMIT 1",
            (new_email, user_id),
        )
        if cursor.fetchone():
            raise ValueError("An account with that email already exists.")

        cursor.execute(
            "UPDATE login SET email = %s WHERE id = %s",
            (new_email, user_id),
        )
        if cursor.rowcount == 0:
            cursor.execute("SELECT 1 FROM login WHERE id = %s", (user_id,))
            if not cursor.fetchone():
                raise LookupError("Account not found.")
        connection.commit()
        return new_email
    except Exception:
        if connection:
            connection.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def update_user_password(user_id, current_password, new_password, confirm_password):
    """Verify the current password and update to a new password hash."""
    current_password = current_password or ""
    new_password = new_password or ""
    confirm_password = confirm_password or ""

    if not current_password:
        raise ValueError("Please enter your current password.")
    if len(new_password) < 6:
        raise ValueError("New password must be at least 6 characters long.")
    if new_password != confirm_password:
        raise ValueError("New password and confirm password do not match.")

    ensure_login_table()
    connection = None
    cursor = None
    try:
        connection = get_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT password_hash FROM login WHERE id = %s LIMIT 1",
            (user_id,),
        )
        row = cursor.fetchone()
        if not row:
            raise LookupError("Account not found.")
        if not check_password_hash(row["password_hash"], current_password):
            raise ValueError("Current password is incorrect.")

        password_hash = generate_password_hash(new_password)
        cursor.execute(
            "UPDATE login SET password_hash = %s WHERE id = %s",
            (password_hash, user_id),
        )
        connection.commit()
    except Exception:
        if connection:
            connection.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def update_user_profile_photo(user_id, photo_rel_path):
    """Save the user's profile photo path and return the previous path."""
    ensure_login_table()
    connection = None
    cursor = None
    try:
        connection = get_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT profile_photo FROM login WHERE id = %s LIMIT 1",
            (user_id,),
        )
        row = cursor.fetchone()
        if not row:
            raise LookupError("Account not found.")
        previous_photo = row.get("profile_photo")

        cursor.execute(
            "UPDATE login SET profile_photo = %s WHERE id = %s",
            (photo_rel_path, user_id),
        )
        connection.commit()
        return previous_photo
    except Exception:
        if connection:
            connection.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()
