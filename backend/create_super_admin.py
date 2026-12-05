from getpass import getpass

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select

from app.core.security import hash_password
from app.database import SessionLocal
from app.models.models import Role, User


def main():
    email_input = input("Super Admin email: ").strip().lower()
    try:
        email = str(TypeAdapter(EmailStr).validate_python(email_input))
    except ValidationError:
        raise SystemExit("Enter a valid email address.")

    full_name = input("Super Admin full name: ").strip()
    if len(full_name) < 2:
        raise SystemExit("Full name must contain at least two characters.")

    password = getpass("Password (minimum 12 characters): ")
    if len(password) < 12:
        raise SystemExit("Password must contain at least 12 characters.")
    if password != getpass("Confirm password: "):
        raise SystemExit("Passwords do not match.")

    db = SessionLocal()
    try:
        if db.scalar(select(User.id).where(User.email == email)):
            raise SystemExit("An account already uses that email address.")
        role = db.scalar(select(Role).where(Role.name == "SuperAdmin"))
        if not role:
            role = Role(name="SuperAdmin")
            db.add(role)
            db.flush()
        db.add(User(
            role_id=role.id,
            email=email,
            password_hash=hash_password(password),
            full_name=full_name,
            is_active=True,
        ))
        db.commit()
        print("Super Admin account created.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
