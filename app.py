from datetime import timedelta
from flask import Flask, make_response, render_template, request, redirect, session, url_for, flash
from auth import authenticate_user, ensure_users_table, login_required, register_user
from database import get_connection
from update import load_edit_record, update_student, update_teacher
from delete import delete_student_record, delete_teacher_record
from registration import add_student, add_teacher
from records import get_student_records, get_teacher_records

app = Flask(__name__)
app.secret_key = "change-this-secret-key"
app.permanent_session_lifetime = timedelta(days=7)

MAJORS = ["CS", "CT", "IT", "SE", "CE"]
STUDENT_STATUSES = ["Still Learning", "Graduated", "Change Major"]
TEACHER_STATUSES = ["Teaching", "Stopped"]
TEACH_YEARS = ["First Year", "Second Year", "Third Year", "Fourth Year", "Fifth Year"]


def no_store_response(html):
    response = make_response(html)
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return response


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("register"))

    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")
        remember_me = bool(request.form.get("remember_me"))

        try:
            user = authenticate_user(identifier, password)
        except Exception as error:
            flash(f"Login error: {error}", "error")
            return redirect(url_for("login"))

        if not user:
            flash("Invalid username/email or password.", "error")
            return redirect(url_for("login"))

        session.clear()
        session["user_id"] = user["id"]
        session["username"] = user["username"]
        session.permanent = remember_me
        flash(f"Welcome back, {user['username']}!")
        return redirect(url_for("register"))

    mode = request.args.get("mode", "login")
    if mode not in ("login", "signup"):
        mode = "login"
    return no_store_response(render_template("login.html", mode=mode))


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if session.get("user_id"):
        return redirect(url_for("register"))

    if request.method == "GET":
        return redirect(url_for("login", mode="signup"))

    username = request.form.get("username", "").strip()
    email = request.form.get("email", "").strip()
    password = request.form.get("password", "")
    confirm_password = request.form.get("confirm_password", "")

    try:
        user = register_user(username, email, password, confirm_password)
        session.clear()
        session["user_id"] = user["id"]
        session["username"] = user["username"]
        flash(f"Account created successfully! Welcome, {user['username']}.")
        return redirect(url_for("register"))
    except Exception as error:
        flash(f"{error}", "error")
        return redirect(url_for("login", mode="signup"))


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.")
    return redirect(url_for("login"))


@app.route("/", methods=["GET", "POST"])
@login_required
def register():
    if request.method == "POST":
        person_type = request.form.get("person_type")
        edit_id = request.form.get("edit_id", "").strip()
        name = request.form.get("name", "").strip()
        date_of_birth = request.form.get("date_of_birth", "").strip() or None
        email = request.form.get("email", "").strip() or None
        phone = request.form.get("phone", "").strip() or None
        major = request.form.get("major")
        year_field = "year" if person_type == "student" else "teach_year"
        year_text = request.form.get(year_field, "").strip()
        work_year_text = request.form.get("work_year", "").strip()
        status = request.form.get("status")

        edit_target = (
            url_for("register", edit_type=person_type, edit_id=edit_id)
            if edit_id and person_type in ("student", "teacher")
            else url_for("register")
        )
        if person_type not in ("student", "teacher"):
            flash("Please choose Student or Teacher.")
            return redirect(url_for("register"))
        if not name or major not in MAJORS or not year_text:
            flash("Please enter name, valid major, and year.")
            return redirect(edit_target)

        if person_type == "student":
            try:
                year = int(year_text)
                if year < 2000 or year > 2100:
                    raise ValueError
            except ValueError:
                flash("Student year must be between 2000 and 2100.")
                return redirect(edit_target)
        else:
            if year_text not in TEACH_YEARS and not edit_id:
                flash("Please choose a valid teaching year.")
                return redirect(edit_target)
            year = year_text
            work_year = None
            if work_year_text:
                try:
                    work_year = int(work_year_text)
                    if work_year < 1900 or work_year > 2100:
                        raise ValueError
                except ValueError:
                    flash("Work year must be between 1900 and 2100.")
                    return redirect(edit_target)
            elif not edit_id:
                flash("Please enter the teacher's work year.")
                return redirect(edit_target)

        connection = None
        cursor = None
        try:
            connection = get_connection()
            cursor = connection.cursor()

            if person_type == "student":
                if status not in STUDENT_STATUSES:
                    raise ValueError("Please choose a valid student status.")

                if edit_id:
                    update_student(
                        connection, cursor, edit_id, name, date_of_birth,
                        email, phone, major, year, status,
                    )
                    return redirect(url_for("students"))

                add_student(
                    connection, cursor, major, year, name, date_of_birth,
                    email, phone, status,
                )

            elif person_type == "teacher":
                if status not in TEACHER_STATUSES:
                    raise ValueError("Please choose a valid teacher status.")

                if edit_id:
                    update_teacher(
                        connection, cursor, edit_id, name, date_of_birth,
                        email, phone, major, work_year, year, status,
                        TEACH_YEARS,
                    )
                    return redirect(url_for("teachers"))

                add_teacher(
                    connection, cursor, work_year, name, date_of_birth,
                    email, phone, major, year, status,
                )
            else:
                raise ValueError("Please choose Student or Teacher.")

        except Exception as error:
            if connection:
                connection.rollback()
            flash(f"Error: {error}")
            return redirect(edit_target)
        finally:
            if cursor:
                cursor.close()
            if connection:
                connection.close()

        return redirect(url_for("register"))

    edit_type = request.args.get("edit_type")
    edit_id = request.args.get("edit_id", "").strip()
    edit_record = None
    if edit_type or edit_id:
        if edit_type not in ("student", "teacher") or not edit_id:
            flash("Invalid record to update.")
            return redirect(url_for("register"))

        try:
            edit_record = load_edit_record(edit_type, edit_id)
            if not edit_record:
                flash("Record not found.")
                return redirect(url_for(
                    "students" if edit_type == "student" else "teachers"
                ))
        except Exception as error:
            flash(f"Error loading record: {error}")
            return redirect(url_for("register"))

    return no_store_response(render_template(
        "register.html",
        majors=MAJORS,
        student_statuses=STUDENT_STATUSES,
        teacher_statuses=TEACHER_STATUSES,
        teach_years=TEACH_YEARS,
        editing_type=edit_type,
        editing_id=edit_id,
        edit_record=edit_record,
    ))


@app.route("/students/<string:stuno>/delete", methods=["POST"])
@login_required
def delete_student(stuno):
    delete_student_record(stuno)
    return redirect(url_for("students"))


@app.route("/teachers/<string:teacher_id>/delete", methods=["POST"])
@login_required
def delete_teacher(teacher_id):
    delete_teacher_record(teacher_id)
    return redirect(url_for("teachers"))


@app.route("/students")
@login_required
def students():
    updated_id = request.args.get("updated", "").strip()
    search_query = request.args.get("q", "").strip()
    records = get_student_records(updated_id, search_query)
    return no_store_response(render_template(
        "records.html", title="Student Records", records=records,
        record_type="student", updated_id=updated_id,
        search_query=search_query,
    ))


@app.route("/teachers")
@login_required
def teachers():
    updated_id = request.args.get("updated", "").strip()
    records = get_teacher_records(updated_id)
    return no_store_response(render_template(
        "records.html", title="Teacher Records", records=records,
        record_type="teacher", updated_id=updated_id,
        search_query="",
    ))


if __name__ == "__main__":
    ensure_users_table()
    app.run(debug=True)
