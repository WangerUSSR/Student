from flask import flash
from database import get_connection
from registration import generate_student_id


def load_edit_record(edit_type, edit_id):
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        if edit_type == "student":
            cursor.execute("""
                SELECT stuno AS student_id, name AS student_name,
                       date_of_birth, email, phone, major, year, status
                FROM student
                WHERE stuno = %s
            """, (edit_id,))
        else:
            cursor.execute(
                "SELECT * FROM teachers WHERE teacher_id = %s",
                (edit_id,),
            )
        return cursor.fetchone()
    finally:
        cursor.close()
        connection.close()


def generate_teacher_id(work_year, cursor):
    prefix = f"CST{work_year}"
    cursor.execute("""
        SELECT MAX(CAST(SUBSTRING(teacher_id, %s) AS UNSIGNED))
        FROM teachers
        WHERE teacher_id LIKE %s
    """, (len(prefix) + 1, prefix + "%"))
    last_number = cursor.fetchone()[0] or 0
    return f"{prefix}{last_number + 1:02d}"


def update_student(connection, cursor, edit_id, name, date_of_birth,
                   email, phone, major, year, status, record_id=None):
    edit_id = (edit_id or "").strip()
    if not edit_id:
        raise ValueError("Student ID cannot be null or empty.")

    cursor.execute(
        "SELECT stuno, major, year FROM student WHERE stuno = %s",
        (edit_id,),
    )
    existing_student = cursor.fetchone()
    if not existing_student:
        raise ValueError("Student record not found.")

    if record_id is not None:
        record_id = str(record_id).strip()
        if not record_id:
            raise ValueError("Student ID cannot be null or empty.")

    student_id = edit_id
    lock_name = None
    try:
        if record_id and record_id != edit_id:
            cursor.execute(
                "SELECT 1 FROM student WHERE stuno = %s LIMIT 1",
                (record_id,),
            )
            if cursor.fetchone():
                raise ValueError(f"Student ID {record_id} already exists.")
            student_id = record_id
        elif (
            existing_student[1] != major
            or existing_student[2] is None
            or int(existing_student[2]) != year
        ):
            lock_name = f"student_{major}_{year}"
            cursor.execute("SELECT GET_LOCK(%s, 10)", (lock_name,))
            if cursor.fetchone()[0] != 1:
                lock_name = None
                raise ValueError("Could not generate Student ID. Please try again.")
            student_id = generate_student_id(major, year, cursor)

        if not student_id or not str(student_id).strip():
            raise ValueError("Student ID cannot be null or empty.")

        cursor.execute("""
            UPDATE student
            SET stuno = %s, name = %s, date_of_birth = %s, email = %s,
                phone = %s, major = %s, year = %s, status = %s
            WHERE stuno = %s
        """, (
            student_id, name, date_of_birth, email, phone,
            major, year, status, edit_id,
        ))
        connection.commit()
        if student_id != edit_id:
            flash(f"Student updated successfully. Student ID: {student_id}")
        else:
            flash(f"Student {student_id} updated successfully.")
    finally:
        if lock_name:
            cursor.execute("SELECT RELEASE_LOCK(%s)", (lock_name,))
            cursor.fetchone()


def update_teacher(connection, cursor, edit_id, name, date_of_birth,
                  email, phone, major, work_year, teach_year, status,
                  teach_years, record_id=None):
    edit_id = (edit_id or "").strip()
    if not edit_id:
        raise ValueError("Teacher ID cannot be null or empty.")

    cursor.execute(
        """SELECT teacher_id, work_year, teach_year
           FROM teachers WHERE teacher_id = %s""",
        (edit_id,),
    )
    existing_teacher = cursor.fetchone()
    if not existing_teacher:
        raise ValueError("Teacher record not found.")
    if teach_year not in teach_years and str(existing_teacher[2]) != teach_year:
        raise ValueError("Please choose a valid teaching year.")

    if record_id is not None:
        record_id = str(record_id).strip()
        if not record_id:
            raise ValueError("Teacher ID cannot be null or empty.")

    existing_work_year = existing_teacher[1]
    if existing_work_year is not None:
        existing_work_year = int(existing_work_year)
    if work_year is None:
        work_year = existing_work_year

    teacher_id = str(existing_teacher[0])
    lock_name = None
    try:
        if record_id and record_id != str(edit_id):
            cursor.execute(
                "SELECT 1 FROM teachers WHERE teacher_id = %s LIMIT 1",
                (record_id,),
            )
            if cursor.fetchone():
                raise ValueError(f"Teacher ID {record_id} already exists.")
            teacher_id = record_id
        elif work_year is not None and work_year != existing_work_year:
            lock_name = f"teacher_{work_year}"
            cursor.execute("SELECT GET_LOCK(%s, 10)", (lock_name,))
            if cursor.fetchone()[0] != 1:
                raise ValueError("Could not generate Teacher ID. Please try again.")
            teacher_id = generate_teacher_id(work_year, cursor)

        if not teacher_id or not str(teacher_id).strip():
            raise ValueError("Teacher ID cannot be null or empty.")

        cursor.execute("""
            UPDATE teachers
            SET teacher_id = %s, teacher_name = %s,
                date_of_birth = %s, email = %s, phone = %s,
                major = %s, work_year = %s, teach_year = %s,
                status = %s
            WHERE teacher_id = %s
        """, (
            teacher_id, name, date_of_birth, email, phone, major,
            work_year, teach_year, status, edit_id,
        ))
        connection.commit()
        flash(f"Teacher updated successfully. Teacher ID: {teacher_id}")
    finally:
        if lock_name:
            try:
                cursor.execute("SELECT RELEASE_LOCK(%s)", (lock_name,))
                cursor.fetchone()
            except Exception:
                pass
