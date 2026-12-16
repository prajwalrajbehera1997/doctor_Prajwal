import logging
from io import BytesIO

import requests
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse, StreamingResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.config import settings
from app.database import get_db
from app.models.models import User
from app.schemas.schemas import ClinicGoogleConfigurationUpdate
from app.services.appointment_automation import (
    clinic_google_account_status,
    create_google_authorization_url,
    disconnect_google_account,
    exchange_google_authorization_code,
    export_google_spreadsheet,
    google_account_status,
    save_clinic_google_configuration,
)

router = APIRouter(tags=["Integrations"])
logger = logging.getLogger(__name__)
GOOGLE_ROLES = ("Doctor", "Patient")


@router.get("/google/status")
def google_status(
    user: User = Depends(require_roles(*GOOGLE_ROLES)),
    db: Session = Depends(get_db),
):
    return google_account_status(db, user.id)


@router.post("/google/connect")
def google_connect(
    user: User = Depends(require_roles(*GOOGLE_ROLES)),
    db: Session = Depends(get_db),
):
    return {"authorization_url": create_google_authorization_url(db, user)}


@router.get("/google/callback")
def google_callback(
    state: str | None = None,
    code: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
):
    result = "error"
    if state and code and not error:
        try:
            exchange_google_authorization_code(db, state, code)
            result = "connected"
        except (requests.RequestException, RuntimeError, ValueError, KeyError, SQLAlchemyError):
            db.rollback()
            logger.exception("Google account linking failed")
        except HTTPException as exc:
            db.rollback()
            logger.warning("Google account linking rejected: %s", exc.detail)
    else:
        logger.warning("Google OAuth callback was cancelled or missing required parameters")
    return RedirectResponse(
        f"{settings.frontend_url.rstrip('/')}/profile?google={result}",
        status_code=303,
    )


@router.delete("/google/disconnect", status_code=204)
def google_disconnect(
    user: User = Depends(require_roles(*GOOGLE_ROLES)),
    db: Session = Depends(get_db),
):
    try:
        disconnect_google_account(db, user.id)
    except requests.RequestException:
        logger.exception("Could not revoke Google OAuth token for user_id=%s", user.id)
        raise HTTPException(502, "Google did not confirm account disconnection")


@router.get("/google/records.xlsx")
def download_google_records(
    user: User = Depends(require_roles(*GOOGLE_ROLES)),
    db: Session = Depends(get_db),
):
    try:
        content = export_google_spreadsheet(db, user.id)
    except requests.RequestException:
        logger.exception("Could not export Google appointment records for user_id=%s", user.id)
        raise HTTPException(502, "Google could not export your appointment spreadsheet")
    return StreamingResponse(
        BytesIO(content),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="appointment-records.xlsx"'},
    )


@router.get("/clinic-google/status")
def clinic_google_status(
    user: User = Depends(require_roles("Admin", "Receptionist", "Doctor", "Patient")),
    db: Session = Depends(get_db),
):
    return clinic_google_account_status(db, user.clinic_id)


@router.get("/automation/status")
def appointment_automation_status(
    _user: User = Depends(require_roles("Admin")),
):
    missing_configuration = [
        name
        for name, value in (
            ("META_WHATSAPP_ACCESS_TOKEN", settings.meta_whatsapp_access_token),
            ("META_WHATSAPP_PHONE_NUMBER_ID", settings.meta_whatsapp_phone_number_id),
            ("WHATSAPP_TEMPLATE_BOOKED", settings.whatsapp_template_booked),
            ("WHATSAPP_TEMPLATE_CONFIRMED", settings.whatsapp_template_confirmed),
            ("WHATSAPP_TEMPLATE_CANCELLED", settings.whatsapp_template_cancelled),
            ("WHATSAPP_TEMPLATE_UPDATED", settings.whatsapp_template_updated),
            ("WHATSAPP_TEMPLATE_REMINDER", settings.whatsapp_template_reminder),
        )
        if not value
    ]
    api_configured = bool(
        settings.meta_whatsapp_access_token
        and settings.meta_whatsapp_phone_number_id
    )
    return {
        "booking_messages_ready": bool(
            api_configured
            and settings.whatsapp_template_booked
            and settings.whatsapp_template_confirmed
        ),
        "cancellations_ready": bool(api_configured and settings.whatsapp_template_cancelled),
        "updates_ready": bool(api_configured and settings.whatsapp_template_updated),
        "reminders_ready": bool(api_configured and settings.whatsapp_template_reminder),
        "missing_configuration": missing_configuration,
    }


@router.put("/clinic-google/config")
def update_clinic_google_config(
    payload: ClinicGoogleConfigurationUpdate,
    user: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
):
    try:
        return save_clinic_google_configuration(
            db,
            user.clinic_id,
            payload.calendar_id.strip(),
            payload.spreadsheet_id.strip(),
        )
    except (RuntimeError, ValueError, KeyError) as exc:
        db.rollback()
        logger.exception("Could not configure shared Google integration for clinic_id=%s", user.clinic_id)
        raise HTTPException(503, str(exc))
