from datetime import date, time
from typing import Literal
from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=72)


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    phone: str = Field(min_length=1, max_length=30)
    country: str = Field(min_length=1, max_length=100)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class UserResponse(BaseModel):
    id: int
    full_name: str
    email: str
    role: str
    phone: str | None = None

    model_config = {"from_attributes": True}


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=20)
    new_password: str = Field(min_length=8, max_length=72)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    full_name: str


class ProfileResponse(BaseModel):
    id: int
    full_name: str
    email: str
    role: str
    phone: str | None = None
    patient_id: int | None = None
    patient_code: str | None = None
    patient_email: str | None = None
    patient_phone: str | None = None
    date_of_birth: date | None = None
    gender: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    specialization: str | None = None
    qualification: str | None = None
    department_name: str | None = None
    registration_number: str | None = None
    bio: str | None = None
    consultation_fee: float | None = None
    consultation_fee_currency: str | None = None


class ProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=30)
    bio: str | None = Field(default=None, max_length=5000)
    date_of_birth: date | None = None
    gender: str | None = Field(default=None, max_length=20)
    address: str | None = None
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=100)


class DepartmentCreate(BaseModel):
    name: str
    description: str | None = None


class DepartmentUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = None


class DepartmentResponse(DepartmentCreate):
    id: int
    is_active: bool
    model_config = {"from_attributes": True}


class PatientCreate(BaseModel):
    full_name: str
    phone: str = Field(min_length=1, max_length=30)
    email: EmailStr | None = None
    date_of_birth: date | None = None
    gender: str | None = None
    address: str | None = None
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=100)


class PatientAccountCreate(PatientCreate):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)


class PatientUpdate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    phone: str = Field(min_length=1, max_length=30)
    email: EmailStr | None = None
    date_of_birth: date | None = None
    gender: str | None = Field(default=None, max_length=20)
    address: str | None = None
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=100)


class PatientResponse(PatientCreate):
    id: int
    patient_code: str
    model_config = {"from_attributes": True}


class DoctorCreate(BaseModel):
    full_name: str
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    phone: str | None = Field(default=None, max_length=30)
    department_id: int
    registration_number: str
    gender: Literal["Female", "Male", "Other"] | None = None
    specialization: str | None = None
    qualification: str | None = None
    bio: str | None = Field(default=None, max_length=5000)
    address: str | None = None
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(min_length=1, max_length=100)
    country: str = Field(min_length=1, max_length=100)
    consultation_fee: float = 0
    consultation_fee_currency: str = Field(default="INR", min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")


class DoctorUpdate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str | None = Field(default=None, min_length=8, max_length=72)
    phone: str | None = Field(default=None, max_length=30)
    department_id: int = Field(gt=0)
    registration_number: str = Field(min_length=1, max_length=50)
    gender: Literal["Female", "Male", "Other"] | None = None
    specialization: str | None = Field(default=None, max_length=100)
    qualification: str | None = Field(default=None, max_length=255)
    bio: str | None = Field(default=None, max_length=5000)
    address: str | None = None
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(min_length=1, max_length=100)
    country: str = Field(min_length=1, max_length=100)
    consultation_fee: float = Field(ge=0)
    consultation_fee_currency: str | None = Field(default=None, min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    is_available: bool


class DoctorFeeUpdate(BaseModel):
    consultation_fee: float = Field(ge=0, le=99999999.99)
    consultation_fee_currency: str | None = Field(default=None, min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")


class DoctorResponse(BaseModel):
    id: int
    department_id: int
    registration_number: str
    gender: str | None = None
    specialization: str | None
    qualification: str | None
    bio: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    phone: str | None = None
    consultation_fee: float
    consultation_fee_currency: str = "INR"
    is_available: bool
    full_name: str
    email: str | None = None


class ScheduleCreate(BaseModel):
    weekday: int = Field(ge=0, le=6)
    start_time: time
    end_time: time
    appointment_duration: Literal[15, 20, 30, 60]
    is_active: bool = True


class ScheduleResponse(ScheduleCreate):
    id: int
    doctor_id: int
    is_active: bool
    model_config = {"from_attributes": True}


class AppointmentCreate(BaseModel):
    patient_id: int | None = None
    patient: PatientCreate | None = None
    doctor_id: int
    alternative_doctor_id: int | None = None
    department_id: int
    appointment_date: date
    appointment_time: time
    appointment_type: str
    consultation_mode: Literal["In-person", "Online"]
    complaint: str | None = None
    symptoms: str | None = None
    problem_duration: str | None = None
    medical_history: str | None = None
    medications: str | None = None
    allergies: str | None = None


class AppointmentUpdate(BaseModel):
    doctor_id: int | None = None
    status: str | None = None


class RescheduleRequest(BaseModel):
    appointment_date: date
    appointment_time: time


class AppointmentResponse(BaseModel):
    id: int
    booking_id: str
    patient_id: int
    patient_code: str
    doctor_id: int | None
    alternative_doctor_id: int | None
    department_id: int
    appointment_date: date
    appointment_time: time
    appointment_type: str
    consultation_mode: str
    status: str
    complaint: str | None
    doctor_code: str | None = None
    model_config = {"from_attributes": True}
