import unittest
from io import BytesIO
from unittest.mock import patch

import app as portal
from openpyxl import load_workbook
from registration import generate_teacher_id


class AdminFlowTests(unittest.TestCase):
    def setUp(self):
        portal.app.config.update(TESTING=True)
        self.client = portal.app.test_client()
        pending_count = patch.object(
            portal, "get_pending_registration_count", return_value=0
        )
        pending_count.start()
        self.addCleanup(pending_count.stop)
        login_lockout = patch.object(
            portal, "get_login_lockout_remaining", return_value=0
        )
        login_lockout.start()
        self.addCleanup(login_lockout.stop)
        clear_login_failures = patch.object(portal, "clear_login_failures")
        clear_login_failures.start()
        self.addCleanup(clear_login_failures.stop)
        record_failed_login = patch.object(
            portal, "record_failed_login", return_value=0
        )
        record_failed_login.start()
        self.addCleanup(record_failed_login.stop)

    def test_admin_login_opens_admin_dashboard(self):
        login_page = self.client.get("/login")
        self.assertIn(b"<style>", login_page.data)
        self.assertIn(b".auth-card", login_page.data)
        self.assertNotIn(b"auth.css", login_page.data)
        self.assertIn(
            b'id="account-entry" type="text" name="account_entry" autocomplete="off"',
            login_page.data,
        )
        self.assertIn(
            b'id="passphrase-entry" type="password" name="passphrase_entry" autocomplete="new-password"',
            login_page.data,
        )
        login_panel = login_page.data.split(b'id="login-panel"', 1)[1]
        login_panel = login_panel.split(b'id="signup-panel"', 1)[0]
        self.assertNotIn(b"placeholder=", login_panel)

        with patch("auth.ADMIN_PASSWORD", "admin123"), patch.object(
            portal, "get_dashboard_counts",
            return_value={
                "users": 3,
                "students": 4,
                "teachers": 2,
                "pending": 1,
            },
        ):
            response = self.client.post(
                "/login",
                data={"identifier": "admin", "password": "admin123"},
                follow_redirects=True,
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Welcome back, admin", response.data)
        self.assertIn(b"Awaiting review", response.data)
        self.assertIn(b"Pending registrations", response.data)
        self.assertGreaterEqual(response.data.count(b"<svg"), 4)

    def test_login_lockout_after_fifth_failed_attempt(self):
        with patch.object(portal, "get_login_lockout_remaining", return_value=0), \
                patch.object(portal, "record_failed_login", side_effect=[0, 0, 0, 0, 180]) as record_failure, \
                patch.object(portal, "authenticate_user", return_value=None):
            responses = [
                self.client.post(
                    "/login",
                    data={"identifier": "wrong-user", "password": "wrong-pass"},
                    follow_redirects=True,
                )
                for _ in range(5)
            ]

        self.assertEqual(record_failure.call_count, 5)
        self.assertIn(b"Try again in 3 minute(s)", responses[-1].data)
        self.assertIn(b'id="account-entry"', responses[-1].data)
        self.assertRegex(
            responses[-1].data,
            rb'id="account-entry"[^>]*disabled',
        )
        self.assertRegex(
            responses[-1].data,
            rb'<button class="submit-btn" type="submit" disabled',
        )

        with patch.object(portal, "get_login_lockout_remaining", return_value=100), \
                patch.object(portal, "authenticate_user") as authenticate:
            blocked = self.client.post(
                "/login",
                data={"identifier": "wrong-user", "password": "anything"},
                follow_redirects=True,
            )

        authenticate.assert_not_called()
        self.assertIn(b"Try again in 2 minute(s)", blocked.data)

    def test_successful_login_clears_failed_attempts(self):
        with patch.object(
            portal, "authenticate_user",
            return_value={"id": 8, "username": "student"},
        ), patch.object(portal, "get_login_lockout_remaining", return_value=0), \
                patch.object(portal, "clear_login_failures") as clear_failures:
            response = self.client.post(
                "/login",
                data={"identifier": "student", "password": "user-pass"},
            )

        self.assertEqual(response.status_code, 302)
        clear_failures.assert_called_once_with("student")

    def test_teacher_id_uses_three_digit_student_style_sequence(self):
        class SequenceCursor:
            def __init__(self):
                self.results = [(8,), (12,), (13,)]

            def execute(self, *_args):
                pass

            def fetchone(self):
                return self.results.pop(0)

        teacher_id = generate_teacher_id("CS", 2026, SequenceCursor())
        self.assertEqual(teacher_id, "CS2026013")

    def test_teacher_registration_explains_automatic_student_style_ids(self):
        with self.client.session_transaction() as session:
            session["user_id"] = 8
            session["username"] = "student"
            session["is_admin"] = False

        response = self.client.get("/register?type=teacher")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"assigned automatically", response.data)
        self.assertIn(b"CS2026001, CS2026002", response.data)

    def test_regular_user_goes_to_home_and_cannot_open_admin(self):
        with patch.object(
            portal, "authenticate_user",
            return_value={"id": 8, "username": "student"},
        ):
            response = self.client.post(
                "/login",
                data={"identifier": "student", "password": "user-pass"},
                follow_redirects=True,
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Welcome to Campus", response.data)
        denied = self.client.get("/admin")
        self.assertEqual(denied.status_code, 302)
        self.assertTrue(denied.headers["Location"].endswith("/"))

    def test_direct_urls_require_login_or_admin_access(self):
        member_pages = [
            "/",
            "/register",
            "/students",
            "/students/export",
            "/teachers",
            "/teachers/export",
        ]
        admin_pages = [
            "/admin",
            "/admin/pending",
            "/admin/students",
            "/admin/students/export",
            "/admin/teachers",
            "/admin/teachers/export",
        ]

        for path in member_pages + admin_pages:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.headers["Location"].endswith("/login"))

        delete_response = self.client.post("/students/CS2026001/delete")
        self.assertEqual(delete_response.status_code, 302)
        self.assertTrue(delete_response.headers["Location"].endswith("/login"))
        for path in (
            "/admin/pending/1/approve",
            "/admin/pending/1/reject",
        ):
            with self.subTest(path=path):
                response = self.client.post(path)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.headers["Location"].endswith("/login"))

        with self.client.session_transaction() as session:
            session["user_id"] = 8
            session["username"] = "student"
            session["is_admin"] = False

        for path in admin_pages:
            with self.subTest(regular_user_path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.headers["Location"].endswith("/"))
        for path in (
            "/admin/pending/1/approve",
            "/admin/pending/1/reject",
        ):
            with self.subTest(regular_user_action=path):
                response = self.client.post(path)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.headers["Location"].endswith("/"))

    def test_new_student_registration_is_queued_for_approval(self):
        with self.client.session_transaction() as session:
            session["user_id"] = 8
            session["username"] = "student"
            session["is_admin"] = False

        with patch.object(portal, "save_pending_registration") as save_pending:
            response = self.client.post("/register", data={
                "person_type": "student",
                "name": "Alex Student",
                "major": "CS",
                "year": "2026",
                "status": "Still Learning",
            })

        self.assertEqual(response.status_code, 302)
        self.assertIn("/register?type=student", response.headers["Location"])
        self.assertEqual(save_pending.call_args.args[0], "student")
        self.assertEqual(save_pending.call_args.args[1]["student_year"], 2026)
        self.assertEqual(save_pending.call_args.args[2], "student")

    def test_admin_can_review_and_accept_pending_registration(self):
        with self.client.session_transaction() as session:
            session["user_id"] = "admin"
            session["username"] = "admin"
            session["is_admin"] = True

        pending = {
            "pending_id": 12,
            "person_type": "teacher",
            "name": "Taylor Teacher",
            "date_of_birth": None,
            "email": "taylor@example.test",
            "phone": None,
            "major": "IT",
            "student_year": None,
            "work_year": 2024,
            "teach_year": "First Year",
            "status": "Teaching",
            "submitted_by": "member",
            "created_at": "2026-12-18",
        }
        pending_student = {
            **pending,
            "pending_id": 13,
            "person_type": "student",
            "name": "Alex Student",
            "email": "alex@example.test",
            "major": "CS",
            "student_year": 2026,
            "work_year": None,
            "teach_year": None,
            "status": "Still Learning",
        }
        with patch.object(
            portal, "get_pending_registrations",
            return_value=[pending, pending_student],
        ):
            page = self.client.get("/admin/pending")

        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Taylor Teacher", page.data)
        self.assertIn(b"Student registrations", page.data)
        self.assertIn(b"Teacher registrations", page.data)
        self.assertIn(b"Alex Student", page.data)
        self.assertIn(b'role="tablist"', page.data)
        self.assertIn(b'id="teacher-pending-panel" role="tabpanel"', page.data)
        self.assertIn(b"Student year", page.data)
        self.assertIn(b"Teaching year", page.data)
        self.assertIn(b'data-pending-search="student-pending-panel"', page.data)
        self.assertIn(b'data-pending-search="teacher-pending-panel"', page.data)
        self.assertIn(b"Accept", page.data)

        with patch.object(
            portal, "approve_pending_registration",
            return_value=("teacher", "IT2024001"),
        ) as approve:
            response = self.client.post("/admin/pending/12/approve?tab=teacher")

        approve.assert_called_once_with(12)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith(
            "/admin/pending?tab=teacher"
        ))

    def test_sidebar_shows_pending_count_and_hides_zero(self):
        with self.client.session_transaction() as session:
            session["user_id"] = "admin"
            session["username"] = "admin"
            session["is_admin"] = True

        with patch.object(portal, "get_pending_registration_count", return_value=7), \
                patch.object(portal, "get_pending_registrations", return_value=[]):
            page = self.client.get("/admin/pending")
        self.assertIn(
            b'<span class="sidebar-badge" aria-label="7 pending registrations">7</span>',
            page.data,
        )

        with patch.object(portal, "get_pending_registration_count", return_value=0), \
                patch.object(portal, "get_pending_registrations", return_value=[]):
            empty_page = self.client.get("/admin/pending")
        self.assertNotIn(b"sidebar-badge", empty_page.data)

    def test_admin_directory_has_actions_and_downloads_excel(self):
        with self.client.session_transaction() as session:
            session["user_id"] = "admin"
            session["username"] = "admin"
            session["is_admin"] = True

        student = {
            "student_id": "CS2026001",
            "student_name": "=2+2",
            "date_of_birth": None,
            "email": "alex@example.test",
            "phone": None,
            "major": "CS",
            "year": 2026,
            "status": "Still Learning",
        }
        with patch.object(portal, "get_student_records", return_value=[student]):
            page = self.client.get("/admin/students")
            download = self.client.get("/admin/students/export")

        self.assertIn(b"Update", page.data)
        self.assertIn(b"Delete", page.data)
        self.assertIn(b"Download Excel", page.data)
        self.assertNotIn(b"nav-icon", page.data)
        self.assertEqual(download.status_code, 200)
        self.assertIn("student_records.xlsx", download.headers["Content-Disposition"])

        workbook = load_workbook(BytesIO(download.data), data_only=False)
        sheet = workbook["Student Records"]
        self.assertEqual(sheet["A1"].value, "Student ID")
        self.assertEqual(sheet["B2"].value, "=2+2")
        self.assertEqual(sheet["B2"].data_type, "s")

    def test_user_view_downloads_filtered_records_as_excel(self):
        with self.client.session_transaction() as session:
            session["user_id"] = 8
            session["username"] = "student"
            session["is_admin"] = False

        with patch.object(portal, "get_teacher_records", return_value=[{
            "teacher_id": "IT2024001",
            "teacher_name": "Taylor Teacher",
            "date_of_birth": None,
            "email": "taylor@example.test",
            "phone": None,
            "major": "IT",
            "work_year": 2024,
            "teach_year": "First Year",
            "status": "Teaching",
        }]) as get_records:
            page = self.client.get("/teachers?q=Taylor")
            download = self.client.get("/teachers/export?q=Taylor")

        self.assertIn(b"Download Excel", page.data)
        get_records.assert_any_call("", "Taylor")
        get_records.assert_any_call(search_query="Taylor")
        workbook = load_workbook(BytesIO(download.data), data_only=True)
        self.assertEqual(workbook["Teacher Records"]["B2"].value, "Taylor Teacher")

    def test_admin_teacher_and_user_student_views_have_excel_downloads(self):
        teacher = {
            "teacher_id": "IT2024001",
            "teacher_name": "Taylor Teacher",
            "date_of_birth": None,
            "email": "taylor@example.test",
            "phone": None,
            "major": "IT",
            "work_year": 2024,
            "teach_year": "First Year",
            "status": "Teaching",
        }
        with self.client.session_transaction() as session:
            session["user_id"] = "admin"
            session["username"] = "admin"
            session["is_admin"] = True
        with patch.object(portal, "get_teacher_records", return_value=[teacher]):
            admin_page = self.client.get("/admin/teachers")
            admin_download = self.client.get("/admin/teachers/export")

        self.assertIn(b"Update", admin_page.data)
        self.assertIn(b"Delete", admin_page.data)
        admin_workbook = load_workbook(BytesIO(admin_download.data), data_only=True)
        self.assertEqual(
            admin_workbook["Teacher Records"]["B2"].value,
            "Taylor Teacher",
        )

        student = {
            "student_id": "CS2026001",
            "student_name": "Alex Student",
            "date_of_birth": None,
            "email": "alex@example.test",
            "phone": None,
            "major": "CS",
            "year": 2026,
            "status": "Still Learning",
        }
        with self.client.session_transaction() as session:
            session["user_id"] = 8
            session["username"] = "student"
            session["is_admin"] = False
        with patch.object(portal, "get_student_records", return_value=[student]):
            user_page = self.client.get("/students")
            user_download = self.client.get("/students/export")

        self.assertIn(b"Download Excel", user_page.data)
        user_workbook = load_workbook(BytesIO(user_download.data), data_only=True)
        self.assertEqual(
            user_workbook["Student Records"]["B2"].value,
            "Alex Student",
        )

    def test_admin_edit_and_delete_return_to_the_admin_directory(self):
        with self.client.session_transaction() as session:
            session["user_id"] = "admin"
            session["username"] = "admin"
            session["is_admin"] = True

        with patch.object(portal, "load_edit_record", return_value={
            "student_id": "CS2026001",
            "student_name": "Alex Student",
            "date_of_birth": None,
            "email": "alex@example.test",
            "phone": None,
            "major": "CS",
            "year": 2026,
            "status": "Still Learning",
        }):
            edit_page = self.client.get(
                "/register?edit_type=student&edit_id=CS2026001"
            )
        self.assertEqual(edit_page.status_code, 200)
        self.assertIn(b"Update Student", edit_page.data)

        class FakeCursor:
            def close(self):
                pass

        class FakeConnection:
            def cursor(self):
                return FakeCursor()

            def close(self):
                pass

        with patch.object(portal, "get_connection", return_value=FakeConnection()), \
                patch.object(portal, "update_student", return_value="CS2026001"):
            updated = self.client.post("/register", data={
                "person_type": "student",
                "edit_id": "CS2026001",
                "record_id": "CS2026001",
                "name": "Alex Student",
                "major": "CS",
                "year": "2026",
                "status": "Still Learning",
            })

        self.assertEqual(updated.status_code, 302)
        self.assertTrue(updated.headers["Location"].endswith(
            "/admin/students?updated=CS2026001"
        ))

        with patch.object(portal, "delete_student_record") as delete_record:
            deleted = self.client.post("/students/CS2026001/delete")
        delete_record.assert_called_once_with("CS2026001")
        self.assertTrue(deleted.headers["Location"].endswith("/admin/students"))


if __name__ == "__main__":
    unittest.main()
