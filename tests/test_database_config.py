import os
import unittest
from unittest.mock import patch

from database import get_connection


class DatabaseConfigTests(unittest.TestCase):
    def test_connection_uses_environment_settings(self):
        settings = {
            "DB_HOST": "mysql",
            "DB_PORT": "3307",
            "DB_USER": "student_app",
            "DB_PASSWORD": "database-password",
            "DB_NAME": "registrations",
        }
        with patch.dict(os.environ, settings, clear=True), patch(
            "database.mysql.connector.connect"
        ) as connect:
            get_connection()

        connect.assert_called_once_with(
            host="mysql",
            port=3307,
            user="student_app",
            password="database-password",
            database="registrations",
        )


if __name__ == "__main__":
    unittest.main()
