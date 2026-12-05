from datetime import date, datetime, time, timedelta
import unittest

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.api.routes.appointments import _reallocate_pending_appointments
from app.api.routes.schedules import _replace_weekly_schedule
from app.database import Base
from app.models.models import (
    Appointment, AppointmentStatusHistory, Clinic, Department, Doctor, DoctorSchedule,
    Notification, Patient, Role, User,
)
from app.schemas.schemas import ScheduleCreate


class AppointmentReallocationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.clinic = Clinic(name="Test Clinic", status="Active")
        self.db.add(self.clinic)
        self.db.flush()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_conflicting_pending_appointment_moves_and_becomes_confirmed(self):
        patient_role = Role(name="Patient")
        doctor_role = Role(name="Doctor")
        self.db.add_all([patient_role, doctor_role])
        self.db.flush()

        patient_user = User(
            role_id=patient_role.id,
            clinic_id=self.clinic.id,
            email="patient@example.test",
            password_hash="test",
            full_name="Test Patient",
        )
        doctor_user = User(
            role_id=doctor_role.id,
            clinic_id=self.clinic.id,
            email="doctor@example.test",
            password_hash="test",
            full_name="Test Doctor",
        )
        department = Department(clinic_id=self.clinic.id, name="General Medicine")
        self.db.add_all([patient_user, doctor_user, department])
        self.db.flush()

        patient = Patient(
            clinic_id=self.clinic.id,
            patient_code="PAT-1001",
            user_id=patient_user.id,
            full_name=patient_user.full_name,
            phone="+911234567890",
        )
        doctor = Doctor(
            clinic_id=self.clinic.id,
            user_id=doctor_user.id,
            department_id=department.id,
            registration_number="DOC-1001",
        )
        self.db.add_all([patient, doctor])
        self.db.flush()

        appointment_date = datetime.now().date() + timedelta(days=1)
        appointment_time = time(10, 30)
        self.db.add(DoctorSchedule(
            doctor_id=doctor.id,
            weekday=appointment_date.weekday(),
            start_time=time(9, 0),
            end_time=time(12, 0),
            appointment_duration=30,
            is_active=True,
        ))
        confirmed_appointment = Appointment(
            clinic_id=self.clinic.id,
            booking_id="APT-1001",
            patient_id=patient.id,
            doctor_id=doctor.id,
            department_id=department.id,
            appointment_date=appointment_date,
            appointment_time=appointment_time,
            appointment_type="New Consultation",
            consultation_mode="In-person",
            status="Confirmed",
        )
        pending_appointment = Appointment(
            clinic_id=self.clinic.id,
            booking_id="APT-1002",
            patient_id=patient.id,
            doctor_id=doctor.id,
            department_id=department.id,
            appointment_date=appointment_date,
            appointment_time=appointment_time,
            appointment_type="New Consultation",
            consultation_mode="In-person",
            status="Pending",
        )
        self.db.add_all([confirmed_appointment, pending_appointment])
        self.db.flush()

        _reallocate_pending_appointments(
            self.db,
            confirmed_appointment,
            doctor_user.id,
        )
        self.db.flush()

        self.assertEqual(pending_appointment.appointment_date, appointment_date)
        self.assertEqual(pending_appointment.appointment_time, time(11, 0))
        self.assertEqual(pending_appointment.status, "Confirmed")

        history = self.db.scalar(select(AppointmentStatusHistory).where(
            AppointmentStatusHistory.appointment_id == pending_appointment.id,
        ))
        self.assertEqual(history.old_status, "Pending")
        self.assertEqual(history.new_status, "Confirmed")

        notification = self.db.scalar(select(Notification).where(
            Notification.appointment_id == pending_appointment.id,
        ))
        self.assertIn("is now confirmed", notification.message)

    def test_weekly_schedule_change_moves_appointments_and_preserves_status(self):
        patient_role = Role(name="Patient")
        doctor_role = Role(name="Doctor")
        self.db.add_all([patient_role, doctor_role])
        self.db.flush()

        patient_user = User(
            role_id=patient_role.id,
            clinic_id=self.clinic.id,
            email="patient2@example.test",
            password_hash="test",
            full_name="Test Patient Two",
        )
        doctor_user = User(
            role_id=doctor_role.id,
            clinic_id=self.clinic.id,
            email="doctor2@example.test",
            password_hash="test",
            full_name="Test Doctor Two",
        )
        department = Department(clinic_id=self.clinic.id, name="Family Medicine")
        self.db.add_all([patient_user, doctor_user, department])
        self.db.flush()

        patient = Patient(
            clinic_id=self.clinic.id,
            patient_code="PAT-2001",
            user_id=patient_user.id,
            full_name=patient_user.full_name,
            phone="+911234567891",
        )
        doctor = Doctor(
            clinic_id=self.clinic.id,
            user_id=doctor_user.id,
            department_id=department.id,
            registration_number="DOC-2001",
        )
        self.db.add_all([patient, doctor])
        self.db.flush()

        appointment_date = datetime.now().date() + timedelta(days=1)
        self.db.add(DoctorSchedule(
            doctor_id=doctor.id,
            weekday=appointment_date.weekday(),
            start_time=time(9, 0),
            end_time=time(17, 0),
            appointment_duration=30,
            is_active=True,
        ))
        pending = Appointment(
            clinic_id=self.clinic.id,
            booking_id="APT-2001",
            patient_id=patient.id,
            doctor_id=doctor.id,
            department_id=department.id,
            appointment_date=appointment_date,
            appointment_time=time(10, 0),
            appointment_type="New Consultation",
            consultation_mode="In-person",
            status="Pending",
        )
        confirmed = Appointment(
            clinic_id=self.clinic.id,
            booking_id="APT-2002",
            patient_id=patient.id,
            doctor_id=doctor.id,
            department_id=department.id,
            appointment_date=appointment_date,
            appointment_time=time(10, 0),
            appointment_type="New Consultation",
            consultation_mode="In-person",
            status="Confirmed",
        )
        self.db.add_all([pending, confirmed])
        self.db.flush()

        weekly_schedule = [
            ScheduleCreate(
                weekday=weekday,
                start_time=time(11, 0) if weekday == appointment_date.weekday() else time(9, 0),
                end_time=time(12, 0) if weekday == appointment_date.weekday() else time(17, 0),
                appointment_duration=30,
                is_active=weekday == appointment_date.weekday(),
            )
            for weekday in range(7)
        ]
        _replace_weekly_schedule(
            doctor.id,
            weekly_schedule,
            self.db,
            doctor_user.id,
            self.clinic.id,
        )

        self.assertEqual(pending.status, "Pending")
        self.assertEqual(confirmed.status, "Confirmed")
        self.assertEqual(
            {pending.appointment_time, confirmed.appointment_time},
            {time(11, 0), time(11, 30)},
        )
        history_rows = self.db.scalars(select(AppointmentStatusHistory).where(
            AppointmentStatusHistory.appointment_id.in_([pending.id, confirmed.id]),
        )).all()
        self.assertEqual(len(history_rows), 2)
        self.assertTrue(all(row.old_status == row.new_status for row in history_rows))
        notifications = self.db.scalars(select(Notification).where(
            Notification.appointment_id.in_([pending.id, confirmed.id]),
        )).all()
        self.assertEqual(len(notifications), 2)
        self.assertTrue(all("weekly availability changed" in row.message for row in notifications))


if __name__ == "__main__":
    unittest.main()
