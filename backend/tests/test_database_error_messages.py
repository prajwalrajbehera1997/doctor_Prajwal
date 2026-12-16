import unittest
from unittest.mock import patch

from sqlalchemy.exc import OperationalError, ProgrammingError

from app.main import _database_error_detail


class DatabaseErrorMessageTests(unittest.TestCase):
    def test_missing_table_error_points_to_existing_database_migration(self):
        error = ProgrammingError(
            "SELECT * FROM clinics",
            {},
            Exception(1146, "Table does not exist"),
        )
        with patch("app.main.settings.database_url", "mysql+pymysql://configured"):
            detail = _database_error_detail(error)

        self.assertIn("database is reachable", detail)
        self.assertIn("2026_12_04_add_super_admin_clinic_management.sql", detail)
        self.assertIn("2026_12_07_add_subscription_payment_ledgers.sql", detail)
        self.assertIn("Do not import the fresh-install schema", detail)

    def test_access_denied_error_identifies_credentials(self):
        error = OperationalError("connect", {}, Exception(1045, "Access denied"))
        with patch("app.main.settings.database_url", "mysql+pymysql://configured"):
            detail = _database_error_detail(error)

        self.assertIn("rejected the configured credentials", detail)

    def test_missing_column_error_points_to_pending_migrations(self):
        error = OperationalError("SELECT whatsapp_opt_in FROM users", {}, Exception(1054, "Unknown column"))
        with patch("app.main.settings.database_url", "mysql+pymysql://configured"):
            detail = _database_error_detail(error)

        self.assertIn("database is reachable", detail)
        self.assertIn("2026_12_10_add_appointment_automations.sql", detail)


if __name__ == "__main__":
    unittest.main()
