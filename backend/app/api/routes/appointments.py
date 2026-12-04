from datetime import date, datetime, time, timedelta
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user
from app.core.identifiers import booking_code_for_id, patient_code_for_id
from app.core.patient_records import find_duplicate_patient
from app.database import get_db
from app.services.appointment_scheduling import (
    NON_BLOCKING_STATUSES,
    RESCHEDULE_LOOKAHEAD_DAYS,
    find_next_available_slots,
)
from app.models.models import (
    Appointment, AppointmentStatusHistory, Doctor, DoctorBlockedDate,
    DoctorBreak, DoctorSchedule, Notification, Patient, Role, User,
)
from app.schemas.schemas import (
    AppointmentCreate, AppointmentResponse, AppointmentUpdate, RescheduleRequest,
)

router = APIRouter(prefix="/appointments", tags=["Appointments"])
RELEASED_STATUSES = {"cancelled", "canceled", "rejected"}


def _blocks_slot(status: str | None) -> bool:
    return (status or "").strip().lower() not in NON_BLOCKING_STATUSES


def _is_released(status: str | None) -> bool:
    return (status or "").strip().lower() in RELEASED_STATUSES


def _lock_doctor(db: Session, doctor_id: int) -> Doctor:
    doctor = db.scalar(
        select(Doctor).where(Doctor.id == doctor_id).with_for_update()
    )
    if not doctor:
        raise HTTPException(404, "Doctor not found")
    return doctor


def _lock_doctors(db: Session, *doctor_ids: int | None) -> None:
    for doctor_id in sorted({value for value in doctor_ids if value is not None}):
        _lock_doctor(db, doctor_id)


def _lock_appointment(db: Session, appointment_id: int) -> Appointment:
    current = db.get(Appointment, appointment_id)
    if not current:
        raise HTTPException(404, "Appointment not found")
    doctor_id = current.doctor_id
    appointment_state = (current.appointment_date, current.appointment_time, current.status)
    _lock_doctors(db, doctor_id)
    row = db.scalar(
        select(Appointment)
        .where(Appointment.id == appointment_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not row:
        raise HTTPException(404, "Appointment not found")
    if (
        row.doctor_id != doctor_id
        or (row.appointment_date, row.appointment_time, row.status) != appointment_state
    ):
        raise HTTPException(409, "Appointment changed; reload and try again")
    return row


def _has_confirmed_appointment(
    db: Session,
    doctor_id: int,
    appointment_date: date,
    appointment_time: time,
    exclude_appointment_id: int | None = None,
) -> bool:
    query = select(Appointment.id).where(
        Appointment.doctor_id == doctor_id,
        Appointment.appointment_date == appointment_date,
        Appointment.appointment_time == appointment_time,
        func.lower(Appointment.status).not_in(NON_BLOCKING_STATUSES),
    )
    if exclude_appointment_id is not None:
        query = query.where(Appointment.id != exclude_appointment_id)
    return db.scalar(query.with_for_update()) is not None


def _reallocate_pending_appointments(
    db: Session,
    confirmed_appointment: Appointment,
    changed_by: int,
) -> None:
    pending_appointments = db.scalars(select(Appointment).where(
        Appointment.doctor_id == confirmed_appointment.doctor_id,
        Appointment.appointment_date == confirmed_appointment.appointment_date,
        Appointment.appointment_time == confirmed_appointment.appointment_time,
        func.lower(Appointment.status) == "pending",
        Appointment.id != confirmed_appointment.id,
    ).order_by(Appointment.id).with_for_update()).all()
    if not pending_appointments:
        return

    destinations = find_next_available_slots(
        db,
        confirmed_appointment.doctor_id,
        confirmed_appointment.appointment_date,
        confirmed_appointment.appointment_time,
        set(),
        len(pending_appointments),
    )
    no_slot_found = False
    for index, pending in enumerate(pending_appointments):
        old_date = pending.appointment_date
        old_time = pending.appointment_time
        if index < len(destinations):
            new_date, new_time = destinations[index]
            pending.appointment_date = new_date
            pending.appointment_time = new_time
            pending.status = "Confirmed"
            db.add(AppointmentStatusHistory(
                appointment_id=pending.id,
                old_status="Pending",
                new_status="Confirmed",
                changed_by=changed_by,
                note=(
                    f"Automatically moved from {old_date} {old_time.strftime('%H:%M')} "
                    f"to {new_date} {new_time.strftime('%H:%M')} and confirmed after another "
                    "appointment was confirmed. The original slot was released."
                ),
            ))
            if pending.patient.user_id:
                db.add(Notification(
                    user_id=pending.patient.user_id,
                    appointment_id=pending.id,
                    subject="Rescheduled appointment confirmed",
                    message=(
                        f"Your appointment {pending.booking_id} was moved from "
                        f"{old_date} at {old_time.strftime('%H:%M')} to "
                        f"{new_date} at {new_time.strftime('%H:%M')} and is now confirmed."
                    ),
                ))
        else:
            no_slot_found = True
            db.add(AppointmentStatusHistory(
                appointment_id=pending.id,
                old_status="Pending",
                new_status="Pending",
                changed_by=changed_by,
                note=(
                    "Automatic rescheduling needed; no available slot found within "
                    f"{RESCHEDULE_LOOKAHEAD_DAYS} days."
                ),
            ))

    if no_slot_found:
        staff_user_ids = db.scalars(select(User.id).join(
            Role, User.role_id == Role.id,
        ).where(
            Role.name.in_(["Admin", "Receptionist"]),
            User.is_active == True,
        )).all()
        for pending in pending_appointments[len(destinations):]:
            for staff_user_id in staff_user_ids:
                db.add(Notification(
                    user_id=staff_user_id,
                    appointment_id=pending.id,
                    subject="Pending appointment needs rescheduling",
                    message=(
                        f"Pending appointment {pending.booking_id} still conflicts with a confirmed slot. "
                        f"No replacement appointment time was available within {RESCHEDULE_LOOKAHEAD_DAYS} days."
                    ),
                ))


@router.get("/available-slots")
def available_slots(
    doctor_id: int,
    appointment_date: str,
    db: Session = Depends(get_db),
):
    date = datetime.strptime(appointment_date, "%Y-%m-%d").date()
    now = datetime.now()
    if date < now.date():
        return []
    weekday = date.weekday()
    schedule = db.scalar(select(DoctorSchedule).where(
        DoctorSchedule.doctor_id == doctor_id,
        DoctorSchedule.weekday == weekday,
        DoctorSchedule.is_active == True,
    ))
    if not schedule:
        raise HTTPException(409, "This doctor is not scheduled on this date. Choose another date or ask the clinic to add a schedule.")
    if db.scalar(select(DoctorBlockedDate).where(
        DoctorBlockedDate.doctor_id == doctor_id,
        DoctorBlockedDate.blocked_date == date,
    )):
        raise HTTPException(409, "This doctor is unavailable on this date. Choose another date.")

    appointment_rows = db.scalars(select(Appointment.appointment_time).where(
        Appointment.doctor_id == doctor_id,
        Appointment.appointment_date == date,
        func.lower(Appointment.status).not_in(NON_BLOCKING_STATUSES),
    )).all()
    occupied_slots = {
        appointment_time.strftime("%H:%M")
        for appointment_time in appointment_rows
    }

    breaks = db.scalars(select(DoctorBreak).where(
        DoctorBreak.doctor_id == doctor_id,
        ((DoctorBreak.weekday == weekday) | (DoctorBreak.break_date == date)),
    )).all()
    current = datetime.combine(date, schedule.start_time)
    end = datetime.combine(date, schedule.end_time)
    current_time = now.time() if date == now.date() else None
    slots = []
    while current + timedelta(minutes=schedule.appointment_duration) <= end:
        candidate = current.time()
        if current_time is None or candidate > current_time:
            in_break = any(
                br.start_time <= candidate < br.end_time for br in breaks
            )
            if not in_break:
                slot = candidate.strftime("%H:%M")
                slots.append({
                    "time": slot,
                    "status": "booked" if slot in occupied_slots else "available",
                })
        current += timedelta(minutes=schedule.appointment_duration)
    return slots


@router.post("", response_model=AppointmentResponse)
def create_appointment(
    payload: AppointmentCreate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    now = datetime.now()
    if payload.appointment_date < now.date() or (
        payload.appointment_date == now.date() and payload.appointment_time <= now.time()
    ):
        raise HTTPException(409, "Selected appointment time has already passed")

    if user.role.name == "Patient":
        patient = db.scalar(select(Patient).where(Patient.user_id == user.id))
        if payload.patient_id is not None and (
            patient is None or payload.patient_id != patient.id
        ):
            raise HTTPException(403, "Patients can only book using their own profile")
    else:
        patient = db.get(Patient, payload.patient_id) if payload.patient_id else None
        if payload.patient_id is not None and patient is None:
            raise HTTPException(404, "Patient not found")

    if not patient and payload.patient:
        patient = find_duplicate_patient(
            db,
            full_name=payload.patient.full_name,
            phone=payload.patient.phone,
            email=str(payload.patient.email) if payload.patient.email else None,
        )
        if patient and user.role.name == "Patient" and patient.user_id not in {None, user.id}:
            raise HTTPException(409, "A patient record with these details is already linked to another account")
        if not patient:
            patient = Patient(
                patient_code=f"TMP-{uuid4().hex[:16]}",
                user_id=user.id if user.role.name == "Patient" else None,
                **payload.patient.model_dump(),
            )
            db.add(patient)
            db.flush()
            patient.patient_code = patient_code_for_id(patient.id)
    if not patient:
        raise HTTPException(422, "Patient information is required")
    if payload.patient:
        for field, value in payload.patient.model_dump().items():
            setattr(patient, field, value)

    doctor = _lock_doctor(db, payload.doctor_id)
    if not doctor.is_available:
        raise HTTPException(409, "Selected doctor is unavailable")
    if payload.consultation_mode == "In-person":
        for field in ("city", "state", "country"):
            patient_location = (getattr(patient, field) or "").strip().lower()
            doctor_location = (getattr(doctor, field) or "").strip().lower()
            if not patient_location or patient_location != doctor_location:
                raise HTTPException(
                    409,
                    "In-person appointments require an available doctor in the patient's same city, state, and country.",
                )

    schedule = db.scalar(select(DoctorSchedule).where(
        DoctorSchedule.doctor_id == doctor.id,
        DoctorSchedule.weekday == payload.appointment_date.weekday(),
        DoctorSchedule.is_active == True,
    ))
    if not schedule:
        raise HTTPException(409, "Doctor is not scheduled on this date")
    if db.scalar(select(DoctorBlockedDate).where(
        DoctorBlockedDate.doctor_id == doctor.id,
        DoctorBlockedDate.blocked_date == payload.appointment_date,
    )):
        raise HTTPException(409, "Doctor is unavailable on this date")
    if not (schedule.start_time <= payload.appointment_time < schedule.end_time):
        raise HTTPException(409, "Selected time is outside doctor working hours")
    if _has_confirmed_appointment(
        db, doctor.id, payload.appointment_date, payload.appointment_time,
    ):
        raise HTTPException(409, "This time slot is already booked")

    row = Appointment(
        booking_id=f"TMP-{uuid4().hex[:16]}",
        patient_id=patient.id,
        doctor_id=payload.doctor_id,
        alternative_doctor_id=payload.alternative_doctor_id,
        department_id=payload.department_id,
        appointment_date=payload.appointment_date,
        appointment_time=payload.appointment_time,
        appointment_type=payload.appointment_type,
        consultation_mode=payload.consultation_mode,
        complaint=payload.complaint,
        symptoms=payload.symptoms,
        problem_duration=payload.problem_duration,
        medical_history=payload.medical_history,
        medications=payload.medications,
        allergies=payload.allergies,
        created_by=user.id,
        status="Pending",
    )
    db.add(row)
    db.flush()
    row.booking_id = booking_code_for_id(row.id)
    db.add(AppointmentStatusHistory(
        appointment_id=row.id,
        old_status=None,
        new_status="Pending",
        changed_by=user.id,
    ))
    db.add(Notification(
        user_id=patient.user_id,
        appointment_id=row.id,
        subject="Appointment request received",
        message=f"Appointment {row.booking_id} is pending approval.",
    ))
    db.commit()
    db.refresh(row)
    return row


@router.get("", response_model=list[AppointmentResponse])
def list_appointments(
    db: Session = Depends(get_db),
    status: str | None = None,
    appointment_date: str | None = None,
    doctor_id: int | None = None,
    user=Depends(get_current_user),
):
    query = select(Appointment).options(
        selectinload(Appointment.patient),
        selectinload(Appointment.doctor),
    )
    if status:
        query = query.where(Appointment.status == status)
    if appointment_date:
        date = datetime.strptime(appointment_date, "%Y-%m-%d").date()
        query = query.where(Appointment.appointment_date == date)
    if doctor_id:
        query = query.where(Appointment.doctor_id == doctor_id)
    if user.role.name == "Doctor":
        doctor = db.scalar(select(Doctor).where(Doctor.user_id == user.id))
        if doctor:
            query = query.where(Appointment.doctor_id == doctor.id)
    elif user.role.name == "Patient":
        patient = db.scalar(select(Patient).where(Patient.user_id == user.id))
        if patient:
            query = query.where(Appointment.patient_id == patient.id)
    return db.scalars(query.order_by(Appointment.appointment_date.desc(), Appointment.appointment_time.desc())).all()


@router.get("/{appointment_id}", response_model=AppointmentResponse)
def get_appointment(appointment_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    row = db.get(Appointment, appointment_id)
    if not row:
        raise HTTPException(404, "Appointment not found")
    return row


@router.patch("/{appointment_id}/cancel", response_model=AppointmentResponse)
def cancel_appointment(appointment_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    row = _lock_appointment(db, appointment_id)
    if user.role.name == "Patient":
        patient = db.scalar(select(Patient).where(Patient.user_id == user.id))
        if not patient or row.patient_id != patient.id:
            raise HTTPException(404, "Appointment not found")
    elif user.role.name == "Doctor":
        doctor = db.scalar(select(Doctor).where(Doctor.user_id == user.id))
        if not doctor or row.doctor_id != doctor.id:
            raise HTTPException(404, "Appointment not found")
    elif user.role.name not in {"Admin", "Receptionist"}:
        raise HTTPException(403, "Permission denied")
    old = row.status
    row.status = "Cancelled"
    db.add(AppointmentStatusHistory(appointment_id=row.id, old_status=old, new_status="Cancelled", changed_by=user.id))
    db.commit()
    db.refresh(row)
    return row


@router.patch("/{appointment_id}/reschedule", response_model=AppointmentResponse)
def reschedule_appointment(
    appointment_id: int,
    payload: RescheduleRequest,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    row = _lock_appointment(db, appointment_id)
    if row.doctor_id and not _is_released(row.status) and _has_confirmed_appointment(
        db,
        row.doctor_id,
        payload.appointment_date,
        payload.appointment_time,
        exclude_appointment_id=row.id,
    ):
        raise HTTPException(409, "This time slot is already booked")
    old_status = row.status
    row.appointment_date = payload.appointment_date
    row.appointment_time = payload.appointment_time
    db.add(AppointmentStatusHistory(
        appointment_id=row.id, old_status=old_status, new_status=row.status,
        changed_by=user.id, note="Appointment rescheduled",
    ))
    if row.doctor_id and _blocks_slot(row.status):
        _reallocate_pending_appointments(db, row, user.id)
    db.commit()
    db.refresh(row)
    return row


@router.put("/{appointment_id}", response_model=AppointmentResponse)
def update_appointment(
    appointment_id: int,
    payload: AppointmentUpdate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    current = db.get(Appointment, appointment_id)
    if not current:
        raise HTTPException(404, "Appointment not found")
    if user.role.name == "Doctor":
        doctor = db.scalar(select(Doctor).where(Doctor.user_id == user.id))
        if not doctor or current.doctor_id != doctor.id:
            raise HTTPException(404, "Appointment not found")
        if payload.doctor_id is not None:
            raise HTTPException(403, "Doctors cannot reassign appointments")
        allowed_doctor_statuses = {"Confirmed", "Checked In", "In Consultation", "Completed", "No Show"}
        if payload.status is not None and payload.status not in allowed_doctor_statuses:
            raise HTTPException(403, "Doctors cannot set this appointment status")
    elif user.role.name not in {"Admin", "Receptionist"}:
        raise HTTPException(403, "Permission denied")
    allowed = {"Pending","Confirmed","Checked In","In Consultation","Completed","Cancelled","Rejected","No Show"}
    if payload.status is not None and payload.status not in allowed:
        raise HTTPException(422, "Invalid appointment status")

    original_doctor_id = current.doctor_id
    original_state = (current.appointment_date, current.appointment_time, current.status)
    target_doctor_id = payload.doctor_id if payload.doctor_id is not None else original_doctor_id
    _lock_doctors(db, original_doctor_id, target_doctor_id)
    row = db.scalar(
        select(Appointment)
        .where(Appointment.id == appointment_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not row:
        raise HTTPException(404, "Appointment not found")
    if (
        row.doctor_id != original_doctor_id
        or (row.appointment_date, row.appointment_time, row.status) != original_state
    ):
        raise HTTPException(409, "Appointment changed; reload and try again")

    next_status = payload.status if payload.status is not None else row.status
    if (
        target_doctor_id is not None
        and not _is_released(next_status)
        and _has_confirmed_appointment(
            db,
            target_doctor_id,
            row.appointment_date,
            row.appointment_time,
            exclude_appointment_id=row.id,
        )
    ):
        raise HTTPException(409, "This time slot is already booked")

    old_status = row.status
    old_doctor_id = row.doctor_id
    if payload.doctor_id is not None:
        row.doctor_id = payload.doctor_id
    if payload.status is not None:
        row.status = payload.status
    if payload.status is not None and old_status != row.status:
        db.add(AppointmentStatusHistory(
            appointment_id=row.id, old_status=old_status, new_status=row.status, changed_by=user.id,
        ))
        if old_status != "Confirmed" and row.status == "Confirmed":
            db.add(Notification(
                user_id=row.patient.user_id,
                appointment_id=row.id,
                subject="Appointment confirmed",
                message=f"Your appointment {row.booking_id} has been confirmed.",
            ))
    if (
        row.doctor_id
        and _blocks_slot(row.status)
        and (
            row.status == "Confirmed"
            or not _blocks_slot(old_status)
            or old_doctor_id != row.doctor_id
        )
    ):
        _reallocate_pending_appointments(db, row, user.id)
    db.commit()
    db.refresh(row)
    return row
