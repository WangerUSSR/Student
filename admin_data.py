from auth import ensure_login_table
from database import get_connection
from registration import add_student, add_teacher


def ensure_pending_registrations_table():
    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS pending_registrations (
                pending_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
                person_type ENUM('student', 'teacher') NOT NULL,
                name VARCHAR(100) NOT NULL,
                date_of_birth DATE NULL,
                email VARCHAR(100) NULL,
                phone VARCHAR(20) NULL,
                major VARCHAR(10) NOT NULL,
                student_year INT NULL,
                work_year INT NULL,
                teach_year VARCHAR(20) NULL,
                status VARCHAR(30) NOT NULL,
                submitted_by VARCHAR(50) NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            ) ENGINE=InnoDB
        """)
        connection.commit()
    finally:
        cursor.close()
        connection.close()


def save_pending_registration(person_type, values, submitted_by):
    ensure_pending_registrations_table()
    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            INSERT INTO pending_registrations
                (person_type, name, date_of_birth, email, phone, major,
                 student_year, work_year, teach_year, status, submitted_by)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            person_type, values["name"], values["date_of_birth"],
            values["email"], values["phone"], values["major"],
            values["student_year"], values["work_year"],
            values["teach_year"], values["status"], submitted_by,
        ))
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def get_dashboard_counts():
    ensure_login_table()
    ensure_pending_registrations_table()
    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            "SELECT COUNT(*) FROM login WHERE LOWER(username) <> %s",
            ("admin",),
        )
        user_count = cursor.fetchone()[0] + 1
        cursor.execute("SELECT COUNT(*) FROM student")
        student_count = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM teachers")
        teacher_count = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM pending_registrations")
        pending_count = cursor.fetchone()[0]
        return {
            "users": user_count,
            "students": student_count,
            "teachers": teacher_count,
            "pending": pending_count,
        }
    finally:
        cursor.close()
        connection.close()


def get_pending_registrations():
    ensure_pending_registrations_table()
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT pending_id, person_type, name, date_of_birth, email, phone,
                   major, student_year, work_year, teach_year, status,
                   submitted_by, created_at
            FROM pending_registrations
            ORDER BY created_at DESC, pending_id DESC
        """)
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def get_pending_registration_count():
    ensure_pending_registrations_table()
    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute("SELECT COUNT(*) FROM pending_registrations")
        return cursor.fetchone()[0]
    finally:
        cursor.close()
        connection.close()


def approve_pending_registration(pending_id):
    ensure_pending_registrations_table()
    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            "SELECT * FROM pending_registrations WHERE pending_id = %s FOR UPDATE",
            (pending_id,),
        )
        row = cursor.fetchone()
        if not row:
            raise LookupError("That pending registration no longer exists.")
        pending = dict(zip(
            (column[0] for column in cursor.description),
            row,
        ))

        if pending["person_type"] == "student":
            record_id = add_student(
                connection, cursor, pending["major"], pending["student_year"],
                pending["name"], pending["date_of_birth"], pending["email"],
                pending["phone"], pending["status"], commit=False,
                notify=False,
            )
        else:
            record_id = add_teacher(
                connection, cursor, pending["work_year"], pending["name"],
                pending["date_of_birth"], pending["email"], pending["phone"],
                pending["major"], pending["teach_year"], pending["status"],
                commit=False, notify=False,
            )

        cursor.execute(
            "DELETE FROM pending_registrations WHERE pending_id = %s",
            (pending_id,),
        )
        connection.commit()
        return pending["person_type"], record_id
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def reject_pending_registration(pending_id):
    ensure_pending_registrations_table()
    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            "DELETE FROM pending_registrations WHERE pending_id = %s",
            (pending_id,),
        )
        if cursor.rowcount == 0:
            raise LookupError("That pending registration no longer exists.")
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()
