from datetime import date, datetime, time, timedelta, timezone
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.api.routes.integrations import appointment_automation_status
from app.services.appointment_automation import (
    _sync_clinic_calendar_record,
    _sync_clinic_sheet_record,
    _send_whatsapp_template,
    _sync_calendar_record,
    _sync_user_google_history,
    run_appointment_automation,
    send_due_appointment_reminders,
)
from app.database import Base
from app.models.models import (
    Appointment, AppointmentReminder, Clinic, ClinicGoogleAppointmentRecord,
    ClinicGoogleIntegration, Department, Doctor, GoogleIntegration, Patient,
    Role, User,
)


class AppointmentAutomationTests(unittest.TestCase):
    def setUp(self):
        self.appointment = SimpleNamespace(
            id=10,
            booking_id="APT-1010",
            appointment_date=date(2027, 1, 5),
            appointment_time=time(10, 30),
            status="Pending",
            patient=SimpleNamespace(
                full_name="Alex Patient",
                phone="+1 202 555 0134",
                user=SimpleNamespace(whatsapp_opt_in=True),
            ),
            doctor=SimpleNamespace(
                user=SimpleNamespace(
                    full_name="Dr. Taylor",
                    phone="+1 202 555 0198",
                    whatsapp_opt_in=True,
                ),
            ),
        )

    def test_booking_message_is_sent_to_patient_and_doctor(self):
        with (
            patch("app.services.appointment_automation._send_whatsapp_safely") as send,
            patch("app.services.appointment_automation._google_sync_appointment") as sync,
        ):
            run_appointment_automation(None, self.appointment, "booked")

        self.assertEqual(send.call_count, 2)
        self.assertEqual(send.call_args_list[0].args[:2], ("+1 202 555 0134", "booked"))
        self.assertEqual(send.call_args_list[0].args[3], "Dr. Taylor")
        self.assertEqual(send.call_args_list[1].args[:2], ("+1 202 555 0198", "booked"))
        self.assertEqual(send.call_args_list[1].args[3], "Alex Patient")
        sync.assert_called_once_with(None, self.appointment)

    def test_booking_message_is_not_sent_without_whatsapp_opt_in(self):
        self.appointment.patient.user.whatsapp_opt_in = False
        self.appointment.doctor.user.whatsapp_opt_in = False
        with (
            patch("app.services.appointment_automation._send_whatsapp_safely") as send,
            patch("app.services.appointment_automation._google_sync_appointment"),
        ):
            run_appointment_automation(None, self.appointment, "booked")

        send.assert_not_called()

    def test_confirmation_message_is_sent_to_patient_and_doctor(self):
        with (
            patch("app.services.appointment_automation._send_whatsapp_safely") as send,
            patch("app.services.appointment_automation._google_sync_appointment"),
        ):
            run_appointment_automation(None, self.appointment, "confirmed")

        self.assertEqual(send.call_count, 2)
        self.assertEqual(send.call_args_list[0].args[:2], ("+1 202 555 0134", "confirmed"))
        self.assertEqual(send.call_args_list[0].args[3], "Dr. Taylor")
        self.assertEqual(send.call_args_list[1].args[:2], ("+1 202 555 0198", "confirmed"))
        self.assertEqual(send.call_args_list[1].args[3], "Alex Patient")

    def test_reschedule_update_message_is_sent_to_both_opted_in_participants(self):
        with (
            patch("app.services.appointment_automation._send_whatsapp_safely") as send,
            patch("app.services.appointment_automation._google_sync_appointment"),
        ):
            run_appointment_automation(None, self.appointment, "rescheduled")

        self.assertEqual(send.call_count, 2)
        self.assertEqual(send.call_args_list[0].args[:2], ("+1 202 555 0134", "updated"))
        self.assertEqual(send.call_args_list[1].args[:2], ("+1 202 555 0198", "updated"))

    def test_cancelled_appointment_message_is_sent_to_both_opted_in_participants(self):
        self.appointment.status = "Cancelled"
        with (
            patch("app.services.appointment_automation._send_whatsapp_safely") as send,
            patch("app.services.appointment_automation._google_sync_appointment"),
        ):
            run_appointment_automation(None, self.appointment, "cancelled")

        self.assertEqual(send.call_count, 2)
        self.assertEqual(send.call_args_list[0].args[:2], ("+1 202 555 0134", "cancelled"))
        self.assertEqual(send.call_args_list[1].args[:2], ("+1 202 555 0198", "cancelled"))

    def test_direct_cancel_status_update_sends_cancellation_template(self):
        self.appointment.status = "Cancelled"
        with (
            patch("app.services.appointment_automation._send_whatsapp_safely") as send,
            patch("app.services.appointment_automation._google_sync_appointment"),
        ):
            run_appointment_automation(None, self.appointment, "updated")

        self.assertEqual(send.call_count, 2)
        self.assertTrue(all(call.args[1] == "cancelled" for call in send.call_args_list))

    def test_meta_template_uses_four_approved_template_parameters(self):
        with (
            patch.object(settings, "meta_whatsapp_access_token", "test-token"),
            patch.object(settings, "meta_whatsapp_phone_number_id", "phone-id"),
            patch.object(settings, "meta_whatsapp_api_version", "v21.0"),
            patch.object(settings, "whatsapp_template_booked", "appointment_booked"),
            patch.object(settings, "whatsapp_template_language", "en"),
            patch("app.services.appointment_automation.requests.post") as post,
        ):
            post.return_value.raise_for_status.return_value = None
            delivered = _send_whatsapp_template(
                "+1 (202) 555-0134",
                "booked",
                "APT-1010",
                "Alex Patient",
                "2027-01-05",
                "10:30",
                "Pending",
            )

        self.assertTrue(delivered)
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["to"], "12025550134")
        self.assertEqual(
            [item["text"] for item in payload["template"]["components"][0]["parameters"]],
            ["APT-1010", "Alex Patient", "2027-01-05", "10:30"],
        )

    def test_update_template_includes_appointment_status(self):
        with (
            patch.object(settings, "meta_whatsapp_access_token", "test-token"),
            patch.object(settings, "meta_whatsapp_phone_number_id", "phone-id"),
            patch.object(settings, "meta_whatsapp_api_version", "v21.0"),
            patch.object(settings, "whatsapp_template_updated", "appointment_updated"),
            patch.object(settings, "whatsapp_template_language", "en"),
            patch("app.services.appointment_automation.requests.post") as post,
        ):
            post.return_value.raise_for_status.return_value = None
            delivered = _send_whatsapp_template(
                "+1 (202) 555-0134",
                "updated",
                "APT-1010",
                "Alex Patient",
                "2027-01-05",
                "10:30",
                "Confirmed",
            )

        self.assertTrue(delivered)
        parameters = post.call_args.kwargs["json"]["template"]["components"][0]["parameters"]
        self.assertEqual([item["text"] for item in parameters], [
            "APT-1010", "Alex Patient", "2027-01-05", "10:30", "Confirmed",
        ])

    def test_whatsapp_status_reports_missing_settings_without_exposing_credentials(self):
        with (
            patch.object(settings, "meta_whatsapp_access_token", None),
            patch.object(settings, "meta_whatsapp_phone_number_id", None),
            patch.object(settings, "whatsapp_template_booked", None),
            patch.object(settings, "whatsapp_template_confirmed", None),
            patch.object(settings, "whatsapp_template_cancelled", None),
            patch.object(settings, "whatsapp_template_updated", None),
            patch.object(settings, "whatsapp_template_reminder", None),
        ):
            status = appointment_automation_status(_user=SimpleNamespace())

        self.assertFalse(status["booking_messages_ready"])
        self.assertFalse(status["cancellations_ready"])
        self.assertFalse(status["updates_ready"])
        self.assertFalse(status["reminders_ready"])
        self.assertIn("META_WHATSAPP_ACCESS_TOKEN", status["missing_configuration"])
        self.assertNotIn("access_token", status)

    def test_pending_appointment_is_added_as_tentative_calendar_event(self):
        db = MagicMock()
        db.scalar.side_effect = [None, None]
        integration = SimpleNamespace()
        appointment = SimpleNamespace(
            id=10,
            booking_id="APT-1010",
            status="Pending",
            appointment_date=date(2027, 1, 5),
            appointment_time=time(10, 30),
            doctor_id=3,
            patient=SimpleNamespace(full_name="Alex Patient"),
            doctor=SimpleNamespace(user=SimpleNamespace(full_name="Dr. Taylor")),
        )
        response = MagicMock()
        response.json.return_value = {"id": "google-event-1010"}
        user = SimpleNamespace(id=1)

        with (
            patch("app.services.appointment_automation._appointment_timezone", return_value="UTC"),
            patch("app.services.appointment_automation._google_request", return_value=response) as request,
        ):
            _sync_calendar_record(db, integration, appointment, user)

        self.assertEqual(
            request.call_args.args[2:4],
            ("POST", "https://www.googleapis.com/calendar/v3/calendars/primary/events"),
        )
        self.assertEqual(request.call_args.kwargs["json"]["status"], "tentative")
        db.commit.assert_called_once()

    def test_shared_clinic_google_sync_tracks_sheet_row_and_calendar_event(self):
        engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(engine)
        try:
            with Session(engine) as db:
                patient_role = Role(name="Patient")
                doctor_role = Role(name="Doctor")
                clinic = Clinic(name="Shared Google Test Clinic", status="Active")
                db.add_all([patient_role, doctor_role, clinic])
                db.flush()
                department = Department(clinic_id=clinic.id, name="Test Medicine")
                patient_user = User(
                    role_id=patient_role.id,
                    clinic_id=clinic.id,
                    email="shared-patient@example.test",
                    password_hash="test",
                    full_name="Alex Patient",
                )
                doctor_user = User(
                    role_id=doctor_role.id,
                    clinic_id=clinic.id,
                    email="shared-doctor@example.test",
                    password_hash="test",
                    full_name="Dr. Taylor",
                )
                db.add_all([department, patient_user, doctor_user])
                db.flush()
                patient = Patient(
                    clinic_id=clinic.id,
                    patient_code="PAT-SHARED-1",
                    user_id=patient_user.id,
                    full_name=patient_user.full_name,
                    phone="+15550001111",
                )
                doctor = Doctor(
                    clinic_id=clinic.id,
                    user_id=doctor_user.id,
                    department_id=department.id,
                    registration_number="DOC-SHARED-1",
                )
                db.add_all([patient, doctor])
                db.flush()
                appointment = Appointment(
                    clinic_id=clinic.id,
                    booking_id="APT-SHARED-1",
                    patient_id=patient.id,
                    doctor_id=doctor.id,
                    department_id=department.id,
                    appointment_date=date(2027, 1, 5),
                    appointment_time=time(10, 30),
                    appointment_type="Consultation",
                    consultation_mode="In-person",
                    status="Pending",
                )
                integration = ClinicGoogleIntegration(
                    clinic_id=clinic.id,
                    calendar_id="clinic-calendar@example.test",
                    spreadsheet_id="clinic-spreadsheet",
                )
                db.add_all([appointment, integration])
                db.commit()
                db.refresh(appointment)

                sheet_response = MagicMock()
                sheet_response.json.return_value = {
                    "updates": {"updatedRange": "Sheet1!A2:H2"},
                }
                with patch(
                    "app.services.appointment_automation._clinic_google_request",
                    return_value=sheet_response,
                ) as sheet_request:
                    _sync_clinic_sheet_record(db, integration, appointment)
                sheet_record = db.scalar(select(ClinicGoogleAppointmentRecord).where(
                    ClinicGoogleAppointmentRecord.appointment_id == appointment.id,
                ))
                self.assertEqual(sheet_record.spreadsheet_row, 2)
                self.assertEqual(sheet_request.call_count, 2)

                event_response = MagicMock()
                event_response.json.return_value = {"id": "shared-event-1"}
                delete_response = MagicMock(status_code=204)
                with (
                    patch("app.services.appointment_automation._appointment_timezone", return_value="UTC"),
                    patch(
                        "app.services.appointment_automation._clinic_google_request",
                        side_effect=[event_response, MagicMock(), delete_response],
                    ) as calendar_request,
                ):
                    _sync_clinic_calendar_record(db, integration, appointment)
                    self.assertEqual(calendar_request.call_args_list[0].kwargs["json"]["status"], "tentative")
                    appointment.status = "Confirmed"
                    _sync_clinic_calendar_record(db, integration, appointment)
                    self.assertEqual(calendar_request.call_args_list[1].kwargs["json"]["status"], "confirmed")
                    appointment.status = "Cancelled"
                    _sync_clinic_calendar_record(db, integration, appointment)
                    self.assertEqual(calendar_request.call_args_list[2].args[0], "DELETE")

                db.refresh(sheet_record)
                self.assertEqual(sheet_record.calendar_event_id, None)
        finally:
            engine.dispose()

    def test_due_reminder_is_sent_to_both_appointment_participants(self):
        engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(engine)
        try:
            with Session(engine) as db:
                patient_role = Role(name="Patient")
                doctor_role = Role(name="Doctor")
                clinic = Clinic(name="Reminder Test Clinic", status="Active")
                db.add_all([patient_role, doctor_role, clinic])
                db.flush()
                department = Department(clinic_id=clinic.id, name="Test Medicine")
                patient_user = User(
                    role_id=patient_role.id,
                    clinic_id=clinic.id,
                    email="reminder-patient@example.test",
                    password_hash="test",
                    full_name="Alex Patient",
                    phone="+1 202 555 0134",
                    whatsapp_opt_in=True,
                )
                doctor_user = User(
                    role_id=doctor_role.id,
                    clinic_id=clinic.id,
                    email="reminder-doctor@example.test",
                    password_hash="test",
                    full_name="Dr. Taylor",
                    phone="+1 202 555 0198",
                    whatsapp_opt_in=True,
                )
                db.add_all([department, patient_user, doctor_user])
                db.flush()
                patient = Patient(
                    clinic_id=clinic.id,
                    patient_code="PAT-9010",
                    user_id=patient_user.id,
                    full_name=patient_user.full_name,
                    phone=patient_user.phone,
                )
                doctor = Doctor(
                    clinic_id=clinic.id,
                    user_id=doctor_user.id,
                    department_id=department.id,
                    registration_number="DOC-9010",
                )
                db.add_all([patient, doctor])
                db.flush()
                starts_at = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=20)
                appointment = Appointment(
                    clinic_id=clinic.id,
                    booking_id="APT-9010",
                    patient_id=patient.id,
                    doctor_id=doctor.id,
                    department_id=department.id,
                    appointment_date=starts_at.date(),
                    appointment_time=starts_at.time(),
                    appointment_type="Consultation",
                    consultation_mode="In-person",
                    status="Confirmed",
                )
                db.add(appointment)
                db.flush()
                reminder = AppointmentReminder(appointment_id=appointment.id)
                db.add(reminder)
                db.commit()

                with (
                    patch.object(settings, "meta_whatsapp_access_token", "test-token"),
                    patch.object(settings, "meta_whatsapp_phone_number_id", "phone-id"),
                    patch.object(settings, "whatsapp_template_reminder", "appointment_reminder"),
                    patch(
                        "app.services.appointment_automation._send_whatsapp_safely",
                        side_effect=[False, True, True],
                    ) as send,
                ):
                    send_due_appointment_reminders(db)

                    stored_reminder = db.scalar(select(AppointmentReminder).where(
                        AppointmentReminder.appointment_id == appointment.id,
                    ))
                    self.assertFalse(stored_reminder.patient_sent)
                    self.assertTrue(stored_reminder.doctor_sent)
                    send_due_appointment_reminders(db)

                self.assertEqual(send.call_count, 3)
                self.assertEqual(send.call_args_list[0].args[0], patient.phone)
                self.assertEqual(send.call_args_list[1].args[0], doctor_user.phone)
                self.assertTrue(stored_reminder.patient_sent)
                self.assertTrue(stored_reminder.doctor_sent)

                patient_user.whatsapp_opt_in = False
                stored_reminder.patient_sent = False
                stored_reminder.doctor_sent = False
                db.commit()
                with (
                    patch.object(settings, "meta_whatsapp_access_token", "test-token"),
                    patch.object(settings, "meta_whatsapp_phone_number_id", "phone-id"),
                    patch.object(settings, "whatsapp_template_reminder", "appointment_reminder"),
                    patch(
                        "app.services.appointment_automation._clinic_local_now",
                        return_value=starts_at - timedelta(minutes=60),
                    ),
                    patch(
                        "app.services.appointment_automation._send_whatsapp_safely",
                        return_value=True,
                    ) as send,
                ):
                    send_due_appointment_reminders(db)

                self.assertEqual(send.call_count, 1)
                self.assertEqual(send.call_args.args[0], doctor_user.phone)
                self.assertTrue(stored_reminder.patient_sent)
                self.assertTrue(stored_reminder.doctor_sent)
        finally:
            engine.dispose()

    def test_reconnect_syncs_past_and_future_appointments(self):
        engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(engine)
        try:
            with Session(engine) as db:
                patient_role = Role(name="Patient")
                clinic = Clinic(name="History Sync Clinic", status="Active")
                db.add_all([patient_role, clinic])
                db.flush()
                patient_user = User(
                    role_id=patient_role.id,
                    clinic_id=clinic.id,
                    email="history-patient@example.test",
                    password_hash="test",
                    full_name="Alex Patient",
                )
                db.add(patient_user)
                db.flush()
                patient = Patient(
                    clinic_id=clinic.id,
                    patient_code="PAT-HISTORY-1",
                    user_id=patient_user.id,
                    full_name=patient_user.full_name,
                    phone="+15550002222",
                )
                db.add(patient)
                db.flush()
                department = Department(clinic_id=clinic.id, name="Test Medicine")
                db.add(department)
                db.flush()
                past = Appointment(
                    clinic_id=clinic.id,
                    booking_id="APT-PAST",
                    patient_id=patient.id,
                    department_id=department.id,
                    appointment_date=date(2020, 1, 5),
                    appointment_time=time(9, 0),
                    appointment_type="Consultation",
                    consultation_mode="In-person",
                    status="Completed",
                )
                future = Appointment(
                    clinic_id=clinic.id,
                    booking_id="APT-FUTURE",
                    patient_id=patient.id,
                    department_id=department.id,
                    appointment_date=date(2030, 1, 5),
                    appointment_time=time(10, 0),
                    appointment_type="Consultation",
                    consultation_mode="In-person",
                    status="Confirmed",
                )
                db.add_all([past, future])
                db.add(GoogleIntegration(
                    user_id=patient_user.id,
                    google_email=patient_user.email,
                    access_token_encrypted="token",
                    refresh_token_encrypted="refresh",
                    access_token_expires_at=datetime(2030, 1, 1),
                ))
                db.commit()
                db.refresh(patient_user)

                with (
                    patch(
                        "app.services.appointment_automation._sync_sheet_record",
                    ) as sheet_sync,
                    patch(
                        "app.services.appointment_automation._sync_calendar_record",
                    ) as calendar_sync,
                ):
                    _sync_user_google_history(db, patient_user)

                synced_ids = {
                    call.args[2].id
                    for call in sheet_sync.call_args_list + calendar_sync.call_args_list
                }
                self.assertEqual(synced_ids, {past.id, future.id})
        finally:
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
