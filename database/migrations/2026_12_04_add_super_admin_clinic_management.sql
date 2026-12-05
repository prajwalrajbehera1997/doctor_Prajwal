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

INSERT INTO clinics (
 name, clinic_type, email, phone, address, status
)
SELECT
 COALESCE(NULLIF(cs.clinic_name, ''), 'Smart Clinic'),
 'Clinic',
 cs.email,
 cs.phone,
 cs.address,
 'Active'
FROM clinic_settings cs
WHERE cs.id = 1
  AND NOT EXISTS (SELECT 1 FROM clinics);

INSERT INTO clinics (name, clinic_type, status)
SELECT 'Smart Clinic', 'Clinic', 'Active'
WHERE NOT EXISTS (SELECT 1 FROM clinics);

ALTER TABLE users ADD COLUMN clinic_id BIGINT NULL;
ALTER TABLE departments ADD COLUMN clinic_id BIGINT NULL;
ALTER TABLE patients ADD COLUMN clinic_id BIGINT NULL;
ALTER TABLE doctors ADD COLUMN clinic_id BIGINT NULL;
ALTER TABLE appointments ADD COLUMN clinic_id BIGINT NULL;
ALTER TABLE users ADD COLUMN activation_pending BOOLEAN NOT NULL DEFAULT FALSE;

UPDATE users
SET clinic_id = (SELECT id FROM clinics ORDER BY id LIMIT 1)
WHERE clinic_id IS NULL;

UPDATE departments
SET clinic_id = (SELECT id FROM clinics ORDER BY id LIMIT 1)
WHERE clinic_id IS NULL;

UPDATE patients
SET clinic_id = (SELECT id FROM clinics ORDER BY id LIMIT 1)
WHERE clinic_id IS NULL;

UPDATE doctors
SET clinic_id = (SELECT id FROM clinics ORDER BY id LIMIT 1)
WHERE clinic_id IS NULL;

UPDATE appointments
SET clinic_id = (SELECT id FROM clinics ORDER BY id LIMIT 1)
WHERE clinic_id IS NULL;

ALTER TABLE departments MODIFY clinic_id BIGINT NOT NULL;
ALTER TABLE patients MODIFY clinic_id BIGINT NOT NULL;
ALTER TABLE doctors MODIFY clinic_id BIGINT NOT NULL;
ALTER TABLE appointments MODIFY clinic_id BIGINT NOT NULL;

ALTER TABLE users
 ADD CONSTRAINT fk_users_clinic FOREIGN KEY (clinic_id) REFERENCES clinics(id),
 ADD INDEX idx_users_clinic (clinic_id);
ALTER TABLE departments
 DROP INDEX name,
 ADD CONSTRAINT uq_department_clinic_name UNIQUE (clinic_id, name),
 ADD CONSTRAINT fk_departments_clinic FOREIGN KEY (clinic_id) REFERENCES clinics(id),
 ADD INDEX idx_departments_clinic (clinic_id);
ALTER TABLE patients
 ADD CONSTRAINT fk_patients_clinic FOREIGN KEY (clinic_id) REFERENCES clinics(id),
 ADD INDEX idx_patients_clinic (clinic_id);
ALTER TABLE doctors
 ADD CONSTRAINT fk_doctors_clinic FOREIGN KEY (clinic_id) REFERENCES clinics(id),
 ADD INDEX idx_doctors_clinic (clinic_id);
ALTER TABLE appointments
 ADD CONSTRAINT fk_appointments_clinic FOREIGN KEY (clinic_id) REFERENCES clinics(id),
 ADD INDEX idx_appointments_clinic (clinic_id);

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

CREATE TABLE clinic_subscriptions (
 id BIGINT AUTO_INCREMENT PRIMARY KEY,
 clinic_id BIGINT NOT NULL UNIQUE,
 plan VARCHAR(30) NOT NULL DEFAULT 'Free',
 status VARCHAR(20) NOT NULL DEFAULT 'Active',
 start_date DATE NOT NULL,
 expiry_date DATE,
 CONSTRAINT fk_subscription_clinic FOREIGN KEY (clinic_id) REFERENCES clinics(id),
 INDEX idx_subscription_status (status)
);

INSERT INTO clinic_subscriptions (clinic_id, plan, status, start_date)
SELECT id, 'Free', 'Active', CURRENT_DATE()
FROM clinics
WHERE id = (SELECT MIN(id) FROM clinics)
  AND NOT EXISTS (SELECT 1 FROM clinic_subscriptions);

INSERT IGNORE INTO roles (name) VALUES ('SuperAdmin');
