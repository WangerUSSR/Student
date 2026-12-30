from datetime import date, timedelta
import os
import secrets
import time
from flask import (
    Flask, make_response, render_template, request, redirect, session,
    url_for, flash, send_file,
)
from auth import (
    ADMIN_USERNAME,
    authenticate_admin,
    authenticate_user,
    clear_login_failures,
    ensure_login_table,
    get_login_lockout_remaining,
    get_user_by_id,
    login_required,
    admin_required,
    record_failed_login,
    register_user,
    update_user_email,
    update_user_password,
    update_user_profile_name,
    update_user_profile_photo,
)
from database import get_connection
from update import load_edit_record, update_student, update_teacher
from delete import delete_student_record, delete_teacher_record
from admin_data import (
    approve_pending_registration,
    get_dashboard_counts,
    get_pending_registration_count,
    get_pending_registrations,
    reject_pending_registration,
    save_pending_registration,
)
from records import get_student_records, get_teacher_records
from excel_export import build_records_workbook
from portal_data import MAJORS_INFO, UNIVERSITY_INFO
from schedule_data import (
    DAYS_OF_WEEK,
    TIME_PARTS,
    build_timetable_matrix,
    delete_schedule_entry,
    delete_timetable_settings,
    format_academic_year,
    get_available_teachers,
    get_schedule_by_id,
    get_schedules,
    get_timetable_settings,
    save_schedule,
    save_timetable_settings,
)

def _load_or_create_secret_key():
    env_key = os.environ.get("FLASK_SECRET_KEY")
    if env_key:
        return env_key
    key_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".secret_key")
    try:
        if os.path.isfile(key_path):
            saved = open(key_path, "r", encoding="utf-8").read().strip()
            if saved:
                return saved
        generated = secrets.token_urlsafe(32)
        with open(key_path, "w", encoding="utf-8") as handle:
            handle.write(generated)
        return generated
    except OSError:
        return secrets.token_urlsafe(32)


app = Flask(__name__)
app.secret_key = _load_or_create_secret_key()
app.permanent_session_lifetime = timedelta(days=7)
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB max upload

PROFILE_UPLOAD_DIR = os.path.join(app.static_folder, "uploads", "profiles")
ALLOWED_PHOTO_EXTENSIONS = {".png", ".jpg", ".jpeg", ".jfif", ".gif", ".webp", ".bmp"}


def _detect_image_extension(header):
    """Detect real image type from magic bytes and return a safe extension."""
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if header.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if header.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return ".webp"
    if header.startswith(b"BM"):
        return ".bmp"
    return None

MAJORS = ["CS", "CT", "IT", "SE", "CE"]
STUDENT_YEAR_LABELS = {
    1: "First Year",
    2: "Second Year",
    3: "Third Year",
    4: "Fourth Year",
    5: "Fifth Year",
}
STUDENT_STATUSES = ["Still Learning", "Graduated", "Change Major"]
TEACHER_STATUSES = ["Teaching", "Stopped"]
TEACH_YEARS = ["First Year", "Second Year", "Third Year", "Fourth Year", "Fifth Year"]


@app.context_processor
def inject_portal_context():
    context = {
        "university_info": UNIVERSITY_INFO,
        "admin_pending_count": 0,
        "current_user_photo": session.get("profile_photo"),
    }
    if session.get("is_admin"):
        context["admin_pending_count"] = get_pending_registration_count()
    return context


def no_store_response(html):
    response = make_response(html)
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return response


def records_export_response(records, record_type):
    filename = f"{record_type}_records.xlsx"
    response = send_file(
        build_records_workbook(record_type, records),
        as_attachment=True,
        download_name=filename,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        destination = "admin_dashboard" if session.get("is_admin") else "index"
        return redirect(url_for(destination))

    if request.method == "POST":
        identifier = request.form.get(
            "account_entry", request.form.get("identifier", "")
        ).strip()
        password = request.form.get(
            "passphrase_entry", request.form.get("password", "")
        )
        remember_me = bool(request.form.get("remember_me"))

        try:
            remaining = get_login_lockout_remaining(identifier)
            if remaining:
                session["login_lockout_until"] = time.time() + remaining
                minutes = max(1, (remaining + 59) // 60)
                flash(
                    f"Too many incorrect attempts. Try again in {minutes} minute(s).",
                    "error",
                )
                return redirect(url_for("login"))

            if identifier.casefold() == ADMIN_USERNAME:
                is_admin = authenticate_admin(identifier, password)
                user = (
                    {"id": "admin", "username": ADMIN_USERNAME}
                    if is_admin else None
                )
            else:
                is_admin = False
                user = authenticate_user(identifier, password)
        except Exception as error:
            flash(f"Login error: {error}", "error")
            return redirect(url_for("login"))

        if not user:
            try:
                remaining = record_failed_login(identifier)
            except Exception as error:
                flash(f"Login error: {error}", "error")
                return redirect(url_for("login"))
            if remaining:
                session["login_lockout_until"] = time.time() + remaining
                minutes = max(1, (remaining + 59) // 60)
                flash(
                    f"Too many incorrect attempts. Try again in {minutes} minute(s).",
                    "error",
                )
            else:
                flash("Invalid username/email or password.", "error")
            return redirect(url_for("login"))

        try:
            clear_login_failures(identifier)
        except Exception as error:
            flash(f"Login error: {error}", "error")
            return redirect(url_for("login"))

        session.clear()
        session["user_id"] = user["id"]
        session["username"] = user["username"]
        session["is_admin"] = is_admin
        session["profile_photo"] = user.get("profile_photo")
        session.permanent = remember_me
        flash(f"Welcome back, {user['username']}!")
        destination = "admin_dashboard" if is_admin else "index"
        return redirect(url_for(destination))

    mode = request.args.get("mode", "login")
    if mode not in ("login", "signup"):
        mode = "login"
    login_lockout_remaining = max(
        0, int(session.get("login_lockout_until", 0) - time.time())
    )
    if not login_lockout_remaining:
        session.pop("login_lockout_until", None)
    return no_store_response(render_template(
        "login.html",
        mode=mode,
        login_lockout_remaining=login_lockout_remaining,
    ))


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if session.get("user_id"):
        return redirect(url_for("index"))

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
        session["is_admin"] = False
        flash(f"Account created successfully! Welcome, {user['username']}.")
        return redirect(url_for("index"))
    except Exception as error:
        flash(f"{error}", "error")
        return redirect(url_for("login", mode="signup"))


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.")
    return redirect(url_for("login"))


@app.route("/")
@login_required
def index():
    if session.get("is_admin"):
        return redirect(url_for("admin_dashboard"))
    return no_store_response(render_template(
        "index.html",
        majors_info=MAJORS_INFO,
        active_page="home",
    ))


@app.route("/register", methods=["GET", "POST"])
@login_required
def register():
    if session.get("is_admin"):
        if request.method == "GET":
            edit_type = request.args.get("edit_type")
            edit_id = request.args.get("edit_id", "").strip()
            if edit_type not in ("student", "teacher") or not edit_id:
                return redirect(url_for("admin_dashboard"))
        elif not request.form.get("edit_id", "").strip():
            return redirect(url_for("admin_dashboard"))

    if request.method == "POST":
        person_type = request.form.get("person_type")
        edit_id = request.form.get("edit_id", "").strip()
        record_id = request.form.get("record_id")
        name = request.form.get("name", "").strip()
        date_of_birth = request.form.get("date_of_birth", "").strip() or None
        email = request.form.get("email", "").strip() or None
        phone = request.form.get("phone", "").strip() or None
        major = request.form.get("major")
        year_field = "year" if person_type == "student" else "teach_year"
        year_text = request.form.get(year_field, "").strip()
        work_year_text = request.form.get("work_year", "").strip()
        status = request.form.get("status")

        if person_type not in ("student", "teacher"):
            flash("Please choose Student or Teacher.")
            return redirect(url_for("register"))

        edit_target = (
            url_for("register", edit_type=person_type, edit_id=edit_id)
            if edit_id
            else url_for("register", type=person_type)
        )
        if edit_id and (record_id is None or not record_id.strip()):
            flash("ID cannot be null or empty when updating.")
            return redirect(edit_target)
        if not name or major not in MAJORS or not year_text:
            flash("Please enter name, valid major, and year.")
            return redirect(edit_target)

        if person_type == "student":
            try:
                year = int(year_text)
                if not 2000 <= year <= 2100 and not (
                    edit_id and year in range(1, 6)
                ):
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

        if person_type == "student" and status not in STUDENT_STATUSES:
            flash("Please choose a valid student status.")
            return redirect(edit_target)
        if person_type == "teacher" and status not in TEACHER_STATUSES:
            flash("Please choose a valid teacher status.")
            return redirect(edit_target)

        if not edit_id:
            try:
                save_pending_registration(
                    person_type,
                    {
                        "name": name,
                        "date_of_birth": date_of_birth,
                        "email": email,
                        "phone": phone,
                        "major": major,
                        "student_year": year if person_type == "student" else None,
                        "work_year": work_year if person_type == "teacher" else None,
                        "teach_year": year if person_type == "teacher" else None,
                        "status": status,
                    },
                    session.get("username", ""),
                )
                flash("Registration submitted. It will appear after admin approval.")
                return redirect(url_for("register", type=person_type))
            except Exception as error:
                flash(f"Error submitting registration: {error}")
                return redirect(edit_target)

        connection = None
        cursor = None
        try:
            connection = get_connection()
            cursor = connection.cursor()

            if person_type == "student":
                student_id = update_student(
                    connection, cursor, edit_id, name, date_of_birth,
                    email, phone, major, year, status,
                )
                destination = "admin_students" if session.get("is_admin") else "students"
                return redirect(url_for(destination, updated=student_id))

            elif person_type == "teacher":
                teacher_id = update_teacher(
                    connection, cursor, edit_id, name, date_of_birth,
                    email, phone, major, work_year, year, status,
                    TEACH_YEARS,
                )
                destination = "admin_teachers" if session.get("is_admin") else "teachers"
                return redirect(url_for(destination, updated=teacher_id))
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

        return redirect(url_for("register", type=person_type))

    reg_type = request.args.get("type", "student").strip().lower()
    if reg_type not in ("student", "teacher"):
        reg_type = "student"

    edit_type = request.args.get("edit_type")
    edit_id = request.args.get("edit_id", "").strip()
    edit_record = None
    if edit_type is not None or "edit_id" in request.args:
        if edit_type not in ("student", "teacher"):
            flash("Invalid record to update.")
            return redirect(url_for("index"))
        if not edit_id:
            flash("ID cannot be null or empty when updating a record.")
            return redirect(url_for(
                "students" if edit_type == "student" else "teachers"
            ))

        try:
            edit_record = load_edit_record(edit_type, edit_id)
            if not edit_record:
                flash("Record not found.")
                return redirect(url_for(
                    "students" if edit_type == "student" else "teachers"
                ))
            reg_type = edit_type
        except Exception as error:
            flash(f"Error loading record: {error}")
            return redirect(url_for("register", type=edit_type))

    return no_store_response(render_template(
        "register.html",
        majors=MAJORS,
        student_statuses=STUDENT_STATUSES,
        teacher_statuses=TEACHER_STATUSES,
        teach_years=TEACH_YEARS,
        reg_type=reg_type,
        editing_type=edit_type,
        editing_id=edit_id,
        edit_record=edit_record,
        active_page="register",
    ))


@app.route("/students/<string:stuno>/delete", methods=["POST"])
@login_required
def delete_student(stuno):
    delete_student_record(stuno)
    destination = "admin_students" if session.get("is_admin") else "students"
    return redirect(url_for(destination))


@app.route("/teachers/<string:teacher_id>/delete", methods=["POST"])
@login_required
def delete_teacher(teacher_id):
    delete_teacher_record(teacher_id)
    destination = "admin_teachers" if session.get("is_admin") else "teachers"
    return redirect(url_for(destination))


@app.route("/students")
@login_required
def students():
    updated_id = request.args.get("updated", "").strip()
    search_query = request.args.get("q", "").strip()
    records = get_student_records(updated_id, search_query)
    return no_store_response(render_template(
        "records.html", title="Student Records", records=records,
        record_type="student", updated_id=updated_id,
        search_query=search_query, active_page="students",
        student_year_labels=STUDENT_YEAR_LABELS,
    ))


@app.route("/students/export")
@login_required
def export_students():
    search_query = request.args.get("q", "").strip()
    return records_export_response(
        get_student_records(search_query=search_query),
        "student",
    )


@app.route("/teachers")
@login_required
def teachers():
    updated_id = request.args.get("updated", "").strip()
    search_query = request.args.get("q", "").strip()
    records = get_teacher_records(updated_id, search_query)
    return no_store_response(render_template(
        "records.html", title="Teacher Records", records=records,
        record_type="teacher", updated_id=updated_id,
        search_query=search_query, active_page="teachers",
    ))


@app.route("/teachers/export")
@login_required
def export_teachers():
    search_query = request.args.get("q", "").strip()
    return records_export_response(
        get_teacher_records(search_query=search_query),
        "teacher",
    )


@app.route("/admin")
@admin_required
def admin_dashboard():
    return no_store_response(render_template(
        "admin/dashboard.html",
        active_page="dashboard",
        counts=get_dashboard_counts(),
    ))


@app.route("/admin/pending")
@admin_required
def admin_pending():
    active_pending_tab = request.args.get("tab", "student")
    if active_pending_tab not in ("student", "teacher"):
        active_pending_tab = "student"
    return no_store_response(render_template(
        "admin/pending.html",
        active_page="pending",
        registrations=get_pending_registrations(),
        active_pending_tab=active_pending_tab,
    ))


@app.route("/admin/pending/<int:pending_id>/approve", methods=["POST"])
@admin_required
def admin_approve_registration(pending_id):
    try:
        person_type, record_id = approve_pending_registration(pending_id)
        label = "Student" if person_type == "student" else "Teacher"
        flash(f"{label} registration approved. Record ID: {record_id}")
    except LookupError as error:
        flash(str(error), "error")
    except Exception as error:
        flash(f"Could not approve registration: {error}", "error")
    tab = request.args.get("tab", "student")
    if tab not in ("student", "teacher"):
        tab = "student"
    return redirect(url_for("admin_pending", tab=tab))


@app.route("/admin/pending/<int:pending_id>/reject", methods=["POST"])
@admin_required
def admin_reject_registration(pending_id):
    try:
        reject_pending_registration(pending_id)
        flash("Registration rejected.")
    except LookupError as error:
        flash(str(error), "error")
    except Exception as error:
        flash(f"Could not reject registration: {error}", "error")
    tab = request.args.get("tab", "student")
    if tab not in ("student", "teacher"):
        tab = "student"
    return redirect(url_for("admin_pending", tab=tab))


@app.route("/admin/students")
@admin_required
def admin_students():
    search_query = request.args.get("q", "").strip()
    return no_store_response(render_template(
        "admin/records.html",
        active_page="students",
        title="Student Information",
        record_type="student",
        records=get_student_records(search_query=search_query),
        search_query=search_query,
        student_year_labels=STUDENT_YEAR_LABELS,
    ))


@app.route("/admin/students/export")
@admin_required
def export_admin_students():
    search_query = request.args.get("q", "").strip()
    return records_export_response(
        get_student_records(search_query=search_query),
        "student",
    )


@app.route("/admin/teachers")
@admin_required
def admin_teachers():
    search_query = request.args.get("q", "").strip()
    return no_store_response(render_template(
        "admin/records.html",
        active_page="teachers",
        title="Teacher Information",
        record_type="teacher",
        records=get_teacher_records(search_query=search_query),
        search_query=search_query,
        student_year_labels=STUDENT_YEAR_LABELS,
    ))


@app.route("/admin/teachers/export")
@admin_required
def export_admin_teachers():
    search_query = request.args.get("q", "").strip()
    return records_export_response(
        get_teacher_records(search_query=search_query),
        "teacher",
    )


@app.errorhandler(413)
def handle_file_too_large(_error):
    flash("Profile photo must be 10 MB or smaller.", "error")
    return redirect(url_for("profile"))


@app.route("/profile")
@login_required
def profile():
    is_admin = bool(session.get("is_admin"))
    user_info = None
    if not is_admin:
        user_info = get_user_by_id(session.get("user_id"))
        if user_info:
            session["username"] = user_info["username"]
            session["profile_photo"] = user_info.get("profile_photo")
    return no_store_response(render_template(
        "profile.html",
        active_page="profile",
        user_info=user_info,
        is_admin=is_admin,
    ))


@app.route("/profile/name", methods=["POST"])
@login_required
def update_profile_name():
    if session.get("is_admin"):
        flash("Administrator account name cannot be changed here.", "error")
        return redirect(url_for("profile"))

    new_name = request.form.get("username", "").strip()
    try:
        updated_name = update_user_profile_name(session.get("user_id"), new_name)
        session["username"] = updated_name
        session.modified = True
        flash("Account name updated successfully.")
    except (ValueError, LookupError) as error:
        flash(str(error), "error")
    except Exception as error:
        flash(f"Could not update account name: {error}", "error")
    return redirect(url_for("profile"))


@app.route("/profile/email", methods=["POST"])
@login_required
def update_profile_email():
    if session.get("is_admin"):
        flash("Administrator email cannot be changed here.", "error")
        return redirect(url_for("profile"))

    new_email = request.form.get("email", "").strip()
    try:
        updated_email = update_user_email(session.get("user_id"), new_email)
        session.modified = True
        flash(f"Email updated to {updated_email}.")
    except (ValueError, LookupError) as error:
        flash(str(error), "error")
    except Exception as error:
        flash(f"Could not update email: {error}", "error")
    return redirect(url_for("profile"))


@app.route("/profile/password", methods=["POST"])
@login_required
def update_profile_password():
    if session.get("is_admin"):
        flash("Administrator password is managed via environment settings.", "error")
        return redirect(url_for("profile"))

    current_password = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    confirm_password = request.form.get("confirm_password", "")
    try:
        update_user_password(
            session.get("user_id"),
            current_password,
            new_password,
            confirm_password,
        )
        flash("Password updated successfully.")
    except (ValueError, LookupError) as error:
        flash(str(error), "error")
    except Exception as error:
        flash(f"Could not update password: {error}", "error")
    return redirect(url_for("profile"))


@app.route("/profile/photo", methods=["POST"])
@login_required
def update_profile_photo():
    if session.get("is_admin"):
        flash("Administrator profile photo is not stored in user accounts.", "error")
        return redirect(url_for("profile"))

    uploaded = request.files.get("profile_photo")
    if not uploaded or not uploaded.filename:
        flash("Please choose an image file to upload.", "error")
        return redirect(url_for("profile"))

    ext = os.path.splitext(uploaded.filename)[1].lower()
    if ext not in ALLOWED_PHOTO_EXTENSIONS:
        flash("Allowed image formats: PNG, JPG, JPEG, GIF, WEBP, or BMP.", "error")
        return redirect(url_for("profile"))

    header = uploaded.stream.read(16)
    uploaded.stream.seek(0)
    detected_ext = _detect_image_extension(header)
    if not detected_ext:
        flash("The uploaded file is not a valid image.", "error")
        return redirect(url_for("profile"))

    os.makedirs(PROFILE_UPLOAD_DIR, exist_ok=True)
    filename = f"{secrets.token_hex(16)}{detected_ext}"
    abs_path = os.path.join(PROFILE_UPLOAD_DIR, filename)
    rel_path = f"uploads/profiles/{filename}"

    try:
        uploaded.save(abs_path)
        previous_photo = update_user_profile_photo(session.get("user_id"), rel_path)
        session["profile_photo"] = rel_path

        if previous_photo and previous_photo.startswith("uploads/profiles/"):
            old_abs = os.path.join(app.static_folder, previous_photo.replace("/", os.sep))
            if os.path.isfile(old_abs) and os.path.abspath(old_abs).startswith(os.path.abspath(PROFILE_UPLOAD_DIR)):
                try:
                    os.remove(old_abs)
                except OSError:
                    pass

        flash("Profile photo updated successfully.")
    except Exception as error:
        if os.path.isfile(abs_path):
            try:
                os.remove(abs_path)
            except OSError:
                pass
        flash(f"Could not update profile photo: {error}", "error")
    return redirect(url_for("profile"))


def _build_timetable_view_context():
    settings = get_timetable_settings()
    schedules = get_schedules()
    timetable_rows = build_timetable_matrix(schedules)
    year_timetables = []
    for yr in TEACH_YEARS:
        yr_schedules = [row for row in schedules if row.get("year_level") == yr]
        year_timetables.append({
            "year_level": yr,
            "count": len(yr_schedules),
            "timetable_rows": build_timetable_matrix(yr_schedules),
        })

    start_date = settings["start_date"]
    end_date = settings["end_date"]
    start_iso = start_date.isoformat() if hasattr(start_date, "isoformat") else (str(start_date) if start_date else "")
    end_iso = end_date.isoformat() if hasattr(end_date, "isoformat") else (str(end_date) if end_date else "")

    return {
        "timetable_settings": settings,
        "academic_year": settings["academic_year"],
        "start_iso": start_iso,
        "end_iso": end_iso,
        "schedules": schedules,
        "timetable_rows": timetable_rows,
        "year_timetables": year_timetables,
        "days_of_week": DAYS_OF_WEEK,
        "time_parts": TIME_PARTS,
        "majors": MAJORS,
        "teach_years": TEACH_YEARS,
    }


@app.route("/schedule")
@login_required
def user_schedule():
    context = _build_timetable_view_context()
    return no_store_response(render_template(
        "schedule.html",
        active_page="schedule",
        **context,
    ))


@app.route("/admin/schedule")
@admin_required
def admin_schedule():
    prefill_day = request.args.get("day", "").strip()
    prefill_part = request.args.get("part", "").strip()
    prefill_year = request.args.get("year_level", "").strip()
    edit_id = request.args.get("edit", type=int)

    edit_entry = None
    if edit_id:
        edit_entry = get_schedule_by_id(edit_id)
        if not edit_entry:
            flash("That schedule entry could not be found.", "error")

    context = _build_timetable_view_context()
    teachers = get_available_teachers()
    form_day = (
        edit_entry["day_of_week"]
        if edit_entry
        else (prefill_day if prefill_day in DAYS_OF_WEEK else DAYS_OF_WEEK[0])
    )
    form_part = (
        int(edit_entry["part_number"])
        if edit_entry
        else (int(prefill_part) if prefill_part in ("1", "2", "3", "4") else 1)
    )
    form_year = (
        edit_entry["year_level"]
        if edit_entry
        else (prefill_year if prefill_year in TEACH_YEARS else TEACH_YEARS[0])
    )
    if edit_entry:
        form_start = edit_entry["start_date"].isoformat() if hasattr(edit_entry["start_date"], "isoformat") else str(edit_entry["start_date"])
        form_end = edit_entry["end_date"].isoformat() if hasattr(edit_entry["end_date"], "isoformat") else str(edit_entry["end_date"])
        form_academic_year = edit_entry["academic_year"]
    else:
        form_start = context["start_iso"]
        form_end = context["end_iso"]
        form_academic_year = context["academic_year"]

    return no_store_response(render_template(
        "admin/schedule.html",
        active_page="schedule",
        teachers=teachers,
        edit_entry=edit_entry,
        form_day=form_day,
        form_part=form_part,
        form_year=form_year,
        form_start=form_start,
        form_end=form_end,
        form_academic_year=form_academic_year,
        **context,
    ))


@app.route("/admin/schedule/dates", methods=["POST"])
@admin_required
def admin_save_schedule_dates():
    start_str = request.form.get("start_date", "").strip()
    end_str = request.form.get("end_date", "").strip()
    academic_year = request.form.get("academic_year", "").strip()
    apply_to_existing = bool(request.form.get("apply_to_existing"))

    redirect_params = {}
    filter_major = request.form.get("filter_major", "").strip().upper()
    filter_year = request.form.get("filter_year", "").strip()
    if filter_major in MAJORS:
        redirect_params["major"] = filter_major
    if filter_year in TEACH_YEARS:
        redirect_params["year_level"] = filter_year

    try:
        start_date = date.fromisoformat(start_str)
        end_date = date.fromisoformat(end_str)
    except ValueError:
        flash("Please enter valid start and end dates for the timetable.", "error")
        return redirect(url_for("admin_schedule", **redirect_params))


    if end_date < start_date:
        flash("End date must be on or after the start date.", "error")
        return redirect(url_for("admin_schedule", **redirect_params))


    if not academic_year:
        academic_year = format_academic_year(start_date, end_date)
    if len(academic_year) > 30:
        flash("Academic year label must be 30 characters or fewer.", "error")
        return redirect(url_for("admin_schedule", **redirect_params))


    try:
        save_timetable_settings(
            academic_year=academic_year,
            start_date=start_date.isoformat(),
            end_date=end_date.isoformat(),
            updated_by=session.get("username", "admin"),
            apply_to_existing=apply_to_existing,
        )
        flash(
            f"Timetable date setup saved: {academic_year} ({start_date.isoformat()} to {end_date.isoformat()})."
        )
    except Exception as error:
        flash(f"Could not save timetable dates: {error}", "error")

    return redirect(url_for("admin_schedule", **redirect_params))



@app.route("/admin/schedule/save", methods=["POST"])
@admin_required
def admin_save_schedule():
    schedule_id = request.form.get("schedule_id", type=int)
    start_str = request.form.get("start_date", "").strip()
    end_str = request.form.get("end_date", "").strip()
    academic_year = request.form.get("academic_year", "").strip()
    day_of_week = request.form.get("day_of_week", "").strip()
    part_str = request.form.get("part_number", "").strip()
    subject = request.form.get("subject", "").strip()
    teacher_id = request.form.get("teacher_id", "").strip()
    major = request.form.get("major", "").strip().upper()
    year_level = request.form.get("year_level", "").strip()
    room = request.form.get("room", "").strip()
    notes = request.form.get("notes", "").strip()

    redirect_params = {}
    filter_major = request.form.get("filter_major", "").strip().upper()
    filter_year = request.form.get("filter_year", "").strip()
    if filter_major in MAJORS:
        redirect_params["major"] = filter_major
    if filter_year in TEACH_YEARS:
        redirect_params["year_level"] = filter_year
    if schedule_id:
        redirect_params["edit"] = schedule_id

    try:
        start_date = date.fromisoformat(start_str)
        end_date = date.fromisoformat(end_str)
    except ValueError:
        flash("Please choose valid start and end dates for the 1-year timetable.", "error")
        return redirect(url_for("admin_schedule", **redirect_params))


    if end_date < start_date:
        flash("End date must be on or after the start date.", "error")
        return redirect(url_for("admin_schedule", **redirect_params))


    if not academic_year:
        academic_year = format_academic_year(start_date, end_date)
    if len(academic_year) > 30:
        flash("Academic year label must be 30 characters or fewer.", "error")
        return redirect(url_for("admin_schedule", **redirect_params))


    if day_of_week not in DAYS_OF_WEEK:
        flash("Please select a valid day of the week (Monday to Friday).", "error")
        return redirect(url_for("admin_schedule", **redirect_params))


    if part_str not in ("1", "2", "3", "4"):
        flash("Please choose a valid timetable part (Part 1 to Part 4).", "error")
        return redirect(url_for("admin_schedule", **redirect_params))

    part_number = int(part_str)

    if not subject:
        flash("Subject name is required.", "error")
        return redirect(url_for("admin_schedule", **redirect_params))

    if len(subject) > 120:
        flash("Subject name must be 120 characters or fewer.", "error")
        return redirect(url_for("admin_schedule", **redirect_params))

    if not teacher_id:
        flash("Please select an existing teacher.", "error")
        return redirect(url_for("admin_schedule", **redirect_params))

    if major not in MAJORS:
        flash("Please select a valid major.", "error")
        return redirect(url_for("admin_schedule", **redirect_params))

    if year_level not in TEACH_YEARS:
        flash("Please select a valid year level.", "error")
        return redirect(url_for("admin_schedule", **redirect_params))


    try:
        save_schedule(
            academic_year=academic_year,
            start_date=start_date.isoformat(),
            end_date=end_date.isoformat(),
            day_of_week=day_of_week,
            part_number=part_number,
            subject=subject,
            teacher_id=teacher_id,
            major=major,
            year_level=year_level,
            room=room,
            notes=notes,
            created_by=session.get("username", "admin"),
            schedule_id=schedule_id,
        )
        # Keep global date setup aligned with the latest created/updated dates
        save_timetable_settings(
            academic_year=academic_year,
            start_date=start_date.isoformat(),
            end_date=end_date.isoformat(),
            updated_by=session.get("username", "admin"),
            apply_to_existing=False,
        )
        redirect_params.pop("edit", None)
        action = "updated" if schedule_id else "created"
        flash(
            f"Timetable slot {action}: {day_of_week} Part {part_number} — {subject} ({academic_year})."
        )
    except (ValueError, LookupError) as error:
        flash(str(error), "error")
    except Exception as error:
        flash(f"Could not save schedule: {error}", "error")

    return redirect(url_for("admin_schedule", **redirect_params))



@app.route("/admin/schedule/<int:schedule_id>/delete", methods=["POST"])
@admin_required
def admin_delete_schedule(schedule_id):
    redirect_params = {}
    major_val = request.form.get("filter_major", "").strip().upper()
    year_val = request.form.get("filter_year", "").strip()
    if major_val in MAJORS:
        redirect_params["major"] = major_val
    if year_val in TEACH_YEARS:
        redirect_params["year_level"] = year_val

    try:
        delete_schedule_entry(schedule_id)
        flash("Timetable slot deleted.")
    except LookupError as error:
        flash(str(error), "error")
    except Exception as error:
        flash(f"Could not delete schedule: {error}", "error")

    return redirect(url_for("admin_schedule", **redirect_params))



@app.route("/admin/schedule/dates/delete", methods=["POST"])
@admin_required
def admin_delete_schedule_dates():
    try:
        delete_timetable_settings()
        flash("Academic year calendar date setup deleted.")
    except Exception as error:
        flash(f"Could not delete calendar date setup: {error}", "error")
    return redirect(url_for("admin_schedule"))


if __name__ == "__main__":
    ensure_login_table()
    app.run(debug=True)
