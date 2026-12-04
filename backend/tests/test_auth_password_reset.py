import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.routes import auth
from app.database import Base
from app.models.models import Role, User
from app.schemas.schemas import ForgotPasswordRequest, ResetPasswordRequest


class ForgotPasswordTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        role = Role(name="Patient")
        self.db.add(role)
        self.db.flush()
        self.db.add(User(
            role_id=role.id,
            email="patient@example.com",
            password_hash="old-hash",
            full_name="Test Patient",
        ))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_debug_password_reset_returns_token_instead_of_sending_email(self):
        with (
            patch.object(auth.settings, "debug", True),
            patch.object(auth.settings, "smtp_host", "smtp.example.test"),
            patch.object(auth.settings, "email_from", "clinic@example.test"),
            patch.object(auth.settings, "smtp_username", "smtp-user"),
            patch.object(auth.settings, "smtp_password", "smtp-password"),
            patch.object(auth, "_send_reset_email") as send_reset_email,
        ):
            response = auth.forgot_password(
                ForgotPasswordRequest(email="patient@example.com"),
                self.db,
            )

        self.assertIn("development_reset_token", response)
        self.assertEqual(send_reset_email.call_count, 0)

        reset_response = auth.reset_password(
            ResetPasswordRequest(
                token=response["development_reset_token"],
                new_password="NewPassword123",
            ),
            self.db,
        )
        self.assertEqual(reset_response["message"], "Password reset successfully. You can now sign in.")


if __name__ == "__main__":
    unittest.main()
