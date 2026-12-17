"""Create the first Super Admin, Clinic Admin and Receptionist logins.

Reads the shared starting password from INITIAL_USER_PASSWORD (set it as a
service variable, never in git). Existing accounts are left untouched, so it is
safe to run on every deploy. Does nothing when the variable is unset.
"""
import os

from sqlalchemy import select

from app.core.security import hash_password
from app.database import SessionLocal
from app.models.models import Clinic, User
from seed import seed

ACCOUNTS = (
    ("SuperAdmin", "superadmin@smartclinic.com", "Super Admin"),
    ("Admin", "admin@smartclinic.com", "Clinic Admin"),
    ("Receptionist", "reception@smartclinic.com", "Receptionist"),
)


def main():
    password = os.environ.get("INITIAL_USER_PASSWORD")
    if not password:
        print("INITIAL_USER_PASSWORD not set; skipping initial users.")
        return
    seed()  # roles + default clinic
    from app.models.models import Role

    with SessionLocal.begin() as db:
        clinic = db.scalar(select(Clinic).order_by(Clinic.id).limit(1))
        for role_name, email, full_name in ACCOUNTS:
            if db.scalar(select(User).where(User.email == email)):
                print(f"{email}: exists, unchanged")
                continue
            role = db.scalar(select(Role).where(Role.name == role_name))
            db.add(User(
                role_id=role.id,
                clinic_id=None if role_name == "SuperAdmin" else clinic.id,
                email=email,
                password_hash=hash_password(password),
                full_name=full_name,
                is_active=True,
            ))
            print(f"{email}: created ({role_name})")


if __name__ == "__main__":
    main()
