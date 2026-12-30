from io import BytesIO
import os
import unittest
from unittest.mock import patch

import app as portal


class ProfileFlowTests(unittest.TestCase):
    def setUp(self):
        portal.app.config.update(TESTING=True)
        self.client = portal.app.test_client()

    def _login_lumin(self):
        with self.client.session_transaction() as session:
            session["user_id"] = 2
            session["username"] = "lumin"
            session["is_admin"] = False
            session["profile_photo"] = None

    def test_profile_routes_require_login(self):
        self.assertEqual(self.client.get("/profile").status_code, 302)
        self.assertEqual(self.client.post("/profile/name").status_code, 302)
        self.assertEqual(self.client.post("/profile/email").status_code, 302)
        self.assertEqual(self.client.post("/profile/password").status_code, 302)
        self.assertEqual(self.client.post("/profile/photo").status_code, 302)

    def test_navbar_shows_profile_logo_and_lumin_without_logout(self):
        self._login_lumin()
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"nav-profile-link", response.data)
        self.assertIn(b"nav-profile-avatar", response.data)
        self.assertIn(b"lumin", response.data)
        self.assertIn(b'href="/profile"', response.data)
        # Ensure logout button is NOT in the navbar
        nav_html = response.data.split(b"</nav>", 1)[0]
        self.assertNotIn(b"Logout", nav_html)
        self.assertNotIn(b"Log out", nav_html)
        self.assertNotIn(b"/logout", nav_html)

    def test_profile_page_contains_all_sections_and_logout(self):
        self._login_lumin()
        with patch.object(
            portal, "get_user_by_id",
            return_value={
                "id": 2,
                "username": "lumin",
                "email": "lumin@gmail.com",
                "profile_photo": None,
            },
        ):
            response = self.client.get("/profile")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Change Profile Photo", response.data)
        self.assertIn(b"Change Account Name", response.data)
        self.assertIn(b"Change Email", response.data)
        self.assertIn(b'action="/profile/email"', response.data)
        self.assertIn(b"Current Password", response.data)
        self.assertIn(b"New Password", response.data)
        self.assertIn(b"Confirm Password", response.data)
        self.assertEqual(response.data.count(b'class="g-password-toggle"'), 3)
        self.assertIn(b"White Mode", response.data)
        self.assertIn(b"Dark Mode", response.data)
        self.assertIn(b"Log Out", response.data)
        self.assertIn(b"/logout", response.data)

    def test_update_name_and_password(self):
        self._login_lumin()
        with patch.object(
            portal, "update_user_profile_name", return_value="lumin_new"
        ) as name_mock:
            res = self.client.post("/profile/name", data={"username": "lumin_new"})
        self.assertEqual(res.status_code, 302)
        name_mock.assert_called_once_with(2, "lumin_new")
        with self.client.session_transaction() as session:
            self.assertEqual(session["username"], "lumin_new")

        with patch.object(
            portal, "update_user_email", return_value="new@example.test"
        ) as email_mock:
            res = self.client.post("/profile/email", data={"email": "new@example.test"})
        self.assertEqual(res.status_code, 302)
        email_mock.assert_called_once_with(2, "new@example.test")

        with patch.object(portal, "update_user_password") as pw_mock:
            res = self.client.post("/profile/password", data={
                "current_password": "oldpassword",
                "new_password": "newpassword123",
                "confirm_password": "newpassword123",
            })
        self.assertEqual(res.status_code, 302)
        pw_mock.assert_called_once_with(
            2, "oldpassword", "newpassword123", "newpassword123"
        )

    def test_upload_profile_photo_validates_and_saves_image(self):
        self._login_lumin()

        # Invalid extension rejected
        with patch.object(portal, "update_user_profile_photo") as photo_mock:
            bad = self.client.post(
                "/profile/photo",
                data={"profile_photo": (BytesIO(b"not an image"), "bad.txt")},
                content_type="multipart/form-data",
            )
        self.assertEqual(bad.status_code, 302)
        photo_mock.assert_not_called()

        # Spoofed magic bytes rejected
        with patch.object(portal, "update_user_profile_photo") as photo_mock:
            spoof = self.client.post(
                "/profile/photo",
                data={"profile_photo": (BytesIO(b"fake png bytes"), "fake.png")},
                content_type="multipart/form-data",
            )
        self.assertEqual(spoof.status_code, 302)
        photo_mock.assert_not_called()

        # Valid PNG header accepted
        valid_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
        saved_paths = []

        def fake_save(_uid, rel_path):
            saved_paths.append(rel_path)
            return None

        with patch.object(
            portal, "update_user_profile_photo", side_effect=fake_save
        ):
            ok = self.client.post(
                "/profile/photo",
                data={"profile_photo": (BytesIO(valid_png), "avatar.png")},
                content_type="multipart/form-data",
            )

        self.assertEqual(ok.status_code, 302)
        self.assertEqual(len(saved_paths), 1)
        rel_path = saved_paths[0]
        self.assertTrue(rel_path.startswith("uploads/profiles/"))
        abs_path = os.path.join(portal.app.static_folder, rel_path.replace("/", os.sep))
        self.assertTrue(os.path.isfile(abs_path))
        os.remove(abs_path)


if __name__ == "__main__":
    unittest.main()
