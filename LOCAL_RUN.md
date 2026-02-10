# Running the Pest Risk App Locally

Use this checklist each time you want to develop/test locally.

## 1. Start the backend (FastAPI)

```powershell
cd "C:\Users\Andrew\.openclaw\workspace\pest-risk-app\backend"
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app:app --reload
```

Leave that PowerShell window open so the server keeps running.

## 2. Seed data (call run-daily)

Open a second PowerShell window and run:

```powershell
Invoke-WebRequest -Uri http://127.0.0.1:8000/api/run-daily -Method POST
```

(or `curl.exe -X POST http://127.0.0.1:8000/api/run-daily`)

This fetches weather data + updates pest status.

## 3. Open the dashboard

Option A: double-click `frontend/index.html` in File Explorer (loads via `file:///`)

Option B (preferred): run a simple web server:

```powershell
cd "C:\Users\Andrew\.openclaw\workspace\pest-risk-app\frontend"
python -m http.server 5500
```

Then visit <http://localhost:5500/index.html> in your browser. The dashboard will call the backend at `http://127.0.0.1:8000` (default `API_BASE` in `dashboard.js`).

---

### Notes
- If you edit backend code, Uvicorn auto-reloads.
- If you edit frontend JS/CSS, refresh the browser.
- When you deploy, remember to change `API_BASE` in `frontend/dashboard.js` to your Render backend URL.
