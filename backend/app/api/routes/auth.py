import hashlib
import logging
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.email import send_email
from app.core.identifiers import patient_code_for_id
from app.core.patient_records import find_duplicate_patient
from app.core.security import create_access_token, hash_password, verify_password
from app.database import get_db
from app.api.deps import get_current_user
from app.models.models import (
    Clinic, ClinicRegistrationRequest, Doctor, DoctorRegistrationRequest,
    PasswordResetToken, Patient, Role, User,
)
from app.schemas.schemas import (
    DoctorRegistrationRequestCreate, DoctorRegistrationRequestResponse,
    ForgotPasswordRequest, LoginRequest, ProfileResponse, ProfileUpdate,
    RegisterRequest, ResetPasswordRequest, TokenResponse, UserResponse,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])
logger = logging.getLogger(__name__)


def _send_reset_email(recipient: str, reset_url: str):
    send_email(
        recipient,
        "Reset your Smart Clinic password",
        "Use this link within 30 minutes to reset your Smart Clinic password:\n\n"
        f"{reset_url}\n\nIf you did not request this, you can ignore this email."
    )


@router.post("/register", response_model=UserResponse, status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    full_name = payload.full_name.strip()
    phone = payload.phone.strip()
    email = str(payload.email).strip().lower()
    if len(full_name) < 2:
        raise HTTPException(422, "Full name must contain at least two characters")
    if not phone:
        raise HTTPException(422, "Phone number is required")
    if db.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise HTTPException(409, "Email is already registered. Please sign in or use a different email.")
    if db.scalar(select(Patient.id).where(func.lower(Patient.email) == email)):
        raise HTTPException(409, "This email is already on a patient record. Contact the clinic to link your account.")
    role = db.scalar(select(Role).where(Role.name == "Patient"))
    if not role:
        raise HTTPException(500, "Patient role is missing")
    clinic_id = payload.clinic_id
    if clinic_id is None:
        active_clinics = db.scalars(
            select(Clinic.id).where(Clinic.status == "Active").order_by(Clinic.id)
        ).all()
        if len(active_clinics) != 1:
            raise HTTPException(422, "Choose a clinic to create your patient account")
        clinic_id = active_clinics[0]
    clinic = db.get(Clinic, clinic_id)
    if not clinic or clinic.status != "Active":
        raise HTTPException(404, "Active clinic not found")
    if find_duplicate_patient(
        db,
        full_name=full_name,
        phone=phone,
        email=None,
        clinic_id=clinic.id,
    ):
        raise HTTPException(409, "A patient record with this name and phone already exists. Contact the clinic.")
    user = User(
        role_id=role.id,
        clinic_id=clinic.id,
        email=email,
        password_hash=hash_password(payload.password),
        full_name=full_name,
        phone=phone,
    )
    db.add(user)
    try:
        db.flush()
        patient = Patient(
            patient_code=f"TMP-{uuid4().hex[:16]}",
            clinic_id=clinic.id,
            user_id=user.id,
            full_name=full_name,
            phone=phone,
            email=email,
            country=payload.country.strip(),
        )
        db.add(patient)
        db.flush()
        patient.patient_code = patient_code_for_id(patient.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email is already registered. Please sign in or use a different email.")
    db.refresh(user)
    return UserResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role="Patient",
        clinic_id=user.clinic_id,
        phone=user.phone,
    )


@router.post(
    "/register-doctor",
    response_model=DoctorRegistrationRequestResponse,
    status_code=201,
)
def register_doctor(
    payload: DoctorRegistrationRequestCreate,
    db: Session = Depends(get_db),
):
    full_name = payload.full_name.strip()
    email = str(payload.email).strip().lower()
    phone = payload.phone.strip()
    registration_number = payload.registration_number.strip()
    clinic = db.get(Clinic, payload.clinic_id)
    if not clinic or clinic.status != "Active":
        raise HTTPException(404, "Active clinic not found")
    if db.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise HTTPException(409, "Email is already registered")
    if db.scalar(select(Doctor.id).where(
        Doctor.registration_number == registration_number,
    )):
        raise HTTPException(409, "Doctor registration number is already registered")
    if db.scalar(select(DoctorRegistrationRequest.id).where(
        DoctorRegistrationRequest.clinic_id == clinic.id,
        func.lower(DoctorRegistrationRequest.email) == email,
        DoctorRegistrationRequest.status == "Pending",
    )):
        raise HTTPException(409, "A doctor registration request is already pending for this email")
    if db.scalar(select(DoctorRegistrationRequest.id).where(
        DoctorRegistrationRequest.registration_number == registration_number,
        DoctorRegistrationRequest.status == "Pending",
    )):
        raise HTTPException(409, "A doctor registration request is already pending for this registration number")

    request = DoctorRegistrationRequest(
        clinic_id=clinic.id,
        full_name=full_name,
        email=email,
        password_hash=hash_password(payload.password),
        phone=phone,
        registration_number=registration_number,
        specialization=payload.specialization.strip() if payload.specialization else None,
        qualification=payload.qualification.strip() if payload.qualification else None,
        address=payload.address.strip() if payload.address else None,
        city=payload.city.strip(),
        state=payload.state.strip(),
        country=payload.country.strip(),
    )
    db.add(request)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A doctor registration request with these details already exists")
    db.refresh(request)
    return request


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    if not user.is_active:
        if user.role.name == "Admin" and user.clinic_id is None:
            latest_request = db.scalar(
                select(ClinicRegistrationRequest)
                .where(func.lower(ClinicRegistrationRequest.administrator_email) == email)
                .order_by(ClinicRegistrationRequest.id.desc())
            )
            if latest_request and latest_request.status == "Rejected":
                raise HTTPException(403, "Your clinic registration was not approved")
            raise HTTPException(403, "Your clinic registration is waiting for approval")
        raise HTTPException(403, "Account is inactive")
    if user.role.name != "SuperAdmin":
        clinic = db.get(Clinic, user.clinic_id) if user.clinic_id else None
        if not clinic or clinic.status != "Active":
            raise HTTPException(403, "Your clinic account is inactive")
    return TokenResponse(
        access_token=create_access_token(str(user.id), user.role.name),
        role=user.role.name,
        full_name=user.full_name,
        clinic_id=user.clinic_id,
    )


@router.post("/forgot-password", status_code=202)
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    smtp_configured = bool(
        settings.smtp_host
        and settings.email_from
        and (bool(settings.smtp_username) == bool(settings.smtp_password))
    )
    if not smtp_configured and not settings.debug:
        raise HTTPException(503, "Password reset delivery is not configured")

    user = db.scalar(select(User).where(User.email == str(payload.email)))
    development_reset_token = None
    if user and (user.is_active or user.activation_pending):
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        reset_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(reset_token.encode()).hexdigest()
        db.execute(
            update(PasswordResetToken)
            .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
            .values(used_at=now)
        )
        db.add(PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=now + timedelta(minutes=30),
        ))
        db.commit()
        reset_url = f"{settings.frontend_url.rstrip('/')}/reset-password?token={reset_token}"

        if settings.debug:
            logger.info("Development password reset token generated for %s", user.email)
            development_reset_token = reset_token
        elif smtp_configured:
            try:
                _send_reset_email(user.email, reset_url)
            except (OSError, smtplib.SMTPException):
                logger.exception("Could not deliver a password reset email")

    response = {"message": "If an active account matches that email, password reset instructions will be sent."}
    if settings.debug and development_reset_token:
        response["development_reset_token"] = development_reset_token
    return response


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    token_hash = hashlib.sha256(payload.token.encode()).hexdigest()
    reset_record = db.scalar(
        select(PasswordResetToken)
        .where(
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.expires_at > now,
            PasswordResetToken.used_at.is_(None),
        )
        .with_for_update()
    )
    if not reset_record:
        raise HTTPException(400, "Reset link is invalid or expired")

    user = db.get(User, reset_record.user_id)
    if not user or (not user.is_active and not user.activation_pending):
        raise HTTPException(400, "Reset link is invalid or expired")
    reset_record.used_at = now
    user.password_hash = hash_password(payload.new_password)
    if user.activation_pending:
        user.is_active = True
        user.activation_pending = False
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    db.commit()
    return {"message": "Password reset successfully. You can now sign in."}


@router.post("/logout")
def logout():
    return {"message": "Logged out"}


def _profile_response(user: User, db: Session):
    patient = db.scalar(select(Patient).where(Patient.user_id == user.id))
    doctor = db.scalar(select(Doctor).where(Doctor.user_id == user.id))
    return ProfileResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role.name,
        clinic_id=user.clinic_id,
        phone=user.phone,
        whatsapp_opt_in=user.whatsapp_opt_in,
        patient_id=patient.id if patient else None,
        patient_code=patient.patient_code if patient else None,
        patient_email=patient.email if patient else None,
        patient_phone=patient.phone if patient else None,
        date_of_birth=patient.date_of_birth if patient else None,
        gender=patient.gender if patient else None,
        address=patient.address if patient else doctor.address if doctor else None,
        city=patient.city if patient else doctor.city if doctor else None,
        state=patient.state if patient else doctor.state if doctor else None,
        country=patient.country if patient else doctor.country if doctor else None,
        specialization=doctor.specialization if doctor else None,
        qualification=doctor.qualification if doctor else None,
        department_name=doctor.department.name if doctor else None,
        registration_number=doctor.registration_number if doctor else None,
        bio=doctor.bio if doctor else None,
        consultation_fee=float(doctor.consultation_fee) if doctor else None,
        consultation_fee_currency=doctor.consultation_fee_currency if doctor else None,
    )


@router.get("/me", response_model=ProfileResponse)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _profile_response(user, db)


@router.patch("/me", response_model=ProfileResponse)
def update_profile(
    payload: ProfileUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    updates = payload.model_dump(exclude_unset=True)
    patient_fields = {"date_of_birth", "gender"}
    location_fields = {"city", "state", "country"}
    supplied_patient_fields = patient_fields.intersection(updates)
    supplied_location_fields = location_fields.intersection(updates)
    if supplied_patient_fields and user.role.name != "Patient":
        raise HTTPException(403, "Only patients can update patient-specific profile fields")
    if supplied_location_fields and user.role.name not in {"Patient", "Doctor"}:
        raise HTTPException(403, "Only patients and doctors can update location fields")
    if "bio" in updates and user.role.name != "Doctor":
        raise HTTPException(403, "Only doctors can update their bio")
    if "whatsapp_opt_in" in updates and user.role.name not in {"Patient", "Doctor"}:
        raise HTTPException(403, "Only patients and doctors can update WhatsApp preferences")
    if "address" in updates and user.role.name not in {"Patient", "Doctor"}:
        raise HTTPException(403, "Only patients and doctors can update their address")

    if "full_name" in updates:
        if updates["full_name"] is None:
            raise HTTPException(422, "Full name cannot be empty")
        user.full_name = updates["full_name"]
    if "phone" in updates:
        user.phone = updates["phone"]
        if user.role.name == "Patient":
            patient = db.scalar(select(Patient).where(Patient.user_id == user.id))
            if patient:
                patient.phone = updates["phone"] or ""
    if "whatsapp_opt_in" in updates:
        if updates["whatsapp_opt_in"] is None:
            raise HTTPException(422, "WhatsApp preference must be true or false")
        user.whatsapp_opt_in = updates["whatsapp_opt_in"]

    if (
        supplied_patient_fields
        or (supplied_location_fields and user.role.name == "Patient")
        or ("address" in updates and user.role.name == "Patient")
    ):
        patient = db.scalar(select(Patient).where(Patient.user_id == user.id))
        if not patient:
            raise HTTPException(404, "Patient profile not found")
        fields = supplied_patient_fields
        if user.role.name == "Patient":
            fields |= supplied_location_fields
            if "address" in updates:
                fields.add("address")
        for field in fields:
            setattr(patient, field, updates[field])

    if (supplied_location_fields or "address" in updates or "bio" in updates) and user.role.name == "Doctor":
        doctor = db.scalar(select(Doctor).where(Doctor.user_id == user.id))
        if not doctor:
            raise HTTPException(404, "Doctor profile not found")
        if supplied_location_fields:
            location = {
                field: updates.get(field, getattr(doctor, field))
                for field in location_fields
            }
            if any(not isinstance(value, str) or not value.strip() for value in location.values()):
                raise HTTPException(422, "City, state/province, and country are required")
            for field in supplied_location_fields:
                setattr(doctor, field, location[field].strip())
        if "address" in updates:
            doctor.address = updates["address"].strip() if updates["address"] else None
        if "bio" in updates:
            doctor.bio = updates["bio"].strip() if updates["bio"] else None

    db.commit()
    db.refresh(user)
    return _profile_response(user, db)
