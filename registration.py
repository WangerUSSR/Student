from flask import flash


def generate_student_id(major, year, cursor):
    prefix = f"{major}{year}"
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS student_id_sequence (
            major VARCHAR(10) NOT NULL,
            year INT NOT NULL,
            last_number INT UNSIGNED NOT NULL DEFAULT 0,
            PRIMARY KEY (major, year)
        ) ENGINE=InnoDB
    """)
    cursor.execute("""
        SELECT MAX(CAST(SUBSTRING(stuno, %s) AS UNSIGNED))
        FROM student
        WHERE stuno LIKE %s
    """, (len(prefix) + 1, prefix + "%"))
    existing_last_number = cursor.fetchone()[0] or 0

    cursor.execute("""
        SELECT last_number FROM student_id_sequence
        WHERE major = %s AND year = %s
    """, (major, year))
    sequence_row = cursor.fetchone()
    sequence_last_number = sequence_row[0] if sequence_row else 0
    last_number = max(existing_last_number, sequence_last_number)

    cursor.execute("""
        INSERT INTO student_id_sequence (major, year, last_number)
        VALUES (%s, %s, %s)
        ON DUPLICATE KEY UPDATE last_number = GREATEST(last_number, VALUES(last_number))
    """, (major, year, last_number))
    cursor.execute("""
        UPDATE student_id_sequence
        SET last_number = last_number + 1
        WHERE major = %s AND year = %s
    """, (major, year))
    cursor.execute("""
        SELECT last_number FROM student_id_sequence
        WHERE major = %s AND year = %s
    """, (major, year))
    next_number = cursor.fetchone()[0]
    return f"{prefix}{next_number:03d}"


def generate_teacher_id(major, work_year, cursor):
    prefix = f"{major}{work_year}"
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS teacher_id_sequence (
            major VARCHAR(10) NOT NULL,
            work_year INT NOT NULL,
            last_number INT UNSIGNED NOT NULL DEFAULT 0,
            PRIMARY KEY (major, work_year)
        ) ENGINE=InnoDB
    """)
    cursor.execute("""
        SELECT MAX(CAST(SUBSTRING(teacher_id, %s) AS UNSIGNED))
        FROM teachers
        WHERE teacher_id LIKE %s
    """, (len(prefix) + 1, prefix + "%"))
    existing_last_number = cursor.fetchone()[0] or 0

    cursor.execute("""
        SELECT last_number FROM teacher_id_sequence
        WHERE major = %s AND work_year = %s
    """, (major, work_year))
    sequence_row = cursor.fetchone()
    sequence_last_number = sequence_row[0] if sequence_row else 0
    last_number = max(existing_last_number, sequence_last_number)

    cursor.execute("""
        INSERT INTO teacher_id_sequence (major, work_year, last_number)
        VALUES (%s, %s, %s)
        ON DUPLICATE KEY UPDATE last_number = GREATEST(last_number, VALUES(last_number))
    """, (major, work_year, last_number))
    cursor.execute("""
        UPDATE teacher_id_sequence
        SET last_number = last_number + 1
        WHERE major = %s AND work_year = %s
    """, (major, work_year))
    cursor.execute("""
        SELECT last_number FROM teacher_id_sequence
        WHERE major = %s AND work_year = %s
    """, (major, work_year))
    next_number = cursor.fetchone()[0]
    return f"{prefix}{next_number:03d}"


def add_student(connection, cursor, major, year, name, date_of_birth,
                email, phone, status, *, commit=True, notify=True):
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
        if commit:
            connection.commit()
        if notify:
            flash(f"Student saved successfully. Student ID: {student_id}")
    finally:
        cursor.execute("SELECT RELEASE_LOCK(%s)", (lock_name,))
        cursor.fetchone()
    return student_id


def add_teacher(connection, cursor, work_year, name, date_of_birth,
                email, phone, major, teach_year, status, *, commit=True,
                notify=True):
    lock_name = f"teacher_{major}_{work_year}"
    cursor.execute("SELECT GET_LOCK(%s, 10)", (lock_name,))
    if cursor.fetchone()[0] != 1:
        raise ValueError("Could not generate Teacher ID. Please try again.")

    try:
        teacher_id = generate_teacher_id(major, work_year, cursor)
        cursor.execute("""
            INSERT INTO teachers
            (teacher_id, teacher_name, date_of_birth, email, phone,
             major, work_year, teach_year, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            teacher_id, name, date_of_birth, email, phone, major,
            work_year, teach_year, status,
        ))
        if commit:
            connection.commit()
        if notify:
            flash(f"Teacher saved successfully. Teacher ID: {teacher_id}")
    finally:
        cursor.execute("SELECT RELEASE_LOCK(%s)", (lock_name,))
        cursor.fetchone()
    return teacher_id
