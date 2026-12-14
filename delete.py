from flask import flash
from database import get_connection


def delete_student_record(student_id):
    connection = None
    cursor = None
    try:
        connection = get_connection()
        cursor = connection.cursor()
        cursor.execute("DELETE FROM student WHERE stuno = %s", (student_id,))
        if cursor.rowcount:
            connection.commit()
            flash(f"Student {student_id} deleted.")
        else:
            flash("Student record not found.")
    except Exception as error:
        if connection:
            connection.rollback()
        flash(f"Error deleting student: {error}")
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def delete_teacher_record(teacher_id):
    connection = None
    cursor = None
    try:
        connection = get_connection()
        cursor = connection.cursor()
        cursor.execute(
            "DELETE FROM teachers WHERE teacher_id = %s",
            (teacher_id,),
        )
        if cursor.rowcount:
            connection.commit()
            flash(f"Teacher {teacher_id} deleted.")
        else:
            flash("Teacher record not found.")
    except Exception as error:
        if connection:
            connection.rollback()
        flash(f"Error deleting teacher: {error}")
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()
