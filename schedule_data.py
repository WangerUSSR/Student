from datetime import date, timedelta

from database import get_connection

DAYS_OF_WEEK = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]

TIME_PARTS = [
    {"part": 1, "label": "Part 1", "time": "08:30 – 10:00", "period": "Morning 1"},
    {"part": 2, "label": "Part 2", "time": "10:15 – 11:45", "period": "Morning 2"},
    {"part": 3, "label": "Part 3", "time": "13:00 – 14:30", "period": "Afternoon 1"},
    {"part": 4, "label": "Part 4", "time": "14:45 – 16:15", "period": "Afternoon 2"},
]
TIME_PART_MAP = {item["part"]: item for item in TIME_PARTS}


def default_academic_year_dates(reference_date=None):
    base = reference_date or date.today()
    start = base
    try:
        end = date(start.year + 1, start.month, start.day) - timedelta(days=1)
    except ValueError:
        # Handle Feb 29 start dates
        end = date(start.year + 1, 2, 28)
    label = f"{start.year}-{end.year}"
    return label, start, end


def format_academic_year(start_date, end_date):
    if start_date.year == end_date.year:
        return str(start_date.year)
    return f"{start_date.year}-{end_date.year}"


def _migrate_legacy_schedules_table(cursor):
    """Migrate old single-day `schedule_date` table to the 1-year timetable schema."""
    cursor.execute("""
        SELECT COLUMN_NAME
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'schedules'
    """)
    columns = {row[0] for row in cursor.fetchall()}
    if not columns or "day_of_week" in columns:
        return

    cursor.execute("SELECT * FROM schedules")
    legacy_rows = cursor.fetchall()
    col_names = [desc[0] for desc in cursor.description]
    legacy_dicts = [dict(zip(col_names, row)) for row in legacy_rows]

    cursor.execute("DROP TABLE schedules")
    cursor.execute("""
        CREATE TABLE schedules (
            schedule_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
            academic_year VARCHAR(30) NOT NULL,
            start_date DATE NOT NULL,
            end_date DATE NOT NULL,
            day_of_week ENUM('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday') NOT NULL,
            part_number TINYINT UNSIGNED NOT NULL,
            subject VARCHAR(120) NOT NULL,
            teacher_id VARCHAR(20) NOT NULL,
            major VARCHAR(10) NOT NULL,
            year_level VARCHAR(20) NOT NULL,
            room VARCHAR(50) NULL,
            notes VARCHAR(255) NULL,
            created_by VARCHAR(50) NOT NULL DEFAULT 'admin',
            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                ON UPDATE CURRENT_TIMESTAMP,
            UNIQUE KEY uq_timetable_slot
                (academic_year, day_of_week, part_number, major, year_level),
            KEY idx_timetable_lookup (academic_year, major, year_level),
            KEY idx_timetable_teacher (academic_year, day_of_week, part_number, teacher_id),
            CONSTRAINT chk_schedule_part CHECK (part_number BETWEEN 1 AND 4),
            CONSTRAINT chk_schedule_dates CHECK (end_date >= start_date),
            CONSTRAINT fk_schedules_teacher
                FOREIGN KEY (teacher_id) REFERENCES teachers(teacher_id)
                ON UPDATE CASCADE ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
    """)

    for item in legacy_dicts:
        old_date = item.get("schedule_date") or date.today()
        weekday_idx = old_date.weekday()
        day_name = DAYS_OF_WEEK[weekday_idx] if weekday_idx < 5 else "Monday"
        label, start_d, end_d = default_academic_year_dates(old_date)
        cursor.execute("""
            INSERT IGNORE INTO schedules
                (academic_year, start_date, end_date, day_of_week, part_number,
                 subject, teacher_id, major, year_level, room, notes, created_by)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            label, start_d, end_d, day_name, int(item["part_number"]),
            item["subject"], item["teacher_id"], item["major"],
            item["year_level"], item.get("room"), item.get("notes"),
            item.get("created_by") or "admin",
        ))


def ensure_schedules_table():
    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS timetable_settings (
                setting_id INT NOT NULL PRIMARY KEY,
                academic_year VARCHAR(30) NOT NULL,
                start_date DATE NOT NULL,
                end_date DATE NOT NULL,
                updated_by VARCHAR(50) NOT NULL DEFAULT 'admin',
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,
                CONSTRAINT chk_settings_dates CHECK (end_date >= start_date)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS schedules (
                schedule_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
                academic_year VARCHAR(30) NOT NULL,
                start_date DATE NOT NULL,
                end_date DATE NOT NULL,
                day_of_week ENUM('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday') NOT NULL,
                part_number TINYINT UNSIGNED NOT NULL,
                subject VARCHAR(120) NOT NULL,
                teacher_id VARCHAR(20) NOT NULL,
                major VARCHAR(10) NOT NULL,
                year_level VARCHAR(20) NOT NULL,
                room VARCHAR(50) NULL,
                notes VARCHAR(255) NULL,
                created_by VARCHAR(50) NOT NULL DEFAULT 'admin',
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,
                UNIQUE KEY uq_timetable_slot
                    (academic_year, day_of_week, part_number, major, year_level),
                KEY idx_timetable_lookup (academic_year, major, year_level),
                KEY idx_timetable_teacher (academic_year, day_of_week, part_number, teacher_id),
                CONSTRAINT chk_schedule_part CHECK (part_number BETWEEN 1 AND 4),
                CONSTRAINT chk_schedule_dates CHECK (end_date >= start_date),
                CONSTRAINT fk_schedules_teacher
                    FOREIGN KEY (teacher_id) REFERENCES teachers(teacher_id)
                    ON UPDATE CASCADE ON DELETE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
        """)

        _migrate_legacy_schedules_table(cursor)

        connection.commit()
    finally:
        cursor.close()
        connection.close()


def get_timetable_settings():
    ensure_schedules_table()
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT academic_year, start_date, end_date, updated_by, updated_at
            FROM timetable_settings
            WHERE setting_id = 1
        """)
        row = cursor.fetchone()
        if row:
            return row
        return {
            "academic_year": "",
            "start_date": None,
            "end_date": None,
            "updated_by": "admin",
        }
    finally:
        cursor.close()
        connection.close()


def delete_timetable_settings():
    """Remove the saved academic year date setup without deleting class slots."""
    ensure_schedules_table()
    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute("DELETE FROM timetable_settings WHERE setting_id = 1")
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def save_timetable_settings(
    academic_year, start_date, end_date, updated_by="admin", apply_to_existing=True
):
    ensure_schedules_table()
    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            INSERT INTO timetable_settings
                (setting_id, academic_year, start_date, end_date, updated_by)
            VALUES (1, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                academic_year = VALUES(academic_year),
                start_date = VALUES(start_date),
                end_date = VALUES(end_date),
                updated_by = VALUES(updated_by)
        """, (academic_year, start_date, end_date, updated_by))

        if apply_to_existing:
            cursor.execute("""
                UPDATE schedules
                SET academic_year = %s, start_date = %s, end_date = %s
            """, (academic_year, start_date, end_date))

        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def build_timetable_matrix(schedules):
    """Return a list of rows for Monday..Friday, each holding 4 part buckets."""
    grid = {day: {part["part"]: [] for part in TIME_PARTS} for day in DAYS_OF_WEEK}
    for row in schedules:
        day_name = row.get("day_of_week")
        part_num = int(row.get("part_number", 0))
        if day_name in grid and part_num in grid[day_name]:
            grid[day_name][part_num].append(row)

    return [
        {
            "day": day,
            "parts": [
                {**part, "entries": grid[day][part["part"]]}
                for part in TIME_PARTS
            ],
        }
        for day in DAYS_OF_WEEK
    ]


def get_schedules(major="", year_level=""):
    ensure_schedules_table()
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        clauses = []
        params = []
        if major:
            clauses.append("s.major = %s")
            params.append(major)
        if year_level:
            clauses.append("s.year_level = %s")
            params.append(year_level)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        cursor.execute(f"""
            SELECT s.schedule_id, s.academic_year, s.start_date, s.end_date,
                   s.day_of_week, s.part_number, s.subject,
                   s.teacher_id, t.teacher_name, t.major AS teacher_major,
                   t.status AS teacher_status, s.major, s.year_level,
                   s.room, s.notes, s.created_by, s.created_at, s.updated_at
            FROM schedules s
            INNER JOIN teachers t ON t.teacher_id = s.teacher_id
            {where_sql}
            ORDER BY FIELD(s.day_of_week, 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'),
                     s.part_number ASC, s.major ASC, s.year_level ASC
        """, tuple(params))
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def get_schedule_by_id(schedule_id):
    ensure_schedules_table()
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT s.schedule_id, s.academic_year, s.start_date, s.end_date,
                   s.day_of_week, s.part_number, s.subject,
                   s.teacher_id, t.teacher_name, s.major, s.year_level,
                   s.room, s.notes
            FROM schedules s
            INNER JOIN teachers t ON t.teacher_id = s.teacher_id
            WHERE s.schedule_id = %s
        """, (schedule_id,))
        return cursor.fetchone()
    finally:
        cursor.close()
        connection.close()


def get_available_teachers():
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT teacher_id, teacher_name, major, teach_year, status
            FROM teachers
            ORDER BY FIELD(status, 'Teaching', 'Stopped'), teacher_name ASC, teacher_id ASC
        """)
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def save_schedule(
    academic_year, start_date, end_date, day_of_week, part_number,
    subject, teacher_id, major, year_level, room="", notes="",
    created_by="admin", schedule_id=None,
):
    ensure_schedules_table()
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT teacher_id, teacher_name FROM teachers WHERE teacher_id = %s",
            (teacher_id,),
        )
        teacher = cursor.fetchone()
        if not teacher:
            raise ValueError("Selected teacher does not exist.")

        # Prevent teacher double-booking in the same academic year, day & part
        if schedule_id:
            cursor.execute("""
                SELECT schedule_id, subject, major, year_level
                FROM schedules
                WHERE academic_year = %s AND day_of_week = %s AND part_number = %s
                  AND teacher_id = %s AND schedule_id <> %s
            """, (academic_year, day_of_week, part_number, teacher_id, schedule_id))
        else:
            cursor.execute("""
                SELECT schedule_id, subject, major, year_level
                FROM schedules
                WHERE academic_year = %s AND day_of_week = %s AND part_number = %s
                  AND teacher_id = %s
            """, (academic_year, day_of_week, part_number, teacher_id))
        teacher_conflict = cursor.fetchone()
        if teacher_conflict:
            raise ValueError(
                f"{teacher['teacher_name']} is already assigned to {day_of_week} "
                f"Part {part_number} ({teacher_conflict['major']} "
                f"{teacher_conflict['year_level']} — {teacher_conflict['subject']})."
            )

        # Prevent duplicate slot for same academic year, day, part, major & year_level
        if schedule_id:
            cursor.execute("""
                SELECT schedule_id, subject
                FROM schedules
                WHERE academic_year = %s AND day_of_week = %s AND part_number = %s
                  AND major = %s AND year_level = %s AND schedule_id <> %s
            """, (academic_year, day_of_week, part_number, major, year_level, schedule_id))
        else:
            cursor.execute("""
                SELECT schedule_id, subject
                FROM schedules
                WHERE academic_year = %s AND day_of_week = %s AND part_number = %s
                  AND major = %s AND year_level = %s
            """, (academic_year, day_of_week, part_number, major, year_level))
        slot_conflict = cursor.fetchone()
        if slot_conflict:
            raise ValueError(
                f"{major} ({year_level}) already has a class on {day_of_week} "
                f"Part {part_number}: {slot_conflict['subject']}."
            )

        clean_room = (room or "").strip() or None
        clean_notes = (notes or "").strip() or None

        if schedule_id:
            cursor.execute("""
                UPDATE schedules
                SET academic_year = %s, start_date = %s, end_date = %s,
                    day_of_week = %s, part_number = %s, subject = %s,
                    teacher_id = %s, major = %s, year_level = %s,
                    room = %s, notes = %s
                WHERE schedule_id = %s
            """, (
                academic_year, start_date, end_date, day_of_week, part_number,
                subject, teacher_id, major, year_level, clean_room, clean_notes,
                schedule_id,
            ))
            if cursor.rowcount == 0:
                cursor.execute(
                    "SELECT 1 FROM schedules WHERE schedule_id = %s",
                    (schedule_id,),
                )
                if not cursor.fetchone():
                    raise LookupError("That schedule entry no longer exists.")
            saved_id = schedule_id
        else:
            cursor.execute("""
                INSERT INTO schedules
                    (academic_year, start_date, end_date, day_of_week, part_number,
                     subject, teacher_id, major, year_level, room, notes, created_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                academic_year, start_date, end_date, day_of_week, part_number,
                subject, teacher_id, major, year_level, clean_room, clean_notes,
                created_by,
            ))
            saved_id = cursor.lastrowid

        connection.commit()
        return saved_id
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def delete_schedule_entry(schedule_id):
    ensure_schedules_table()
    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            "DELETE FROM schedules WHERE schedule_id = %s",
            (schedule_id,),
        )
        if cursor.rowcount == 0:
            raise LookupError("That schedule entry no longer exists.")
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()
