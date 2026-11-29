# MediCare Connect: A Web-Based Hospital Management System with AI-Assisted Disease Prediction

MediCare Connect is a web-based Hospital Management System (HMS) developed as an MCA project. It features role-based access control for Patients, Doctors, and Administrators, automated 30-minute appointment scheduling, automatic consultation billing, doctor weekly availability management, and an offline-trained Random Forest AI symptom checker that guides patients toward suitable medical specializations.

---

## Tech Stack

- **Backend:** Python 3.10+ (tested on Python 3.14), Django 5.2 LTS
- **Database:** MySQL (using `mysqlclient`)
- **Frontend:** Django Templates, Bootstrap 5.3 (CDN), Bootstrap Icons
- **Machine Learning & Data:** scikit-learn, pandas, joblib, numpy
- **Configuration:** `python-dotenv` (environment variables via `.env`)

---

## Project Modules & Status

| Module | Description | Status |
|---|---|---|
| **Accounts** | Custom `User` model (`patient`, `doctor`, `admin`), login/logout, password change, role-based dashboards (`@role_required`). | **Complete** |
| **Patients** | Patient medical profile (`age`, `gender`, `address`, `medical_history`), public self-registration. | **Complete** |
| **Doctors** | Specialization directory, profile edit (qualifications, fee, experience), weekly recurring availability with custom analog clock picker, Head Doctor privileges. | **Complete** |
| **Appointments** | 30-minute slot generation, atomic booking (`select_for_update`), slot conflict resolution & reuse, patient cancellation, doctor status updates. | **Complete** |
| **Billing** | Automatic invoice generation on appointment completion, patient billing history with unpaid totals, admin invoice management and payment recording. | **Complete** |
| **Prediction** | Offline Random Forest classifier (50 symptoms, 12 diseases), interactive searchable symptom checker, emergency alerts, medical disclaimer, and pre-filtered specialist booking. | **Complete** |
| **Dashboards** | Real-time, role-isolated dashboards displaying relevant metrics, next appointments, pending tasks, and recent hospital activity. | **Complete** |

---

## User Roles & Workflow

MediCare Connect enforces strict server-side role boundaries:

- **Patient:**
  - Self-registers via the public registration form (`/accounts/register/`).
  - The server strictly forces `role='patient'`. Registration cannot be used to create doctors or admins.
  - Can check symptoms using the AI tool, book consultation slots, view and cancel upcoming appointments, and track invoice statuses.
- **Doctor:**
  - Doctors **cannot** self-register.
  - New doctor accounts are created and onboarded exclusively by the **Head Doctor** (or Admin) with assigned specializations and passwords.
  - Doctors manage their weekly availability hours, view scheduled consultations for today and upcoming dates, and mark appointments as completed or cancelled.
- **Admin:**
  - Oversees hospital operations, monitors key statistics (patient/doctor counts, today's consultations, total revenue), reviews all invoices, marks bills paid, and accesses the Django Admin panel.

---

## AI Symptom Checker & Medical Disclaimer Note

The disease prediction module is trained offline on the Kaggle `symptom_disease.csv` dataset using a `RandomForestClassifier`.

> [!IMPORTANT]
> **Academic Benchmark Notice:**
> The 100% accuracy achieved by the model reflects performance on this curated, synthetic benchmark dataset. It does **not** represent real-world clinical diagnostic accuracy and must never be considered a substitute for professional medical judgment.
> 
> The application displays the mandatory notice:
> **"Preliminary guidance only, not a medical diagnosis. Please consult a doctor."**
> Furthermore, potentially life-threatening conditions (such as *Heart attack* or *Paralysis / brain hemorrhage*) automatically trigger a prominent emergency alert instructing the user to contact emergency services (112) immediately.

---

## macOS Setup & Run Guide

Follow these exact steps to set up and run the project locally on macOS:

### 1. Clone the repository & create a virtual environment
```bash
git clone <repository_url> medicare_connect
cd medicare_connect

python3 -m venv venv
source venv/bin/activate
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Create the MySQL Database & User
Ensure MySQL is running (e.g. via Homebrew: `brew services start mysql`), then open the MySQL client:
```bash
mysql -u root -p
```
Run the following SQL commands:
```sql
CREATE DATABASE medicare_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'medicare_user'@'localhost' IDENTIFIED BY 'medicare_pass';
GRANT ALL PRIVILEGES ON medicare_db.* TO 'medicare_user'@'localhost';
GRANT ALL PRIVILEGES ON test_medicare_db.* TO 'medicare_user'@'localhost';
FLUSH PRIVILEGES;
EXIT;
```

### 4. Configure Environment Variables
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```
Ensure `.env` matches your database configuration:
```env
SECRET_KEY=your-secret-key-here
DEBUG=True

DB_NAME=medicare_db
DB_USER=medicare_user
DB_PASSWORD=medicare_pass
DB_HOST=localhost
DB_PORT=3306
```

### 5. Run Database Migrations
```bash
python manage.py migrate
```

### 6. Train the Disease Prediction ML Model
Trains the Random Forest model on `prediction/data/symptom_disease.csv` and outputs model artifacts to `prediction/model/`:
```bash
python manage.py train_model
```

### 7. Seed Demo Data
Populates the database with demo accounts, availability slots, appointments, invoices, and symptom records:
```bash
python manage.py seed_demo
```

### 8. Run the Development Server
```bash
python manage.py runserver
```
Visit `http://127.0.0.1:8000/` in your web browser.

### 9. Run the Test Suite
Run all unit and integration tests across all modules:
```bash
python manage.py test
```

---

## Demo Accounts & Credentials

Running `python manage.py seed_demo` creates the following test accounts:

| Role | Username | Password | Details |
|---|---|---|---|
| **Admin** | `admin_demo` | `AdminPass123!` | System Administrator |
| **Head Doctor** | `dr_rathod` | `DoctorPass123!` | Dr. Arvind Rathod (Cardiologist) |
| **Doctor** | `dr_neha` | `DoctorPass123!` | Dr. Neha Verma (Dermatologist) |
| **Doctor** | `dr_rajesh` | `DoctorPass123!` | Dr. Rajesh Sharma (General Physician) |
| **Patient** | `patient_rahul` | `PatientPass123!` | Rahul Kumar |
| **Patient** | `patient_priya` | `PatientPass123!` | Priya Patel |
| **Patient** | `patient_amit` | `PatientPass123!` | Amit Singh |
