from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from datetime import datetime, timezone
from uuid import uuid4

from app.api.deps import require_roles
from app.core.identifiers import patient_code_for_id
from app.core.patient_records import find_duplicate_patient
from app.core.security import hash_password
from app.database import get_db
from app.models.models import (
    Department, Doctor, DoctorRegistrationRequest, Patient, Role, User,
)
from app.schemas.schemas import (
    DepartmentCreate, DepartmentResponse, DepartmentUpdate, DoctorCreate,
    DoctorFeeUpdate, DoctorRegistrationDecision,
    DoctorRegistrationRejection, DoctorRegistrationRequestResponse,
    DoctorResponse, DoctorUpdate, PatientAccountCreate, PatientResponse, PatientUpdate,
)

router = APIRouter(tags=["Management"])


def _doctor_location(payload):
    location = {
        field: getattr(payload, field).strip()
        for field in ("city", "state", "country")
    }
    if not all(location.values()):
        raise HTTPException(422, "Doctor city, state/province, and country are required")
    return location


@router.get("/departments", response_model=list[DepartmentResponse])
def list_departments(
    db: Session = Depends(get_db),
    user=Depends(require_roles("Admin", "Receptionist", "Doctor", "Patient")),
):
    rows = db.scalars(select(Department).where(
        Department.clinic_id == user.clinic_id,
        Department.is_active,
    )).all()
    return rows


@router.post("/departments", response_model=DepartmentResponse)
def create_department(payload: DepartmentCreate, db: Session = Depends(get_db), user=Depends(require_roles("Admin"))):
    if db.scalar(select(Department).where(
        Department.clinic_id == user.clinic_id,
        Department.name == payload.name,
    )):
        raise HTTPException(409, "Department already exists")
    row = Department(clinic_id=user.clinic_id, **payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.put("/departments/{department_id}", response_model=DepartmentResponse)
def update_department(
    department_id: int,
    payload: DepartmentUpdate,
    db: Session = Depends(get_db),
    user=Depends(require_roles("Admin")),
):
    row = db.scalar(select(Department).where(
        Department.id == department_id,
        Department.clinic_id == user.clinic_id,
    ))
    if not row:
        raise HTTPException(404, "Department not found")
    duplicate = db.scalar(select(Department).where(
        Department.clinic_id == user.clinic_id,
        Department.name == payload.name,
        Department.id != department_id,
    ))
    if duplicate:
        raise HTTPException(409, "Department already exists")
    row.name = payload.name
    row.description = payload.description
    db.commit()
    db.refresh(row)
    return row


@router.get("/patients", response_model=list[PatientResponse])
def list_patients(db: Session = Depends(get_db), user=Depends(require_roles("Admin", "Receptionist", "Doctor"))):
    return db.scalars(select(Patient).where(
        Patient.clinic_id == user.clinic_id,
        Patient.is_active,
    )).all()


@router.post("/patients", response_model=PatientResponse)
def create_patient(
    payload: PatientAccountCreate,
    db: Session = Depends(get_db),
    user=Depends(require_roles("Admin", "Receptionist")),
):
    full_name = payload.full_name.strip()
    phone = payload.phone.strip()
    if len(full_name) < 2:
        raise HTTPException(422, "Full name must contain at least two characters")
    if not phone:
        raise HTTPException(422, "Phone number is required")
    email = str(payload.email).strip().lower()
    if db.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise HTTPException(409, "An account with this email already exists")
    if find_duplicate_patient(
        db,
        full_name=full_name,
        phone=phone,
        email=email,
        clinic_id=user.clinic_id,
    ):
        raise HTTPException(409, "A patient with this email or matching name and phone already exists")

    role = db.scalar(select(Role).where(Role.name == "Patient"))
    if not role:
        raise HTTPException(500, "Patient role is missing")

    user = User(
        role_id=role.id,
        clinic_id=user.clinic_id,
        email=email,
        password_hash=hash_password(payload.password),
        full_name=full_name,
        phone=phone,
    )
    db.add(user)
    try:
        db.flush()
        patient_data = payload.model_dump(exclude={"password"})
        patient_data["email"] = email
        patient_data["full_name"] = full_name
        patient_data["phone"] = phone
        row = Patient(
            clinic_id=user.clinic_id,
            patient_code=f"TMP-{uuid4().hex[:16]}",
            user_id=user.id,
            **patient_data,
        )
        db.add(row)
        db.flush()
        row.patient_code = patient_code_for_id(row.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A patient account with these details already exists")
    db.refresh(row)
    return row


@router.put("/patients/{patient_id}", response_model=PatientResponse)
def update_patient(
    patient_id: int,
    payload: PatientUpdate,
    db: Session = Depends(get_db),
    user=Depends(require_roles("Admin")),
):
    row = db.scalar(select(Patient).where(
        Patient.id == patient_id,
        Patient.clinic_id == user.clinic_id,
    ))
    if not row:
        raise HTTPException(404, "Patient not found")
    linked_user = db.get(User, row.user_id) if row.user_id else None
    email = str(payload.email).strip().lower() if payload.email else None
    if linked_user:
        if email is None:
            raise HTTPException(422, "Email is required for a patient account")
    if email:
        user_query = select(User.id).where(func.lower(User.email) == email)
        if linked_user:
            user_query = user_query.where(User.id != linked_user.id)
        if db.scalar(user_query):
            raise HTTPException(409, "Email address already exists")
    if find_duplicate_patient(
        db,
        full_name=payload.full_name,
        phone=payload.phone,
        email=email,
        clinic_id=user.clinic_id,
        exclude_id=patient_id,
    ):
        raise HTTPException(409, "A patient with this email or matching name and phone already exists")
    if linked_user:
        linked_user.full_name = payload.full_name
        linked_user.email = email
        linked_user.phone = payload.phone
    updates = payload.model_dump()
    updates["email"] = email
    for field, value in updates.items():
        setattr(row, field, value)
    db.commit()
    db.refresh(row)
    return row


@router.get("/patients/{patient_id}", response_model=PatientResponse)
def get_patient(
    patient_id: int,
    db: Session = Depends(get_db),
    user=Depends(require_roles("Admin", "Receptionist", "Doctor")),
):
    row = db.scalar(select(Patient).where(
        Patient.id == patient_id,
        Patient.clinic_id == user.clinic_id,
    ))
    if not row:
        raise HTTPException(404, "Patient not found")
    return row


@router.get("/doctors", response_model=list[DoctorResponse])
def list_doctors(
    db: Session = Depends(get_db),
    user=Depends(require_roles("Admin", "Receptionist", "Doctor", "Patient")),
):
    can_view_full_directory = user.role.name in {"Admin", "Receptionist"}
    rows = db.scalars(select(Doctor).where(Doctor.clinic_id == user.clinic_id)).all()
    return [
        DoctorResponse(
            id=r.id, department_id=r.department_id, registration_number=r.registration_number,
            gender=r.gender, specialization=r.specialization, qualification=r.qualification, bio=r.bio,
            address=r.address if can_view_full_directory else None,
            city=r.city, state=r.state, country=r.country,
            phone=r.user.phone if can_view_full_directory else None,
            consultation_fee=float(r.consultation_fee),
            consultation_fee_currency=r.consultation_fee_currency, is_available=r.is_available,
            full_name=r.user.full_name,
            email=r.user.email if can_view_full_directory else None,
        ) for r in rows
    ]


@router.put("/doctors/me/consultation-fee")
def update_own_consultation_fee(
    payload: DoctorFeeUpdate,
    db: Session = Depends(get_db),
    user=Depends(require_roles("Doctor")),
):
    doctor = db.scalar(select(Doctor).where(
        Doctor.user_id == user.id,
        Doctor.clinic_id == user.clinic_id,
    ))
    if not doctor:
        raise HTTPException(404, "Doctor profile not found")
    doctor.consultation_fee = payload.consultation_fee
    if payload.consultation_fee_currency is not None:
        doctor.consultation_fee_currency = payload.consultation_fee_currency
    db.commit()
    db.refresh(doctor)
    return {
        "consultation_fee": float(doctor.consultation_fee),
        "consultation_fee_currency": doctor.consultation_fee_currency,
    }


@router.post("/doctors", response_model=DoctorResponse)
def create_doctor(
    payload: DoctorCreate,
    db: Session = Depends(get_db),
    user=Depends(require_roles("Admin", "Receptionist")),
):
    if db.scalar(select(User).where(User.email == payload.email)):
        raise HTTPException(409, "Doctor email already exists")
    location = _doctor_location(payload)
    role = db.scalar(select(Role).where(Role.name == "Doctor"))
    if not role:
        raise HTTPException(500, "Doctor role is missing")
    account = User(
        role_id=role.id,
        clinic_id=user.clinic_id,
        email=str(payload.email),
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        phone=payload.phone,
    )
    department = db.scalar(select(Department).where(
        Department.id == payload.department_id,
        Department.clinic_id == user.clinic_id,
        Department.is_active == True,
    ))
    if not department:
        raise HTTPException(404, "Department not found")
    db.add(account)
    db.flush()
    doctor = Doctor(
        clinic_id=user.clinic_id,
        user_id=account.id, department_id=payload.department_id,
        registration_number=payload.registration_number,
        gender=payload.gender,
        specialization=payload.specialization, qualification=payload.qualification,
        bio=payload.bio.strip() if payload.bio else None,
        address=payload.address.strip() if payload.address else None,
        **location,
        consultation_fee=payload.consultation_fee,
        consultation_fee_currency=payload.consultation_fee_currency,
    )
    db.add(doctor)
    db.commit()
    db.refresh(doctor)
    return DoctorResponse(
        id=doctor.id, department_id=doctor.department_id,
        registration_number=doctor.registration_number, gender=doctor.gender,
        specialization=doctor.specialization,
        qualification=doctor.qualification, bio=doctor.bio, address=doctor.address,
        city=doctor.city, state=doctor.state, country=doctor.country,
        phone=account.phone, consultation_fee=float(doctor.consultation_fee),
        consultation_fee_currency=doctor.consultation_fee_currency,
        is_available=doctor.is_available, full_name=account.full_name, email=account.email,
    )


@router.get(
    "/doctor-registration-requests",
    response_model=list[DoctorRegistrationRequestResponse],
)
def list_doctor_registration_requests(
    db: Session = Depends(get_db),
    user=Depends(require_roles("Admin")),
):
    return db.scalars(select(DoctorRegistrationRequest).where(
        DoctorRegistrationRequest.clinic_id == user.clinic_id,
        DoctorRegistrationRequest.status == "Pending",
    ).order_by(DoctorRegistrationRequest.created_at)).all()


@router.post(
    "/doctor-registration-requests/{request_id}/approve",
    response_model=DoctorResponse,
)
def approve_doctor_registration(
    request_id: int,
    payload: DoctorRegistrationDecision,
    db: Session = Depends(get_db),
    user=Depends(require_roles("Admin")),
):
    request = db.scalar(select(DoctorRegistrationRequest).where(
        DoctorRegistrationRequest.id == request_id,
        DoctorRegistrationRequest.clinic_id == user.clinic_id,
    ).with_for_update())
    if not request or request.status != "Pending":
        raise HTTPException(404, "Pending doctor registration request not found")
    if not request.password_hash:
        raise HTTPException(409, "Doctor registration request is missing its password credential")
    if db.scalar(select(User.id).where(func.lower(User.email) == request.email.lower())):
        raise HTTPException(409, "This email is already attached to an account")
    if db.scalar(select(Doctor.id).where(
        Doctor.registration_number == request.registration_number,
    )):
        raise HTTPException(409, "Doctor registration number is already in use")
    department = db.scalar(select(Department).where(
        Department.id == payload.department_id,
        Department.clinic_id == user.clinic_id,
        Department.is_active.is_(True),
    ))
    if not department:
        raise HTTPException(404, "Active department not found")
    role = db.scalar(select(Role).where(Role.name == "Doctor"))
    if not role:
        raise HTTPException(500, "Doctor role is missing")

    account = User(
        role_id=role.id,
        clinic_id=user.clinic_id,
        email=request.email,
        password_hash=request.password_hash,
        full_name=request.full_name,
        phone=request.phone,
    )
    doctor = Doctor(
        clinic_id=user.clinic_id,
        user=account,
        department_id=department.id,
        registration_number=request.registration_number,
        specialization=request.specialization,
        qualification=request.qualification,
        address=request.address,
        city=request.city,
        state=request.state,
        country=request.country,
    )
    db.add_all([account, doctor])
    request.status = "Approved"
    request.password_hash = None
    request.reviewed_by = user.id
    request.reviewed_at = datetime.now(timezone.utc).replace(tzinfo=None)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Doctor account could not be created because the email or registration number is already in use")
    db.refresh(doctor)
    return DoctorResponse(
        id=doctor.id,
        department_id=doctor.department_id,
        registration_number=doctor.registration_number,
        gender=doctor.gender,
        specialization=doctor.specialization,
        qualification=doctor.qualification,
        bio=doctor.bio,
        address=doctor.address,
        city=doctor.city,
        state=doctor.state,
        country=doctor.country,
        phone=account.phone,
        consultation_fee=float(doctor.consultation_fee),
        consultation_fee_currency=doctor.consultation_fee_currency,
        is_available=doctor.is_available,
        full_name=account.full_name,
        email=account.email,
    )


@router.post(
    "/doctor-registration-requests/{request_id}/reject",
    response_model=DoctorRegistrationRequestResponse,
)
def reject_doctor_registration(
    request_id: int,
    payload: DoctorRegistrationRejection,
    db: Session = Depends(get_db),
    user=Depends(require_roles("Admin")),
):
    request = db.scalar(select(DoctorRegistrationRequest).where(
        DoctorRegistrationRequest.id == request_id,
        DoctorRegistrationRequest.clinic_id == user.clinic_id,
    ).with_for_update())
    if not request or request.status != "Pending":
        raise HTTPException(404, "Pending doctor registration request not found")
    request.status = "Rejected"
    request.rejection_reason = payload.reason.strip()
    request.password_hash = None
    request.reviewed_by = user.id
    request.reviewed_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    db.refresh(request)
    return request


@router.put("/doctors/{doctor_id}", response_model=DoctorResponse)
def update_doctor(
    doctor_id: int,
    payload: DoctorUpdate,
    db: Session = Depends(get_db),
    user=Depends(require_roles("Admin")),
):
    doctor = db.scalar(select(Doctor).where(
        Doctor.id == doctor_id,
        Doctor.clinic_id == user.clinic_id,
    ))
    if not doctor:
        raise HTTPException(404, "Doctor not found")
    if db.scalar(select(User).where(User.email == payload.email, User.id != doctor.user_id)):
        raise HTTPException(409, "Doctor email already exists")
    if db.scalar(select(Doctor).where(
        Doctor.registration_number == payload.registration_number,
        Doctor.id != doctor_id,
    )):
        raise HTTPException(409, "Doctor registration number already exists")
    department = db.scalar(select(Department).where(
        Department.id == payload.department_id,
        Department.clinic_id == user.clinic_id,
    ))
    if not department or not department.is_active:
        raise HTTPException(404, "Department not found")
    location = _doctor_location(payload)

    doctor.user.full_name = payload.full_name
    doctor.user.email = str(payload.email)
    doctor.user.phone = payload.phone
    if payload.password:
        doctor.user.password_hash = hash_password(payload.password)
    doctor.department_id = payload.department_id
    doctor.registration_number = payload.registration_number
    if "gender" in payload.model_fields_set:
        doctor.gender = payload.gender
    doctor.specialization = payload.specialization
    doctor.qualification = payload.qualification
    if "bio" in payload.model_fields_set:
        doctor.bio = payload.bio.strip() if payload.bio else None
    doctor.address = payload.address.strip() if payload.address else None
    doctor.city = location["city"]
    doctor.state = location["state"]
    doctor.country = location["country"]
    doctor.consultation_fee = payload.consultation_fee
    if payload.consultation_fee_currency is not None:
        doctor.consultation_fee_currency = payload.consultation_fee_currency
    doctor.is_available = payload.is_available
    db.commit()
    db.refresh(doctor)
    return DoctorResponse(
        id=doctor.id, department_id=doctor.department_id,
        registration_number=doctor.registration_number, gender=doctor.gender,
        specialization=doctor.specialization,
        qualification=doctor.qualification, bio=doctor.bio, address=doctor.address,
        city=doctor.city, state=doctor.state, country=doctor.country,
        phone=doctor.user.phone, consultation_fee=float(doctor.consultation_fee),
        consultation_fee_currency=doctor.consultation_fee_currency,
        is_available=doctor.is_available, full_name=doctor.user.full_name, email=doctor.user.email,
    )
