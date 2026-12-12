# AI-Based Hospital Appointment Scheduling and Queue Optimization System

Academic prototype using React, Python FastAPI, MySQL, scikit-learn. Uses simulated records and models trained on generated data. Not intended for clinical use. Patient, doctor and admin views are demonstration views, not authenticated roles.

## Windows setup
1. Open `database/setup.sql` in MySQL Workbench and run it on a local MySQL server.
2. Open the project folder in VS Code and open a PowerShell terminal. Run:

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DB_USER="root"
$env:DB_PASSWORD="YOUR_MYSQL_PASSWORD"
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

If `py` does not work, use `python -m venv .venv`. Change the username/password to match your local Workbench connection. Keep the terminal open. The backend creates tables and sample appointments automatically.

3. Open another terminal in the project folder:

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Open http://localhost:5173. Backend API documentation: http://127.0.0.1:8000/docs.

If MySQL is unavailable, a temporary SQLite demo can run with `$env:DEMO_SQLITE="1"` before starting the backend. This is a fallback only, not a MySQL demonstration. Clear it using `Remove-Item Env:DEMO_SQLITE` before starting with MySQL.

## Demonstration
- Overview: appointments, doctor workload, model evaluation.
- Smart booking: select a department and date, enter a sample name, compare ranked slots and confirm.
- Appointments: check in a patient, reschedule or cancel a booking.
- Live queue: complete the current consultation and observe updated waiting estimates; start the next one.
- AI insights: compare holdout duration MAE against mean-duration baseline, inspect forecast and reminder recommendations.
- Prediction details: open the Details link on an appointment to inspect local duration-model sensitivity.
- Assistant: ask about booking, rescheduling or waiting. The trained intent classifier directs the user to the correct workflow, where the user confirms actions.

## Technical notes
- Random forests for duration, no-show probability and demand. Training data is generated reproducibly during startup. Reported evaluation is on held-out synthetic records only.
- Smart scheduling: exact enumeration of candidate single-slot choices with a weighted delay, overlap, duration and workload objective. Uses no-show risk only for reminder suggestions, not care ordering. This implementation does not use OR-Tools.
- Waiting estimates sum predicted durations of earlier patients and any current consultation. Current consultation duration is not adjusted for elapsed time. No-show and cancellation release a reserved slot. Queue order respects scheduled time and then arrival order.
- Explanations use local one-at-a-time feature sensitivity (not SHAP). Assistant uses TF-IDF and logistic regression, not a general LLM.
- Prototype limitations: fixed clinic hours (09:00–16:00, 30-minute slots); no authentication, clinical triage, real patient data, or production security. No direct medical recommendations. No real-world waiting-time or optimization performance claims. Use fictitious names only.

## GitHub (after testing)
From the project root, create a new empty repository in GitHub, then:

```powershell
git init
git add .
git commit -m "Initial hospital appointment prototype"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPOSITORY.git
git push -u origin main
```
Never commit database credentials or real patient data. The database password above is a session environment variable, not a source file.
