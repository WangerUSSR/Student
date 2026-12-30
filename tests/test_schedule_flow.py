from datetime import date
import unittest
from unittest.mock import patch

import app as portal


SAMPLE_TEACHERS = [
    {
        "teacher_id": "CS2003003",
        "teacher_name": "Daw Daw",
        "major": "CS",
        "teach_year": "Second Year",
        "status": "Teaching",
    },
    {
        "teacher_id": "SE201001",
        "teacher_name": "Daw mya",
        "major": "SE",
        "teach_year": "Fourth Year",
        "status": "Teaching",
    },
]

SAMPLE_SETTINGS = {
    "academic_year": "2026-2027",
    "start_date": date(2026, 12, 30),
    "end_date": date(2027, 12, 29),
    "updated_by": "admin",
}

SAMPLE_SCHEDULE = {
    "schedule_id": 1,
    "academic_year": "2026-2027",
    "start_date": date(2026, 12, 30),
    "end_date": date(2027, 12, 29),
    "day_of_week": "Wednesday",
    "part_number": 1,
    "subject": "Programming",
    "teacher_id": "CS2003003",
    "teacher_name": "Daw Daw",
    "teacher_major": "CS",
    "teacher_status": "Teaching",
    "major": "CS",
    "year_level": "First Year",
    "room": "F-1",
    "notes": None,
}


class ScheduleFlowTests(unittest.TestCase):
    def setUp(self):
        portal.app.config.update(TESTING=True)
        self.client = portal.app.test_client()
        pending_count = patch.object(
            portal, "get_pending_registration_count", return_value=0
        )
        pending_count.start()
        self.addCleanup(pending_count.stop)

    def _login_admin(self):
        with self.client.session_transaction() as session:
            session["user_id"] = "admin"
            session["username"] = "admin"
            session["is_admin"] = True

    def _login_user(self):
        with self.client.session_transaction() as session:
            session["user_id"] = 8
            session["username"] = "student"
            session["is_admin"] = False

    def test_admin_sidebar_uses_school_logo_and_has_schedule_link(self):
        self._login_admin()
        with patch.object(
            portal, "get_dashboard_counts",
            return_value={"users": 2, "students": 1, "teachers": 2, "pending": 0},
        ):
            response = self.client.get("/admin")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"images/school-logo.jpg", response.data)
        self.assertIn(b"admin-brand-logo", response.data)
        self.assertNotIn(b"admin-brand-mark", response.data)
        self.assertIn(b"/admin/schedule", response.data)

    def test_schedule_routes_enforce_authentication_and_admin_role(self):
        self.assertEqual(self.client.get("/schedule").status_code, 302)
        self.assertEqual(self.client.get("/admin/schedule").status_code, 302)
        self.assertEqual(self.client.post("/admin/schedule/dates").status_code, 302)
        self.assertEqual(self.client.post("/admin/schedule/dates/delete").status_code, 302)
        self.assertEqual(self.client.post("/admin/schedule/save").status_code, 302)
        self.assertEqual(self.client.post("/admin/schedule/1/delete").status_code, 302)

        self._login_user()
        res = self.client.get("/admin/schedule")
        self.assertEqual(res.status_code, 302)
        self.assertTrue(res.headers["Location"].endswith("/"))
        for url in (
            "/admin/schedule/dates",
            "/admin/schedule/save",
            "/admin/schedule/1/delete",
        ):
            res = self.client.post(url)
            self.assertEqual(res.status_code, 302)
            self.assertTrue(res.headers["Location"].endswith("/"))

    def test_admin_schedule_shows_date_setup_timetable_grid_and_no_calendar(self):
        self._login_admin()
        with patch.object(
            portal, "get_timetable_settings", return_value=SAMPLE_SETTINGS
        ), patch.object(
            portal, "get_schedules", return_value=[SAMPLE_SCHEDULE]
        ), patch.object(
            portal, "get_available_teachers", return_value=SAMPLE_TEACHERS
        ):
            response = self.client.get("/admin/schedule")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Date Setup", response.data)
        self.assertIn(b"2026-2027", response.data)
        self.assertIn(b"2026-12-30", response.data)
        self.assertIn(b"2027-12-29", response.data)
        self.assertIn(b"Monday", response.data)
        self.assertIn(b"Friday", response.data)
        self.assertIn(b"Part 1", response.data)
        self.assertIn(b"Part 4", response.data)
        self.assertIn(b"Programming", response.data)
        self.assertIn(b"Daw Daw", response.data)
        self.assertIn(b"F-1", response.data)
        # Ensure calendar was completely removed
        self.assertNotIn(b"calendar-grid", response.data)
        self.assertNotIn(b"calendar-weekdays", response.data)
        for yr in (b"First Year", b"Second Year", b"Third Year", b"Fourth Year", b"Fifth Year"):
            self.assertIn(yr, response.data)
        self.assertNotIn(b"timetable-inline-filter", response.data)

    def test_admin_can_save_date_setup_and_timetable_slot(self):
        self._login_admin()
        with patch.object(portal, "save_timetable_settings") as save_dates:
            res = self.client.post("/admin/schedule/dates", data={
                "academic_year": "2026-2027",
                "start_date": "2026-12-30",
                "end_date": "2027-12-29",
                "apply_to_existing": "1",
            })
        self.assertEqual(res.status_code, 302)
        save_dates.assert_called_once()

        # End date before start date is rejected
        with patch.object(portal, "save_timetable_settings") as save_dates:
            bad = self.client.post("/admin/schedule/dates", data={
                "academic_year": "2026-2027",
                "start_date": "2027-12-30",
                "end_date": "2026-12-29",
            })
        self.assertEqual(bad.status_code, 302)
        save_dates.assert_not_called()

        with patch.object(portal, "save_schedule", return_value=10) as save_mock, \
                patch.object(portal, "save_timetable_settings") as save_dates:
            res = self.client.post("/admin/schedule/save", data={
                "academic_year": "2026-2027",
                "start_date": "2026-12-30",
                "end_date": "2027-12-29",
                "day_of_week": "Tuesday",
                "part_number": "2",
                "teacher_id": "SE201001",
                "subject": "Software Testing",
                "major": "SE",
                "year_level": "Fourth Year",
                "room": "Room A-10",
                "notes": "Lab session",
            })
        self.assertEqual(res.status_code, 302)
        save_mock.assert_called_once()
        kwargs = save_mock.call_args.kwargs
        self.assertEqual(kwargs["day_of_week"], "Tuesday")
        self.assertEqual(kwargs["part_number"], 2)
        self.assertEqual(kwargs["academic_year"], "2026-2027")
        self.assertEqual(kwargs["start_date"], "2026-12-30")
        self.assertEqual(kwargs["end_date"], "2027-12-29")
        save_dates.assert_called_once()

        # Invalid day of week is rejected
        with patch.object(portal, "save_schedule") as save_mock:
            bad_day = self.client.post("/admin/schedule/save", data={
                "academic_year": "2026-2027",
                "start_date": "2026-12-30",
                "end_date": "2027-12-29",
                "day_of_week": "Sunday",
                "part_number": "2",
                "teacher_id": "SE201001",
                "subject": "Bad Day",
                "major": "SE",
                "year_level": "Fourth Year",
            })
        self.assertEqual(bad_day.status_code, 302)
        save_mock.assert_not_called()

        with patch.object(portal, "delete_schedule_entry") as del_mock:
            del_res = self.client.post("/admin/schedule/10/delete")
        self.assertEqual(del_res.status_code, 302)
        del_mock.assert_called_once_with(10)

        with patch.object(portal, "delete_timetable_settings") as del_dates:
            del_cal_res = self.client.post("/admin/schedule/dates/delete")
        self.assertEqual(del_cal_res.status_code, 302)
        del_dates.assert_called_once()

    def test_user_schedule_displays_timetable_format_without_calendar(self):
        self._login_user()
        with patch.object(
            portal, "get_timetable_settings", return_value=SAMPLE_SETTINGS
        ), patch.object(
            portal, "get_schedules", return_value=[SAMPLE_SCHEDULE]
        ):
            response = self.client.get("/schedule")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'href="/schedule"', response.data)
        self.assertIn(b"user-timetable-grid", response.data)
        self.assertIn(b"2026-2027", response.data)
        self.assertIn(b"2026-12-30", response.data)
        self.assertIn(b"2027-12-29", response.data)
        self.assertIn(b"Monday", response.data)
        self.assertIn(b"Wednesday", response.data)
        self.assertIn(b"Part 1", response.data)
        self.assertIn(b"Part 4", response.data)
        self.assertIn(b"Programming", response.data)
        self.assertIn(b"Daw Daw", response.data)
        self.assertNotIn(b"calendar-grid", response.data)
        self.assertNotIn(b"user-schedule-filter", response.data)
        self.assertNotIn(b"Apply Filter", response.data)
        for yr in (b"First Year", b"Second Year", b"Third Year", b"Fourth Year", b"Fifth Year"):
            self.assertIn(yr, response.data)
        self.assertNotIn(b"/admin/schedule/save", response.data)
        self.assertNotIn(b"/admin/schedule/1/delete", response.data)

    def test_user_view_pages_have_no_update_or_delete_buttons(self):
        self._login_user()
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
        teacher = {
            "teacher_id": "CS2003003",
            "teacher_name": "Daw Daw",
            "date_of_birth": None,
            "email": "daw@example.test",
            "phone": None,
            "major": "CS",
            "work_year": 2003,
            "teach_year": "First Year",
            "status": "Teaching",
        }
        with patch.object(portal, "get_student_records", return_value=[student]):
            students_page = self.client.get("/students")
        with patch.object(portal, "get_teacher_records", return_value=[teacher]):
            teachers_page = self.client.get("/teachers")

        for page in (students_page, teachers_page):
            self.assertEqual(page.status_code, 200)
            self.assertNotIn(b">Update<", page.data)
            self.assertNotIn(b">Delete<", page.data)
            self.assertNotIn(b"<th>Actions</th>", page.data)
            self.assertIn(b"Download Excel", page.data)


if __name__ == "__main__":
    unittest.main()
