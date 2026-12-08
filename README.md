# RailGaadi Simple (Python FastAPI + HTML/JS)

A simplified, single-service version of **RailGaadi** designed for **easy reading** and **zero-hassle deployment** (no monorepo, no NestJS, no Next.js build step, no PostgreSQL/PostGIS/Redis required).

## Structure

```text
simple-app/
├── main.py            # FastAPI server (API + static frontend)
├── providers.py       # RailRadar & OpenWeather adapters + TTL cache
├── requirements.txt   # Python dependencies
├── vercel.json        # 1-file Vercel Python deployment
├── Procfile           # Render / Railway start command
├── Dockerfile         # Container deployment
└── static/
    ├── index.html     # Tailwind CSS + MapLibre GL JS + Turf.js UI
    └── app.js         # Frontend logic (search, live polling, map, weather, favourites)
```

## Run Locally

1. Install Python dependencies:
   ```bash
   cd simple-app
   pip install -r requirements.txt
   ```
2. Configure environment variables:
   - Copy `.env.example` to `.env` and set `RAILRADAR_API_KEY` (and optionally `OPENWEATHER_API_KEY`).
   - Note: `main.py` automatically falls back to `../.env` if you already configured keys in the root `railGadi/.env`.
3. Start the server:
   ```bash
   uvicorn main:app --reload --port 8000
   ```
4. Open `http://localhost:8000`.

## Run Tests

Run the API and homepage regression tests with Python's built-in test runner:
```bash
python -m unittest discover -s tests -v
```

## Easy Deployment

### Option 1: Render / Railway (Recommended for Python)
1. Set **Root Directory** to `simple-app`.
2. **Build Command:** `pip install -r requirements.txt`
3. **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT`
4. Add `RAILRADAR_API_KEY` and `OPENWEATHER_API_KEY` in Environment Variables.

### Option 2: Vercel
1. Set **Root Directory** to `simple-app` in Vercel Project Settings.
2. Add `RAILRADAR_API_KEY` and `OPENWEATHER_API_KEY` in Vercel Environment Variables.
3. Deploy — `vercel.json` routes all requests directly to `main.py`.

### Option 3: Docker
```bash
docker build -t railgaadi-simple .
docker run -p 8000:8000 --env-file .env railgaadi-simple
```
