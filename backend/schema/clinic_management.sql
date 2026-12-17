CREATE DATABASE IF NOT EXISTS clinic_management CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE clinic_management;

CREATE TABLE roles (
 id INT AUTO_INCREMENT PRIMARY KEY,
 name VARCHAR(30) NOT NULL UNIQUE,
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

CREATE TABLE clinics (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 name VARCHAR(150) NOT NULL UNIQUE,
 clinic_type VARCHAR(30) NOT NULL DEFAULT 'Clinic',
 logo_url VARCHAR(500),
 email VARCHAR(255),
 phone VARCHAR(30),
 address TEXT,
 city VARCHAR(100),
 state VARCHAR(100),
 country VARCHAR(100),
 postal_code VARCHAR(20),
 registration_number VARCHAR(100) UNIQUE,
 status VARCHAR(20) NOT NULL DEFAULT 'Pending',
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 INDEX idx_clinics_status_created (status, created_at)
);

INSERT INTO clinics (name, clinic_type, status)
VALUES ('Smart Clinic', 'Clinic', 'Active');

CREATE TABLE users (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 role_id INT NOT NULL,
 clinic_id BIGINT NULL,
 email VARCHAR(255) NOT NULL UNIQUE,
 password_hash VARCHAR(255) NOT NULL,
 full_name VARCHAR(150) NOT NULL,
 phone VARCHAR(30),
 whatsapp_opt_in BOOLEAN NOT NULL DEFAULT FALSE,
 is_active BOOLEAN NOT NULL DEFAULT TRUE,
 activation_pending BOOLEAN NOT NULL DEFAULT FALSE,
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
 CONSTRAINT fk_users_role FOREIGN KEY (role_id) REFERENCES roles(id),
 CONSTRAINT fk_users_clinic FOREIGN KEY (clinic_id) REFERENCES clinics(id),
 INDEX idx_users_role (role_id),
 INDEX idx_users_clinic (clinic_id)
);

CREATE TABLE password_reset_tokens (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 user_id BIGINT NOT NULL,
 token_hash CHAR(64) NOT NULL UNIQUE,
 expires_at DATETIME NOT NULL,
 used_at DATETIME NULL,
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT fk_reset_token_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
 INDEX idx_reset_token_user (user_id),
 INDEX idx_reset_token_expiry (expires_at)
);

CREATE TABLE departments (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 clinic_id BIGINT NOT NULL,
 name VARCHAR(100) NOT NULL,
 description TEXT,
 is_active BOOLEAN NOT NULL DEFAULT TRUE,
 CONSTRAINT fk_departments_clinic FOREIGN KEY (clinic_id) REFERENCES clinics(id),
 UNIQUE KEY uq_department_clinic_name (clinic_id, name),
 INDEX idx_departments_clinic (clinic_id),
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

CREATE TABLE patients (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 clinic_id BIGINT NOT NULL,
 patient_code VARCHAR(20) NOT NULL UNIQUE,
 user_id BIGINT UNIQUE,
 full_name VARCHAR(150) NOT NULL,
 phone VARCHAR(30) NOT NULL,
 email VARCHAR(255),
 date_of_birth DATE,
 gender VARCHAR(20),
 address TEXT,
 city VARCHAR(100),
 state VARCHAR(100),
 country VARCHAR(100),
 is_active BOOLEAN NOT NULL DEFAULT TRUE,
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
 CONSTRAINT fk_patients_clinic FOREIGN KEY (clinic_id) REFERENCES clinics(id),
 CONSTRAINT fk_patients_user FOREIGN KEY (user_id) REFERENCES users(id),
 INDEX idx_patients_clinic (clinic_id),
 INDEX idx_patients_phone (phone),
 INDEX idx_patients_name (full_name)
);

CREATE TABLE doctors (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 clinic_id BIGINT NOT NULL,
 user_id BIGINT NOT NULL UNIQUE,
 department_id BIGINT NOT NULL,
 registration_number VARCHAR(50) NOT NULL UNIQUE,
 gender VARCHAR(20),
 specialization VARCHAR(100),
 qualification VARCHAR(255),
 bio TEXT,
 address TEXT,
 city VARCHAR(100),
 state VARCHAR(100),
 country VARCHAR(100),
 consultation_fee DECIMAL(10,2) NOT NULL DEFAULT 0,
 consultation_fee_currency CHAR(3) NOT NULL DEFAULT 'INR',
 is_available BOOLEAN NOT NULL DEFAULT TRUE,
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
 CONSTRAINT fk_doctors_clinic FOREIGN KEY (clinic_id) REFERENCES clinics(id),
 CONSTRAINT fk_doctors_user FOREIGN KEY (user_id) REFERENCES users(id),
 CONSTRAINT fk_doctors_department FOREIGN KEY (department_id) REFERENCES departments(id),
 INDEX idx_doctors_clinic (clinic_id),
 INDEX idx_doctors_department (department_id)
);

CREATE TABLE doctor_schedules (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 doctor_id BIGINT NOT NULL,
 weekday TINYINT NOT NULL,
 start_time TIME NOT NULL,
 end_time TIME NOT NULL,
 appointment_duration SMALLINT NOT NULL,
 is_active BOOLEAN NOT NULL DEFAULT TRUE,
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
 CONSTRAINT fk_schedule_doctor FOREIGN KEY (doctor_id) REFERENCES doctors(id),
 UNIQUE KEY uq_schedule (doctor_id, weekday),
 CONSTRAINT chk_schedule_time CHECK (start_time < end_time),
 CONSTRAINT chk_duration CHECK (appointment_duration IN (15,20,30,60))
);

CREATE TABLE doctor_breaks (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 doctor_id BIGINT NOT NULL,
 weekday TINYINT,
 break_date DATE,
 start_time TIME NOT NULL,
 end_time TIME NOT NULL,
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT fk_break_doctor FOREIGN KEY (doctor_id) REFERENCES doctors(id),
 INDEX idx_break_doctor_date (doctor_id, break_date)
);

CREATE TABLE doctor_blocked_dates (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 doctor_id BIGINT NOT NULL,
 blocked_date DATE NOT NULL,
 reason VARCHAR(255),
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT fk_blocked_doctor FOREIGN KEY (doctor_id) REFERENCES doctors(id),
 UNIQUE KEY uq_blocked (doctor_id, blocked_date)
);

CREATE TABLE appointments (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 clinic_id BIGINT NOT NULL,
 booking_id VARCHAR(30) NOT NULL UNIQUE,
 patient_id BIGINT NOT NULL,
 doctor_id BIGINT,
 alternative_doctor_id BIGINT,
 department_id BIGINT NOT NULL,
 appointment_date DATE NOT NULL,
 appointment_time TIME NOT NULL,
 appointment_type VARCHAR(30) NOT NULL,
 consultation_mode VARCHAR(20) NOT NULL,
 status VARCHAR(20) NOT NULL DEFAULT 'Pending',
 complaint TEXT,
 symptoms TEXT,
 problem_duration VARCHAR(100),
 medical_history TEXT,
 medications TEXT,
 allergies TEXT,
 created_by BIGINT,
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
 CONSTRAINT fk_appointments_clinic FOREIGN KEY (clinic_id) REFERENCES clinics(id),
 CONSTRAINT fk_appt_patient FOREIGN KEY (patient_id) REFERENCES patients(id),
 CONSTRAINT fk_appt_doctor FOREIGN KEY (doctor_id) REFERENCES doctors(id),
 CONSTRAINT fk_appt_alt_doctor FOREIGN KEY (alternative_doctor_id) REFERENCES doctors(id),
 CONSTRAINT fk_appt_department FOREIGN KEY (department_id) REFERENCES departments(id),
 INDEX idx_appt_patient (patient_id),
 INDEX idx_appt_doctor_slot (doctor_id, appointment_date, appointment_time),
 INDEX idx_appt_status (status),
 INDEX idx_appt_date (appointment_date),
 INDEX idx_appointments_clinic (clinic_id)
);

CREATE TABLE appointment_status_history (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 appointment_id BIGINT NOT NULL,
 old_status VARCHAR(20),
 new_status VARCHAR(20) NOT NULL,
 changed_by BIGINT,
 note TEXT,
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT fk_status_appt FOREIGN KEY (appointment_id) REFERENCES appointments(id) ON DELETE CASCADE
);

CREATE TABLE patient_medical_history (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 patient_id BIGINT NOT NULL,
 description TEXT NOT NULL,
 record_date DATE,
 document_path VARCHAR(500),
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT fk_history_patient FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE
);

CREATE TABLE consultations (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 appointment_id BIGINT NOT NULL UNIQUE,
 doctor_id BIGINT NOT NULL,
 diagnosis TEXT,
 notes TEXT,
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
 CONSTRAINT fk_consult_appt FOREIGN KEY (appointment_id) REFERENCES appointments(id),
 CONSTRAINT fk_consult_doctor FOREIGN KEY (doctor_id) REFERENCES doctors(id)
);

CREATE TABLE prescriptions (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 consultation_id BIGINT NOT NULL,
 prescription_number VARCHAR(30) NOT NULL UNIQUE,
 instructions TEXT,
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT fk_prescription_consult FOREIGN KEY (consultation_id) REFERENCES consultations(id)
);

CREATE TABLE prescription_items (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 prescription_id BIGINT NOT NULL,
 medicine_name VARCHAR(150) NOT NULL,
 dosage VARCHAR(100),
 frequency VARCHAR(100),
 duration VARCHAR(100),
 instructions TEXT,
 CONSTRAINT fk_prescription_item FOREIGN KEY (prescription_id) REFERENCES prescriptions(id) ON DELETE CASCADE
);

CREATE TABLE notifications (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 user_id BIGINT,
 appointment_id BIGINT,
 channel VARCHAR(20) NOT NULL DEFAULT 'in_app',
 subject VARCHAR(255),
 message TEXT NOT NULL,
 is_read BOOLEAN NOT NULL DEFAULT FALSE,
 sent_at TIMESTAMP NULL,
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT fk_notification_user FOREIGN KEY (user_id) REFERENCES users(id),
 CONSTRAINT fk_notification_appt FOREIGN KEY (appointment_id) REFERENCES appointments(id)
);

CREATE TABLE clinic_settings (
 id SMALLINT PRIMARY KEY DEFAULT 1,
 clinic_name VARCHAR(150) NOT NULL DEFAULT 'Smart Clinic',
 address TEXT,
 phone VARCHAR(30),
 email VARCHAR(255),
 timezone VARCHAR(50) NOT NULL DEFAULT 'UTC',
 online_booking_enabled BOOLEAN NOT NULL DEFAULT TRUE,
 updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

CREATE TABLE clinic_registration_requests (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 clinic_name VARCHAR(150) NOT NULL,
 clinic_type VARCHAR(30) NOT NULL,
 logo_url VARCHAR(500),
 email VARCHAR(255) NOT NULL,
 phone VARCHAR(30) NOT NULL,
 address TEXT NOT NULL,
 city VARCHAR(100) NOT NULL,
 state VARCHAR(100) NOT NULL,
 country VARCHAR(100) NOT NULL,
 postal_code VARCHAR(20),
 registration_number VARCHAR(100) NOT NULL,
 administrator_name VARCHAR(150) NOT NULL,
 administrator_email VARCHAR(255) NOT NULL,
 administrator_phone VARCHAR(30) NOT NULL,
 status VARCHAR(20) NOT NULL DEFAULT 'Pending',
 rejection_reason TEXT,
 reviewed_by BIGINT,
 reviewed_at DATETIME,
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT fk_clinic_request_reviewer FOREIGN KEY (reviewed_by) REFERENCES users(id),
 INDEX idx_clinic_requests_status_created (status, created_at)
);

CREATE TABLE doctor_registration_requests (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 clinic_id BIGINT NOT NULL,
 full_name VARCHAR(150) NOT NULL,
 email VARCHAR(255) NOT NULL,
 password_hash VARCHAR(255),
 phone VARCHAR(30) NOT NULL,
 registration_number VARCHAR(50) NOT NULL,
 specialization VARCHAR(100),
 qualification VARCHAR(255),
 address TEXT,
 city VARCHAR(100) NOT NULL,
 state VARCHAR(100) NOT NULL,
 country VARCHAR(100) NOT NULL,
 status VARCHAR(20) NOT NULL DEFAULT 'Pending',
 rejection_reason TEXT,
 reviewed_by BIGINT,
 reviewed_at DATETIME,
 created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT fk_doctor_registration_clinic FOREIGN KEY (clinic_id) REFERENCES clinics(id) ON DELETE CASCADE,
 CONSTRAINT fk_doctor_registration_reviewer FOREIGN KEY (reviewed_by) REFERENCES users(id),
 INDEX idx_doctor_registration_clinic_status (clinic_id, status),
 INDEX idx_doctor_registration_email (email)
);

CREATE TABLE subscription_plans (
 id INT AUTO_INCREMENT PRIMARY KEY,
 name VARCHAR(30) NOT NULL UNIQUE,
 description VARCHAR(500) NOT NULL DEFAULT '',
 price DECIMAL(10,2) NOT NULL DEFAULT 0.00,
 currency CHAR(3) NOT NULL DEFAULT 'INR',
 billing_interval VARCHAR(10) NOT NULL DEFAULT 'month',
 features JSON NOT NULL,
 is_active BOOLEAN NOT NULL DEFAULT TRUE,
 created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO subscription_plans
 (name, description, price, currency, billing_interval, features, is_active)
VALUES
 ('Free', 'Essential tools to get started.', 0.00, 'INR', 'month',
  JSON_ARRAY('Manage appointments', 'Clinic dashboard'), TRUE);

CREATE TABLE clinic_subscriptions (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 clinic_id BIGINT NOT NULL UNIQUE,
 plan_id INT,
 plan VARCHAR(30) NOT NULL DEFAULT 'Free',
 status VARCHAR(20) NOT NULL DEFAULT 'Active',
 start_date DATE NOT NULL,
 expiry_date DATE,
 stripe_customer_id VARCHAR(255),
 stripe_subscription_id VARCHAR(255) UNIQUE,
 CONSTRAINT fk_subscription_clinic FOREIGN KEY (clinic_id) REFERENCES clinics(id),
 CONSTRAINT fk_clinic_subscription_plan FOREIGN KEY (plan_id) REFERENCES subscription_plans(id),
 INDEX idx_subscription_status (status)
);

CREATE TABLE stripe_payments (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 clinic_id BIGINT NOT NULL,
 stripe_invoice_id VARCHAR(255) NOT NULL UNIQUE,
 stripe_payment_intent_id VARCHAR(255),
 plan_name VARCHAR(30) NOT NULL,
 amount DECIMAL(12,3) NOT NULL,
 tax_amount DECIMAL(12,3),
 refunded_amount DECIMAL(12,3) NOT NULL DEFAULT 0.000,
 currency CHAR(3) NOT NULL,
 status VARCHAR(20) NOT NULL,
 paid_at DATETIME,
 created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT fk_stripe_payment_clinic FOREIGN KEY (clinic_id) REFERENCES clinics(id),
 INDEX idx_stripe_payment_clinic (clinic_id),
 INDEX idx_stripe_payment_status (status)
);

CREATE TABLE stripe_payouts (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 stripe_payout_id VARCHAR(255) NOT NULL UNIQUE,
 request_id CHAR(36) NOT NULL,
 amount DECIMAL(12,2) NOT NULL,
 currency CHAR(3) NOT NULL,
 status VARCHAR(20) NOT NULL,
 created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE INDEX uq_stripe_payout_request_currency (request_id, currency),
 INDEX idx_stripe_payout_status (status)
);

INSERT INTO clinic_subscriptions (clinic_id, plan_id, plan, status, start_date)
SELECT id, (SELECT id FROM subscription_plans WHERE name = 'Free'), 'Free', 'Active', CURRENT_DATE()
FROM clinics
WHERE name = 'Smart Clinic';

CREATE TABLE audit_logs (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 user_id BIGINT,
 action VARCHAR(100) NOT NULL,
 entity_type VARCHAR(100),
 entity_id VARCHAR(50),
 details TEXT,
 ip_address VARCHAR(45),
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 INDEX idx_audit_user (user_id),
 INDEX idx_audit_entity (entity_type, entity_id)
);

CREATE TABLE google_integrations (
 user_id BIGINT NOT NULL PRIMARY KEY,
 google_email VARCHAR(255) NOT NULL,
 access_token_encrypted TEXT NOT NULL,
 refresh_token_encrypted TEXT NOT NULL,
 access_token_expires_at DATETIME NOT NULL,
 spreadsheet_id VARCHAR(255),
 spreadsheet_initialized BOOLEAN NOT NULL DEFAULT FALSE,
 created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT fk_google_integrations_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE google_oauth_states (
 state_hash CHAR(64) NOT NULL PRIMARY KEY,
 user_id BIGINT NOT NULL,
 expires_at DATETIME NOT NULL,
 INDEX idx_google_oauth_states_user (user_id),
 CONSTRAINT fk_google_oauth_states_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE google_appointment_records (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 user_id BIGINT NOT NULL,
 appointment_id BIGINT NOT NULL,
 spreadsheet_row INT,
 calendar_event_id VARCHAR(255),
 UNIQUE KEY uq_google_appointment_record_user (user_id, appointment_id),
 INDEX idx_google_appointment_record_appointment (appointment_id),
 CONSTRAINT fk_google_appointment_record_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
 CONSTRAINT fk_google_appointment_record_appointment FOREIGN KEY (appointment_id) REFERENCES appointments(id) ON DELETE CASCADE
);

CREATE TABLE appointment_reminders (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 appointment_id BIGINT NOT NULL UNIQUE,
 patient_sent BOOLEAN NOT NULL DEFAULT FALSE,
 doctor_sent BOOLEAN NOT NULL DEFAULT FALSE,
 CONSTRAINT fk_appointment_reminders_appointment FOREIGN KEY (appointment_id) REFERENCES appointments(id) ON DELETE CASCADE
);

CREATE TABLE clinic_google_integrations (
 clinic_id BIGINT NOT NULL PRIMARY KEY,
 calendar_id VARCHAR(255) NOT NULL,
 spreadsheet_id VARCHAR(255) NOT NULL,
 spreadsheet_initialized BOOLEAN NOT NULL DEFAULT FALSE,
 updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT fk_clinic_google_integration_clinic FOREIGN KEY (clinic_id) REFERENCES clinics(id) ON DELETE CASCADE
);

CREATE TABLE clinic_google_appointment_records (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 clinic_id BIGINT NOT NULL,
 appointment_id BIGINT NOT NULL,
 spreadsheet_row INT,
 calendar_event_id VARCHAR(255),
 UNIQUE KEY uq_clinic_google_appointment (clinic_id, appointment_id),
 INDEX idx_clinic_google_appointment (appointment_id),
 CONSTRAINT fk_clinic_google_record_clinic FOREIGN KEY (clinic_id) REFERENCES clinics(id) ON DELETE CASCADE,
 CONSTRAINT fk_clinic_google_record_appointment FOREIGN KEY (appointment_id) REFERENCES appointments(id) ON DELETE CASCADE
);

INSERT INTO roles(name) VALUES ('Admin'),('Receptionist'),('Doctor'),('Patient'),('SuperAdmin');
INSERT INTO departments(clinic_id,name,description)
SELECT id, 'General Medicine','Primary and general care' FROM clinics WHERE name = 'Smart Clinic';
INSERT INTO departments(clinic_id,name,description)
SELECT id, 'Cardiology','Heart and cardiovascular care' FROM clinics WHERE name = 'Smart Clinic';

CREATE OR REPLACE VIEW v_appointments_with_codes AS
SELECT
 a.id AS appointment_row_id,
 a.booking_id,
 a.patient_id,
 p.patient_code,
 p.full_name AS patient_name,
 a.doctor_id,
 d.registration_number AS doctor_code,
 du.full_name AS doctor_name,
 a.alternative_doctor_id,
 ad.registration_number AS alternative_doctor_code,
 a.department_id,
 a.appointment_date,
 a.appointment_time,
 a.status
FROM appointments a
JOIN patients p ON p.id = a.patient_id
LEFT JOIN doctors d ON d.id = a.doctor_id
LEFT JOIN users du ON du.id = d.user_id
LEFT JOIN doctors ad ON ad.id = a.alternative_doctor_id;

CREATE OR REPLACE VIEW v_doctor_schedules_with_codes AS
SELECT
 s.id AS schedule_id,
 s.doctor_id,
 d.registration_number AS doctor_code,
 u.full_name AS doctor_name,
 s.weekday,
 s.start_time,
 s.end_time,
 s.appointment_duration,
 s.is_active
FROM doctor_schedules s
JOIN doctors d ON d.id = s.doctor_id
JOIN users u ON u.id = d.user_id;

CREATE OR REPLACE VIEW v_doctor_breaks_with_codes AS
SELECT
 b.id AS break_id,
 b.doctor_id,
 d.registration_number AS doctor_code,
 u.full_name AS doctor_name,
 b.weekday,
 b.break_date,
 b.start_time,
 b.end_time
FROM doctor_breaks b
JOIN doctors d ON d.id = b.doctor_id
JOIN users u ON u.id = d.user_id;

CREATE OR REPLACE VIEW v_appointment_status_history_with_codes AS
SELECT
 h.id AS history_id,
 h.appointment_id,
 a.booking_id,
 a.patient_id,
 p.patient_code,
 a.doctor_id,
 d.registration_number AS doctor_code,
 h.changed_by,
 actor.full_name AS changed_by_name,
 h.old_status,
 h.new_status,
 h.note,
 h.created_at
FROM appointment_status_history h
JOIN appointments a ON a.id = h.appointment_id
JOIN patients p ON p.id = a.patient_id
LEFT JOIN doctors d ON d.id = a.doctor_id
LEFT JOIN users actor ON actor.id = h.changed_by;
