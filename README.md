# Smart Clinic Management & Appointment Automation System

## Local development

### MySQL
1. Create the database and import `database/clinic_management.sql`.
2. Copy `backend/.env.example` to `backend/.env`, then replace `YOUR_MYSQL_PASSWORD` with the password for your MySQL user.
   ```powershell
   Copy-Item backend\.env.example backend\.env
   notepad backend\.env
   ```
3. If you already have a database, apply the migrations in `database/migrations/` in date order, including `2026_12_02_add_staff_email_domain.sql`, `2026_12_03_standardize_patient_and_booking_ids.sql`, `2026_12_03_add_readable_identifier_views.sql`, `2026_12_03_allow_pending_appointment_slot_collisions.sql`, and `2026_12_03_add_doctor_gender.sql`.
4. If your password contains URL-reserved characters (such as `@`, `:`, or `/`), URL-encode it in `DATABASE_URL`.
5. With `DEBUG=true`, a successful local password reset request opens the set-password form directly; reset emails are bypassed in debug mode. Never enable debug mode in production.
6. To deliver reset links by email, set `DEBUG=false` and configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and `EMAIL_FROM`.

### Backend
```powershell
cd backend
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Swagger documentation is available at `http://localhost:8000/docs`.

Seed development accounts:
```powershell
cd backend
python seed.py
```
Fresh development seeds create `admin@smartclinic.com` and `reception@smartclinic.com` with the seed password `Password123`; do not use these defaults in production. The configured local database may have rotated passwords recorded in the ignored `CREDENTIALS.txt` file. Doctor and patient roles remain available for normal clinic workflows, but no demo doctor or patient accounts are created by the seed. Passwords are stored as bcrypt hashes in MySQL. Use the forgot-password flow to change an existing account's password.

Patients can self-register with an email and password, or Admin, Reception Desk, and Doctors can create their accounts. Each path checks for an existing email, so trying to create the same account through the other path returns an error. Duplicate patient records with matching name and phone are also prevented, and appointment booking reuses an existing matching patient record.

Multiple appointment requests may remain Pending for the same doctor and time. Confirming one reserves that slot and moves the remaining Pending requests, oldest first, to separate earliest available slots within 90 days, automatically confirming each moved appointment and notifying its patient. Staff are notified if no replacement slot is found.

When weekly availability changes, future Pending and Confirmed appointments that no longer fit the doctor's active schedule are moved to the earliest available slot within 90 days. Their current statuses are preserved, portal patients are notified, and staff are alerted if a patient needs follow-up or no replacement is available.

### Data exports
Appointments can be exported from the Appointments page as CSV or a printable PDF, using the currently loaded role-scoped appointment history. Admin and Receptionist users can export full patient and doctor directories; Doctors can export patient records available to their account and their own full profile; Patients can export their own patient profile and appointment history. Full doctor directory contact details are limited to Admin and Receptionist exports; Doctors can export their own full profile. PDF exports open the browser print dialog; choose “Save as PDF”.

### Frontend
```powershell
cd frontend
npm install
npm run dev
```

The frontend runs at `http://localhost:3000`. Configure the backend API URL in
`frontend/.env` as `VITE_API_BASE_URL` (copy `frontend/.env.example` to get the
local default). All pages use the shared API client, so changing this value
updates their API requests together. Restart the Vite dev server after changing
the `.env` file.
