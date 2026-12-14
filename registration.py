from flask import flash


def generate_student_id(major, year, cursor):
    prefix = f"{major}{year}"
    cursor.execute("""
        SELECT MAX(CAST(SUBSTRING(stuno, %s) AS UNSIGNED))
        FROM student
        WHERE stuno LIKE %s
    """, (len(prefix) + 1, prefix + "%"))
    last_number = cursor.fetchone()[0] or 0
    return f"{prefix}{last_number + 1:03d}"


def generate_teacher_id(work_year, cursor):
    prefix = f"CST{work_year}"
    cursor.execute("""
        SELECT MAX(CAST(SUBSTRING(teacher_id, %s) AS UNSIGNED))
        FROM teachers
        WHERE teacher_id LIKE %s
    """, (len(prefix) + 1, prefix + "%"))
    last_number = cursor.fetchone()[0] or 0
    return f"{prefix}{last_number + 1:02d}"


def add_student(connection, cursor, major, year, name, date_of_birth,
                email, phone, status):
    lock_name = f"student_{major}_{year}"
    cursor.execute("SELECT GET_LOCK(%s, 10)", (lock_name,))
    if cursor.fetchone()[0] != 1:
        raise ValueError("Could not generate Student ID. Please try again.")

    try:
        student_id = generate_student_id(major, year, cursor)
        cursor.execute("""
            INSERT INTO student
            (stuno, name, date_of_birth, email, phone, major, year, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            student_id, name, date_of_birth, email, phone,
            major, year, status,
        ))
        connection.commit()
        flash(f"Student saved successfully. Student ID: {student_id}")
    finally:
        cursor.execute("SELECT RELEASE_LOCK(%s)", (lock_name,))
        cursor.fetchone()


def add_teacher(connection, cursor, work_year, name, date_of_birth,
                email, phone, major, teach_year, status):
    lock_name = f"teacher_{work_year}"
    cursor.execute("SELECT GET_LOCK(%s, 10)", (lock_name,))
    if cursor.fetchone()[0] != 1:
        raise ValueError("Could not generate Teacher ID. Please try again.")

    try:
        teacher_id = generate_teacher_id(work_year, cursor)
        cursor.execute("""
            INSERT INTO teachers
            (teacher_id, teacher_name, date_of_birth, email, phone,
             major, work_year, teach_year, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            teacher_id, name, date_of_birth, email, phone, major,
            work_year, teach_year, status,
        ))
        connection.commit()
        flash(f"Teacher saved successfully. Teacher ID: {teacher_id}")
    finally:
        cursor.execute("SELECT RELEASE_LOCK(%s)", (lock_name,))
        cursor.fetchone()
