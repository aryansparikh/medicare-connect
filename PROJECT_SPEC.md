# MediCare Connect: project specification

College MCA mini project: a web-based Hospital Management System with an AI-assisted disease prediction feature. The student must explain every part in a viva, so keep the code simple, readable, and commented. Do not over-engineer.

## Tech stack (fixed)
- Python 3.10+, Django 5.2 LTS, MySQL (mysqlclient), Django templates with Bootstrap 5 (CDN), scikit-learn + pandas + joblib.
- Do NOT use SQLite, React, or Django REST framework. If mysqlclient fails, stop and tell me. Do not switch databases silently.
- Database credentials come from a .env file (python-dotenv), never hard-coded. Provide .env.example and .gitignore.

## Architecture
One website and one database. Project `medicare_connect` with apps: accounts, patients, doctors, appointments, billing, prediction. Each user sees a different dashboard depending on role.
Custom user model in accounts (AbstractUser plus role and contact_no). Set AUTH_USER_MODEL before the first migration.

## Roles and security (very important)
- Roles: patient, doctor, admin.
- Public registration creates PATIENTS only. The server sets the role. It must never be a form field.
- Doctors are created only by the head doctor (Doctor.is_head_doctor=True) or an admin, from an "Add doctor" page. New doctors get a temporary password and are never head doctors.
- Admin and head doctor accounts are created by a management command or createsuperuser, never from the website.
- A reusable decorator role_required(...) protects every view on the server. A patient who types a doctor or admin URL must get 403.
- Use Django password hashing, CSRF tokens, and the ORM only (no raw SQL).

## Data model (match this ER design)
- User(role, contact_no)
- Patient(user 1-1, age, gender, address, medical_history)
- Specialization(name)
- Doctor(user 1-1, specialization FK, qualification, consultation_fee, experience_years, is_head_doctor)
- Availability(doctor FK, day_of_week, start_time, end_time)
- Appointment(patient FK, doctor FK, appt_date, time_slot, status: scheduled/completed/cancelled, created_at)
- Billing(appointment 1-1, amount, payment_status: unpaid/paid/refunded/void, payment_method: upi/card/netbanking/wallet/cash, transaction_id, paid_at, generated_on)
- SymptomRecord(patient FK, symptoms, predicted_disease, recommended_specialty, created_at)

## Business rules
- Booking: patient picks specialization, then doctor, then date, then a free slot (30-minute slots generated from the doctor's availability). Reject past times, times outside availability, and already-booked slots. Use transaction.atomic() with select_for_update(). Keep UniqueConstraint(doctor, appt_date, time_slot). If a cancelled row exists for that slot, reuse it.
- A patient can cancel their own upcoming appointments. A doctor can mark their own appointments completed or cancelled.
- Billing & payments:
  - A Billing record is created at booking time, in the same transaction as the appointment (use `get_or_create` so there is never more than one per appointment), with `amount` equal to the doctor's `consultation_fee` and `payment_status` `"unpaid"`.
  - Completing an appointment no longer creates the invoice; it only makes sure one exists.
  - Billing fields: `payment_method` (`upi`, `card`, `netbanking`, `wallet`, `cash`; blank until paid), `transaction_id`, `paid_at`, and `payment_status` (`unpaid`, `paid`, `refunded`, or `void`).
  - When an appointment is cancelled, an unpaid invoice becomes `"void"` and a paid invoice becomes `"refunded"` (simulated).
  - The admin can still mark an invoice paid with method `"cash"` for payments made at the clinic.
  - Dashboards and totals: unpaid counts include only `"unpaid"`; revenue includes only `"paid"`.
  - Payment can only be made by the patient who owns the appointment, never twice, and the amount always comes from the server, never from the request.
  - A patient sees only their own invoices.
- Prediction: the patient ticks symptoms from a fixed list of 10 to 15. A RandomForest model, trained offline and saved with joblib and loaded once, returns the predicted disease and a recommended specialty. Save a SymptomRecord. ALWAYS show "Preliminary guidance only, not a medical diagnosis." and a button to book with that specialty.
- Dataset: use prediction/data/symptom_disease.csv. If it is missing, generate a small PLACEHOLDER dataset so the app runs, label it clearly, and tell me it must be replaced with the real Kaggle dataset.

## UI
Bootstrap 5, one shared templates/base.html (navbar changes by role, flash messages), responsive, clean and consistent. Navy (#1b2a4a) navbar, blue primary buttons.

## Quality
- Django tests for: role access control (403), booking success, past date, outside availability, double booking, invoice created at booking, cancellation voids or refunds, prediction shows the disclaimer.
- A `seed_demo` management command: 1 admin, 1 head doctor, 2 more doctors with availability, 3 patients, a few appointments.
- README.md with exact setup, run, and test commands for macOS.

## Working style
Work in small missions. Plan first, then implement. After each mission: run migrations and tests, tell me what to check in the browser, and list the files changed. Do not build features that are not listed here.
