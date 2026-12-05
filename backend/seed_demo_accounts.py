import secrets

from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.database import SessionLocal
from app.models.models import Clinic, Department, Doctor, Patient, Role, User
from seed import seed


DEMO_ACCOUNT_SPECS = (
    ("clinic-admin", "admin@smartclinic.com", "Admin", "Clinic Administrator", "+15550101001"),
    ("super-admin", "superadmin@smartclinic.com", "SuperAdmin", "Super Admin", None),
    ("receptionist", "reception@smartclinic.com", "Receptionist", "Reception Desk", "+15550101002"),
    ("doctor", "doctor@smartclinic.com", "Doctor", "Demo Doctor", "+15550101003"),
    ("patient", "prajwalrajbehera4446@gmail.com", "Patient", "Prajwal Raj Behera", "+15550101004"),
)


def require_local_development_database(database_url: str, debug: bool) -> None:
    if not debug:
        raise RuntimeError("Set DEBUG=true in the local backend environment before seeding demo accounts.")
    if make_url(database_url).host not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("Refusing to seed demo accounts on a non-local database.")


def add_demo_accounts(db: Session, clinic: Clinic) -> list[tuple[str, str, int, str | None]]:
    roles = {
        role.name: role
        for role in db.scalars(select(Role).where(
            Role.name.in_({"Admin", "SuperAdmin", "Receptionist", "Doctor", "Patient"})
        ))
    }
    if len(roles) != 5:
        raise RuntimeError("Run python seed.py first to initialize clinic roles.")

    demo_emails = [spec[1] for spec in DEMO_ACCOUNT_SPECS]
    existing_accounts = {
        account.email: account
        for account in db.scalars(select(User).where(User.email.in_(demo_emails)))
    }
    for _, email, role_name, _, _ in DEMO_ACCOUNT_SPECS:
        account = existing_accounts.get(email)
        if account and account.role.name != role_name:
            raise RuntimeError(
                f"{email} already belongs to a different role; no account was changed."
            )

    credential_accounts = []
    accounts = {}
    for key, email, role_name, full_name, phone in DEMO_ACCOUNT_SPECS:
        account = existing_accounts.get(email)
        password = None
        if account:
            if role_name != "SuperAdmin" and account.clinic_id is None:
                account.clinic_id = clinic.id
        else:
            password = secrets.token_urlsafe(24)
            account = User(
                role_id=roles[role_name].id,
                clinic_id=None if role_name == "SuperAdmin" else clinic.id,
                email=email,
                password_hash=hash_password(password),
                full_name=full_name,
                phone=phone,
                is_active=True,
            )
            db.add(account)
        accounts[key] = account
        credential_accounts.append((role_name, email, account, password))
    db.flush()

    doctor = accounts["doctor"]
    doctor_profile = db.scalar(select(Doctor).where(Doctor.user_id == doctor.id))
    if not doctor_profile:
        doctor_clinic = db.get(Clinic, doctor.clinic_id)
        if not doctor_clinic or doctor_clinic.status != "Active":
            raise RuntimeError("The demo doctor must belong to an active clinic.")
        department = db.scalar(select(Department).where(
            Department.clinic_id == doctor_clinic.id,
            Department.name == "General Medicine",
        ))
        if not department:
            department = Department(
                clinic_id=doctor_clinic.id,
                name="General Medicine",
                description="Local development demo department",
            )
            db.add(department)
            db.flush()
        db.add(Doctor(
            clinic_id=doctor_clinic.id,
            user_id=doctor.id,
            department_id=department.id,
            registration_number=f"DEMO-DOC-{secrets.token_hex(4).upper()}",
            specialization="Family Medicine",
            qualification="MD",
            consultation_fee=100,
            consultation_fee_currency="USD",
            is_available=True,
        ))

    patient = accounts["patient"]
    patient_profile = db.scalar(select(Patient).where(Patient.user_id == patient.id))
    if not patient_profile:
        patient_clinic = db.get(Clinic, patient.clinic_id)
        if not patient_clinic or patient_clinic.status != "Active":
            raise RuntimeError("The demo patient must belong to an active clinic.")
        _, _, _, _, patient_phone = next(
            spec for spec in DEMO_ACCOUNT_SPECS if spec[0] == "patient"
        )
        db.add(Patient(
            clinic_id=patient_clinic.id,
            patient_code=f"DEMO-PAT-{secrets.token_hex(4).upper()}",
            user_id=patient.id,
            full_name=patient.full_name,
            phone=patient.phone or patient_phone,
            email=patient.email,
            country="United States",
            is_active=True,
        ))

    return [
        (role_name, email, account.id, password)
        for role_name, email, account, password in credential_accounts
    ]


def main() -> None:
    require_local_development_database(settings.database_url, settings.debug)
    seed()

    with SessionLocal.begin() as db:
        clinic = db.scalar(select(Clinic).where(
            Clinic.status == "Active",
        ).order_by(Clinic.id))
        if not clinic:
            raise RuntimeError("No active clinic exists for the demo accounts.")
        clinic_name = clinic.name
        credentials = add_demo_accounts(db, clinic)

    print(f"Demo accounts ready for {clinic_name}:")
    for role, email, account_id, password in credentials:
        if password:
            print(f"{role}: id={account_id}, {email} / {password}")
        else:
            print(f"{role}: id={account_id}, {email} (existing password unchanged)")


if __name__ == "__main__":
    main()
