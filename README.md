# Smart Clinic Management & Appointment Automation System

A full-stack clinic management platform designed to manage patients, doctors, appointments, subscriptions, payments, notifications, and Google integrations.

## Technology Stack

- **Frontend:** React + Vite
- **Backend:** Python + FastAPI
- **Database:** MySQL
- **Payment Integration:** Stripe
- **Messaging:** Meta WhatsApp Business API
- **Google Integrations:** Google Calendar, Google Sheets, and Google OAuth

---

## Table of Contents

1. [Local Development](#local-development)
2. [Database Setup](#database-setup)
3. [Backend Setup](#backend-setup)
4. [Initialize Roles and Default Clinic](#initialize-roles-and-default-clinic)
5. [Super Admin and Clinic Onboarding](#super-admin-and-clinic-onboarding)
6. [Subscription Plans and Stripe](#subscription-plans-and-stripe)
7. [Patient and Doctor Registration](#patient-and-doctor-registration)
8. [Appointment Automation](#appointment-automation)
9. [Data Exports](#data-exports)
10. [Appointment Messaging and Google Automation](#appointment-messaging-and-google-automation)
11. [Frontend Setup](#frontend-setup)
12. [Production Deployment](#production-deployment)
13. [Security Notes](#security-notes)

---

## Local Development

The following instructions are for running the application locally.

### Database Setup

1. Start your MySQL server.
2. Create the database.
3. Import the SQL file:

   `database/clinic_management.sql`

4. Configure your backend environment variables.

Copy the example environment file:

```powershell
Copy-Item backend\.env.example backend\.env
notepad backend\.env
```

Replace `YOUR_MYSQL_PASSWORD` with the password of your MySQL user.

If your database password contains URL-reserved characters such as `@`, `:`, or `/`, URL-encode those characters in `DATABASE_URL`.

### Existing Database and Migrations

If you already have a database, take a backup before applying migrations.

Apply the migrations in `database/migrations/` in chronological order.

Apply the existing clinic-management and subscription migrations through:

`2026_12_09_add_subscription_invoice_taxes.sql`

Then apply:

- `2026_12_10_add_appointment_automations.sql`
- `2026_12_11_add_clinic_google_and_doctor_registration.sql`

After applying the migrations, run the following command once from the `backend` directory to localize legacy no-charge subscription invoice records:

```powershell
python backfill_localized_subscription_invoices.py
```

Do not run migrations against a production database without taking a backup and reviewing the migration scripts first.

### Password Reset Configuration

With `DEBUG=true`, a successful local password reset request opens the set-password form directly. Reset emails are bypassed in debug mode.

**Never enable debug mode in production.**

To deliver password reset links by email, set:

- `DEBUG=false`
- `SMTP_HOST`
- `SMTP_PORT`
- `SMTP_USERNAME`
- `SMTP_PASSWORD`
- `EMAIL_FROM`

Configure valid SMTP credentials in `backend/.env`.

---

## Backend Setup

Open PowerShell or the VS Code terminal and run:

```powershell
cd backend

python -m venv .venv

.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt

uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The backend will run at:

`http://localhost:8000`

### API Documentation

FastAPI Swagger documentation:

`http://localhost:8000/docs`

Alternative API documentation:

`http://localhost:8000/redoc`

---

## Initialize Roles and Default Clinic

After configuring the database, initialize the application roles and default clinic.

Run:

```powershell
cd backend

python seed.py
```

The seed command creates the required roles and a default clinic. It does not create accounts with preset credentials.

Create the first Super Admin interactively:

```powershell
python create_super_admin.py
```

The script prompts for the Super Admin's email, name, and password.

Existing user accounts are preserved.

After creating the Super Admin, sign in and onboard clinic administrators through the Super Admin panel.

### Demo Accounts for Local Development

For local development only, you can create or preserve demo accounts.

Set `DEBUG=true` and use a loopback MySQL database.

Run:

```powershell
cd backend

python seed_demo_accounts.py
```

The script creates or preserves the following account types:

- Clinic Admin
- Super Admin
- Receptionist
- Doctor
- Patient

It uses the demo email addresses configured inside the script.

The script also adds a doctor or patient profile when needed.

**Important:**

- Newly created account IDs and generated passwords are printed once.
- Existing passwords are never reset.
- The script refuses to run against a non-local database.
- Do not use demo accounts in production.

---

## Super Admin and Clinic Onboarding

Existing deployments must apply the following migrations in chronological order, after all earlier migrations:

1. `2026_12_04_add_super_admin_clinic_management.sql`
2. `2026_12_06_add_subscription_plans_and_stripe.sql`
3. `2026_12_07_add_subscription_payment_ledgers.sql`
4. `2026_12_08_backfill_manual_subscription_invoices.sql`
5. `2026_12_09_add_subscription_invoice_taxes.sql`

These migrations provide the following functionality:

- Create platform-management tables.
- Assign existing records to their respective clinics.
- Add configurable subscription plans and Stripe references.
- Retain legacy plan names as inactive drafts for review.
- Create payment and payout ledgers.
- Record active paid-plan assignments that predate invoice tracking as explicitly no-charge entries.
- Add a nullable tax snapshot to subscription invoices.

The payment-ledger migration uses `CREATE TABLE IF NOT EXISTS`, so it is safe if those tables were already created by the `2026_12_06` migration.

These migrations are additive and do not drop or truncate clinic data.

**Before applying migrations to TiDB Cloud or another production database, review every migration and take a database backup.**

### Create the First Super Admin

After applying the migrations, create the first platform administrator:

```powershell
cd backend

python create_super_admin.py
```

The script interactively requests:

- Super Admin email
- Super Admin name
- Password

It does not provision a default account.

Sign in through:

`/login`

Clinic administrators can be created by Super Admins or after a clinic request is approved.

Their accounts remain inactive until they set a password using the emailed activation link.

Configure the existing SMTP environment variables to deliver activation emails.

When `DEBUG=true`, a development activation token is exposed in the Super Admin UI instead.

### Clinic Management and Data Isolation

- New patient registrations must select an active clinic when more than one clinic exists.
- Clinic dashboards and management APIs are scoped to the signed-in user's clinic.
- Super Admin monitoring returns platform totals and clinic-level counts.
- Super Admin monitoring does not expose individual patient medical records.

---

## Subscription Plans and Stripe

### Subscription Management

Super Admins can create and maintain subscription plans from the Subscriptions section.

Clinic administrators can:

- Review their current subscription plan.
- View available subscription plans.
- Start a paid plan from the Subscription page.
- Review subscription and invoice information.

### Stripe Configuration

Add the following environment variables to `backend/.env`:

```env
STRIPE_SECRET_KEY=your_stripe_secret_key
STRIPE_WEBHOOK_SECRET=your_stripe_webhook_secret
```

Stripe Checkout is unavailable until both values are configured.

Use Stripe test keys and a test webhook secret for local testing.

### Demo Checkout

When Stripe is unavailable, the application provides a clearly labelled demo checkout.

Demo checkout can activate a paid plan for the selected billing period without:

- Collecting payment details.
- Processing a real payment.
- Charging money.

Clinic administrators can switch a demo or manual plan to Free at any time.

An active Stripe subscription must be cancelled through the billing portal before switching to Free.

### Subscription Expiration and Grace Period

After a subscription expires:

1. The clinic retains its existing plan during a two-day renewal grace period.
2. An hourly backend sweep checks expired subscriptions.
3. If the subscription has not been renewed, the clinic is moved to the Free plan.

### Stripe Webhooks

Stripe webhooks are the source of truth for paid subscription activation and renewal.

In your Stripe Dashboard, add the following webhook endpoint:

```text
https://<your-api-host>/api/stripe/webhook
```

Subscribe to these events:

```text
checkout.session.completed
customer.subscription.updated
customer.subscription.deleted
invoice.paid
invoice.payment_failed
charge.refunded
payout.paid
payout.failed
payout.canceled
```

Enable the Stripe customer portal if clinics should manage their payment methods or cancel subscriptions themselves.

### Stripe Tax Configuration

Configure Stripe Tax registrations for every jurisdiction where tax should be collected.

Subscription Checkout:

- Collects a billing address.
- Enables automatic Stripe Tax.
- Adds applicable tax on top of the plan price.

Applicable tax is snapshotted from Stripe invoices and displayed separately on downloadable invoices.

Tax is not guessed for demo or manual activations.

If Stripe Tax is not configured, those invoices explicitly indicate that tax and the tax-inclusive total were not calculated.

### Currency Conversion

Plan prices are displayed and checked out in the acting administrator's selected regional currency.

If no regional currency is supplied, the clinic country's currency is used.

Prices are converted from the configured plan currency using the latest available Frankfurter exchange rate.

The backend requires outbound HTTPS access to:

`https://api.frankfurter.dev`

If an exchange rate cannot be retrieved, checkout and plan display return an error rather than silently using an incorrect currency.

Manual Super Admin assignments use the clinic country's currency.

Paid invoices display the actual amount and currency recorded by Stripe.

The Super Admin payment history explicitly identifies the currency.

### Revenue and Payment Tracking

Super Admins can:

- Track subscription payments.
- View payment history.
- Download branded invoice PDFs.
- Review payout information.

Revenue is calculated as follows:

- Net of recorded refunds.
- Excludes Stripe Tax.
- Reported separately for each currency.
- Reported before Stripe fees.

Clinic administrators can download their organization's invoices from the Subscription page.

### Invoice Downloads

Invoice exports open the browser print dialog.

To download an invoice:

1. Open the invoice.
2. Select Print.
3. Choose **Save as PDF**.

### Stripe Payouts

The Super Admin Payments page can initiate a real payout of all available Stripe balances, per currency, to the platform Stripe account's configured default payout destination.

Configure the default payout destination in Stripe before initiating a payout.

**Important:** Payouts are irreversible once processed by Stripe.

Keep your Stripe secret key and webhook secret private.

### Archived Subscription Plans

- Archived plans remain attached to existing subscriptions.
- Archived plans cannot be newly selected.
- Super Admins can delete unused plans.
- The Free plan and plans assigned to an organization must be kept or archived instead of deleted.

---

## Patient and Doctor Registration

### Patient Registration

Patients can:

- Self-register using an email address and password.
- Have their accounts created by clinic Admin or Receptionist users.
- Book appointments with available doctors.
- Follow up on existing appointments.

### Doctor Registration

Doctors can self-register by submitting a pending registration request to the selected clinic.

The clinic Admin can:

- Review pending doctor registration requests.
- Assign a department.
- Approve or reject registration requests.

Admin and Receptionist users can also create doctor accounts directly.

### Super Admin Account Creation

Super Admins can create patient or doctor accounts from an active clinic's View panel without accessing that clinic's patient directory.

### Duplicate Patient Prevention

The application prevents duplicate patient records with matching names and phone numbers.

When a patient books an appointment, the system reuses an existing matching patient record where available.

---

## Appointment Automation

### Appointment Booking and Conflict Handling

Multiple appointment requests may remain Pending for the same doctor and time.

When one appointment is confirmed:

1. The selected appointment reserves that time slot.
2. Remaining Pending requests are processed in oldest-first order.
3. Each remaining request is moved to a separate earliest available slot within 90 days.
4. Each successfully moved appointment is automatically confirmed.
5. The affected patient is notified.

Staff are notified if no replacement slot can be found.

### Doctor Availability Changes

When a doctor's weekly availability changes, the application checks future Pending and Confirmed appointments.

Appointments that no longer fit the doctor's active schedule are moved to the earliest available slot within 90 days.

The automation:

- Preserves the current appointment status.
- Notifies portal patients about rescheduled appointments.
- Alerts staff if a patient needs follow-up.
- Alerts staff if no replacement slot is available.

---

## Data Exports

The application supports role-based data exports.

### Appointment Exports

Users can export appointments from the Appointments page as:

- CSV
- Printable PDF

Exports use the currently loaded, role-scoped appointment history.

### Patient and Doctor Directory Exports

Admin and Receptionist users can export:

- Full patient directory.
- Full doctor directory.

### Doctor Exports

Doctors can export:

- Patient records available to their account.
- Their own full doctor profile.

### Patient Exports

Patients can export:

- Their own patient profile.
- Their appointment history.

### Export Permissions

Full doctor directory contact details are limited to Admin and Receptionist exports.

Doctors can export their own full profile.

### PDF Downloads

PDF exports open the browser print dialog.

To download a PDF:

1. Open the export.
2. Select Print.
3. Choose **Save as PDF**.

---

## Appointment Messaging and Google Automation

Apply the following migrations after the existing migrations and before starting the updated backend:

- `2026_12_10_add_appointment_automations.sql`
- `2026_12_11_add_clinic_google_and_doctor_registration.sql`

These migrations add:

- Encrypted legacy Google account links.
- Clinic-shared Google mappings.
- Doctor registration requests.
- Persistent reminder delivery state.

### WhatsApp Business Integration

Configure the following environment variables in `backend/.env`:

```env
META_WHATSAPP_ACCESS_TOKEN=your_meta_whatsapp_access_token
META_WHATSAPP_PHONE_NUMBER_ID=your_whatsapp_phone_number_id

WHATSAPP_TEMPLATE_BOOKING=your_booking_template
WHATSAPP_TEMPLATE_CONFIRMATION=your_confirmation_template
WHATSAPP_TEMPLATE_CANCELLATION=appointment_cancelled
WHATSAPP_TEMPLATE_UPDATE=your_update_template
WHATSAPP_TEMPLATE_REMINDER=your_reminder_template
```

Create and obtain approval for Meta WhatsApp Business templates for:

1. Appointment booking.
2. Appointment confirmation.
3. Appointment cancellation.
4. Appointment updates.
5. Appointment reminders.

Use the template name:

`appointment_cancelled`

Example cancellation template body:

```text
Appointment {{1}} with {{2}} scheduled for {{3}} at {{4}} has been cancelled.
```

### WhatsApp Template Parameters

Booking, confirmation, cancellation, and reminder templates must accept four text parameters in this order:

1. Booking ID.
2. Other participant's name.
3. Appointment date.
4. Appointment time.

The appointment update template must accept the same four parameters followed by the appointment status.

The configured template language must match the approved WhatsApp template language.

### WhatsApp Recipient Requirements

- Store recipient phone numbers with their international dialing code in E.164 format.
- Patients and doctors must opt in under My Profile before receiving WhatsApp messages.
- Booking, confirmation, and cancellation messages are sent to both opted-in participants.
- Reschedules and other active appointment changes use the update template and are sent to both participants.
- A background worker sends the configured reminder template to both participants approximately one hour before a confirmed appointment.

Reminder delivery is tracked separately for each participant.

If WhatsApp temporarily fails, reminder delivery is retried while the appointment is still upcoming.

### Google Calendar and Google Sheets Integration

The application supports clinic-shared Google Calendar and Google Sheets synchronization.

#### Google Cloud Setup

1. Create a Google Cloud service account.
2. Enable the Google Calendar API.
3. Enable the Google Sheets API.
4. Generate a service-account JSON key.
5. Store the JSON key securely outside the repository.

Configure the following environment variable in `backend/.env`:

```env
GOOGLE_SERVICE_ACCOUNT_FILE=path_to_your_service_account_json_file
```

Never commit the service-account JSON key to GitHub.

#### Clinic Google Resources

Each clinic must:

1. Create or select a Google Calendar.
2. Create or select a Google Sheet.
3. Share both resources with the service-account email address.
4. Grant the service account edit access.
5. Ensure the spreadsheet contains a tab named `Sheet1`.

A clinic Admin enters the following IDs under My Profile:

- Calendar ID
- Spreadsheet ID

This clinic-wide integration does not require Google sign-in from patients or doctors.

#### Calendar Synchronization

Appointment statuses are synchronized as follows:

- Pending appointments appear as tentative events.
- Confirmed appointments appear as confirmed events.
- Cancelled appointments are removed from the calendar.

#### Google Sheets Synchronization

- A spreadsheet row is appended when an appointment is booked.
- The corresponding row is updated when the appointment status changes.

The integration does not backfill appointments created before it was configured.

External synchronization works only after valid service-account credentials and shared Google resources are configured.

### Patient Google Consent

Patients are automatically redirected to Google consent:

- After self-registration.
- On their first sign-in if an Admin or Super Admin created their account.

This starts the Google connection flow.

Access cannot be granted until the patient signs in to Google and approves the requested permissions.

If a patient cancels the consent process, their account remains usable. They can connect their Google account later from My Profile.

### Doctor Google Account Connection

Doctors can optionally connect their own Google accounts from My Profile.

Configure the following environment variables in `backend/.env`:

```env
GOOGLE_CLIENT_ID=your_google_oauth_client_id
GOOGLE_CLIENT_SECRET=your_google_oauth_client_secret
GOOGLE_REDIRECT_URI=your_google_oauth_redirect_uri
GOOGLE_TOKEN_ENCRYPTION_KEY=your_google_token_encryption_key
```

Register the exact redirect URI in your Google OAuth client configuration.

While the Google OAuth consent screen is in Testing mode, add each patient's Google account as a test user.

The shared clinic Calendar and Google Sheet continue to synchronize independently of individual patient or doctor Google account connections.

### Using Google and WhatsApp Integrations Locally

These integrations can be used during local development. Deploying the application is not required.

The local backend still needs:

- Outbound internet access.
- Valid provider credentials.
- Approved WhatsApp templates.
- Opted-in WhatsApp recipients.
- Valid Google service-account credentials.
- Google resources shared with the service account.

The `backend/.env.example` file contains placeholders only.

Copy it to `backend/.env`, replace the placeholders with your own credentials, and restart the backend.

WhatsApp message sending is an outbound API request and does not require a public webhook.

Inbound Meta webhooks, if added, require a publicly reachable HTTPS endpoint.

---

## Frontend Setup

Open a new terminal in VS Code.

Run:

```powershell
cd frontend

npm install

npm run dev
```

The frontend will run at the local URL displayed by Vite, usually:

`http://localhost:5173`

### Frontend API Configuration

Configure the backend API URL in `frontend/.env`.

Copy the example environment file:

```powershell
Copy-Item frontend\.env.example frontend\.env
```

Set:

```env
VITE_API_BASE_URL=http://localhost:8000
```

The frontend uses a shared API client, so changing `VITE_API_BASE_URL` updates API requests across the application.

**Important:** Restart the Vite development server after changing the `.env` file.

---

## Production Deployment

For production deployment, the frontend, backend, and database must be configured separately.

### Frontend

Deploy the React + Vite frontend to a suitable static hosting provider.

Configure the production API URL:

```env
VITE_API_BASE_URL=https://<your-api-host>
```

Build the frontend:

```powershell
cd frontend

npm install

npm run build
```

The production build is generated in the `frontend/dist` directory.

### Backend

Deploy the FastAPI backend to a hosting provider that supports Python applications.

Configure the production environment variables privately on the backend host.

At minimum, configure:

- Database connection settings.
- `DEBUG=false`.
- `FRONTEND_URL` with the deployed frontend HTTPS address.
- SMTP credentials, if email delivery is required.
- Stripe credentials, if real payments are required.
- WhatsApp credentials, if WhatsApp messaging is enabled.
- Google credentials, if Google integrations are enabled.

Use the production HTTPS frontend and backend addresses.

### Database

Configure a production MySQL-compatible database.

You can use a managed database provider such as TiDB Cloud, provided the database is accessible to your backend host.

Import the initial SQL file and apply the required migrations in chronological order.

Keep database credentials private.

### Production Google OAuth

Register the exact production Google OAuth callback URL in Google Cloud.

Update `GOOGLE_REDIRECT_URI` to match the production callback URL.

Do not use localhost URLs for production OAuth callbacks.

### Production URL Configuration

Set the frontend API URL and backend `FRONTEND_URL` to their deployed HTTPS addresses.

**Important:** Localhost URLs in a production deployment refer to the server itself, not the end user's browser.

---

## Security Notes

- Never commit `.env` files to GitHub.
- Never expose MySQL credentials in frontend code.
- Never expose Stripe secret keys in frontend code.
- Never commit Google service-account JSON keys.
- Keep WhatsApp access tokens private.
- Use `DEBUG=false` in production.
- Use HTTPS for production frontend and backend services.
- Back up your database before applying migrations.
- Use Stripe test credentials for local payment testing.
- Use separate development and production credentials.
- Store all production secrets as private environment variables on the hosting provider.

---

## Project Structure

```text
Smart-Clinic-Management-System/
│
├── frontend/
│   ├── src/
│   ├── public/
│   ├── .env.example
│   ├── package.json
│   └── vite.config.js
│
├── backend/
│   ├── app/
│   ├── .env.example
│   ├── requirements.txt
│   ├── main.py
│   ├── seed.py
│   ├── create_super_admin.py
│   └── seed_demo_accounts.py
│
├── database/
│   ├── clinic_management.sql
│   └── migrations/
│
├── .gitignore
└── README.md
```

*Note: This is a representative project structure. Your actual folders and files may contain additional modules.*

---

## License

This project is maintained by its developer. Add your preferred open-source or proprietary license before distributing the project publicly.
