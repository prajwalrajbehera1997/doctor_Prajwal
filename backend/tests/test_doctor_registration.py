import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.routes import auth, management, super_admin
from app.core.security import create_access_token, hash_password, verify_password
from app.database import Base, get_db
from app.models.models import (
    Clinic, Department, Doctor, DoctorRegistrationRequest, Patient, Role, User,
)


class DoctorRegistrationTests(unittest.TestCase):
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
            for name in ("Admin", "SuperAdmin", "Patient", "Doctor")
        }
        self.db.add_all(self.roles.values())
        self.db.flush()
        self.clinic = Clinic(name="Registration Clinic", status="Active")
        self.db.add(self.clinic)
        self.db.flush()
        self.department = Department(clinic_id=self.clinic.id, name="General Medicine")
        self.admin = User(
            role_id=self.roles["Admin"].id,
            clinic_id=self.clinic.id,
            email="admin@example.test",
            password_hash=hash_password("AdminPassword123"),
            full_name="Clinic Admin",
            is_active=True,
        )
        self.super_admin = User(
            role_id=self.roles["SuperAdmin"].id,
            email="super@example.test",
            password_hash=hash_password("SuperPassword123"),
            full_name="Super Admin",
            is_active=True,
        )
        self.db.add_all([self.department, self.admin, self.super_admin])
        self.db.commit()

        app = FastAPI()
        app.include_router(auth.router, prefix="/api")
        app.include_router(management.router, prefix="/api")
        app.include_router(super_admin.router, prefix="/api")

        def override_get_db():
            session = Session(self.engine)
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.db.close()
        self.engine.dispose()

    @staticmethod
    def _auth_header(user):
        token = create_access_token(str(user.id), user.role.name)
        return {"Authorization": f"Bearer {token}"}

    def test_doctor_self_registration_requires_admin_approval_before_login(self):
        payload = {
            "full_name": "Dr. Applicant",
            "email": "doctor@example.com",
            "password": "DoctorPassword123",
            "phone": "+15550001111",
            "country": "United States",
            "clinic_id": self.clinic.id,
            "registration_number": "DOC-REQ-1",
            "specialization": "Family medicine",
            "qualification": "MD",
            "city": "Springfield",
            "state": "Illinois",
        }
        response = self.client.post("/api/auth/register-doctor", json=payload)

        self.assertEqual(response.status_code, 201)
        request_id = response.json()["id"]
        request = self.db.get(DoctorRegistrationRequest, request_id)
        self.assertTrue(verify_password(payload["password"], request.password_hash))
        self.assertIsNone(self.db.scalar(select(User.id).where(User.email == payload["email"])))
        self.assertEqual(
            self.client.post(
                "/api/auth/login",
                json={"email": payload["email"], "password": payload["password"]},
            ).status_code,
            401,
        )

        approval = self.client.post(
            f"/api/doctor-registration-requests/{request_id}/approve",
            headers=self._auth_header(self.admin),
            json={"department_id": self.department.id},
        )
        self.assertEqual(approval.status_code, 200, approval.text)
        doctor = self.db.scalar(select(Doctor).where(Doctor.registration_number == "DOC-REQ-1"))
        user = self.db.get(User, doctor.user_id)
        self.assertEqual(user.role.name, "Doctor")
        self.assertTrue(verify_password(payload["password"], user.password_hash))
        stored_request = self.db.get(DoctorRegistrationRequest, request_id)
        self.db.refresh(stored_request)
        self.assertIsNone(stored_request.password_hash)
        self.assertEqual(
            self.client.post(
                "/api/auth/login",
                json={"email": payload["email"], "password": payload["password"]},
            ).status_code,
            200,
        )

    def test_super_admin_can_create_patient_but_cannot_browse_clinic_patient_records(self):
        response = self.client.post(
            f"/api/super-admin/clinics/{self.clinic.id}/patients",
            headers=self._auth_header(self.super_admin),
            json={
                "full_name": "Created Patient",
                "email": "patient@example.com",
                "password": "PatientPassword123",
                "phone": "+15550002222",
                "country": "United States",
            },
        )
        self.assertEqual(response.status_code, 201, response.text)
        patient = self.db.scalar(select(Patient).where(Patient.email == "patient@example.com"))
        self.assertEqual(patient.clinic_id, self.clinic.id)

        list_response = self.client.get(
            "/api/patients",
            headers=self._auth_header(self.super_admin),
        )
        self.assertEqual(list_response.status_code, 403)

    def test_super_admin_can_create_doctor_for_a_selected_clinic(self):
        response = self.client.post(
            f"/api/super-admin/clinics/{self.clinic.id}/doctors",
            headers=self._auth_header(self.super_admin),
            json={
                "full_name": "Dr. Created",
                "email": "created-doctor@example.com",
                "password": "DoctorPassword123",
                "phone": "+15550003333",
                "department_id": self.department.id,
                "registration_number": "DOC-SUPER-1",
                "city": "Springfield",
                "state": "Illinois",
                "country": "United States",
            },
        )
        self.assertEqual(response.status_code, 201, response.text)
        doctor = self.db.scalar(select(Doctor).where(
            Doctor.registration_number == "DOC-SUPER-1",
        ))
        self.assertEqual(doctor.clinic_id, self.clinic.id)


if __name__ == "__main__":
    unittest.main()
