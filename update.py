from flask import flash
from database import get_connection
from registration import generate_student_id, generate_teacher_id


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


def update_student(connection, cursor, edit_id, name, date_of_birth,
                   email, phone, major, year, status):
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
    existing_year = existing_student[2]
    if year not in range(2000, 2101) and not (
        year in range(1, 6)
        and existing_year is not None
        and int(existing_year) == year
    ):
        raise ValueError("Student year must be between 2000 and 2100.")

    student_id = edit_id
    lock_name = None
    try:
        if (
            existing_student[1] != major
            or existing_year is None
            or int(existing_year) != year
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
    return student_id


def update_teacher(connection, cursor, edit_id, name, date_of_birth,
                  email, phone, major, work_year, teach_year, status,
                  teach_years):
    edit_id = (edit_id or "").strip()
    if not edit_id:
        raise ValueError("Teacher ID cannot be null or empty.")

    cursor.execute(
        """SELECT teacher_id, major, work_year, teach_year
           FROM teachers WHERE teacher_id = %s""",
        (edit_id,),
    )
    existing_teacher = cursor.fetchone()
    if not existing_teacher:
        raise ValueError("Teacher record not found.")
    if teach_year not in teach_years and str(existing_teacher[3]) != teach_year:
        raise ValueError("Please choose a valid teaching year.")

    existing_work_year = existing_teacher[2]
    if existing_work_year is not None:
        existing_work_year = int(existing_work_year)
    if work_year is None:
        work_year = existing_work_year

    if work_year is None:
        raise ValueError("Please enter the teacher's work year.")

    teacher_id = edit_id
    lock_name = None
    try:
        if existing_teacher[1] != major or existing_work_year != work_year:
            lock_name = f"teacher_{major}_{work_year}"
            cursor.execute("SELECT GET_LOCK(%s, 10)", (lock_name,))
            if cursor.fetchone()[0] != 1:
                lock_name = None
                raise ValueError("Could not generate Teacher ID. Please try again.")
            teacher_id = generate_teacher_id(major, work_year, cursor)

        cursor.execute("""
            UPDATE teachers
            SET teacher_id = %s, teacher_name = %s, date_of_birth = %s,
                email = %s, phone = %s, major = %s, work_year = %s,
                teach_year = %s, status = %s
            WHERE teacher_id = %s
        """, (
            teacher_id, name, date_of_birth, email, phone, major,
            work_year, teach_year, status, edit_id,
        ))
        connection.commit()
        if teacher_id != edit_id:
            flash(f"Teacher updated successfully. Teacher ID: {teacher_id}")
        else:
            flash(f"Teacher {teacher_id} updated successfully.")
    finally:
        if lock_name:
            cursor.execute("SELECT RELEASE_LOCK(%s)", (lock_name,))
            cursor.fetchone()
    return teacher_id
