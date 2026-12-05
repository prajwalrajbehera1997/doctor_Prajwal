from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.database import get_db
from app.models.models import Appointment, Doctor, Patient

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/admin")
def admin_dashboard(
    db: Session = Depends(get_db),
    user=Depends(require_roles("Admin")),
):
    today = date.today()
    clinic_filter = user.clinic_id
    total_patients = db.scalar(select(func.count(Patient.id)).where(
        Patient.clinic_id == clinic_filter,
    )) or 0
    total_doctors = db.scalar(select(func.count(Doctor.id)).where(
        Doctor.clinic_id == clinic_filter,
    )) or 0
    today_appointments = db.scalar(select(func.count(Appointment.id)).where(
        Appointment.clinic_id == clinic_filter,
        Appointment.appointment_date == today,
    )) or 0
    status_counts = dict(db.execute(
        select(Appointment.status, func.count(Appointment.id))
        .where(Appointment.clinic_id == clinic_filter)
        .group_by(Appointment.status)
    ).all())
    available_doctors = db.scalar(select(func.count(Doctor.id)).where(
        Doctor.clinic_id == clinic_filter,
        Doctor.is_available == True,
    )) or 0
    recent = db.scalars(
        select(Appointment)
        .where(Appointment.clinic_id == clinic_filter)
        .order_by(Appointment.id.desc())
        .limit(10)
    ).all()
    return {
        "total_patients": total_patients,
        "total_doctors": total_doctors,
        "today_appointments": today_appointments,
        "pending_appointments": status_counts.get("Pending", 0),
        "confirmed_appointments": status_counts.get("Confirmed", 0),
        "completed_appointments": status_counts.get("Completed", 0),
        "cancelled_appointments": status_counts.get("Cancelled", 0),
        "available_doctors": available_doctors,
        "recent_appointments": [
            {
                "id": row.id,
                "booking_id": row.booking_id,
                "patient_code": row.patient.patient_code,
                "doctor_code": row.doctor.registration_number if row.doctor else None,
                "status": row.status,
                "appointment_date": str(row.appointment_date),
                "appointment_time": str(row.appointment_time),
                "patient_name": row.patient.full_name,
                "doctor_name": row.doctor.user.full_name if row.doctor else "Unassigned",
            } for row in recent
        ],
    }


@router.get("/doctor")
def doctor_dashboard(
    db: Session = Depends(get_db),
    user=Depends(require_roles("Doctor")),
):
    doctor = db.scalar(select(Doctor).where(
        Doctor.user_id == user.id,
        Doctor.clinic_id == user.clinic_id,
    ))
    if not doctor:
        return {
            "today": [],
            "upcoming": [],
            "completed": 0,
            "consultation_fee": 0,
            "consultation_fee_currency": "INR",
        }
    today = date.today()
    today_rows = db.scalars(select(Appointment).where(
        Appointment.clinic_id == user.clinic_id,
        Appointment.doctor_id == doctor.id,
        Appointment.appointment_date == today,
    ).order_by(Appointment.appointment_time)).all()
    upcoming = db.scalars(select(Appointment).where(
        Appointment.clinic_id == user.clinic_id,
        Appointment.doctor_id == doctor.id,
        Appointment.appointment_date > today,
    ).order_by(Appointment.appointment_date, Appointment.appointment_time).limit(20)).all()
    completed = db.scalar(select(func.count(Appointment.id)).where(
        Appointment.clinic_id == user.clinic_id,
        Appointment.doctor_id == doctor.id,
        Appointment.status == "Completed",
    )) or 0
    serialize = lambda rows: [
        {"id": r.id, "booking_id": r.booking_id, "status": r.status,
         "appointment_date": str(r.appointment_date), "appointment_time": str(r.appointment_time),
         "patient_name": r.patient.full_name, "patient_code": r.patient.patient_code,
         "doctor_code": r.doctor.registration_number if r.doctor else None}
        for r in rows
    ]
    return {
        "today": serialize(today_rows),
        "upcoming": serialize(upcoming),
        "completed": completed,
        "consultation_fee": float(doctor.consultation_fee),
        "consultation_fee_currency": doctor.consultation_fee_currency,
    }


@router.get("/receptionist")
def receptionist_dashboard(
    db: Session = Depends(get_db),
    user=Depends(require_roles("Admin", "Receptionist")),
):
    today = date.today()
    rows = db.scalars(select(Appointment).where(
        Appointment.clinic_id == user.clinic_id,
        Appointment.appointment_date == today,
    ).order_by(Appointment.appointment_time)).all()
    return {
        "today_appointments": [
            {"id": r.id, "booking_id": r.booking_id, "status": r.status,
             "appointment_date": str(r.appointment_date),
             "appointment_time": str(r.appointment_time),
             "patient_code": r.patient.patient_code,
             "doctor_code": r.doctor.registration_number if r.doctor else None,
             "patient_name": r.patient.full_name,
             "doctor_name": r.doctor.user.full_name if r.doctor else "Unassigned"} for r in rows
        ]
    }


@router.get("/patient")
def patient_dashboard(
    db: Session = Depends(get_db),
    user=Depends(require_roles("Patient")),
):
    patient = db.scalar(select(Patient).where(
        Patient.user_id == user.id,
        Patient.clinic_id == user.clinic_id,
    ))
    if not patient:
        return {"upcoming": [], "history": []}
    today = date.today()
    upcoming = db.scalars(select(Appointment).where(
        Appointment.clinic_id == user.clinic_id,
        Appointment.patient_id == patient.id,
        Appointment.appointment_date >= today,
        Appointment.status.not_in(["Cancelled", "Rejected", "Completed"]),
    ).order_by(Appointment.appointment_date, Appointment.appointment_time)).all()
    history = db.scalars(select(Appointment).where(
        Appointment.clinic_id == user.clinic_id,
        Appointment.patient_id == patient.id,
    ).order_by(Appointment.appointment_date.desc()).limit(50)).all()
    serialize = lambda rows: [
        {"id": r.id, "booking_id": r.booking_id, "status": r.status,
         "appointment_date": str(r.appointment_date), "appointment_time": str(r.appointment_time),
         "doctor_name": r.doctor.user.full_name if r.doctor else "Unassigned",
         "doctor_code": r.doctor.registration_number if r.doctor else None}
        for r in rows
    ]
    return {"upcoming": serialize(upcoming), "history": serialize(history)}
