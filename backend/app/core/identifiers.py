def patient_code_for_id(patient_id: int) -> str:
    return f"PAT-{patient_id + 1000:04d}"


def booking_code_for_id(appointment_id: int) -> str:
    return f"APT-{appointment_id + 1000:04d}"
