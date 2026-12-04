from sqlalchemy import select

from app.database import SessionLocal
from app.core.security import hash_password
from app.models.models import Role, User


def seed():
    db = SessionLocal()
    try:
        roles = {}
        for name in ("Admin", "Receptionist", "Doctor", "Patient"):
            role = db.scalar(select(Role).where(Role.name == name))
            if not role:
                role = Role(name=name)
                db.add(role)
                db.flush()
            roles[name] = role

        def create_user(email, name, role_name, password="Password123"):
            user = db.scalar(select(User).where(User.email == email))
            if not user:
                user = User(
                    role_id=roles[role_name].id,
                    email=email,
                    password_hash=hash_password(password),
                    full_name=name,
                    phone="555-0100",
                )
                db.add(user)
                db.flush()
            return user

        create_user("admin@smartclinic.com", "Clinic Administrator", "Admin")
        create_user("reception@smartclinic.com", "Reception Desk", "Receptionist")
        db.commit()
        print("Seeded development accounts:")
        print("  admin@smartclinic.com / Password123")
        print("  reception@smartclinic.com / Password123")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
