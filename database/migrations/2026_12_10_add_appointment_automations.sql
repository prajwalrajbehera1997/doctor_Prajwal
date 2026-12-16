CREATE TABLE google_integrations (
    user_id BIGINT NOT NULL PRIMARY KEY,
    google_email VARCHAR(255) NOT NULL,
    access_token_encrypted TEXT NOT NULL,
    refresh_token_encrypted TEXT NOT NULL,
    access_token_expires_at DATETIME NOT NULL,
    spreadsheet_id VARCHAR(255) NULL,
    spreadsheet_initialized BOOLEAN NOT NULL DEFAULT FALSE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_google_integrations_user
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

ALTER TABLE users
    ADD COLUMN whatsapp_opt_in BOOLEAN NOT NULL DEFAULT FALSE;

CREATE TABLE google_oauth_states (
    state_hash VARCHAR(64) NOT NULL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    expires_at DATETIME NOT NULL,
    INDEX idx_google_oauth_states_user (user_id),
    CONSTRAINT fk_google_oauth_states_user
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE google_appointment_records (
    id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    appointment_id BIGINT NOT NULL,
    spreadsheet_row INT NULL,
    calendar_event_id VARCHAR(255) NULL,
    UNIQUE KEY uq_google_appointment_record_user (user_id, appointment_id),
    INDEX idx_google_appointment_record_appointment (appointment_id),
    CONSTRAINT fk_google_appointment_record_user
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_google_appointment_record_appointment
        FOREIGN KEY (appointment_id) REFERENCES appointments(id) ON DELETE CASCADE
);

CREATE TABLE appointment_reminders (
    id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    appointment_id BIGINT NOT NULL UNIQUE,
    patient_sent BOOLEAN NOT NULL DEFAULT FALSE,
    doctor_sent BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT fk_appointment_reminders_appointment
        FOREIGN KEY (appointment_id) REFERENCES appointments(id) ON DELETE CASCADE
);

INSERT INTO appointment_reminders (appointment_id, patient_sent, doctor_sent)
SELECT id, FALSE, FALSE
FROM appointments;
