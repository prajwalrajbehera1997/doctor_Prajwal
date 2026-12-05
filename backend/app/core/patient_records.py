from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.models import Patient, User


def _normalized_phone(phone: str) -> str:
    return "".join(character for character in phone if character.isdigit())


def find_duplicate_patient(
    db: Session,
    *,
    full_name: str,
    phone: str,
    email: str | None,
    clinic_id: int | None = None,
    exclude_id: int | None = None,
) -> Patient | None:
    conditions = []
    normalized_email = email.strip().lower() if email else None
    normalized_name = full_name.strip().lower()
    normalized_phone = _normalized_phone(phone)

    if normalized_email:
        email_query = (
            select(Patient)
            .outerjoin(User, Patient.user_id == User.id)
            .where(or_(
                    func.lower(func.trim(Patient.email)) == normalized_email,
                    func.lower(User.email) == normalized_email,
                ))
        )
        if clinic_id is not None:
            email_query = email_query.where(Patient.clinic_id == clinic_id)
        if exclude_id is not None:
            email_query = email_query.where(Patient.id != exclude_id)
        match = db.scalar(email_query.limit(1))
        if match:
            return match

    if normalized_name and normalized_phone:
        name_query = select(Patient).where(
            func.lower(func.trim(Patient.full_name)) == normalized_name,
        )
        if clinic_id is not None:
            name_query = name_query.where(Patient.clinic_id == clinic_id)
        if exclude_id is not None:
            name_query = name_query.where(Patient.id != exclude_id)
        for patient in db.scalars(name_query):
            if _normalized_phone(patient.phone) == normalized_phone:
                return patient
    return None
