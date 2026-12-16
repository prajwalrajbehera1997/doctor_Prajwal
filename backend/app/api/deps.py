from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database import get_db
from app.models.models import Clinic, User
from app.services.subscriptions import ensure_clinic_subscription

security = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        user_id = int(payload["sub"])
    except (JWTError, KeyError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Inactive or unknown user")
    if user.role.name != "SuperAdmin":
        clinic = db.get(Clinic, user.clinic_id) if user.clinic_id else None
        if not clinic or clinic.status != "Active":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Clinic access is inactive")
        _, subscription_changed = ensure_clinic_subscription(db, clinic.id)
        if subscription_changed:
            db.commit()
    return user


def require_roles(*roles: str):
    def checker(user: User = Depends(get_current_user)):
        role = user.role.name if user.role else None
        if role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")
        return user
    return checker
