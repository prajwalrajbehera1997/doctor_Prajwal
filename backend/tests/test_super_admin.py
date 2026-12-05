import unittest
from datetime import date, datetime, time
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.routes import auth, management, super_admin
from app.core.security import create_access_token, hash_password
from app.database import Base, get_db
from app.models.models import (
    Appointment, AppointmentStatusHistory, AuditLog, Clinic, ClinicRegistrationRequest,
    ClinicSubscription, Consultation, Department, Doctor, DoctorBlockedDate, DoctorBreak,
    DoctorSchedule, Notification, PasswordResetToken, Patient, PatientMedicalHistory,
    Prescription, PrescriptionItem, Role, User,
)
from app.schemas.schemas import (
    ClinicCreate, ClinicRegistrationRequestCreate, LoginRequest, ResetPasswordRequest,
)


class SuperAdminTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.super_role = Role(name="SuperAdmin")
        self.admin_role = Role(name="Admin")
        self.db.add_all([self.super_role, self.admin_role])
        self.db.flush()
        self.clinic = Clinic(
            name="Existing Clinic",
            clinic_type="Clinic",
            status="Active",
        )
        self.db.add(self.clinic)
        self.db.flush()
        self.super_admin = User(
            role_id=self.super_role.id,
            email="platform@example.test",
            password_hash=hash_password("PlatformPassword123"),
            full_name="Platform Admin",
            is_active=True,
        )
        self.clinic_admin = User(
            role_id=self.admin_role.id,
            clinic_id=self.clinic.id,
            email="clinic@example.test",
            password_hash=hash_password("ClinicPassword123"),
            full_name="Clinic Admin",
            is_active=True,
        )
        self.db.add_all([self.super_admin, self.clinic_admin])
        self.db.commit()

        app = FastAPI()
        app.include_router(super_admin.router, prefix="/api")
        app.include_router(super_admin.public_router, prefix="/api")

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

    def _auth_header(self, user):
        token = create_access_token(str(user.id), user.role.name)
        return {"Authorization": f"Bearer {token}"}

    def test_clinic_admin_is_denied_from_super_admin_routes(self):
        response = self.client.get(
            "/api/super-admin/dashboard",
            headers=self._auth_header(self.clinic_admin),
        )
        self.assertEqual(response.status_code, 403)

    def test_super_admin_dashboard_reads_database_and_protects_clinic_routes(self):
        response = self.client.get(
            "/api/super-admin/dashboard",
            headers=self._auth_header(self.super_admin),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["totals"]["clinics"], 1)
        self.assertEqual(response.json()["totals"]["clinic_administrators"], 1)

        clinic_admin_response = self.client.get(
            "/api/super-admin/clinic-administrators",
            headers=self._auth_header(self.clinic_admin),
        )
        self.assertEqual(clinic_admin_response.status_code, 403)

    def test_platform_statistics_aggregate_without_exposing_patient_records(self):
        patient_role = Role(name="Patient")
        doctor_role = Role(name="Doctor")
        self.db.add_all([patient_role, doctor_role])
        self.db.flush()
        patient_user = User(
            role_id=patient_role.id,
            clinic_id=self.clinic.id,
            email="patient@example.com",
            password_hash="test",
            full_name="Private Patient Name",
        )
        doctor_user = User(
            role_id=doctor_role.id,
            clinic_id=self.clinic.id,
            email="doctor@example.com",
            password_hash="test",
            full_name="Clinic Doctor",
        )
        self.db.add_all([patient_user, doctor_user])
        self.db.flush()
        department = Department(clinic_id=self.clinic.id, name="General Medicine")
        self.db.add(department)
        self.db.flush()
        patient = Patient(
            clinic_id=self.clinic.id,
            patient_code="PAT-TEST-1",
            user_id=patient_user.id,
            full_name=patient_user.full_name,
            phone="+15550001111",
        )
        doctor = Doctor(
            clinic_id=self.clinic.id,
            user_id=doctor_user.id,
            department_id=department.id,
            registration_number="DOC-TEST-1",
        )
        self.db.add_all([patient, doctor])
        self.db.flush()
        self.db.add(Appointment(
            clinic_id=self.clinic.id,
            booking_id="APT-TEST-1",
            patient_id=patient.id,
            doctor_id=doctor.id,
            department_id=department.id,
            appointment_date=date.today(),
            appointment_time=time(12, 0),
            appointment_type="Consultation",
            consultation_mode="Online",
        ))
        self.db.commit()

        response = self.client.get(
            "/api/super-admin/dashboard",
            headers=self._auth_header(self.super_admin),
        )
        self.assertEqual(response.status_code, 200)
        totals = response.json()["totals"]
        self.assertEqual(totals["doctors"], 1)
        self.assertEqual(totals["patients"], 1)
        self.assertEqual(totals["appointments"], 1)
        self.assertNotIn("patient_name", response.json()["clinic_stats"][0])
        self.assertNotIn("medical_history", response.json()["clinic_stats"][0])

    def test_clinic_admin_patient_list_is_scoped_to_its_clinic(self):
        other_clinic = Clinic(
            name="Other Clinic",
            clinic_type="Hospital",
            status="Active",
        )
        self.db.add(other_clinic)
        self.db.flush()
        own_patient = Patient(
            clinic_id=self.clinic.id,
            patient_code="PAT-OWN-1",
            full_name="Clinic Patient",
            phone="+15550001111",
        )
        other_patient = Patient(
            clinic_id=other_clinic.id,
            patient_code="PAT-OTHER-1",
            full_name="Other Patient",
            phone="+15550002222",
        )
        self.db.add_all([own_patient, other_patient])
        self.db.flush()

        patients = management.list_patients(self.db, self.clinic_admin)

        self.assertEqual(patients, [own_patient])

    def test_public_clinic_registration_creates_user_and_allows_login_after_approval(self):
        payload = ClinicRegistrationRequestCreate(
            name="Applicant Clinic",
            clinic_type="Clinic",
            email="contact@applicant.com",
            phone="+15550003333",
            address="200 Main Street",
            city="Springfield",
            state="State",
            country="Country",
            registration_number="REG-REQUEST-1",
            administrator_name="Applicant Admin",
            administrator_email="applicant-admin@example.com",
            administrator_phone="+15550004444",
            password="PrivateClinicPassword123",
        )
        number_response = self.client.get(
            "/api/public/clinics/next-registration-number",
            params={"clinic_type": "Clinic"},
        )
        self.assertEqual(number_response.status_code, 200)
        self.assertEqual(number_response.json()["registration_number"], "REGD-C-1001")
        response = self.client.post(
            "/api/public/clinic-registration",
            json=payload.model_dump(mode="json"),
        )
        self.assertEqual(response.status_code, 201)
        result = response.json()
        self.assertEqual(result["status"], "Pending")
        self.assertEqual(result["registration_number"], "REGD-C-1001")
        self.assertIsNone(self.db.scalar(select(Clinic).where(Clinic.name == "Applicant Clinic")))
        admin = self.db.scalar(select(User).where(User.email == "applicant-admin@example.com"))
        self.assertIsNotNone(admin)
        self.assertFalse(admin.is_active)
        self.assertFalse(admin.activation_pending)
        self.assertIsNone(admin.clinic_id)
        self.assertEqual(self.db.scalar(select(func.count()).select_from(User)), 3)
        with self.assertRaises(Exception) as pending_login:
            auth.login(
                LoginRequest(email="applicant-admin@example.com", password="PrivateClinicPassword123"),
                self.db,
            )
        self.assertEqual(pending_login.exception.status_code, 403)

        request = self.db.scalar(select(ClinicRegistrationRequest).where(
            ClinicRegistrationRequest.administrator_email == "applicant-admin@example.com",
        ))
        approved = self.client.post(
            f"/api/super-admin/clinic-requests/{request.id}/approve",
            headers=self._auth_header(self.super_admin),
        )
        self.assertEqual(approved.status_code, 200)
        self.assertTrue(approved.json()["login_ready"])
        self.db.expire_all()
        clinic = self.db.scalar(select(Clinic).where(Clinic.name == "Applicant Clinic"))
        self.assertEqual(clinic.status, "Active")
        self.assertEqual(clinic.registration_number, "REGD-C-1001")
        self.db.refresh(admin)
        self.assertTrue(admin.is_active)
        self.assertEqual(admin.clinic_id, clinic.id)
        login = auth.login(
            LoginRequest(email="applicant-admin@example.com", password="PrivateClinicPassword123"),
            self.db,
        )
        self.assertEqual(login.role, "Admin")
        self.assertEqual(login.clinic_id, clinic.id)

    def test_created_clinic_admin_is_activated_only_after_password_setup(self):
        payload = ClinicCreate(
            name="New Clinic",
            clinic_type="Clinic",
            email="contact@newclinic.example",
            phone="+15550001111",
            address="100 Main Street",
            city="Springfield",
            state="State",
            country="Country",
            registration_number="REG-NEW-1",
            administrator_name="New Administrator",
            administrator_email="new-admin@example.com",
            administrator_phone="+15550002222",
        )
        with patch.object(super_admin.settings, "debug", True):
            result = super_admin.create_clinic(payload, self.db, self.super_admin)

        self.assertEqual(result["clinic"]["registration_number"], "REGD-C-1001")
        self.assertIn("development_activation_token", result)
        account = self.db.scalar(select(User).where(User.email == "new-admin@example.com"))
        self.assertFalse(account.is_active)
        self.assertTrue(account.activation_pending)
        self.assertIsNotNone(self.db.scalar(select(ClinicSubscription).where(
            ClinicSubscription.clinic_id == account.clinic_id,
        )))

        response = auth.reset_password(
            ResetPasswordRequest(
                token=result["development_activation_token"],
                new_password="ActivatedPassword123",
            ),
            self.db,
        )
        self.assertIn("sign in", response["message"])
        self.db.refresh(account)
        self.assertTrue(account.is_active)
        self.assertFalse(account.activation_pending)

    def test_clinic_registration_number_cannot_be_changed(self):
        self.clinic.registration_number = "REGD-C-1001"
        self.db.commit()
        response = self.client.patch(
            f"/api/super-admin/clinics/{self.clinic.id}",
            headers=self._auth_header(self.super_admin),
            json={"registration_number": "REGD-C-9000"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["registration_number"], "REGD-C-1001")

    def test_deleting_clinic_removes_linked_data_and_preserves_other_clinics(self):
        with self.engine.connect() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys = ON")
            connection.commit()
        self.clinic.registration_number = "REGD-C-DELETE"

        patient_role = Role(name="Patient")
        doctor_role = Role(name="Doctor")
        self.db.add_all([patient_role, doctor_role])
        self.db.flush()
        patient_user = User(
            role_id=patient_role.id,
            clinic_id=self.clinic.id,
            email="delete-patient@example.test",
            password_hash="test",
            full_name="Delete Patient",
        )
        doctor_user = User(
            role_id=doctor_role.id,
            clinic_id=self.clinic.id,
            email="delete-doctor@example.test",
            password_hash="test",
            full_name="Delete Doctor",
        )
        self.db.add_all([patient_user, doctor_user])
        self.db.flush()
        department = Department(clinic_id=self.clinic.id, name="Delete Department")
        patient = Patient(
            clinic_id=self.clinic.id,
            patient_code="PAT-DELETE-1",
            user_id=patient_user.id,
            full_name=patient_user.full_name,
            phone="+15550001111",
        )
        self.db.add_all([department, patient])
        self.db.flush()
        doctor = Doctor(
            clinic_id=self.clinic.id,
            user_id=doctor_user.id,
            department_id=department.id,
            registration_number="DOC-DELETE-1",
        )
        self.db.add(doctor)
        self.db.flush()
        appointment = Appointment(
            clinic_id=self.clinic.id,
            booking_id="APT-DELETE-1",
            patient_id=patient.id,
            doctor_id=doctor.id,
            department_id=department.id,
            appointment_date=date.today(),
            appointment_time=time(12, 0),
            appointment_type="Consultation",
            consultation_mode="In-person",
            created_by=self.clinic_admin.id,
        )
        self.db.add(appointment)
        self.db.flush()
        consultation = Consultation(
            appointment_id=appointment.id,
            doctor_id=doctor.id,
            diagnosis="Private diagnosis",
        )
        self.db.add_all([
            AppointmentStatusHistory(
                appointment_id=appointment.id,
                new_status="Cancelled",
                changed_by=self.clinic_admin.id,
            ),
            PatientMedicalHistory(
                patient_id=patient.id,
                description="Private medical record",
            ),
            DoctorSchedule(
                doctor_id=doctor.id,
                weekday=0,
                start_time=time(9, 0),
                end_time=time(17, 0),
                appointment_duration=30,
            ),
            DoctorBreak(
                doctor_id=doctor.id,
                weekday=0,
                start_time=time(12, 0),
                end_time=time(13, 0),
            ),
            DoctorBlockedDate(doctor_id=doctor.id, blocked_date=date.today()),
            Notification(
                user_id=self.clinic_admin.id,
                appointment_id=appointment.id,
                message="Clinic-specific notification",
            ),
            PasswordResetToken(
                user_id=self.clinic_admin.id,
                token_hash="a" * 64,
                expires_at=datetime(2099, 1, 1),
            ),
            AuditLog(
                user_id=self.clinic_admin.id,
                action="clinic.test",
                entity_type="clinic",
                entity_id=str(self.clinic.id),
                details="Retain audit record without its deleted user",
            ),
            ClinicRegistrationRequest(
                clinic_name=self.clinic.name,
                clinic_type=self.clinic.clinic_type,
                email="clinic@example.test",
                phone="+15550001111",
                address="1 Main Street",
                city="Springfield",
                state="State",
                country="Country",
                registration_number="REGD-C-DELETE",
                administrator_name="Clinic Admin",
                administrator_email="clinic@example.test",
                administrator_phone="+15550001111",
                status="Approved",
                reviewed_by=self.clinic_admin.id,
            ),
            ClinicSubscription(
                clinic_id=self.clinic.id,
                plan="Free",
                status="Active",
                start_date=date.today(),
            ),
        ])
        self.db.add(consultation)
        self.db.flush()
        prescription = Prescription(
            consultation_id=consultation.id,
            prescription_number="RX-DELETE-1",
        )
        self.db.add(prescription)
        self.db.flush()
        self.db.add(PrescriptionItem(
            prescription_id=prescription.id,
            medicine_name="Test medicine",
        ))

        other_clinic = Clinic(name="Other Clinic", status="Active")
        self.db.add(other_clinic)
        self.db.flush()
        other_department = Department(clinic_id=other_clinic.id, name="Other Department")
        other_patient = Patient(
            clinic_id=other_clinic.id,
            patient_code="PAT-OTHER-DELETE",
            full_name="Other Patient",
            phone="+15550002222",
        )
        self.db.add_all([other_department, other_patient])
        self.db.flush()
        other_appointment = Appointment(
            clinic_id=other_clinic.id,
            booking_id="APT-OTHER-DELETE",
            patient_id=other_patient.id,
            department_id=other_department.id,
            appointment_date=date.today(),
            appointment_time=time(14, 0),
            appointment_type="Consultation",
            consultation_mode="In-person",
            created_by=self.clinic_admin.id,
        )
        self.db.add(other_appointment)
        self.db.commit()
        clinic_id = self.clinic.id
        clinic_admin_id = self.clinic_admin.id
        other_appointment_id = other_appointment.id

        response = self.client.delete(
            f"/api/super-admin/clinics/{clinic_id}",
            headers=self._auth_header(self.super_admin),
        )

        self.assertEqual(response.status_code, 204, response.text)
        self.db.expire_all()
        self.assertIsNone(self.db.get(Clinic, clinic_id))
        self.assertIsNone(self.db.get(User, clinic_admin_id))
        self.assertIsNotNone(self.db.get(Clinic, other_clinic.id))
        retained_appointment = self.db.get(Appointment, other_appointment_id)
        self.assertIsNotNone(retained_appointment)
        self.assertIsNone(retained_appointment.created_by)
        self.assertEqual(self.db.scalar(select(func.count()).select_from(AuditLog)), 2)
        audit_log = self.db.scalar(select(AuditLog).where(AuditLog.action == "clinic.test"))
        self.assertIsNone(audit_log.user_id)
        expected_remaining = {
            Department: 1,
            Patient: 1,
            Appointment: 1,
        }
        for model in (
            Department, Doctor, Patient, Appointment, AppointmentStatusHistory,
            PatientMedicalHistory, DoctorSchedule, DoctorBreak, DoctorBlockedDate,
            Consultation, Prescription, PrescriptionItem, Notification,
            PasswordResetToken, ClinicSubscription, ClinicRegistrationRequest,
        ):
            self.assertEqual(
                self.db.scalar(select(func.count()).select_from(model)),
                expected_remaining.get(model, 0),
                model.__name__,
            )

    def test_registration_number_sequences_are_unique_by_organization_type(self):
        headers = self._auth_header(self.super_admin)
        clinic_response = self.client.get(
            "/api/super-admin/clinics/next-registration-number",
            params={"clinic_type": "Clinic"},
            headers=headers,
        )
        hospital_response = self.client.get(
            "/api/super-admin/clinics/next-registration-number",
            params={"clinic_type": "Hospital"},
            headers=headers,
        )
        self.assertEqual(clinic_response.json()["registration_number"], "REGD-C-1001")
        self.assertEqual(hospital_response.json()["registration_number"], "REGD-H-1001")
        public_hospital = self.client.get(
            "/api/public/clinics/next-registration-number",
            params={"clinic_type": "Hospital"},
        )
        self.assertEqual(public_hospital.json()["registration_number"], "REGD-H-1001")

        self.clinic.registration_number = "REGD-C-1001"
        self.db.commit()
        self.assertEqual(
            super_admin._next_clinic_registration_number(self.db, "Clinic"),
            "REGD-C-1002",
        )
        self.assertEqual(
            super_admin._next_clinic_registration_number(self.db, "Hospital"),
            "REGD-H-1001",
        )

    def test_clinic_logo_upload_is_publicly_retrievable(self):
        image = b"\x89PNG\r\n\x1a\n"
        with TemporaryDirectory() as upload_dir, patch.object(
            super_admin.settings, "upload_dir", upload_dir
        ):
            response = self.client.post(
                "/api/super-admin/clinics/logo",
                headers=self._auth_header(self.super_admin),
                files={"file": ("logo.png", image, "image/png")},
            )
            self.assertEqual(response.status_code, 200)
            logo_url = response.json()["logo_url"]
            logo_response = self.client.get(logo_url)
            self.assertEqual(logo_response.status_code, 200)
            self.assertEqual(logo_response.content, image)


if __name__ == "__main__":
    unittest.main()
