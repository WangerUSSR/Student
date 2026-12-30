from database import get_connection


def _escape_like(value):
    return (
        value.replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


def get_student_records(updated_id="", search_query=""):
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        search_query = (search_query or "").strip()
        if search_query:
            pattern = f"%{_escape_like(search_query)}%"
            cursor.execute("""
                SELECT stuno AS student_id, name AS student_name, date_of_birth,
                       email, phone, major, year, status
                FROM student
                WHERE LOWER(TRIM(COALESCE(stuno, ''))) LIKE LOWER(%s)
                   OR LOWER(TRIM(COALESCE(name, ''))) LIKE LOWER(%s)
                ORDER BY major, year, stuno
            """, (pattern, pattern))
        else:
            cursor.execute("""
                SELECT stuno AS student_id, name AS student_name, date_of_birth,
                       email, phone, major, year, status
                FROM student
                ORDER BY major, year, stuno
            """)
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def get_teacher_records(updated_id="", search_query=""):
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        search_query = (search_query or "").strip()
        if search_query:
            pattern = f"%{_escape_like(search_query)}%"
            cursor.execute("""
                SELECT * FROM teachers
                WHERE LOWER(TRIM(COALESCE(teacher_id, ''))) LIKE LOWER(%s)
                   OR LOWER(TRIM(COALESCE(teacher_name, ''))) LIKE LOWER(%s)
                ORDER BY major, work_year, teacher_id
            """, (pattern, pattern))
        else:
            cursor.execute(
                "SELECT * FROM teachers ORDER BY major, work_year, teacher_id"
            )
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()
