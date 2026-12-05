from sqlalchemy import select

from app.database import SessionLocal
from app.models.models import Clinic, Role, User


def seed():
    db = SessionLocal()
    try:
        roles = {}
        for name in ("Admin", "Receptionist", "Doctor", "Patient", "SuperAdmin"):
            role = db.scalar(select(Role).where(Role.name == name))
            if not role:
                role = Role(name=name)
                db.add(role)
                db.flush()
            roles[name] = role

        clinic = db.scalar(select(Clinic).order_by(Clinic.id).limit(1))
        if not clinic:
            clinic = Clinic(name="Smart Clinic", status="Active")
            db.add(clinic)
            db.flush()

        for user in db.scalars(select(User).where(User.clinic_id.is_(None))):
            if user.role_id != roles["SuperAdmin"].id:
                user.clinic_id = clinic.id

        db.commit()
        print("Seeded roles and default clinic.")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
