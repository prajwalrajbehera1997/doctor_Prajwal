<<<<<<< HEAD
# Smart Clinic Management & Appointment Automation System

## Local development

### MySQL
1. Create the database and import `database/clinic_management.sql`.
2. Copy `backend/.env.example` to `backend/.env`, then replace `YOUR_MYSQL_PASSWORD` with the password for your MySQL user.
   ```powershell
   Copy-Item backend\.env.example backend\.env
   notepad backend\.env
   ```
3. If you already have a database, back it up and apply the migrations in `database/migrations/` in date order. Apply the existing clinic-management and subscription migrations through `2026_12_09_add_subscription_invoice_taxes.sql`, then apply `2026_12_10_add_appointment_automations.sql` and `2026_12_11_add_clinic_google_and_doctor_registration.sql`. Then, from `backend`, run `python backfill_localized_subscription_invoices.py` once to localize any legacy no-charge records.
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
Existing deployments must apply `2026_12_04_add_super_admin_clinic_management.sql`, `2026_12_06_add_subscription_plans_and_stripe.sql`, `2026_12_07_add_subscription_payment_ledgers.sql`, `2026_12_08_backfill_manual_subscription_invoices.sql`, and `2026_12_09_add_subscription_invoice_taxes.sql` in date order, after earlier migrations. They create the platform-management tables, assign existing records to their clinic, add configurable subscription plans and Stripe references, retain legacy plan names as inactive drafts for review, create payment/payout ledgers, record active paid-plan assignments that predate invoice tracking as explicitly no-charge entries, and add a nullable tax snapshot to subscription invoices. The payment-ledger migration uses `CREATE TABLE IF NOT EXISTS`, so it is safe if those tables were already created by the 2026-12-06 migration. These migrations are additive and do not drop or truncate clinic data. Review each migration and take a database backup before applying it to TiDB Cloud.

Create the first platform administrator interactively after the migration:
```powershell
cd backend
python create_super_admin.py
```
The script prompts for the Super Admin's email, name, and password; it does not provision a default account. Sign in at `/login`. Clinic administrators are created by Super Admins or after a clinic request is approved. Their accounts remain inactive until they set a password from the emailed activation link. Configure the existing SMTP environment variables for delivery; `DEBUG=true` exposes a development activation token in the Super Admin UI instead.

New patient registrations must select an active clinic when more than one exists. Clinic dashboards and management APIs are scoped to the signed-in user's clinic. Super Admin monitoring returns platform totals and clinic-level counts, not individual patient medical records.

### Subscription plans and Stripe
Super Admins create and maintain plans in **Subscriptions**. Clinic administrators can review the current plan and start a paid plan from the **Subscription** page. Configure `STRIPE_SECRET_KEY` and `STRIPE_WEBHOOK_SECRET` in `backend/.env`; Stripe Checkout is unavailable until both are configured. While Stripe is unavailable, a clearly labeled demo checkout can activate a paid plan for its selected billing period without collecting payment details or charging money. Clinic administrators can switch a demo/manual plan to Free at any time; an active Stripe subscription must be cancelled through the billing portal before switching to Free. After a plan expires, the clinic keeps its plan during a two-day renewal grace period; an hourly backend sweep then moves it to Free if it has not been renewed.

Stripe webhooks are the source of truth for paid subscription activation and renewal. In Stripe, add a webhook endpoint at `https://<your-api-host>/api/stripe/webhook` and subscribe it to `checkout.session.completed`, `customer.subscription.updated`, `customer.subscription.deleted`, `invoice.paid`, `invoice.payment_failed`, `charge.refunded`, `payout.paid`, `payout.failed`, and `payout.canceled`. Enable the Stripe customer portal if clinics should manage payment methods or cancel subscriptions themselves. Configure Stripe Tax registrations for every jurisdiction where tax should be collected. Subscription Checkout collects a billing address, enables automatic Stripe Tax, and adds tax on top of the plan price; applicable tax is snapshotted from Stripe invoices and shown separately on the downloadable invoice. Tax is not guessed for demo/manual activations: if Stripe Tax is not configured, those invoices explicitly show that tax and the tax-inclusive total were not calculated. Plan prices are displayed and checked out in the acting administrator's selected regional currency; if none is supplied, the clinic country's currency is used. Prices are converted from the configured plan currency using the latest available Frankfurter rate. Manual Super Admin assignments use the clinic country's currency. Paid invoices show the actual amount and currency recorded by Stripe, and the Super Admin payment history identifies that currency explicitly. Revenue is net of recorded refunds, excludes Stripe Tax, and is reported per currency before Stripe fees. The backend needs outbound HTTPS access to `api.frankfurter.dev`; if a rate cannot be retrieved, checkout and plan display return an error instead of silently using the wrong currency. Super Admins can track payments and download branded invoice PDFs from **Payments**; clinic administrators can download their organization's invoices from **Subscription**. These invoice exports open the browser print dialog; select “Save as PDF” to download. The Super Admin Payments page can also initiate a real payout of all available Stripe balances, per currency, to the platform Stripe account's configured default payout destination; configure that destination in Stripe first. Payouts are irreversible once processed by Stripe. Keep both keys private and use Stripe test keys and a test webhook secret for local testing.

Archived plans remain attached to existing subscriptions but cannot be newly selected. Super Admins can delete unused plans; the Free plan and plans assigned to an organization must be kept or archived instead.

Patients can self-register with an email and password, or clinic Admin and Receptionist users can create their accounts. Doctor self-registration submits a pending request to the selected clinic; its Admin assigns a department and approves or rejects the request from **Doctors**. Admin and Receptionist users can also create doctor accounts directly. Super Admins can create patient or doctor accounts from an active clinic's **View** panel without access to that clinic's patient directory. Duplicate patient records with matching name and phone are prevented, and appointment booking reuses an existing matching patient record.

Multiple appointment requests may remain Pending for the same doctor and time. Confirming one reserves that slot and moves the remaining Pending requests, oldest first, to separate earliest available slots within 90 days, automatically confirming each moved appointment and notifying its patient. Staff are notified if no replacement slot is found.

When weekly availability changes, future Pending and Confirmed appointments that no longer fit the doctor's active schedule are moved to the earliest available slot within 90 days. Their current statuses are preserved, portal patients are notified, and staff are alerted if a patient needs follow-up or no replacement is available.

### Data exports
Appointments can be exported from the Appointments page as CSV or a printable PDF, using the currently loaded role-scoped appointment history. Admin and Receptionist users can export full patient and doctor directories; Doctors can export patient records available to their account and their own full profile; Patients can export their own patient profile and appointment history. Full doctor directory contact details are limited to Admin and Receptionist exports; Doctors can export their own full profile. PDF exports open the browser print dialog; choose “Save as PDF”.

### Appointment messaging and Google automation
Apply `2026_12_10_add_appointment_automations.sql` and `2026_12_11_add_clinic_google_and_doctor_registration.sql` after the existing migrations before starting the updated backend. They add encrypted legacy Google account links, clinic-shared Google mappings, doctor registration requests, and persistent reminder delivery state.

For WhatsApp, configure `META_WHATSAPP_ACCESS_TOKEN`, `META_WHATSAPP_PHONE_NUMBER_ID`, and the five `WHATSAPP_TEMPLATE_*` settings in `backend/.env`. Create and get approval for Meta WhatsApp Business templates for booking, confirmation, cancellation, appointment updates, and reminders. Use the template name `appointment_cancelled` for cancellations, with a body such as `Appointment {{1}} with {{2}} scheduled for {{3}} at {{4}} has been cancelled.` Booking, confirmation, cancellation, and reminder templates must accept four text parameters in this order: booking ID, the other participant's name, appointment date, and appointment time. The update template must accept those same four parameters followed by the appointment status. The configured language must match the template language. Store recipient numbers with their international dialing code (E.164). Patients and doctors must opt in under **My profile** before receiving WhatsApp messages. Booking, confirmation, and cancellation messages go to both opted-in participants; reschedules and other active appointment changes send the update template to both; a background worker sends the configured reminder template to both about one hour before a confirmed appointment. Reminder delivery is tracked separately for each participant and retried while the appointment is still upcoming if WhatsApp temporarily fails.

For shared clinic Calendar and Sheets sync, create a Google Cloud service account, enable the Google Calendar API and Google Sheets API, and securely place its JSON key outside the repository. Set `GOOGLE_SERVICE_ACCOUNT_FILE` in `backend/.env` to that file path; never commit the key. Each clinic creates or selects a Calendar and a Google Sheet, shares both with the service-account email with edit access, and ensures the spreadsheet has a `Sheet1` tab. A clinic Admin enters the Calendar ID and Spreadsheet ID in **My profile**. This clinic-wide integration needs no Google sign-in from patients or doctors. Pending appointments appear as tentative events; confirmed appointments are confirmed; cancelled appointments are removed. Sheet rows are appended on booking and updated when appointment status changes. The integration does not backfill appointments created before it was configured. External sync only works after valid service-account credentials and shared Google resources are configured.

Patients are automatically sent to Google consent after self-registration, or on their first sign-in if an Admin or Super Admin created the account. This starts the connection flow but cannot grant access without the patient signing in to Google and approving it. If they cancel, they can connect later from **My profile**; their account remains usable. Doctors can optionally connect their own Google accounts from **My profile**. Configure `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, and `GOOGLE_TOKEN_ENCRYPTION_KEY` in `backend/.env`, and register the exact redirect URI in the Google OAuth client. While the OAuth consent screen is in Testing, add each patient’s Google account as a test user. The shared clinic Calendar and Sheet continue to sync independently.

These integrations can be used while developing on localhost; deploying the app is not required. The local backend still needs outbound internet access and valid provider credentials, approved WhatsApp templates, opted-in recipients, and Google resources shared with the service account. `backend/.env.example` contains placeholders only: copy it to `backend/.env`, replace the placeholders with your own credentials, and restart the backend. For production, configure the same settings as private environment variables on the backend host, point the frontend API URL and `FRONTEND_URL` at the deployed HTTPS addresses, and register the production Google OAuth callback URL exactly in Google Cloud. Localhost URLs in a production deployment refer to the server itself, not the user's browser. WhatsApp message sending is an outbound API request and does not require a public webhook; inbound Meta webhooks, if added, do require a publicly reachable HTTPS endpoint.

### Frontend
```powershell
cd frontend
npm install
npm run dev
```

The frontend runs at `FRONTEND_URL`. Configure the backend API URL in
`frontend/.env` as `VITE_API_BASE_URL` (copy `frontend/.env.example` to get the
local default). All pages use the shared API client, so changing this value
updates their API requests together. Restart the Vite dev server after changing
the `.env` file.
=======
# doctor_Prajwal
>>>>>>> 2e054f843ed11899740344016e2794f8e65c6327
