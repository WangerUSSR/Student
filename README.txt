STUDENT AND TEACHER REGISTRATION (Flask + MySQL)

1. Extract this folder.
2. Open schema.sql in MySQL Workbench and execute it.
3. Open a terminal in this project folder.
4. Create and activate a virtual environment (optional but recommended):
   py -m venv .venv
   .venv\Scripts\Activate.ps1
5. Install packages:
   pip install -r requirements.txt
6. Start the app:
   python app.py
7. Open http://127.0.0.1:5000

TABLE NAMES:
- Student table: student (singular)
- Teacher table: teachers (plural)

STUDENT STATUS:
- Still Learning
- Graduated
- Change Major

TEACHER STATUS:
- Teaching
- Stopped

TEACHER DETAILS:
- Date of birth is optional.
- Work year is the calendar year used in the teacher ID.
- Teach year is selected from First Year through Fifth Year.
- New teacher IDs use `CST` + work year + a two-digit-minimum sequence, e.g.
  `CST201612`. The sequence starts at 01 for each work year.

STUDENT ID:
Stored in `stuno` as MAJOR + YEAR + 3-digit sequence, e.g. CS2026001.
The sequence restarts for each major/year combination.

TEACHER ID:
Existing integer IDs are retained as text during migration. New teachers use
the format above; changing an existing teacher's work year regenerates its ID.

IMPORTANT:
This starter project supports registration, viewing, updating, and deleting
records. Select Update from a records table to load the selected row into the
registration form; saving returns to the table with the updated row highlighted.
For the existing `teachers` table, run this migration once in MySQL Workbench.
It preserves existing integer IDs as text and leaves existing work years NULL.
The old `year` values are preserved under the new `teach_year` column.
If you already ran the earlier migration that added `date_of_birth` and changed
`year` to `VARCHAR(20)`, run the first statement. Otherwise, run the second:

    ALTER TABLE teachers
        MODIFY COLUMN teacher_id VARCHAR(20) NOT NULL,
        ADD COLUMN work_year INT NULL,
        CHANGE COLUMN year teach_year VARCHAR(20) NULL;

    ALTER TABLE teachers
        MODIFY COLUMN teacher_id VARCHAR(20) NOT NULL,
        ADD COLUMN date_of_birth DATE NULL,
        ADD COLUMN work_year INT NULL,
        CHANGE COLUMN year teach_year VARCHAR(20) NULL;

The app is for local development; do not deploy with debug=True. Back up
existing database data before changing table structures.
