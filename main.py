"""
RailGaadi Simple — Single-service Python FastAPI backend + static frontend.
Easy to run locally (`uvicorn main:app --reload`) and easy to deploy (Vercel, Render, Railway, Docker).
"""

from __future__ import annotations

import secrets
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from providers import (
    ProviderError,
    get_train_live,
    get_weather_by_coords,
    search_trains,
)

# Load .env from simple-app/.env first, then fallback to parent monorepo ../.env
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR.parent / ".env")

STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="RailGaadi Simple API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory share store (simple & zero-DB; swap for SQLite/Postgres if persistence across restarts is needed)
SHARES: dict[str, dict[str, Any]] = {}


class CreateShareRequest(BaseModel):
    trainNumber: str
    journeyDate: str | None = None


def _validate_journey_date(journey_date: str) -> str:
    try:
        parsed = date.fromisoformat(journey_date)
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="journeyDate must use YYYY-MM-DD format.")
    return parsed.isoformat()


@app.exception_handler(ProviderError)
async def provider_error_handler(_, exc: ProviderError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message}},
    )


@app.get("/api/v1/health")
async def health():
    return {"status": "ok", "service": "railgaadi-simple", "timestamp": datetime.now(timezone.utc).isoformat()}


@app.get("/api/v1/trains/search")
async def api_search_trains(q: str = Query(..., min_length=1)):
    query = q.strip()
    if not query:
        raise HTTPException(status_code=422, detail="Search query cannot be empty.")
    results = await search_trains(query)
    return {"data": results}


@app.get("/api/v1/trains/{train_number}/live")
async def api_train_live(
    train_number: str,
    date_str: str | None = Query(default=None, alias="date"),
):
    train_number = train_number.strip()
    if not train_number:
        raise HTTPException(status_code=422, detail="Train number cannot be empty.")
    journey_date = _validate_journey_date(date_str or date.today().isoformat())
    data = await get_train_live(train_number, journey_date)
    return {"data": data}


@app.get("/api/v1/weather/coordinates")
async def api_weather_coords(
    lat: float = Query(...),
    lon: float = Query(...),
    name: str | None = Query(default=None),
    forecast: bool = Query(default=False),
):
    if not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise HTTPException(status_code=422, detail="Latitude or longitude is out of range.")
    data = await get_weather_by_coords(lat, lon, name=name, forecast=forecast)
    return {"data": data}


@app.post("/api/v1/shares")
async def api_create_share(body: CreateShareRequest):
    train_number = body.trainNumber.strip()
    if not train_number:
        raise HTTPException(status_code=422, detail="Train number cannot be empty.")
    share_id = secrets.token_urlsafe(6)
    journey_date = _validate_journey_date(body.journeyDate or date.today().isoformat())
    record = {
        "shareId": share_id,
        "trainNumber": train_number,
        "journeyDate": journey_date,
        "createdAt": datetime.now(timezone.utc).isoformat(),
    }
    SHARES[share_id] = record
    return {"data": record}


@app.get("/api/v1/shares/{share_id}")
async def api_get_share(share_id: str):
    record = SHARES.get(share_id)
    if not record:
        raise HTTPException(status_code=404, detail="Share link not found or expired.")
    live = await get_train_live(record["trainNumber"], record["journeyDate"])
    return {"data": {"share": record, "live": live}}


# Serve static files & SPA entry point
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
async def serve_index():
    return FileResponse(STATIC_DIR / "index.html")
