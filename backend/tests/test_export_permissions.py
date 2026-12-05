import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.routes.management import create_doctor, list_doctors, update_doctor
from app.database import Base
from app.models.models import Clinic, Department, Doctor, Role, User
from app.schemas.schemas import DoctorCreate, DoctorUpdate


class DoctorExportPermissionTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.clinic = Clinic(name="Test Clinic", status="Active")
        self.db.add(self.clinic)
        self.db.flush()

        patient_role = Role(name="Patient")
        admin_role = Role(name="Admin")
        receptionist_role = Role(name="Receptionist")
        doctor_role = Role(name="Doctor")
        self.db.add_all([patient_role, admin_role, receptionist_role, doctor_role])
        self.db.flush()

        self.patient = User(
            role_id=patient_role.id,
            clinic_id=self.clinic.id,
            email="patient@example.com",
            password_hash="test",
            full_name="Test Patient",
        )
        self.receptionist = User(
            role_id=receptionist_role.id,
            clinic_id=self.clinic.id,
            email="reception@example.com",
            password_hash="test",
            full_name="Test Receptionist",
        )
        doctor_user = User(
            role_id=doctor_role.id,
            clinic_id=self.clinic.id,
            email="doctor@example.com",
            password_hash="test",
            full_name="Test Doctor",
            phone="+441234567890",
        )
        self.admin = User(
            role_id=admin_role.id,
            clinic_id=self.clinic.id,
            email="admin@example.com",
            password_hash="test",
            full_name="Test Admin",
        )
        self.department = Department(clinic_id=self.clinic.id, name="General Medicine")
        self.db.add_all([self.patient, self.receptionist, doctor_user, self.admin, self.department])
        self.db.flush()
        self.db.add(Doctor(
            clinic_id=self.clinic.id,
            user_id=doctor_user.id,
            department_id=self.department.id,
            registration_number="DOC-1001",
            gender="Female",
            address="10 Clinic Road",
            city="London",
            state="England",
            country="United Kingdom",
        ))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_only_admin_and_receptionist_receive_full_doctor_contact_details(self):
        patient_row = list_doctors(self.db, self.patient)[0]
        self.assertIsNone(patient_row.email)
        self.assertIsNone(patient_row.phone)
        self.assertIsNone(patient_row.address)
        self.assertEqual(patient_row.gender, "Female")

        staff_row = list_doctors(self.db, self.receptionist)[0]
        self.assertEqual(staff_row.email, "doctor@example.com")
        self.assertEqual(staff_row.phone, "+441234567890")
        self.assertEqual(staff_row.address, "10 Clinic Road")
        self.assertEqual(staff_row.gender, "Female")

    def test_admin_can_create_and_update_doctor_gender(self):
        created = create_doctor(
            DoctorCreate(
                full_name="Second Doctor",
                email="second.doctor@example.com",
                password="StrongPass123",
                department_id=self.department.id,
                registration_number="DOC-1002",
                gender="Female",
                city="London",
                state="England",
                country="United Kingdom",
            ),
            self.db,
            self.receptionist,
        )
        self.assertEqual(created.gender, "Female")

        updated = update_doctor(
            created.id,
            DoctorUpdate(
                full_name="Second Doctor",
                email="second.doctor@example.com",
                department_id=self.department.id,
                registration_number="DOC-1002",
                gender="Male",
                city="London",
                state="England",
                country="United Kingdom",
                consultation_fee=0,
                is_available=True,
            ),
            self.db,
            self.admin,
        )
        self.assertEqual(updated.gender, "Male")
        listed = {doctor.id: doctor.gender for doctor in list_doctors(self.db, self.patient)}
        self.assertEqual(listed[created.id], "Male")


if __name__ == "__main__":
    unittest.main()
