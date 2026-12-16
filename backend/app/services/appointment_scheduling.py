from datetime import date, datetime, time, timedelta

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.models import (
    Appointment, AppointmentReminder, AppointmentStatusHistory, DoctorBlockedDate,
    DoctorBreak, DoctorSchedule, Notification, Role, User,
)

NON_BLOCKING_STATUSES = {"pending", "cancelled", "canceled", "rejected"}
RESCHEDULE_LOOKAHEAD_DAYS = 90


def find_next_available_slots(
    db: Session,
    doctor_id: int,
    start_date: date,
    start_time: time,
    clinic_id: int,
    reserved_slots: set[tuple[date, time]],
    slots_needed: int,
) -> list[tuple[date, time]]:
    if slots_needed <= 0:
        return []

    last_date = start_date + timedelta(days=RESCHEDULE_LOOKAHEAD_DAYS)
    schedules = {
        schedule.weekday: schedule
        for schedule in db.scalars(select(DoctorSchedule).where(
            DoctorSchedule.doctor_id == doctor_id,
            DoctorSchedule.is_active == True,
        )).all()
    }
    blocked_dates = set(db.scalars(select(DoctorBlockedDate.blocked_date).where(
        DoctorBlockedDate.doctor_id == doctor_id,
        DoctorBlockedDate.blocked_date >= start_date,
        DoctorBlockedDate.blocked_date <= last_date,
    )).all())
    breaks = db.scalars(select(DoctorBreak).where(
        DoctorBreak.doctor_id == doctor_id,
        or_(
            DoctorBreak.weekday.is_not(None),
            DoctorBreak.break_date.between(start_date, last_date),
        ),
    )).all()
    booked_slots = {
        (booked_date, booked_time)
        for booked_date, booked_time in db.execute(select(
            Appointment.appointment_date,
            Appointment.appointment_time,
        ).where(
            Appointment.clinic_id == clinic_id,
            Appointment.doctor_id == doctor_id,
            Appointment.appointment_date >= start_date,
            Appointment.appointment_date <= last_date,
            func.lower(Appointment.status).not_in(NON_BLOCKING_STATUSES),
        ).with_for_update()).all()
    }

    now = datetime.now()
    results = []
    for day_offset in range(RESCHEDULE_LOOKAHEAD_DAYS + 1):
        appointment_date = start_date + timedelta(days=day_offset)
        schedule = schedules.get(appointment_date.weekday())
        if not schedule or appointment_date in blocked_dates:
            continue

        current = datetime.combine(appointment_date, schedule.start_time)
        end = datetime.combine(appointment_date, schedule.end_time)
        while current + timedelta(minutes=schedule.appointment_duration) <= end:
            slot = current.time()
            slot_end = current + timedelta(minutes=schedule.appointment_duration)
            if (
                current > now
                and (appointment_date != start_date or slot > start_time)
                and (appointment_date, slot) not in booked_slots
                and (appointment_date, slot) not in reserved_slots
            ):
                overlaps_break = any(
                    (break_row.weekday == appointment_date.weekday()
                     or break_row.break_date == appointment_date)
                    and current < datetime.combine(appointment_date, break_row.end_time)
                    and slot_end > datetime.combine(appointment_date, break_row.start_time)
                    for break_row in breaks
                )
                if not overlaps_break:
                    results.append((appointment_date, slot))
                    reserved_slots.add((appointment_date, slot))
                    if len(results) == slots_needed:
                        return results
            current += timedelta(minutes=schedule.appointment_duration)
    return results


def _fits_weekly_schedule(appointment: Appointment, schedule: DoctorSchedule | None) -> bool:
    if not schedule or not schedule.is_active:
        return False

    appointment_start = datetime.combine(
        appointment.appointment_date,
        appointment.appointment_time,
    )
    schedule_start = datetime.combine(
        appointment.appointment_date,
        schedule.start_time,
    )
    schedule_end = datetime.combine(
        appointment.appointment_date,
        schedule.end_time,
    )
    elapsed_seconds = (appointment_start - schedule_start).total_seconds()
    appointment_end = appointment_start + timedelta(minutes=schedule.appointment_duration)
    slot_seconds = schedule.appointment_duration * 60
    return (
        elapsed_seconds >= 0
        and appointment_end <= schedule_end
        and elapsed_seconds % slot_seconds == 0
    )


def reschedule_future_appointments_outside_weekly_schedule(
    db: Session,
    doctor_id: int,
    changed_by: int,
) -> list[Appointment]:
    now = datetime.now()
    schedules = {
        schedule.weekday: schedule
        for schedule in db.scalars(select(DoctorSchedule).where(
            DoctorSchedule.doctor_id == doctor_id,
        )).all()
    }
    appointments = db.scalars(
        select(Appointment)
        .options(selectinload(Appointment.patient))
        .where(
            Appointment.doctor_id == doctor_id,
            func.lower(Appointment.status).in_({"pending", "confirmed"}),
            or_(
                Appointment.appointment_date > now.date(),
                and_(
                    Appointment.appointment_date == now.date(),
                    Appointment.appointment_time > now.time(),
                ),
            ),
        )
        .order_by(
            Appointment.appointment_date,
            Appointment.appointment_time,
            Appointment.id,
        )
        .with_for_update()
    ).all()

    affected = [
        appointment
        for appointment in appointments
        if not _fits_weekly_schedule(
            appointment,
            schedules.get(appointment.appointment_date.weekday()),
        )
    ]
    reserved_slots: set[tuple[date, time]] = set()
    unresolved = []
    patients_needing_contact = []
    rescheduled = []
    for appointment in affected:
        old_date = appointment.appointment_date
        old_time = appointment.appointment_time
        replacement = find_next_available_slots(
            db,
            doctor_id,
            old_date,
            old_time,
            appointment.clinic_id,
            reserved_slots,
            1,
        )
        if not replacement:
            unresolved.append(appointment)
            db.add(AppointmentStatusHistory(
                appointment_id=appointment.id,
                old_status=appointment.status,
                new_status=appointment.status,
                changed_by=changed_by,
                note=(
                    "Weekly availability changed; no replacement slot was found within "
                    f"{RESCHEDULE_LOOKAHEAD_DAYS} days."
                ),
            ))
            continue

        new_date, new_time = replacement[0]
        appointment.appointment_date = new_date
        appointment.appointment_time = new_time
        reminder = db.scalar(select(AppointmentReminder).where(
            AppointmentReminder.appointment_id == appointment.id,
        ))
        if reminder:
            reminder.patient_sent = False
            reminder.doctor_sent = False
        rescheduled.append(appointment)
        db.add(AppointmentStatusHistory(
            appointment_id=appointment.id,
            old_status=appointment.status,
            new_status=appointment.status,
            changed_by=changed_by,
            note=(
                f"Automatically moved from {old_date} {old_time.strftime('%H:%M')} "
                f"to {new_date} {new_time.strftime('%H:%M')} because the doctor's "
                "weekly availability changed."
            ),
        ))
        if appointment.patient.user_id:
            db.add(Notification(
                user_id=appointment.patient.user_id,
                appointment_id=appointment.id,
                subject="Appointment rescheduled",
                message=(
                    f"Your appointment {appointment.booking_id} was moved from "
                    f"{old_date} at {old_time.strftime('%H:%M')} to "
                    f"{new_date} at {new_time.strftime('%H:%M')}. "
                    f"Its status remains {appointment.status} because the doctor's "
                    "weekly availability changed."
                ),
            ))
        else:
            patients_needing_contact.append(appointment)

    if unresolved or patients_needing_contact:
        staff_user_ids = db.scalars(select(User.id).join(
            Role, User.role_id == Role.id,
        ).where(
            Role.name.in_(["Admin", "Receptionist"]),
            User.is_active == True,
            User.clinic_id == appointments[0].clinic_id,
        )).all()
        for appointment in unresolved:
            for staff_user_id in staff_user_ids:
                db.add(Notification(
                    user_id=staff_user_id,
                    appointment_id=appointment.id,
                    subject="Appointment needs manual follow-up",
                    message=(
                        f"Appointment {appointment.booking_id} no longer matches the doctor's "
                        f"weekly availability. No replacement slot was found within "
                        f"{RESCHEDULE_LOOKAHEAD_DAYS} days."
                    ),
                ))
        for appointment in patients_needing_contact:
            for staff_user_id in staff_user_ids:
                db.add(Notification(
                    user_id=staff_user_id,
                    appointment_id=appointment.id,
                    subject="Patient needs rescheduling update",
                    message=(
                        f"Appointment {appointment.booking_id} was moved to "
                        f"{appointment.appointment_date} at "
                        f"{appointment.appointment_time.strftime('%H:%M')}, but the patient "
                        "has no portal account for an in-app notification. Please contact them."
                    ),
                ))
    return rescheduled
