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
                ORDER BY stuno ASC
            """, (pattern, pattern))
        elif updated_id:
            cursor.execute("""
                SELECT stuno AS student_id, name AS student_name, date_of_birth,
                       email, phone, major, year, status
                FROM student
                WHERE stuno = %s
                ORDER BY stuno ASC
            """, (updated_id,))
        else:
            cursor.execute("""
                SELECT stuno AS student_id, name AS student_name, date_of_birth,
                       email, phone, major, year, status
                FROM student
                ORDER BY stuno ASC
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
                ORDER BY teacher_id ASC
            """, (pattern, pattern))
        elif updated_id:
            cursor.execute(
                "SELECT * FROM teachers WHERE teacher_id = %s ORDER BY teacher_id ASC",
                (updated_id,),
            )
        else:
            cursor.execute("SELECT * FROM teachers ORDER BY teacher_id ASC")
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()
