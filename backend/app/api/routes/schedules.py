from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.database import get_db
from app.services.appointment_scheduling import (
    reschedule_future_appointments_outside_weekly_schedule,
)
from app.models.models import Doctor, DoctorBlockedDate, DoctorSchedule
from app.schemas.schemas import ScheduleCreate, ScheduleResponse
from app.services.appointment_automation import run_appointment_automation

router = APIRouter(prefix="/doctors", tags=["Doctor Schedules"])


def _lock_schedule_doctor(doctor_id: int, db: Session, clinic_id: int) -> Doctor:
    doctor = db.scalar(select(Doctor).where(
        Doctor.id == doctor_id,
        Doctor.clinic_id == clinic_id,
    ).with_for_update())
    if not doctor:
        raise HTTPException(404, "Doctor not found")
    return doctor


def _replace_weekly_schedule(
    doctor_id: int,
    payload: list[ScheduleCreate],
    db: Session,
    changed_by: int,
    clinic_id: int,
):
    weekdays = [schedule.weekday for schedule in payload]
    if len(weekdays) != 7 or set(weekdays) != set(range(7)):
        raise HTTPException(422, "Provide exactly one schedule for each weekday")
    if any(schedule.start_time >= schedule.end_time for schedule in payload):
        raise HTTPException(422, "Each schedule start time must be before its end time")

    _lock_schedule_doctor(doctor_id, db, clinic_id)
    existing = {
        schedule.weekday: schedule
        for schedule in db.scalars(select(DoctorSchedule).where(DoctorSchedule.doctor_id == doctor_id)).all()
    }
    for data in payload:
        row = existing.get(data.weekday)
        if row:
            row.start_time = data.start_time
            row.end_time = data.end_time
            row.appointment_duration = data.appointment_duration
            row.is_active = data.is_active
        else:
            db.add(DoctorSchedule(doctor_id=doctor_id, **data.model_dump()))

    db.flush()
    rescheduled = reschedule_future_appointments_outside_weekly_schedule(
        db,
        doctor_id,
        changed_by,
    )
    db.commit()
    for appointment in rescheduled:
        db.refresh(appointment)
        run_appointment_automation(db, appointment, "rescheduled")
    return db.scalars(
        select(DoctorSchedule)
        .where(DoctorSchedule.doctor_id == doctor_id)
        .order_by(DoctorSchedule.weekday)
    ).all()


def _doctor_for_user(user, db: Session):
    if user.role.name != "Doctor":
        raise HTTPException(403, "Permission denied")
    doctor = db.scalar(select(Doctor).where(
        Doctor.user_id == user.id,
        Doctor.clinic_id == user.clinic_id,
    ))
    if not doctor:
        raise HTTPException(404, "Doctor profile not found")
    return doctor


@router.get("/me/schedules", response_model=list[ScheduleResponse])
def my_weekly_schedule(
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    doctor = _doctor_for_user(user, db)
    return db.scalars(
        select(DoctorSchedule)
        .where(DoctorSchedule.doctor_id == doctor.id)
        .order_by(DoctorSchedule.weekday)
    ).all()


@router.put("/me/schedules", response_model=list[ScheduleResponse])
def update_my_weekly_schedule(
    payload: list[ScheduleCreate],
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    doctor = _doctor_for_user(user, db)
    return _replace_weekly_schedule(doctor.id, payload, db, user.id, user.clinic_id)


@router.post("/{doctor_id}/schedules", response_model=ScheduleResponse)
def upsert_schedule(
    doctor_id: int,
    payload: ScheduleCreate,
    db: Session = Depends(get_db),
    user=Depends(require_roles("Admin")),
):
    if payload.start_time >= payload.end_time:
        raise HTTPException(422, "Start time must be before end time")
    _lock_schedule_doctor(doctor_id, db, user.clinic_id)
    row = db.scalar(select(DoctorSchedule).where(
        DoctorSchedule.doctor_id == doctor_id,
        DoctorSchedule.weekday == payload.weekday,
    ))
    if row:
        row.start_time = payload.start_time
        row.end_time = payload.end_time
        row.appointment_duration = payload.appointment_duration
        row.is_active = payload.is_active
    else:
        row = DoctorSchedule(doctor_id=doctor_id, **payload.model_dump())
        db.add(row)
    db.flush()
    rescheduled = reschedule_future_appointments_outside_weekly_schedule(
        db,
        doctor_id,
        user.id,
    )
    db.commit()
    db.refresh(row)
    for appointment in rescheduled:
        db.refresh(appointment)
        run_appointment_automation(db, appointment, "rescheduled")
    return row


@router.put("/{doctor_id}/schedules", response_model=list[ScheduleResponse])
def replace_weekly_schedule(
    doctor_id: int,
    payload: list[ScheduleCreate],
    db: Session = Depends(get_db),
    user=Depends(require_roles("Admin")),
):
    return _replace_weekly_schedule(doctor_id, payload, db, user.id, user.clinic_id)


@router.get("/{doctor_id}/schedules", response_model=list[ScheduleResponse])
def list_schedules(
    doctor_id: int,
    db: Session = Depends(get_db),
    user=Depends(require_roles("Admin", "Receptionist", "Doctor", "Patient")),
):
    _lock_schedule_doctor(doctor_id, db, user.clinic_id)
    return db.scalars(select(DoctorSchedule).where(DoctorSchedule.doctor_id == doctor_id)).all()


@router.post("/{doctor_id}/blocked-dates")
def block_date(
    doctor_id: int,
    blocked_date: date,
    reason: str | None = None,
    db: Session = Depends(get_db),
    user=Depends(require_roles("Admin")),
):
    _lock_schedule_doctor(doctor_id, db, user.clinic_id)
    existing = db.scalar(select(DoctorBlockedDate).where(
        DoctorBlockedDate.doctor_id == doctor_id,
        DoctorBlockedDate.blocked_date == blocked_date,
    ))
    if existing:
        raise HTTPException(409, "Date is already blocked")
    row = DoctorBlockedDate(doctor_id=doctor_id, blocked_date=blocked_date, reason=reason)
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "blocked_date": blocked_date, "reason": reason}
