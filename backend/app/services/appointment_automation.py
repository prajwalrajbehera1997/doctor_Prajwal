import hashlib
import json
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo

from jose import jwt
import requests
from cryptography.fernet import Fernet
from fastapi import HTTPException
from sqlalchemy import delete, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import (
    Appointment, AppointmentReminder, Clinic, ClinicGoogleAppointmentRecord,
    ClinicGoogleIntegration, ClinicSetting, Doctor, DoctorSchedule, Patient,
    GoogleAppointmentRecord, GoogleIntegration, GoogleOAuthState, User,
)

logger = logging.getLogger(__name__)
GOOGLE_SCOPES = (
    "openid email "
    "https://www.googleapis.com/auth/calendar.events "
    "https://www.googleapis.com/auth/spreadsheets "
    "https://www.googleapis.com/auth/drive.file"
)
GOOGLE_SHEETS_URL = "https://sheets.googleapis.com/v4/spreadsheets"
GOOGLE_CALENDAR_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_CALENDARS_URL = "https://www.googleapis.com/calendar/v3/calendars"
GOOGLE_SERVICE_ACCOUNT_SCOPES = (
    "https://www.googleapis.com/auth/calendar.events "
    "https://www.googleapis.com/auth/spreadsheets"
)
WHATSAPP_TEMPLATE_KEYS = {
    "booked": "whatsapp_template_booked",
    "confirmed": "whatsapp_template_confirmed",
    "cancelled": "whatsapp_template_cancelled",
    "updated": "whatsapp_template_updated",
    "reminder": "whatsapp_template_reminder",
}
SHEET_HEADERS = [
    "Booking ID", "Date", "Time", "Patient", "Doctor",
    "Appointment type", "Consultation mode", "Status",
]


def _fernet() -> Fernet:
    secret = settings.google_token_encryption_key
    if not secret:
        raise RuntimeError("GOOGLE_TOKEN_ENCRYPTION_KEY is not configured")
    key = hashlib.sha256(secret.encode("utf-8")).digest()
    import base64

    return Fernet(base64.urlsafe_b64encode(key))


def _missing_google_configuration() -> list[str]:
    required_settings = (
        ("google_client_id", "GOOGLE_CLIENT_ID"),
        ("google_client_secret", "GOOGLE_CLIENT_SECRET"),
        ("google_redirect_uri", "GOOGLE_REDIRECT_URI"),
        ("google_token_encryption_key", "GOOGLE_TOKEN_ENCRYPTION_KEY"),
    )
    return [
        env_name
        for attribute, env_name in required_settings
        if not getattr(settings, attribute)
    ]


def _service_account_info() -> dict:
    credentials_file = settings.google_service_account_file
    if not credentials_file or not Path(credentials_file).is_file():
        raise RuntimeError("GOOGLE_SERVICE_ACCOUNT_FILE is missing or does not exist")
    with open(credentials_file, encoding="utf-8") as credential_file:
        info = json.load(credential_file)
    if not info.get("client_email") or not info.get("private_key") or not info.get("token_uri"):
        raise ValueError("Google service-account credentials are missing required fields")
    return info


def clinic_google_account_status(db: Session, clinic_id: int) -> dict[str, str | bool | None]:
    integration = db.get(ClinicGoogleIntegration, clinic_id)
    credential_file = settings.google_service_account_file
    has_credentials = bool(credential_file and Path(credential_file).is_file())
    service_account_email = None
    if has_credentials:
        service_account_email = _service_account_info()["client_email"]
    return {
        "service_account_configured": has_credentials,
        "service_account_email": service_account_email,
        "configured": bool(integration and has_credentials),
        "calendar_id": integration.calendar_id if integration else None,
        "spreadsheet_id": integration.spreadsheet_id if integration else None,
        "spreadsheet_url": (
            f"https://docs.google.com/spreadsheets/d/{integration.spreadsheet_id}/edit"
            if integration else None
        ),
    }


def save_clinic_google_configuration(
    db: Session,
    clinic_id: int,
    calendar_id: str,
    spreadsheet_id: str,
) -> dict[str, str | bool | None]:
    if not db.get(Clinic, clinic_id):
        raise HTTPException(404, "Clinic not found")
    _service_account_info()
    integration = db.get(ClinicGoogleIntegration, clinic_id)
    if integration:
        calendar_changed = integration.calendar_id != calendar_id
        spreadsheet_changed = integration.spreadsheet_id != spreadsheet_id
        integration.calendar_id = calendar_id
        integration.spreadsheet_id = spreadsheet_id
        if spreadsheet_changed:
            integration.spreadsheet_initialized = False
        if calendar_changed or spreadsheet_changed:
            records = db.scalars(select(ClinicGoogleAppointmentRecord).where(
                ClinicGoogleAppointmentRecord.clinic_id == clinic_id,
            )).all()
            for record in records:
                if calendar_changed:
                    record.calendar_event_id = None
                if spreadsheet_changed:
                    record.spreadsheet_row = None
        integration.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    else:
        integration = ClinicGoogleIntegration(
            clinic_id=clinic_id,
            calendar_id=calendar_id,
            spreadsheet_id=spreadsheet_id,
        )
        db.add(integration)
    db.commit()
    return clinic_google_account_status(db, clinic_id)


def _clinic_google_access_token() -> str:
    info = _service_account_info()
    now = int(datetime.now(timezone.utc).timestamp())
    assertion = jwt.encode(
        {
            "iss": info["client_email"],
            "scope": GOOGLE_SERVICE_ACCOUNT_SCOPES,
            "aud": info["token_uri"],
            "iat": now,
            "exp": now + 3600,
        },
        info["private_key"],
        algorithm="RS256",
    )
    response = requests.post(
        info["token_uri"],
        data={
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
            "assertion": assertion,
        },
        timeout=15,
    )
    response.raise_for_status()
    access_token = response.json().get("access_token")
    if not access_token:
        raise ValueError("Google did not return a service-account access token")
    return access_token


def _clinic_google_request(
    method: str,
    url: str,
    **kwargs,
) -> requests.Response:
    response = requests.request(
        method,
        url,
        headers={"Authorization": f"Bearer {_clinic_google_access_token()}"},
        timeout=15,
        **kwargs,
    )
    response.raise_for_status()
    return response


def _require_google_config() -> None:
    missing = _missing_google_configuration()
    if missing:
        raise HTTPException(
            503,
            "Google OAuth is not configured on this server. Set: " + ", ".join(missing),
        )


def create_google_authorization_url(db: Session, user: User) -> str:
    _require_google_config()
    state = secrets.token_urlsafe(32)
    state_hash = hashlib.sha256(state.encode("utf-8")).hexdigest()
    db.add(GoogleOAuthState(
        state_hash=state_hash,
        user_id=user.id,
        expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=10),
    ))
    db.commit()
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": GOOGLE_SCOPES,
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)


def _google_request(
    db: Session,
    integration: GoogleIntegration,
    method: str,
    url: str,
    **kwargs,
) -> requests.Response:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if integration.access_token_expires_at <= now + timedelta(seconds=60):
        _refresh_google_token(db, integration)

    response = requests.request(
        method,
        url,
        headers={"Authorization": f"Bearer {_fernet().decrypt(integration.access_token_encrypted.encode()).decode()}"},
        timeout=15,
        **kwargs,
    )
    if response.status_code == 401:
        _refresh_google_token(db, integration)
        response = requests.request(
            method,
            url,
            headers={"Authorization": f"Bearer {_fernet().decrypt(integration.access_token_encrypted.encode()).decode()}"},
            timeout=15,
            **kwargs,
        )
    response.raise_for_status()
    return response


def _refresh_google_token(db: Session, integration: GoogleIntegration) -> None:
    refresh_token = _fernet().decrypt(integration.refresh_token_encrypted.encode()).decode()
    response = requests.post(
        GOOGLE_TOKEN_URL,
        data={
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=15,
    )
    response.raise_for_status()
    token_data = response.json()
    integration.access_token_encrypted = _fernet().encrypt(
        token_data["access_token"].encode(),
    ).decode()
    integration.access_token_expires_at = (
        datetime.now(timezone.utc).replace(tzinfo=None)
        + timedelta(seconds=int(token_data.get("expires_in", 3600)))
    )
    db.commit()


def exchange_google_authorization_code(
    db: Session,
    state: str,
    code: str,
) -> GoogleIntegration:
    _require_google_config()
    state_hash = hashlib.sha256(state.encode("utf-8")).hexdigest()
    oauth_state = db.scalar(select(GoogleOAuthState).where(
        GoogleOAuthState.state_hash == state_hash,
        GoogleOAuthState.expires_at > datetime.now(timezone.utc).replace(tzinfo=None),
    ).with_for_update())
    if not oauth_state:
        raise ValueError("Google OAuth state is invalid or expired")
    user_id = oauth_state.user_id
    db.delete(oauth_state)
    db.commit()

    token_response = requests.post(
        GOOGLE_TOKEN_URL,
        data={
            "code": code,
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "redirect_uri": settings.google_redirect_uri,
            "grant_type": "authorization_code",
        },
        timeout=15,
    )
    token_response.raise_for_status()
    token_data = token_response.json()
    access_token = token_data.get("access_token")
    if not access_token:
        raise ValueError("Google did not return an access token")
    profile_response = requests.get(
        "https://www.googleapis.com/oauth2/v2/userinfo",
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=15,
    )
    profile_response.raise_for_status()
    google_email = profile_response.json().get("email")
    if not google_email:
        raise ValueError("Google did not return an account email")

    existing = db.get(GoogleIntegration, user_id)
    account_changed = bool(
        existing and existing.google_email.lower() != google_email.lower()
    )
    if existing and account_changed:
        db.execute(delete(GoogleAppointmentRecord).where(
            GoogleAppointmentRecord.user_id == user_id,
        ))
        existing.spreadsheet_id = None
        existing.spreadsheet_initialized = False
    refresh_token = token_data.get("refresh_token")
    if not refresh_token and existing and not account_changed:
        refresh_token = _fernet().decrypt(
            existing.refresh_token_encrypted.encode(),
        ).decode()
    if not refresh_token:
        raise ValueError("Google did not provide a refresh token; reconnect and grant offline access")

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    integration = existing or GoogleIntegration(
        user_id=user_id,
        google_email=google_email,
        access_token_encrypted="",
        refresh_token_encrypted="",
        access_token_expires_at=now,
    )
    integration.google_email = google_email
    integration.access_token_encrypted = _fernet().encrypt(access_token.encode()).decode()
    integration.refresh_token_encrypted = _fernet().encrypt(refresh_token.encode()).decode()
    integration.access_token_expires_at = now + timedelta(
        seconds=int(token_data.get("expires_in", 3600)),
    )
    integration.updated_at = now
    db.add(integration)
    db.commit()
    db.refresh(integration)
    _ensure_spreadsheet(db, integration)
    user = db.get(User, user_id)
    if user:
        try:
            _sync_user_google_history(db, user)
        except (requests.RequestException, RuntimeError, ValueError, KeyError, SQLAlchemyError):
            db.rollback()
            logger.exception("Could not backfill Google records for user_id=%s", user_id)
    return integration


def _sync_user_google_history(db: Session, user: User) -> None:
    integration = db.get(GoogleIntegration, user.id)
    if not integration:
        return
    patient = db.scalar(select(Patient).where(Patient.user_id == user.id))
    doctor = db.scalar(select(Doctor).where(Doctor.user_id == user.id))
    clauses = []
    if patient:
        clauses.append(Appointment.patient_id == patient.id)
    if doctor:
        clauses.append(Appointment.doctor_id == doctor.id)
    if not clauses:
        return
    appointments = db.scalars(select(Appointment).where(or_(*clauses))).all()
    for appointment in appointments:
        try:
            _sync_sheet_record(db, integration, appointment, user)
        except (requests.RequestException, RuntimeError, ValueError, KeyError, SQLAlchemyError):
            db.rollback()
            logger.exception(
                "Google Sheets history sync failed for user_id=%s appointment_id=%s",
                user.id,
                appointment.id,
            )
        try:
            _sync_calendar_record(db, integration, appointment, user)
        except (requests.RequestException, RuntimeError, ValueError, KeyError, SQLAlchemyError):
            db.rollback()
            logger.exception(
                "Google Calendar history sync failed for user_id=%s appointment_id=%s",
                user.id,
                appointment.id,
            )


def _ensure_spreadsheet(db: Session, integration: GoogleIntegration) -> None:
    if not integration.spreadsheet_id:
        response = _google_request(
            db,
            integration,
            "POST",
            GOOGLE_SHEETS_URL,
            json={"properties": {"title": "Smart Clinic appointment records"}},
        )
        integration.spreadsheet_id = response.json()["spreadsheetId"]
        db.commit()
    if not integration.spreadsheet_initialized:
        _google_request(
            db,
            integration,
            "POST",
            f"{GOOGLE_SHEETS_URL}/{integration.spreadsheet_id}/values/"
            f"{quote('Sheet1!A1', safe='')}:append",
            params={"valueInputOption": "RAW", "insertDataOption": "INSERT_ROWS"},
            json={"values": [SHEET_HEADERS]},
        )
        integration.spreadsheet_initialized = True
        db.commit()


def _appointment_values(appointment: Appointment) -> list[str]:
    return [
        appointment.booking_id,
        appointment.appointment_date.isoformat(),
        appointment.appointment_time.strftime("%H:%M"),
        appointment.patient.full_name,
        appointment.doctor.user.full_name if appointment.doctor else "Unassigned",
        appointment.appointment_type,
        appointment.consultation_mode,
        appointment.status,
    ]


def _sync_sheet_record(
    db: Session,
    integration: GoogleIntegration,
    appointment: Appointment,
    user: User,
) -> None:
    _ensure_spreadsheet(db, integration)
    record = db.scalar(select(GoogleAppointmentRecord).where(
        GoogleAppointmentRecord.user_id == user.id,
        GoogleAppointmentRecord.appointment_id == appointment.id,
    ))
    values = [_appointment_values(appointment)]
    if record and record.spreadsheet_row:
        range_name = f"Sheet1!A{record.spreadsheet_row}:H{record.spreadsheet_row}"
        _google_request(
            db,
            integration,
            "PUT",
            f"{GOOGLE_SHEETS_URL}/{integration.spreadsheet_id}/values/"
            f"{quote(range_name, safe='')}",
            params={"valueInputOption": "RAW"},
            json={"values": values},
        )
        return

    response = _google_request(
        db,
        integration,
        "POST",
        f"{GOOGLE_SHEETS_URL}/{integration.spreadsheet_id}/values/"
        f"{quote('Sheet1!A:H', safe='')}:append",
        params={"valueInputOption": "RAW", "insertDataOption": "INSERT_ROWS"},
        json={"values": values},
    )
    updated_range = response.json().get("updates", {}).get("updatedRange", "")
    row_match = re.search(r"!A(\d+):", updated_range)
    if not row_match:
        raise ValueError("Google Sheets did not return the appended appointment row")
    row_number = int(row_match.group(1))
    if record:
        record.spreadsheet_row = row_number
    else:
        db.add(GoogleAppointmentRecord(
            user_id=user.id,
            appointment_id=appointment.id,
            spreadsheet_row=row_number,
        ))
    db.commit()


def _appointment_timezone(db: Session) -> str:
    timezone_name = db.scalar(select(ClinicSetting.timezone).limit(1)) or "UTC"
    ZoneInfo(timezone_name)
    return timezone_name


def _sync_calendar_record(
    db: Session,
    integration: GoogleIntegration,
    appointment: Appointment,
    user: User,
) -> None:
    record = db.scalar(select(GoogleAppointmentRecord).where(
        GoogleAppointmentRecord.user_id == user.id,
        GoogleAppointmentRecord.appointment_id == appointment.id,
    ))
    if not record:
        record = GoogleAppointmentRecord(user_id=user.id, appointment_id=appointment.id)
        db.add(record)
        db.flush()
    if appointment.status not in {"Pending", "Confirmed"}:
        if record.calendar_event_id:
            response = _google_request(
                db,
                integration,
                "DELETE",
                f"{GOOGLE_CALENDAR_URL}/{quote(record.calendar_event_id, safe='')}",
            )
            if response.status_code not in (200, 204):
                raise requests.HTTPError(
                    f"Calendar event deletion failed with HTTP {response.status_code}",
                )
            record.calendar_event_id = None
            db.commit()
        return

    timezone_name = _appointment_timezone(db)
    start = datetime.combine(appointment.appointment_date, appointment.appointment_time)
    schedule = db.scalar(select(DoctorSchedule).where(
        DoctorSchedule.doctor_id == appointment.doctor_id,
        DoctorSchedule.weekday == appointment.appointment_date.weekday(),
    ))
    duration_minutes = schedule.appointment_duration if schedule else 30
    end = start + timedelta(minutes=duration_minutes)
    event = {
        "summary": f"Clinic appointment {appointment.booking_id}",
        "description": (
            f"Patient: {appointment.patient.full_name}\n"
            f"Doctor: {appointment.doctor.user.full_name if appointment.doctor else 'Unassigned'}\n"
            f"Status: {appointment.status}"
        ),
        "status": "tentative" if appointment.status == "Pending" else "confirmed",
        "start": {"dateTime": start.isoformat(), "timeZone": timezone_name},
        "end": {"dateTime": end.isoformat(), "timeZone": timezone_name},
    }
    if record.calendar_event_id:
        response = _google_request(
            db,
            integration,
            "PUT",
            f"{GOOGLE_CALENDAR_URL}/{quote(record.calendar_event_id, safe='')}",
            json=event,
        )
    else:
        response = _google_request(db, integration, "POST", GOOGLE_CALENDAR_URL, json=event)
        record.calendar_event_id = response.json()["id"]
    db.commit()


def _google_sync_appointment(db: Session, appointment: Appointment) -> None:
    _sync_clinic_google_appointment(db, appointment)
    patient_user_id = appointment.patient.user_id
    doctor_user_id = appointment.doctor.user_id if appointment.doctor else None
    for user_id in {patient_user_id, doctor_user_id} - {None}:
        user = db.get(User, user_id)
        integration = db.get(GoogleIntegration, user_id)
        if not user or not integration:
            continue
        try:
            _sync_sheet_record(db, integration, appointment, user)
        except (requests.RequestException, RuntimeError, ValueError, KeyError, SQLAlchemyError):
            db.rollback()
            logger.exception(
                "Google Sheets sync failed for user_id=%s appointment_id=%s",
                user_id,
                appointment.id,
            )
        try:
            _sync_calendar_record(db, integration, appointment, user)
        except (requests.RequestException, RuntimeError, ValueError, KeyError, SQLAlchemyError):
            db.rollback()
            logger.exception(
                "Google Calendar sync failed for user_id=%s appointment_id=%s",
                user_id,
                appointment.id,
            )


def _ensure_clinic_spreadsheet(
    db: Session,
    integration: ClinicGoogleIntegration,
) -> None:
    if integration.spreadsheet_initialized:
        return
    _clinic_google_request(
        "POST",
        f"{GOOGLE_SHEETS_URL}/{quote(integration.spreadsheet_id, safe='')}/values/"
        f"{quote('Sheet1!A1', safe='')}:append",
        params={"valueInputOption": "RAW", "insertDataOption": "INSERT_ROWS"},
        json={"values": [SHEET_HEADERS]},
    )
    integration.spreadsheet_initialized = True
    db.commit()


def _sync_clinic_sheet_record(
    db: Session,
    integration: ClinicGoogleIntegration,
    appointment: Appointment,
) -> None:
    _ensure_clinic_spreadsheet(db, integration)
    record = db.scalar(select(ClinicGoogleAppointmentRecord).where(
        ClinicGoogleAppointmentRecord.clinic_id == appointment.clinic_id,
        ClinicGoogleAppointmentRecord.appointment_id == appointment.id,
    ))
    values = [_appointment_values(appointment)]
    if record and record.spreadsheet_row:
        range_name = f"Sheet1!A{record.spreadsheet_row}:H{record.spreadsheet_row}"
        _clinic_google_request(
            "PUT",
            f"{GOOGLE_SHEETS_URL}/{quote(integration.spreadsheet_id, safe='')}/values/"
            f"{quote(range_name, safe='')}",
            params={"valueInputOption": "RAW"},
            json={"values": values},
        )
        return

    response = _clinic_google_request(
        "POST",
        f"{GOOGLE_SHEETS_URL}/{quote(integration.spreadsheet_id, safe='')}/values/"
        f"{quote('Sheet1!A:H', safe='')}:append",
        params={"valueInputOption": "RAW", "insertDataOption": "INSERT_ROWS"},
        json={"values": values},
    )
    updated_range = response.json().get("updates", {}).get("updatedRange", "")
    row_match = re.search(r"!A(\d+):", updated_range)
    if not row_match:
        raise ValueError("Google Sheets did not return the appended appointment row")
    row_number = int(row_match.group(1))
    if record:
        record.spreadsheet_row = row_number
    else:
        db.add(ClinicGoogleAppointmentRecord(
            clinic_id=appointment.clinic_id,
            appointment_id=appointment.id,
            spreadsheet_row=row_number,
        ))
    db.commit()


def _sync_clinic_calendar_record(
    db: Session,
    integration: ClinicGoogleIntegration,
    appointment: Appointment,
) -> None:
    record = db.scalar(select(ClinicGoogleAppointmentRecord).where(
        ClinicGoogleAppointmentRecord.clinic_id == appointment.clinic_id,
        ClinicGoogleAppointmentRecord.appointment_id == appointment.id,
    ))
    if not record:
        record = ClinicGoogleAppointmentRecord(
            clinic_id=appointment.clinic_id,
            appointment_id=appointment.id,
        )
        db.add(record)
        db.flush()
    event_url = (
        f"{GOOGLE_CALENDARS_URL}/{quote(integration.calendar_id, safe='')}/events"
    )
    if appointment.status not in {"Pending", "Confirmed"}:
        if record.calendar_event_id:
            response = _clinic_google_request(
                "DELETE",
                f"{event_url}/{quote(record.calendar_event_id, safe='')}",
            )
            if response.status_code not in (200, 204):
                raise requests.HTTPError(
                    f"Calendar event deletion failed with HTTP {response.status_code}",
                )
            record.calendar_event_id = None
            db.commit()
        return

    timezone_name = _appointment_timezone(db)
    start = datetime.combine(appointment.appointment_date, appointment.appointment_time)
    schedule = db.scalar(select(DoctorSchedule).where(
        DoctorSchedule.doctor_id == appointment.doctor_id,
        DoctorSchedule.weekday == appointment.appointment_date.weekday(),
    ))
    duration_minutes = schedule.appointment_duration if schedule else 30
    end = start + timedelta(minutes=duration_minutes)
    event = {
        "summary": f"Clinic appointment {appointment.booking_id}",
        "description": (
            f"Patient: {appointment.patient.full_name}\n"
            f"Doctor: {appointment.doctor.user.full_name if appointment.doctor else 'Unassigned'}\n"
            f"Status: {appointment.status}"
        ),
        "status": "tentative" if appointment.status == "Pending" else "confirmed",
        "start": {"dateTime": start.isoformat(), "timeZone": timezone_name},
        "end": {"dateTime": end.isoformat(), "timeZone": timezone_name},
    }
    attendee_emails = {
        (
            appointment.patient.user.email
            if appointment.patient.user else None
        ) or appointment.patient.email,
        appointment.doctor.user.email if appointment.doctor else None,
    }
    attendees = [{"email": email} for email in attendee_emails if email]
    if attendees:
        event["attendees"] = attendees
    if record.calendar_event_id:
        _clinic_google_request(
            "PUT",
            f"{event_url}/{quote(record.calendar_event_id, safe='')}",
            params={"sendUpdates": "all"},
            json=event,
        )
    else:
        response = _clinic_google_request(
            "POST",
            event_url,
            params={"sendUpdates": "all"},
            json=event,
        )
        record.calendar_event_id = response.json()["id"]
    db.commit()


def _sync_clinic_google_appointment(
    db: Session,
    appointment: Appointment,
) -> None:
    integration = db.get(ClinicGoogleIntegration, appointment.clinic_id)
    if not integration:
        return
    try:
        _sync_clinic_sheet_record(db, integration, appointment)
    except (requests.RequestException, RuntimeError, ValueError, KeyError, SQLAlchemyError):
        db.rollback()
        logger.exception(
            "Clinic Google Sheets sync failed for clinic_id=%s appointment_id=%s",
            appointment.clinic_id,
            appointment.id,
        )
    try:
        _sync_clinic_calendar_record(db, integration, appointment)
    except (requests.RequestException, RuntimeError, ValueError, KeyError, SQLAlchemyError):
        db.rollback()
        logger.exception(
            "Clinic Google Calendar sync failed for clinic_id=%s appointment_id=%s",
            appointment.clinic_id,
            appointment.id,
        )


def _send_whatsapp_template(
    phone: str | None,
    template_kind: str,
    booking_id: str,
    name: str,
    appointment_date: str,
    appointment_time: str,
    appointment_status: str,
) -> bool:
    template_key = WHATSAPP_TEMPLATE_KEYS[template_kind]
    if not settings.meta_whatsapp_access_token or not settings.meta_whatsapp_phone_number_id:
        logger.info("WhatsApp %s message skipped: Meta Cloud API is not configured", template_kind)
        return False
    if not getattr(settings, template_key):
        logger.warning("WhatsApp %s message skipped: template is not configured", template_kind)
        return False
    digits = re.sub(r"\D", "", phone or "")
    if not 8 <= len(digits) <= 15:
        logger.warning("WhatsApp %s message skipped: recipient phone is missing or invalid", template_kind)
        return False
    template = getattr(settings, template_key)
    url = (
        f"https://graph.facebook.com/{settings.meta_whatsapp_api_version}/"
        f"{settings.meta_whatsapp_phone_number_id}/messages"
    )
    parameters = [
        {"type": "text", "text": booking_id},
        {"type": "text", "text": name},
        {"type": "text", "text": appointment_date},
        {"type": "text", "text": appointment_time},
    ]
    if template_kind == "updated":
        parameters.append({"type": "text", "text": appointment_status})

    response = requests.post(
        url,
        headers={"Authorization": f"Bearer {settings.meta_whatsapp_access_token}"},
        json={
            "messaging_product": "whatsapp",
            "to": digits,
            "type": "template",
            "template": {
                "name": template,
                "language": {"code": settings.whatsapp_template_language},
                "components": [{
                    "type": "body",
                    "parameters": parameters,
                }],
            },
        },
        timeout=15,
    )
    response.raise_for_status()
    return True


def _send_whatsapp_safely(
    phone: str | None,
    template_kind: str,
    appointment: Appointment,
    recipient_name: str,
) -> bool:
    try:
        return _send_whatsapp_template(
            phone,
            template_kind,
            appointment.booking_id,
            recipient_name,
            appointment.appointment_date.isoformat(),
            appointment.appointment_time.strftime("%H:%M"),
            appointment.status,
        )
    except requests.RequestException:
        logger.exception(
            "WhatsApp %s message delivery failed for appointment_id=%s",
            template_kind,
            appointment.id,
        )
        return False


def _send_whatsapp_if_opted_in(
    user: User | None,
    phone: str | None,
    template_kind: str,
    appointment: Appointment,
    recipient_name: str,
) -> None:
    if not user or not user.whatsapp_opt_in:
        logger.info(
            "WhatsApp %s message skipped because recipient has not opted in (appointment_id=%s)",
            template_kind,
            appointment.id,
        )
        return
    _send_whatsapp_safely(phone, template_kind, appointment, recipient_name)


def run_appointment_automation(
    db: Session,
    appointment: Appointment,
    event: str,
) -> None:
    template_kind = {
        "booked": "booked",
        "confirmed": "confirmed",
        "cancelled": "cancelled",
        "rescheduled": "updated",
        "updated": "updated",
    }.get(event)
    if appointment.status == "Cancelled":
        template_kind = "cancelled"
    if template_kind:
        _send_whatsapp_if_opted_in(
            appointment.patient.user,
            appointment.patient.phone,
            template_kind,
            appointment,
            appointment.doctor.user.full_name if appointment.doctor else "your doctor",
        )
        if appointment.doctor:
            _send_whatsapp_if_opted_in(
                appointment.doctor.user,
                appointment.doctor.user.phone,
                template_kind,
                appointment,
                appointment.patient.full_name,
            )
    _google_sync_appointment(db, appointment)


def google_account_status(
    db: Session,
    user_id: int,
) -> dict[str, str | bool | None | list[str]]:
    integration = db.get(GoogleIntegration, user_id)
    missing_configuration = _missing_google_configuration()
    return {
        "configured": not missing_configuration,
        "missing_configuration": missing_configuration,
        "linked": integration is not None,
        "google_email": integration.google_email if integration else None,
        "spreadsheet_url": (
            f"https://docs.google.com/spreadsheets/d/{integration.spreadsheet_id}/edit"
            if integration and integration.spreadsheet_id else None
        ),
    }


def disconnect_google_account(db: Session, user_id: int) -> None:
    integration = db.get(GoogleIntegration, user_id)
    if not integration:
        return
    records = db.scalars(select(GoogleAppointmentRecord).where(
        GoogleAppointmentRecord.user_id == user_id,
        GoogleAppointmentRecord.calendar_event_id.is_not(None),
    )).all()
    for record in records:
        try:
            _google_request(
                db,
                integration,
                "DELETE",
                f"{GOOGLE_CALENDAR_URL}/{quote(record.calendar_event_id, safe='')}",
            )
        except requests.HTTPError as exc:
            if not exc.response or exc.response.status_code != 404:
                raise
    token = _fernet().decrypt(integration.access_token_encrypted.encode()).decode()
    response = requests.post(
        "https://oauth2.googleapis.com/revoke",
        params={"token": token},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=15,
    )
    if response.status_code not in (200, 400):
        response.raise_for_status()
    db.delete(integration)
    db.execute(delete(GoogleAppointmentRecord).where(
        GoogleAppointmentRecord.user_id == user_id,
    ))
    db.commit()


def export_google_spreadsheet(db: Session, user_id: int) -> bytes:
    integration = db.get(GoogleIntegration, user_id)
    if not integration or not integration.spreadsheet_id:
        raise HTTPException(404, "Connect Google to create your downloadable appointment record")
    response = _google_request(
        db,
        integration,
        "GET",
        f"https://www.googleapis.com/drive/v3/files/"
        f"{quote(integration.spreadsheet_id, safe='')}/export",
        params={"mimeType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
    )
    return response.content


def _clinic_local_now(db: Session) -> datetime:
    timezone_name = _appointment_timezone(db)
    return datetime.now(ZoneInfo(timezone_name)).replace(tzinfo=None)


def send_due_appointment_reminders(db: Session) -> None:
    if not (
        settings.meta_whatsapp_access_token
        and settings.meta_whatsapp_phone_number_id
        and settings.whatsapp_template_reminder
    ):
        return
    now = _clinic_local_now(db)
    due_end = now + timedelta(minutes=60)
    appointments = db.scalars(
        select(Appointment)
        .where(
            Appointment.status == "Confirmed",
            Appointment.appointment_date >= now.date(),
            Appointment.appointment_date <= due_end.date(),
        )
    ).all()
    for appointment in appointments:
        starts_at = datetime.combine(appointment.appointment_date, appointment.appointment_time)
        if not now < starts_at <= due_end:
            continue
        reminder = db.scalar(select(AppointmentReminder).where(
            AppointmentReminder.appointment_id == appointment.id,
        ).with_for_update())
        if not reminder:
            reminder = AppointmentReminder(appointment_id=appointment.id)
            db.add(reminder)
            db.commit()
            db.refresh(reminder)

        patient_phone = appointment.patient.phone
        patient_user = appointment.patient.user
        doctor_phone = appointment.doctor.user.phone if appointment.doctor else None
        doctor_user = appointment.doctor.user if appointment.doctor else None
        if not reminder.patient_sent:
            if not patient_user or not patient_user.whatsapp_opt_in:
                logger.info(
                    "Appointment reminder skipped because patient has not opted in (appointment_id=%s)",
                    appointment.id,
                )
                reminder.patient_sent = True
                db.commit()
            elif not patient_phone or not 8 <= len(re.sub(r"\D", "", patient_phone)) <= 15:
                logger.warning("Appointment reminder skipped: patient phone is missing or invalid (appointment_id=%s)", appointment.id)
                reminder.patient_sent = True
                db.commit()
            else:
                delivered = _send_whatsapp_safely(
                    patient_phone,
                    "reminder",
                    appointment,
                    appointment.doctor.user.full_name if appointment.doctor else "your doctor",
                )
                if delivered:
                    reminder.patient_sent = True
                    db.commit()
        if not reminder.doctor_sent:
            if not doctor_user or not doctor_user.whatsapp_opt_in:
                logger.info(
                    "Appointment reminder skipped because doctor has not opted in (appointment_id=%s)",
                    appointment.id,
                )
                reminder.doctor_sent = True
                db.commit()
            elif not doctor_phone or not 8 <= len(re.sub(r"\D", "", doctor_phone)) <= 15:
                logger.warning("Appointment reminder skipped: doctor phone is missing or invalid (appointment_id=%s)", appointment.id)
                reminder.doctor_sent = True
                db.commit()
            else:
                delivered = _send_whatsapp_safely(
                    doctor_phone,
                    "reminder",
                    appointment,
                    appointment.patient.full_name,
                )
                if delivered:
                    reminder.doctor_sent = True
                    db.commit()
