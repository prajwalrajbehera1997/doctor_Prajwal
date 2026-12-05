import hashlib
import logging
import re
import secrets
import smtplib
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.routes.auth import _send_reset_email
from app.core.config import settings
from app.core.email import send_email
from app.core.security import hash_password
from app.database import get_db
from app.models.models import (
    Appointment, AppointmentStatusHistory, AuditLog, Clinic, ClinicRegistrationRequest,
    ClinicSubscription, Consultation, Department, Doctor, DoctorBlockedDate, DoctorBreak,
    DoctorSchedule, Notification, PasswordResetToken, Patient, PatientMedicalHistory,
    Prescription, PrescriptionItem, Role, User,
)
from app.schemas.schemas import (
    ClinicCreate, ClinicRejection, ClinicRegistrationRequestCreate,
    ClinicRegistrationRequestResponse, ClinicStatusUpdate, ClinicSubscriptionUpdate,
    ClinicUpdate, UserStatusUpdate,
)

logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/super-admin",
    tags=["Super Admin"],
    dependencies=[Depends(require_roles("SuperAdmin"))],
)
public_router = APIRouter(prefix="/public", tags=["Public clinic registration"])
MAX_CLINIC_LOGO_SIZE = 5 * 1024 * 1024
CLINIC_LOGO_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}


def _next_clinic_registration_number(db: Session, clinic_type: str) -> str:
    prefix = "REGD-H" if clinic_type == "Hospital" else "REGD-C"
    clinic_numbers = db.scalars(select(Clinic.registration_number)).all()
    request_numbers = db.scalars(
        select(ClinicRegistrationRequest.registration_number).where(
            ClinicRegistrationRequest.status != "Rejected",
        )
    ).all()
    existing_numbers = (
        int(match.group(1))
        for value in (*clinic_numbers, *request_numbers)
        if value and (match := re.fullmatch(rf"{prefix}-(\d+)", value))
    )
    return f"{prefix}-{max(existing_numbers, default=1000) + 1}"


def _clinic_logo_directory() -> Path:
    return Path(settings.upload_dir).resolve() / "clinic-logos"


def _clinic_logo_file(filename: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{32}\.(png|jpg|gif|webp)", filename):
        raise HTTPException(404, "Clinic logo not found")
    path = _clinic_logo_directory() / filename
    if not path.is_file():
        raise HTTPException(404, "Clinic logo not found")
    return path


def _clinic_logo_type(content: bytes) -> tuple[str, str] | None:
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png", "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return ".jpg", "image/jpeg"
    if content.startswith((b"GIF87a", b"GIF89a")):
        return ".gif", "image/gif"
    if content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        return ".webp", "image/webp"
    return None


def _email_delivery_ready() -> bool:
    return bool(
        settings.smtp_host
        and settings.email_from
        and (bool(settings.smtp_username) == bool(settings.smtp_password))
    )


def _require_email_delivery() -> None:
    if not settings.debug and not _email_delivery_ready():
        raise HTTPException(503, "Clinic administrator email delivery is not configured")


def _audit(
    db: Session,
    user: User,
    action: str,
    entity_type: str,
    entity_id: int | str,
    details: str,
) -> None:
    db.add(AuditLog(
        user_id=user.id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        details=details,
    ))


def _issue_activation_token(db: Session, user: User) -> str:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    token = secrets.token_urlsafe(32)
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    db.add(PasswordResetToken(
        user_id=user.id,
        token_hash=hashlib.sha256(token.encode()).hexdigest(),
        expires_at=now + timedelta(hours=24),
    ))
    return token


def _make_clinic_admin(
    db: Session,
    clinic: Clinic,
    name: str,
    email: str,
    phone: str,
) -> tuple[User, str]:
    admin_role = db.scalar(select(Role).where(Role.name == "Admin"))
    if not admin_role:
        raise HTTPException(500, "Clinic Admin role is missing")

    account = db.scalar(select(User).where(func.lower(User.email) == email.lower()))
    if account:
        if account.role.name != "Admin" or account.clinic_id is not None:
            raise HTTPException(409, "Administrator email is already assigned to another account")
        account.clinic_id = clinic.id
        account.full_name = name
        account.phone = phone
    else:
        account = User(
            role_id=admin_role.id,
            clinic_id=clinic.id,
            email=email.lower(),
            password_hash=hash_password(secrets.token_urlsafe(32)),
            full_name=name,
            phone=phone,
        )
        db.add(account)
        db.flush()

    account.is_active = False
    account.activation_pending = True
    token = _issue_activation_token(db, account)
    return account, token


def _send_admin_invitation(recipient: str, token: str) -> bool:
    reset_url = f"{settings.frontend_url.rstrip('/')}/reset-password?token={token}"
    if settings.debug:
        return False
    try:
        _send_reset_email(recipient, reset_url)
    except (OSError, smtplib.SMTPException):
        logger.exception("Could not deliver a clinic administrator activation email")
        return False
    return True


def _send_registration_notice(recipient: str, approved: bool, clinic_name: str, reason: str | None = None) -> bool:
    if settings.debug or not _email_delivery_ready():
        return False
    if approved:
        subject = "SmartClinic registration approved"
        body = f"Your registration request for {clinic_name} has been approved."
    else:
        subject = "SmartClinic registration update"
        body = f"Your registration request for {clinic_name} was not approved.\n\nReason: {reason}"
    try:
        send_email(recipient, subject, body)
    except (OSError, smtplib.SMTPException):
        logger.exception("Could not deliver a clinic registration decision email")
        return False
    return True


def _clinic_payload(db: Session, clinic: Clinic) -> dict:
    admin = db.scalar(
        select(User)
        .join(Role, User.role_id == Role.id)
        .where(User.clinic_id == clinic.id, Role.name == "Admin")
        .order_by(User.id)
    )
    return {
        "id": clinic.id,
        "name": clinic.name,
        "clinic_type": clinic.clinic_type,
        "logo_url": clinic.logo_url,
        "email": clinic.email,
        "phone": clinic.phone,
        "address": clinic.address,
        "city": clinic.city,
        "state": clinic.state,
        "country": clinic.country,
        "postal_code": clinic.postal_code,
        "registration_number": clinic.registration_number,
        "status": clinic.status,
        "created_at": clinic.created_at,
        "administrator_name": admin.full_name if admin else None,
        "administrator_email": admin.email if admin else None,
        "administrator_phone": admin.phone if admin else None,
    }


def _month_start(value: date) -> date:
    return value.replace(day=1)


def _months_back(value: date, count: int) -> list[date]:
    months = []
    year, month = value.year, value.month
    for _ in range(count - 1):
        month -= 1
        if month == 0:
            year -= 1
            month = 12
    for _ in range(count):
        months.append(date(year, month, 1))
        month += 1
        if month == 13:
            year += 1
            month = 1
    return months


def _date_value(value) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return datetime.fromisoformat(str(value)).date()


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    today = date.today()
    months = _months_back(today, 6)
    first_month = months[0]
    clinics = db.scalars(select(Clinic)).all()
    request_counts = dict(db.execute(
        select(ClinicRegistrationRequest.status, func.count(ClinicRegistrationRequest.id))
        .group_by(ClinicRegistrationRequest.status)
    ).all())
    doctor_counts = dict(db.execute(
        select(Doctor.clinic_id, func.count(Doctor.id)).group_by(Doctor.clinic_id)
    ).all())
    patient_counts = dict(db.execute(
        select(Patient.clinic_id, func.count(Patient.id)).group_by(Patient.clinic_id)
    ).all())
    appointment_counts = dict(db.execute(
        select(Appointment.clinic_id, func.count(Appointment.id)).group_by(Appointment.clinic_id)
    ).all())
    admin_count = db.scalar(
        select(func.count(User.id))
        .join(Role, User.role_id == Role.id)
        .where(Role.name == "Admin")
    ) or 0

    registration_by_day = db.execute(
        select(func.date(Clinic.created_at), func.count(Clinic.id))
        .where(Clinic.created_at >= first_month)
        .group_by(func.date(Clinic.created_at))
    ).all()
    appointment_by_day = db.execute(
        select(Appointment.appointment_date, func.count(Appointment.id))
        .where(
            Appointment.appointment_date >= first_month,
            Appointment.appointment_date <= today,
        )
        .group_by(Appointment.appointment_date)
    ).all()
    registrations = {}
    for day_value, count in registration_by_day:
        day = _date_value(day_value)
        key = (day.year, day.month)
        registrations[key] = registrations.get(key, 0) + count
    monthly_appointments = {}
    for day_value, count in appointment_by_day:
        day = _date_value(day_value)
        key = (day.year, day.month)
        monthly_appointments[key] = monthly_appointments.get(key, 0) + count

    clinic_stats = [
        {
            "id": clinic.id,
            "name": clinic.name,
            "status": clinic.status,
            "doctors": doctor_counts.get(clinic.id, 0),
            "patients": patient_counts.get(clinic.id, 0),
            "appointments": appointment_counts.get(clinic.id, 0),
        }
        for clinic in clinics
    ]
    active_count = sum(clinic.status == "Active" for clinic in clinics)
    inactive_count = len(clinics) - active_count
    return {
        "totals": {
            "clinics": len(clinics),
            "active_clinics": active_count,
            "inactive_clinics": inactive_count,
            "pending_registrations": request_counts.get("Pending", 0),
            "doctors": sum(doctor_counts.values()),
            "patients": sum(patient_counts.values()),
            "appointments": sum(appointment_counts.values()),
            "clinic_administrators": admin_count,
        },
        "clinic_registration_growth": [
            {
                "month": month.strftime("%b %Y"),
                "registrations": registrations.get((month.year, month.month), 0),
            }
            for month in months
        ],
        "monthly_appointments": [
            {
                "month": month.strftime("%b %Y"),
                "appointments": monthly_appointments.get((month.year, month.month), 0),
            }
            for month in months
        ],
        "clinic_appointments": [
            {"clinic": row["name"], "appointments": row["appointments"]}
            for row in clinic_stats
        ],
        "clinic_status": [
            {"status": "Active", "clinics": active_count},
            {"status": "Inactive", "clinics": inactive_count},
        ],
        "clinic_stats": clinic_stats,
    }


@router.get("/clinics")
def list_clinics(
    q: str | None = None,
    status: str | None = None,
    clinic_type: str | None = None,
    db: Session = Depends(get_db),
):
    query = select(Clinic)
    if q:
        query = query.where(
            Clinic.name.ilike(f"%{q.strip()}%")
            | Clinic.email.ilike(f"%{q.strip()}%")
            | Clinic.city.ilike(f"%{q.strip()}%")
            | Clinic.registration_number.ilike(f"%{q.strip()}%")
        )
    if status:
        query = query.where(Clinic.status == status)
    if clinic_type:
        query = query.where(Clinic.clinic_type == clinic_type)
    rows = db.scalars(query.order_by(Clinic.created_at.desc(), Clinic.id.desc())).all()
    return [_clinic_payload(db, clinic) for clinic in rows]


@router.get("/clinics/next-registration-number")
def get_next_clinic_registration_number(
    clinic_type: Literal["Clinic", "Hospital"] = Query(default="Clinic"),
    db: Session = Depends(get_db),
):
    return {"registration_number": _next_clinic_registration_number(db, clinic_type)}


@router.post("/clinics", status_code=201)
def create_clinic(
    payload: ClinicCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_email_delivery()
    values = payload.model_dump()
    values.pop("registration_number", None)
    admin_name = values.pop("administrator_name")
    admin_email = str(values.pop("administrator_email")).lower()
    admin_phone = values.pop("administrator_phone")
    clinic = Clinic(**values, status="Active")
    db.add(clinic)
    try:
        db.flush()
        clinic.registration_number = _next_clinic_registration_number(db, clinic.clinic_type)
        _, token = _make_clinic_admin(db, clinic, admin_name, admin_email, admin_phone)
        db.add(ClinicSubscription(
            clinic_id=clinic.id,
            plan="Free",
            status="Active",
            start_date=date.today(),
        ))
        _audit(db, user, "clinic.created", "clinic", clinic.id, f"Created {clinic.name}")
        db.commit()
        db.refresh(clinic)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Clinic name, registration number, or administrator email is already in use")
    email_sent = _send_admin_invitation(admin_email, token)
    return {
        "clinic": _clinic_payload(db, clinic),
        "activation_email_sent": email_sent,
        "development_activation_token": token if settings.debug else None,
    }


@router.post("/clinics/logo")
async def upload_clinic_logo(file: UploadFile = File(...)):
    content = await file.read(MAX_CLINIC_LOGO_SIZE + 1)
    if len(content) > MAX_CLINIC_LOGO_SIZE:
        raise HTTPException(413, "Logo image must be 5 MB or smaller")
    image_type = _clinic_logo_type(content)
    if image_type is None:
        raise HTTPException(415, "Upload a PNG, JPEG, GIF, or WebP image")
    extension, _ = image_type
    directory = _clinic_logo_directory()
    directory.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{extension}"
    (directory / filename).write_bytes(content)
    return {"logo_url": f"/api/public/clinic-logos/{filename}"}


@public_router.get("/clinic-logos/{filename}")
def get_clinic_logo(filename: str):
    path = _clinic_logo_file(filename)
    return FileResponse(
        path,
        media_type=CLINIC_LOGO_TYPES[path.suffix],
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.get("/clinics/{clinic_id}")
def get_clinic(clinic_id: int, db: Session = Depends(get_db)):
    clinic = db.get(Clinic, clinic_id)
    if not clinic:
        raise HTTPException(404, "Clinic not found")
    payload = _clinic_payload(db, clinic)
    payload["statistics"] = {
        "doctors": db.scalar(select(func.count(Doctor.id)).where(Doctor.clinic_id == clinic.id)) or 0,
        "patients": db.scalar(select(func.count(Patient.id)).where(Patient.clinic_id == clinic.id)) or 0,
        "appointments": db.scalar(select(func.count(Appointment.id)).where(Appointment.clinic_id == clinic.id)) or 0,
    }
    return payload


@router.patch("/clinics/{clinic_id}")
def update_clinic(
    clinic_id: int,
    payload: ClinicUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    clinic = db.get(Clinic, clinic_id)
    if not clinic:
        raise HTTPException(404, "Clinic not found")
    updates = payload.model_dump(exclude_unset=True)
    nullable_fields = {"logo_url", "postal_code"}
    for field, value in updates.items():
        if value is None and field not in nullable_fields:
            raise HTTPException(422, f"{field.replace('_', ' ').capitalize()} cannot be empty")
    if updates.get("name"):
        duplicate = db.scalar(select(Clinic.id).where(
            func.lower(Clinic.name) == updates["name"].strip().lower(),
            Clinic.id != clinic.id,
        ))
        if duplicate:
            raise HTTPException(409, "Clinic name is already in use")
    for field, value in updates.items():
        setattr(clinic, field, value.strip() if isinstance(value, str) else value)
    _audit(db, user, "clinic.updated", "clinic", clinic.id, f"Updated {clinic.name}")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Clinic information conflicts with an existing record")
    db.refresh(clinic)
    return _clinic_payload(db, clinic)


@router.patch("/clinics/{clinic_id}/status")
def update_clinic_status(
    clinic_id: int,
    payload: ClinicStatusUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    clinic = db.get(Clinic, clinic_id)
    if not clinic:
        raise HTTPException(404, "Clinic not found")
    old_status = clinic.status
    clinic.status = payload.status
    _audit(
        db,
        user,
        "clinic.status_changed",
        "clinic",
        clinic.id,
        f"Changed status from {old_status} to {clinic.status}",
    )
    db.commit()
    return _clinic_payload(db, clinic)


@router.delete("/clinics/{clinic_id}", status_code=204)
def delete_clinic(
    clinic_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    clinic = db.get(Clinic, clinic_id)
    if not clinic:
        raise HTTPException(404, "Clinic not found")
    clinic_name = clinic.name
    clinic_registration_number = clinic.registration_number
    clinic_user_ids = select(User.id).where(User.clinic_id == clinic.id)
    department_ids = select(Department.id).where(Department.clinic_id == clinic.id)
    doctor_ids = select(Doctor.id).where(Doctor.clinic_id == clinic.id)
    patient_ids = select(Patient.id).where(Patient.clinic_id == clinic.id)
    appointment_ids = select(Appointment.id).where(or_(
        Appointment.clinic_id == clinic.id,
        Appointment.patient_id.in_(patient_ids),
        Appointment.doctor_id.in_(doctor_ids),
        Appointment.alternative_doctor_id.in_(doctor_ids),
        Appointment.department_id.in_(department_ids),
    ))
    consultation_ids = select(Consultation.id).where(
        or_(
            Consultation.appointment_id.in_(appointment_ids),
            Consultation.doctor_id.in_(doctor_ids),
        )
    )
    prescription_ids = select(Prescription.id).where(
        Prescription.consultation_id.in_(consultation_ids)
    )

    try:
        db.execute(update(AuditLog).where(
            AuditLog.user_id.in_(clinic_user_ids),
        ).values(user_id=None))
        db.execute(update(ClinicRegistrationRequest).where(
            ClinicRegistrationRequest.reviewed_by.in_(clinic_user_ids),
        ).values(reviewed_by=None))
        db.execute(update(Appointment).where(
            Appointment.created_by.in_(clinic_user_ids),
            Appointment.id.not_in(appointment_ids),
        ).values(created_by=None))
        db.execute(delete(Notification).where(or_(
            Notification.user_id.in_(clinic_user_ids),
            Notification.appointment_id.in_(appointment_ids),
        )))
        db.execute(delete(PasswordResetToken).where(
            PasswordResetToken.user_id.in_(clinic_user_ids),
        ))
        db.execute(delete(AppointmentStatusHistory).where(
            AppointmentStatusHistory.appointment_id.in_(appointment_ids),
        ))
        db.execute(delete(PatientMedicalHistory).where(
            PatientMedicalHistory.patient_id.in_(patient_ids),
        ))
        db.execute(delete(DoctorSchedule).where(DoctorSchedule.doctor_id.in_(doctor_ids)))
        db.execute(delete(DoctorBreak).where(DoctorBreak.doctor_id.in_(doctor_ids)))
        db.execute(delete(DoctorBlockedDate).where(DoctorBlockedDate.doctor_id.in_(doctor_ids)))
        db.execute(delete(PrescriptionItem).where(
            PrescriptionItem.prescription_id.in_(prescription_ids),
        ))
        db.execute(delete(Prescription).where(
            Prescription.id.in_(prescription_ids),
        ))
        db.execute(delete(Consultation).where(
            Consultation.id.in_(consultation_ids),
        ))
        db.execute(delete(Appointment).where(Appointment.id.in_(appointment_ids)))
        db.execute(delete(Patient).where(Patient.id.in_(patient_ids)))
        db.execute(delete(Doctor).where(Doctor.id.in_(doctor_ids)))
        db.execute(delete(Department).where(Department.id.in_(department_ids)))
        db.execute(delete(ClinicSubscription).where(
            ClinicSubscription.clinic_id == clinic.id,
        ))
        db.execute(delete(User).where(User.id.in_(clinic_user_ids)))
        if clinic_registration_number:
            db.execute(delete(ClinicRegistrationRequest).where(
                ClinicRegistrationRequest.registration_number == clinic_registration_number,
            ))
        db.delete(clinic)
        _audit(db, user, "clinic.deleted", "clinic", clinic.id, f"Deleted clinic {clinic_name} and linked records")
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        logger.exception("Could not delete clinic %s because related data remains", clinic_id)
        raise HTTPException(409, "Clinic and linked records could not be deleted; no changes were saved") from exc


@router.get("/clinic-requests", response_model=list[ClinicRegistrationRequestResponse])
def list_clinic_requests(
    status: str | None = Query(default=None, pattern="^(Pending|Approved|Rejected)$"),
    db: Session = Depends(get_db),
):
    query = select(ClinicRegistrationRequest)
    if status:
        query = query.where(ClinicRegistrationRequest.status == status)
    return db.scalars(
        query.order_by(ClinicRegistrationRequest.created_at.desc(), ClinicRegistrationRequest.id.desc())
    ).all()


@router.post("/clinic-requests/{request_id}/approve")
def approve_clinic_request(
    request_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    request = db.get(ClinicRegistrationRequest, request_id)
    if not request:
        raise HTTPException(404, "Clinic registration request not found")
    if request.status != "Pending":
        raise HTTPException(409, "Clinic registration request has already been reviewed")
    existing_account = db.scalar(
        select(User).where(func.lower(User.email) == request.administrator_email.lower())
    )
    login_ready = bool(
        existing_account
        and existing_account.role.name == "Admin"
        and existing_account.clinic_id is None
        and not existing_account.is_active
        and not existing_account.activation_pending
    )
    if not login_ready:
        _require_email_delivery()
    clinic = Clinic(
        name=request.clinic_name,
        clinic_type=request.clinic_type,
        logo_url=request.logo_url,
        email=request.email,
        phone=request.phone,
        address=request.address,
        city=request.city,
        state=request.state,
        country=request.country,
        postal_code=request.postal_code,
        registration_number=request.registration_number,
        status="Active",
    )
    db.add(clinic)
    try:
        db.flush()
        account = existing_account
        token = None
        if login_ready and account:
            account.clinic_id = clinic.id
            account.full_name = request.administrator_name
            account.phone = request.administrator_phone
            account.is_active = True
        else:
            _, token = _make_clinic_admin(
                db,
                clinic,
                request.administrator_name,
                request.administrator_email,
                request.administrator_phone,
            )
        db.add(ClinicSubscription(
            clinic_id=clinic.id,
            plan="Free",
            status="Active",
            start_date=date.today(),
        ))
        request.status = "Approved"
        request.reviewed_by = user.id
        request.reviewed_at = datetime.now(timezone.utc).replace(tzinfo=None)
        _audit(db, user, "clinic_request.approved", "clinic_request", request.id, clinic.name)
        db.commit()
        db.refresh(clinic)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Clinic registration number, name, or administrator email conflicts with an existing account")
    activation_sent = _send_admin_invitation(request.administrator_email, token) if token else False
    notice_sent = _send_registration_notice(
        request.administrator_email,
        True,
        request.clinic_name,
    )
    return {
        "clinic": _clinic_payload(db, clinic),
        "activation_email_sent": activation_sent,
        "applicant_notified": notice_sent,
        "login_ready": token is None,
        "development_activation_token": token if settings.debug and token else None,
    }


@router.post("/clinic-requests/{request_id}/reject")
def reject_clinic_request(
    request_id: int,
    payload: ClinicRejection,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    request = db.get(ClinicRegistrationRequest, request_id)
    if not request:
        raise HTTPException(404, "Clinic registration request not found")
    if request.status != "Pending":
        raise HTTPException(409, "Clinic registration request has already been reviewed")
    request.status = "Rejected"
    request.rejection_reason = payload.reason.strip()
    request.reviewed_by = user.id
    request.reviewed_at = datetime.now(timezone.utc).replace(tzinfo=None)
    _audit(db, user, "clinic_request.rejected", "clinic_request", request.id, payload.reason.strip())
    db.commit()
    notice_sent = _send_registration_notice(
        request.administrator_email,
        False,
        request.clinic_name,
        request.rejection_reason,
    )
    return {"status": request.status, "applicant_notified": notice_sent}


@router.get("/clinic-administrators")
def list_clinic_administrators(
    q: str | None = None,
    db: Session = Depends(get_db),
):
    query = (
        select(User, Clinic)
        .join(Role, User.role_id == Role.id)
        .join(Clinic, User.clinic_id == Clinic.id)
        .where(Role.name == "Admin")
    )
    if q:
        query = query.where(
            User.full_name.ilike(f"%{q.strip()}%")
            | User.email.ilike(f"%{q.strip()}%")
            | Clinic.name.ilike(f"%{q.strip()}%")
        )
    return [
        {
            "id": admin.id,
            "full_name": admin.full_name,
            "email": admin.email,
            "phone": admin.phone,
            "is_active": admin.is_active,
            "activation_pending": admin.activation_pending,
            "clinic_id": clinic.id,
            "clinic_name": clinic.name,
            "clinic_status": clinic.status,
        }
        for admin, clinic in db.execute(query.order_by(Clinic.name, User.full_name)).all()
    ]


@router.patch("/clinic-administrators/{user_id}/status")
def update_clinic_administrator_status(
    user_id: int,
    payload: UserStatusUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    account = db.scalar(
        select(User)
        .join(Role, User.role_id == Role.id)
        .where(User.id == user_id, Role.name == "Admin")
    )
    if not account:
        raise HTTPException(404, "Clinic administrator not found")
    if payload.is_active and account.activation_pending:
        raise HTTPException(409, "Administrator must set their password from the activation email first")
    clinic = db.get(Clinic, account.clinic_id) if account.clinic_id else None
    if payload.is_active and (not clinic or clinic.status != "Active"):
        raise HTTPException(409, "Activate the clinic before activating its administrator")
    account.is_active = payload.is_active
    _audit(
        db,
        user,
        "clinic_admin.status_changed",
        "user",
        account.id,
        f"Set active={payload.is_active}",
    )
    db.commit()
    return {
        "id": account.id,
        "is_active": account.is_active,
        "activation_pending": account.activation_pending,
    }


@router.get("/overview")
def clinic_overviews(db: Session = Depends(get_db)):
    return [
        {
            "id": clinic.id,
            "clinic_name": clinic.name,
            "clinic_type": clinic.clinic_type,
            "status": clinic.status,
            "registration_date": clinic.created_at,
            "doctors": db.scalar(select(func.count(Doctor.id)).where(Doctor.clinic_id == clinic.id)) or 0,
            "patients": db.scalar(select(func.count(Patient.id)).where(Patient.clinic_id == clinic.id)) or 0,
            "appointments": db.scalar(select(func.count(Appointment.id)).where(Appointment.clinic_id == clinic.id)) or 0,
        }
        for clinic in db.scalars(select(Clinic).order_by(Clinic.name)).all()
    ]


@router.get("/subscriptions")
def list_subscriptions(db: Session = Depends(get_db)):
    rows = db.execute(
        select(ClinicSubscription, Clinic)
        .join(Clinic, ClinicSubscription.clinic_id == Clinic.id)
        .order_by(Clinic.name)
    ).all()
    return [
        {
            "id": subscription.id,
            "clinic_id": clinic.id,
            "clinic_name": clinic.name,
            "plan": subscription.plan,
            "status": subscription.status,
            "start_date": subscription.start_date,
            "expiry_date": subscription.expiry_date,
        }
        for subscription, clinic in rows
    ]


@router.put("/subscriptions/{clinic_id}")
def update_subscription(
    clinic_id: int,
    payload: ClinicSubscriptionUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    clinic = db.get(Clinic, clinic_id)
    if not clinic:
        raise HTTPException(404, "Clinic not found")
    if payload.expiry_date and payload.expiry_date < payload.start_date:
        raise HTTPException(422, "Expiry date cannot be before the subscription start date")
    subscription = db.scalar(select(ClinicSubscription).where(
        ClinicSubscription.clinic_id == clinic_id,
    ))
    if not subscription:
        subscription = ClinicSubscription(clinic_id=clinic_id, **payload.model_dump())
        db.add(subscription)
    else:
        for field, value in payload.model_dump().items():
            setattr(subscription, field, value)
    _audit(db, user, "subscription.updated", "clinic", clinic_id, f"{payload.plan}/{payload.status}")
    db.commit()
    db.refresh(subscription)
    return {
        "id": subscription.id,
        "clinic_id": clinic.id,
        "clinic_name": clinic.name,
        "plan": subscription.plan,
        "status": subscription.status,
        "start_date": subscription.start_date,
        "expiry_date": subscription.expiry_date,
    }


@router.get("/notifications")
def list_notifications(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows = db.scalars(
        select(Notification)
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(100)
    ).all()
    return [
        {
            "id": row.id,
            "subject": row.subject,
            "message": row.message,
            "is_read": row.is_read,
            "created_at": row.created_at,
        }
        for row in rows
    ]


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    notification = db.scalar(select(Notification).where(
        Notification.id == notification_id,
        Notification.user_id == user.id,
    ))
    if not notification:
        raise HTTPException(404, "Notification not found")
    notification.is_read = True
    db.commit()
    return {"id": notification.id, "is_read": notification.is_read}


@router.get("/audit-logs")
def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(AuditLog)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": row.id,
            "user_id": row.user_id,
            "action": row.action,
            "entity_type": row.entity_type,
            "entity_id": row.entity_id,
            "details": row.details,
            "created_at": row.created_at,
        }
        for row in rows
    ]


@router.get("/settings")
def platform_settings():
    return {
        "clinic_registration_policy": "Self-registration stays pending until a Super Admin approves it",
        "activation_email_configured": _email_delivery_ready(),
        "payment_gateway": "Not configured",
    }


@public_router.get("/clinics")
def public_clinics(db: Session = Depends(get_db)):
    return [
        {
            "id": clinic.id,
            "name": clinic.name,
            "clinic_type": clinic.clinic_type,
            "city": clinic.city,
            "country": clinic.country,
        }
        for clinic in db.scalars(
            select(Clinic).where(Clinic.status == "Active").order_by(Clinic.name)
        ).all()
    ]


@public_router.get("/clinics/next-registration-number")
def public_next_registration_number(
    clinic_type: Literal["Clinic", "Hospital"] = Query(default="Clinic"),
    db: Session = Depends(get_db),
):
    return {"registration_number": _next_clinic_registration_number(db, clinic_type)}


@public_router.post("/clinic-registration", status_code=201)
def submit_clinic_registration(
    payload: ClinicRegistrationRequestCreate,
    db: Session = Depends(get_db),
):
    values = payload.model_dump()
    password = values.pop("password")
    values.pop("registration_number", None)
    values["clinic_name"] = values.pop("name")
    values["email"] = str(values["email"]).lower()
    values["administrator_email"] = str(values["administrator_email"]).lower()
    registration_number = _next_clinic_registration_number(db, values["clinic_type"])

    if db.scalar(select(Clinic.id).where(func.lower(Clinic.name) == values["clinic_name"].lower())):
        raise HTTPException(409, "A clinic or hospital with this name already exists")
    if db.scalar(select(ClinicRegistrationRequest.id).where(
        func.lower(ClinicRegistrationRequest.clinic_name) == values["clinic_name"].lower(),
        ClinicRegistrationRequest.status == "Pending",
    )):
        raise HTTPException(409, "A registration request for this name is already waiting for approval")
    if db.scalar(select(ClinicRegistrationRequest.id).where(
        func.lower(ClinicRegistrationRequest.administrator_email) == values["administrator_email"],
        ClinicRegistrationRequest.status == "Pending",
    )):
        raise HTTPException(409, "A registration request for this administrator is already waiting for approval")

    admin_role = db.scalar(select(Role).where(Role.name == "Admin"))
    if not admin_role:
        raise HTTPException(500, "Clinic Admin role is missing")
    account = db.scalar(select(User).where(func.lower(User.email) == values["administrator_email"]))
    if account and (account.is_active or account.clinic_id is not None or account.role.name != "Admin"):
        raise HTTPException(409, "Administrator email is already registered. Sign in or use a different email.")

    request = ClinicRegistrationRequest(
        **values,
        registration_number=registration_number,
        status="Pending",
    )
    if account:
        account.full_name = values["administrator_name"]
        account.phone = values["administrator_phone"]
        account.password_hash = hash_password(password)
        account.role_id = admin_role.id
        account.clinic_id = None
        account.is_active = False
        account.activation_pending = False
    else:
        account = User(
            role_id=admin_role.id,
            clinic_id=None,
            email=values["administrator_email"],
            password_hash=hash_password(password),
            full_name=values["administrator_name"],
            phone=values["administrator_phone"],
            is_active=False,
            activation_pending=False,
        )
        db.add(account)
    db.add(request)
    try:
        super_admin_ids = db.scalars(
            select(User.id)
            .join(Role, User.role_id == Role.id)
            .where(Role.name == "SuperAdmin", User.is_active == True)
        ).all()
        for admin_id in super_admin_ids:
            db.add(Notification(
                user_id=admin_id,
                subject="Clinic registration request",
                message=f"{values['clinic_name']} ({registration_number}) is waiting for approval.",
            ))
        db.commit()
        db.refresh(request)
        db.refresh(account)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Clinic name or administrator email conflicts with an existing account")

    organization = "hospital" if values["clinic_type"] == "Hospital" else "clinic"
    return {
        "id": request.id,
        "status": request.status,
        "registration_number": registration_number,
        "user_id": account.id,
        "message": (
            f"Registration submitted as {registration_number}. "
            f"The administrator can sign in after this {organization} is approved."
        ),
    }
