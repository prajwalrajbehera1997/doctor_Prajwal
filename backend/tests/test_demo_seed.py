import unittest

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password, verify_password
from app.database import Base
from app.models.models import Clinic, Doctor, Patient, Role, User
from seed_demo_accounts import add_demo_accounts, require_local_development_database


class DemoSeedTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.roles = {
            name: Role(name=name)
            for name in ("Admin", "SuperAdmin", "Receptionist", "Doctor", "Patient")
        }
        self.clinic = Clinic(name="Local Demo Clinic", status="Active")
        self.db.add_all([*self.roles.values(), self.clinic])
        self.db.flush()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_seed_creates_requested_roles_doctor_and_patient(self):
        credentials = add_demo_accounts(self.db, self.clinic)
        self.db.commit()

        self.assertEqual(len(credentials), 5)
        self.assertEqual(self.db.scalar(select(func.count()).select_from(Doctor)), 1)
        self.assertEqual(self.db.scalar(select(func.count()).select_from(Patient)), 1)
        expected_roles = {
            "admin@smartclinic.com": "Admin",
            "superadmin@smartclinic.com": "SuperAdmin",
            "reception@smartclinic.com": "Receptionist",
            "doctor@smartclinic.com": "Doctor",
            "prajwalrajbehera4446@gmail.com": "Patient",
        }
        for role, email, account_id, password in credentials:
            account = self.db.scalar(select(User).where(User.email == email))
            self.assertTrue(account.is_active)
            self.assertEqual(account.id, account_id)
            self.assertEqual(account.role.name, expected_roles[email])
            self.assertEqual(role, expected_roles[email])
            self.assertIsNotNone(password)
            self.assertNotEqual(account.password_hash, password)
            self.assertTrue(verify_password(password, account.password_hash))

    def test_existing_super_admin_password_is_preserved(self):
        existing_password_hash = hash_password("ExistingPassword123!")
        self.db.add(User(
            role_id=self.roles["SuperAdmin"].id,
            email="superadmin@smartclinic.com",
            password_hash=existing_password_hash,
            full_name="Existing Super Admin",
            is_active=True,
        ))
        self.db.flush()

        credentials = add_demo_accounts(self.db, self.clinic)
        self.db.commit()

        existing = self.db.scalar(select(User).where(
            User.email == "superadmin@smartclinic.com",
        ))
        super_admin_password = next(
            password for role, email, _, password in credentials
            if role == "SuperAdmin" and email == existing.email
        )
        self.assertIsNone(super_admin_password)
        self.assertEqual(existing.password_hash, existing_password_hash)

    def test_seed_refuses_non_local_databases_and_debug_off(self):
        with self.assertRaises(RuntimeError):
            require_local_development_database(
                "mysql+pymysql://user:password@db.example/clinic",
                True,
            )
        with self.assertRaises(RuntimeError):
            require_local_development_database(
                "mysql+pymysql://user:password@localhost/clinic",
                False,
            )


if __name__ == "__main__":
    unittest.main()
