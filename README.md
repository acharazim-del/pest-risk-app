# SE CT Pest Risk App

This repo contains a FastAPI backend plus a static dashboard frontend. It matches the Render deployment steps from your Copilot plan so you can push straight to GitHub and then create the Render services.

## Local structure

```
pest-risk-app/
├─ backend/
│  ├─ app.py
│  ├─ start.sh
│  ├─ run_daily.py
│  ├─ requirements.txt
│  ├─ database/
│  │  ├─ db.py
│  │  └─ schema.sql
│  ├─ models/
│  │  ├─ degree_days.py
│  │  ├─ smith_kerns.py
│  │  ├─ rule_based_diseases.py
│  │  ├─ spruce_spider_mite.py
│  │  ├─ armored_scales.py
│  │  ├─ insects.py
│  │  ├─ ticks_mosquitoes.py
│  │  ├─ tree_diseases.py
│  │  └─ boxwood_blight.py
│  └─ services/
│     ├─ weather_service.py
│     ├─ risk_engine.py
│     └─ alerts.py
├─ frontend/
│  ├─ index.html
│  ├─ dashboard.js
│  └─ styles.css
├─ render.yaml
└─ .gitignore
```

## Local dev

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # .venv\Scripts\activate on Windows
pip install -r requirements.txt
uvicorn app:app --reload
```

Frontend can be opened directly via `frontend/index.html` during development. Update `dashboard.js` with your backend URL when you deploy.

## Render deployment checklist

1. Push this repo to GitHub.
2. In Render, create a **Web Service** pointing at `backend/` with:
   - Build command: `pip install -r requirements.txt`
   - Start command: `./start.sh`
3. Create a **Static Site** pointing at `frontend/` with:
   - Publish directory: `.`
4. Update `frontend/dashboard.js` so `API_BASE` matches the Render backend URL and push.
5. Edit `render.yaml` so the cron job uses the final backend URL, then commit/push. Render will pick up the cron schedule automatically.

## Cron job

`backend/run_daily.py` gives you a simple way to hit `/api/run-daily` locally. On Render the cron entry in `render.yaml` calls the same endpoint once per day.
