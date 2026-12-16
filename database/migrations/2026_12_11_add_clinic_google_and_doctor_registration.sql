CREATE TABLE doctor_registration_requests (
    id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    clinic_id BIGINT NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NULL,
    phone VARCHAR(30) NOT NULL,
    registration_number VARCHAR(50) NOT NULL,
    specialization VARCHAR(100) NULL,
    qualification VARCHAR(255) NULL,
    address TEXT NULL,
    city VARCHAR(100) NOT NULL,
    state VARCHAR(100) NOT NULL,
    country VARCHAR(100) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'Pending',
    rejection_reason TEXT NULL,
    reviewed_by BIGINT NULL,
    reviewed_at DATETIME NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_doctor_registration_clinic_status (clinic_id, status),
    INDEX idx_doctor_registration_email (email),
    CONSTRAINT fk_doctor_registration_clinic
        FOREIGN KEY (clinic_id) REFERENCES clinics(id) ON DELETE CASCADE,
    CONSTRAINT fk_doctor_registration_reviewer
        FOREIGN KEY (reviewed_by) REFERENCES users(id)
);

CREATE TABLE clinic_google_integrations (
    clinic_id BIGINT NOT NULL PRIMARY KEY,
    calendar_id VARCHAR(255) NOT NULL,
    spreadsheet_id VARCHAR(255) NOT NULL,
    spreadsheet_initialized BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_clinic_google_integration_clinic
        FOREIGN KEY (clinic_id) REFERENCES clinics(id) ON DELETE CASCADE
);

CREATE TABLE clinic_google_appointment_records (
    id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    clinic_id BIGINT NOT NULL,
    appointment_id BIGINT NOT NULL,
    spreadsheet_row INT NULL,
    calendar_event_id VARCHAR(255) NULL,
    UNIQUE KEY uq_clinic_google_appointment (clinic_id, appointment_id),
    INDEX idx_clinic_google_appointment (appointment_id),
    CONSTRAINT fk_clinic_google_record_clinic
        FOREIGN KEY (clinic_id) REFERENCES clinics(id) ON DELETE CASCADE,
    CONSTRAINT fk_clinic_google_record_appointment
        FOREIGN KEY (appointment_id) REFERENCES appointments(id) ON DELETE CASCADE
);
