# Smart Clinic Management & Appointment Automation System

## Local development

### MySQL
1. Create the database and import `database/clinic_management.sql`.
2. Copy `backend/.env.example` to `backend/.env`, then replace `YOUR_MYSQL_PASSWORD` with the password for your MySQL user.
   ```powershell
   Copy-Item backend\.env.example backend\.env
   notepad backend\.env
   ```
3. If you already have a database, back it up and apply the migrations in `database/migrations/` in date order. Apply `2026_12_04_add_super_admin_clinic_management.sql` after the existing migrations.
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

Initialize roles and the default clinic:
```powershell
cd backend
python seed.py
```
The seed command creates roles and a default clinic but does not create accounts with preset credentials. Create the first Super Admin with the interactive `python create_super_admin.py` command, then onboard clinic administrators through the Super Admin panel. Existing user accounts are preserved.

For local development only, set `DEBUG=true` and use a loopback MySQL database, then run `python seed_demo_accounts.py` from `backend`. It creates or preserves the clinic admin, Super Admin, receptionist, doctor, and patient accounts for the demo addresses in the script, adding a doctor or patient profile if needed. Newly created account IDs and generated passwords are printed once; existing passwords are never reset. The script refuses to run against a non-local database.

### Super Admin and clinic onboarding
Existing deployments must apply `2026_12_04_add_super_admin_clinic_management.sql` once, after the earlier migrations. It creates the platform-management tables and assigns existing users, departments, patients, doctors, and appointments to the clinic represented by the current `clinic_settings` row (or a new default clinic if none exists). The migration is additive and does not drop or truncate clinic data. Review the migration and take a database backup before applying it to TiDB Cloud.

Create the first platform administrator interactively after the migration:
```powershell
cd backend
python create_super_admin.py
```
The script prompts for the Super Admin's email, name, and password; it does not provision a default account. Sign in at `/login`. Clinic administrators are created by Super Admins or after a clinic request is approved. Their accounts remain inactive until they set a password from the emailed activation link. Configure the existing SMTP environment variables for delivery; `DEBUG=true` exposes a development activation token in the Super Admin UI instead.

New patient registrations must select an active clinic when more than one exists. Clinic dashboards and management APIs are scoped to the signed-in user's clinic. Super Admin monitoring returns platform totals and clinic-level counts, not individual patient medical records. Subscription plans are stored as account metadata only; no payment gateway is enabled.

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
