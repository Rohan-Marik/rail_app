"""
Simple, readable API adapters for RailRadar and OpenWeather with in-memory TTL caching.
"""

from __future__ import annotations

import os
import time
import math
from datetime import datetime, timezone
from typing import Any

import httpx


class ProviderError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 503):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class TTLCache:
    """Simple in-memory TTL cache with stale fallback."""

    def __init__(self, max_items: int = 200):
        self._store: dict[str, tuple[float, Any]] = {}
        self._max_items = max_items

    def get(self, key: str) -> Any | None:
        item = self._store.get(key)
        if not item:
            return None
        expires_at, value = item
        if time.time() > expires_at:
            return None
        return value

    def get_stale(self, key: str) -> Any | None:
        item = self._store.get(key)
        return item[1] if item else None

    def set(self, key: str, value: Any, ttl_seconds: int) -> None:
        if len(self._store) >= self._max_items:
            oldest_key = next(iter(self._store))
            self._store.pop(oldest_key, None)
        self._store[key] = (time.time() + ttl_seconds, value)


cache = TTLCache()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _first_str(d: dict[str, Any], *keys: str) -> str | None:
    for k in keys:
        v = d.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return None


def _first_num(d: dict[str, Any], *keys: str) -> float | None:
    for k in keys:
        v = d.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v):
            return float(v)
        if isinstance(v, str) and v.strip():
            try:
                num = float(v.strip())
                if math.isfinite(num):
                    return num
            except ValueError:
                pass
    return None


def _format_clock(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    if "T" in raw:
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            # Convert to IST (UTC+5:30)
            ist_seconds = dt.timestamp() + 19800
            ist_dt = datetime.fromtimestamp(ist_seconds, tz=timezone.utc)
            return ist_dt.strftime("%H:%M")
        except ValueError:
            pass
    return raw


def _map_stop(stop: dict[str, Any], idx: int, current_seq: float | None, current_code: str | None) -> dict[str, Any] | None:
    station = stop.get("station") if isinstance(stop.get("station"), dict) else stop
    code = _first_str(stop, "stationCode", "code") or _first_str(station, "code", "stationCode")
    name = _first_str(stop, "stationName", "name") or _first_str(station, "name", "stationName")
    seq = _first_num(stop, "sequence", "seq") or _first_num(station, "sequence")
    lat = _first_num(stop, "lat", "latitude") or _first_num(station, "lat", "latitude")
    lng = _first_num(stop, "lng", "lon", "longitude") or _first_num(station, "lng", "lon", "longitude")

    if not code or not name or lat is None or lng is None:
        return None

    state = (_first_str(stop, "status", "state") or "").lower()
    if (current_seq is not None and seq == current_seq) or (current_code and code == current_code):
        status = "CURRENT"
    elif state in ("departed", "passed", "completed"):
        status = "COMPLETED"
    elif state in ("at-station", "arrived", "current"):
        status = "CURRENT"
    else:
        status = "UPCOMING"

    sch_arr = _format_clock(stop.get("scheduledArrival") or stop.get("arrival"))
    sch_dep = _format_clock(stop.get("scheduledDeparture") or stop.get("departure"))
    act_arr = _format_clock(stop.get("actualArrival") or stop.get("actualArrivalTime"))
    act_dep = _format_clock(stop.get("actualDeparture") or stop.get("actualDepartureTime"))
    est_arr = _format_clock(stop.get("estimatedArrival") or stop.get("expectedArrival") or stop.get("expectedArrivalTime"))
    est_dep = _format_clock(stop.get("estimatedDeparture") or stop.get("expectedDeparture") or stop.get("expectedDepartureTime"))

    return {
        "stationCode": code,
        "stationName": name,
        "sequence": int(seq) if seq is not None else idx + 1,
        "latitude": lat,
        "longitude": lng,
        "distanceFromSourceKm": _first_num(stop, "distanceFromOriginKm", "distanceFromSourceKm", "distance") or 0,
        "scheduledArrival": sch_arr,
        "scheduledDeparture": sch_dep,
        "actualArrival": act_arr,
        "actualDeparture": act_dep,
        "estimatedArrival": est_arr,
        "estimatedDeparture": est_dep,
        "arrivalType": "ACTUAL" if act_arr else ("ESTIMATED" if est_arr else "SCHEDULED"),
        "departureType": "ACTUAL" if act_dep else ("ESTIMATED" if est_dep else "SCHEDULED"),
        "delayMinutes": _first_num(stop, "delayMinutes", "delayArrivalMinutes"),
        "platform": _first_str(stop, "platform"),
        "haltMinutes": _first_num(stop, "haltMinutes"),
        "status": status,
    }


async def _railradar_get(path: str, params: dict[str, str] | None = None) -> dict[str, Any]:
    api_key = os.getenv("RAILRADAR_API_KEY", "").strip()
    base_url = os.getenv("RAILRADAR_BASE_URL", "https://api.railradar.in").strip().rstrip("/")
    if not api_key:
        raise ProviderError(
            "PROVIDER_UNAVAILABLE",
            "RAILRADAR_API_KEY is not configured. Add it to your .env or hosting environment variables.",
            503,
        )

    url = f"{base_url}{path}"
    headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, params=params, headers=headers)
    except httpx.TimeoutException:
        raise ProviderError("PROVIDER_TIMEOUT", "RailRadar did not respond in time. Try again shortly.", 504)
    except httpx.RequestError:
        raise ProviderError("PROVIDER_UNAVAILABLE", "RailRadar is temporarily unavailable.", 503)

    payload: dict[str, Any] = {}
    try:
        payload = resp.json()
    except Exception:
        pass

    if not isinstance(payload, dict):
        raise ProviderError("PROVIDER_ERROR", "RailRadar returned an invalid response.", 502)

    if resp.status_code >= 400 or payload.get("success") is False:
        err = payload.get("error") if isinstance(payload.get("error"), dict) else {}
        code = err.get("code") or "PROVIDER_ERROR"
        msg = err.get("message") or f"RailRadar returned HTTP {resp.status_code}"
        if resp.status_code == 404 or code in ("TRAIN_NOT_FOUND", "STATION_NOT_FOUND"):
            raise ProviderError(code, msg, 404)
        if code == "TRAIN_NOT_RUNNING":
            raise ProviderError(code, msg, 422)
        if resp.status_code == 429:
            raise ProviderError("RATE_LIMITED", "RailRadar rate limit reached. Try again shortly.", 429)
        if resp.status_code in (401, 403):
            raise ProviderError("PROVIDER_UNAVAILABLE", "RailRadar rejected the configured API key.", 503)
        raise ProviderError(code, msg, 502)

    return payload


async def search_trains(query: str) -> list[dict[str, Any]]:
    cache_key = f"search:{query.lower()}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    payload = await _railradar_get("/v1/lookup/search/trains", {"q": query, "limit": "30"})
    items = payload.get("data") or []
    results = []
    for item in items:
        if not isinstance(item, dict):
            continue
        number = _first_str(item, "number", "trainNumber")
        name = _first_str(item, "name", "trainName")
        if not number or not name:
            continue
        results.append({
            "trainNumber": number,
            "trainName": name,
            "source": _first_str(item, "sourceName", "source") or "Unknown",
            "sourceCode": _first_str(item, "source", "sourceCode") or "",
            "destination": _first_str(item, "destName", "destination", "destinationName") or "Unknown",
            "destinationCode": _first_str(item, "dest", "destinationCode") or "",
            "trainType": _first_str(item, "type", "trainType"),
        })
    cache.set(cache_key, results, ttl_seconds=300)
    return results


async def get_train_live(train_number: str, journey_date: str) -> dict[str, Any]:
    cache_key = f"live:{train_number}:{journey_date}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    try:
        payload = await _railradar_get(
            f"/v1/trains/{train_number}/live",
            {
                "date": journey_date,
                "geometry": "true",
                "format": "geojson",
                "includeCoordinates": "true",
            },
        )
    except ProviderError as exc:
        stale = cache.get_stale(cache_key)
        if stale is not None and exc.status_code >= 500:
            return {
                "status": {**stale["status"], "isStale": True},
                "route": stale["route"],
            }
        raise

    data = payload.get("data") or {}
    train = data.get("train") if isinstance(data.get("train"), dict) else {}
    curr_loc = data.get("currentLocation") or data.get("position") or {}
    if not isinstance(curr_loc, dict):
        curr_loc = {}

    curr_seq = _first_num(curr_loc, "sequence")
    curr_code = _first_str(curr_loc, "stationCode", "code")

    raw_stops = data.get("route") if isinstance(data.get("route"), list) else []
    stations = [
        s for idx, stop in enumerate(raw_stops)
        if isinstance(stop, dict)
        and (s := _map_stop(stop, idx, curr_seq, curr_code)) is not None
    ]

    # Mark stations before current as COMPLETED if not already marked
    current_idx = next((i for i, s in enumerate(stations) if s["status"] == "CURRENT"), None)
    if current_idx is not None:
        for i in range(current_idx):
            stations[i]["status"] = "COMPLETED"

    current_station = stations[current_idx] if current_idx is not None else None
    next_station = (
        stations[current_idx + 1]
        if current_idx is not None and current_idx + 1 < len(stations)
        else next((s for s in stations if s["status"] == "UPCOMING"), None)
    )

    # Extract geometry coordinates
    coords: list[list[float]] = []
    geom = data.get("geometry")
    if isinstance(geom, dict):
        if isinstance(geom.get("coordinates"), list):
            coords = geom["coordinates"]
        elif isinstance(geom.get("geojson"), dict) and isinstance(geom["geojson"].get("coordinates"), list):
            coords = geom["geojson"]["coordinates"]
        elif isinstance(geom.get("features"), list):
            for feat in geom["features"]:
                g = feat.get("geometry") if isinstance(feat, dict) else None
                if isinstance(g, dict) and g.get("type") == "LineString" and isinstance(g.get("coordinates"), list):
                    coords = g["coordinates"]
                    break
    if not coords and len(stations) >= 2:
        coords = [[s["longitude"], s["latitude"]] for s in stations]

    total_km = (
        _first_num(data, "totalDistanceKm")
        or (stations[-1]["distanceFromSourceKm"] if stations else 0)
        or 0
    )
    covered_km = (
        _first_num(curr_loc, "distanceFromOriginKm", "distanceFromSourceKm")
        or (current_station["distanceFromSourceKm"] if current_station else 0)
        or 0
    )
    remaining_km = max(0.0, total_km - covered_km)
    progress = min(100.0, max(0.0, round((covered_km / total_km) * 100, 1))) if total_km > 0 else 0.0

    delay = int(_first_num(curr_loc, "delayMinutes", "delay") or _first_num(data, "delayMinutes") or 0)
    raw_status = (_first_str(data, "status", "runningStatus") or "").upper()
    if raw_status in ("CANCELLED", "RESCHEDULED", "NOT_STARTED", "COMPLETED", "ARRIVED"):
        status_code = raw_status
    elif delay > 5:
        status_code = "DELAYED"
    elif delay < -2:
        status_code = "EARLY"
    else:
        status_code = "ON_TIME"

    pos_lat = _first_num(curr_loc, "lat", "latitude") or (current_station["latitude"] if current_station else None)
    pos_lng = _first_num(curr_loc, "lng", "lon", "longitude") or (current_station["longitude"] if current_station else None)
    position = None
    if pos_lat is not None and pos_lng is not None:
        has_gps = _first_num(curr_loc, "lat", "latitude") is not None
        position = {
            "latitude": pos_lat,
            "longitude": pos_lng,
            "source": "PROVIDER" if has_gps else "STATION_DERIVED",
            "isEstimated": not has_gps,
            "label": "Live GPS" if has_gps else f"Near {current_station['stationName']}" if current_station else "Station Derived",
        }

    train_name = _first_str(train, "name", "trainName") or _first_str(data, "trainName") or f"Train {train_number}"
    src_name = stations[0]["stationName"] if stations else (_first_str(train, "sourceName") or "Origin")
    dst_name = stations[-1]["stationName"] if stations else (_first_str(train, "destName") or "Destination")

    result = {
        "status": {
            "trainNumber": train_number,
            "trainName": train_name,
            "journeyDate": journey_date,
            "status": status_code,
            "statusMessage": _first_str(data, "statusMessage", "message") or f"Running {'on time' if delay == 0 else f'{delay}m late' if delay > 0 else f'{abs(delay)}m early'}",
            "currentStation": current_station,
            "nextStation": next_station,
            "position": position,
            "delayMinutes": delay,
            "distanceCoveredKm": round(covered_km, 1),
            "distanceRemainingKm": round(remaining_km, 1),
            "totalDistanceKm": round(total_km, 1),
            "progressPercentage": progress,
            "providerName": "RailRadar",
            "lastUpdatedAt": _first_str(data, "lastUpdatedAt", "updatedAt") or _now_iso(),
            "retrievedAt": _now_iso(),
            "isStale": False,
        },
        "route": {
            "trainNumber": train_number,
            "trainName": train_name,
            "sourceStationCode": stations[0]["stationCode"] if stations else "",
            "sourceStationName": src_name,
            "destinationStationCode": stations[-1]["stationCode"] if stations else "",
            "destinationStationName": dst_name,
            "totalDistanceKm": round(total_km, 1),
            "geometry": {"type": "LineString", "coordinates": coords},
            "stations": stations,
        },
    }
    cache.set(cache_key, result, ttl_seconds=20)
    return result


async def get_weather_by_coords(lat: float, lon: float, name: str | None = None, forecast: bool = False) -> dict[str, Any]:
    cache_key = f"weather:{lat:.3f}:{lon:.3f}:{forecast}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    api_key = os.getenv("OPENWEATHER_API_KEY", "").strip()
    if not api_key:
        raise ProviderError("PROVIDER_UNAVAILABLE", "OPENWEATHER_API_KEY is not configured.", 503)

    endpoint = "forecast" if forecast else "weather"
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(
                f"https://api.openweathermap.org/data/2.5/{endpoint}",
                params={"lat": lat, "lon": lon, "appid": api_key, "units": "metric"},
            )
    except httpx.TimeoutException:
        raise ProviderError("PROVIDER_TIMEOUT", "OpenWeather did not respond in time.", 504)
    except httpx.RequestError:
        raise ProviderError("PROVIDER_UNAVAILABLE", "OpenWeather is temporarily unavailable.", 503)

    if resp.status_code >= 400:
        raise ProviderError("PROVIDER_UNAVAILABLE", "OpenWeather is temporarily unavailable.", 503)

    try:
        payload = resp.json()
    except Exception:
        raise ProviderError("PROVIDER_ERROR", "OpenWeather returned an invalid response.", 502)
    item = (payload.get("list") or [{}])[0] if forecast else payload
    main = item.get("main") or {}
    weather = (item.get("weather") or [{}])[0]
    wind = item.get("wind") or {}

    result = {
        "latitude": lat,
        "longitude": lon,
        "locationName": name or payload.get("name"),
        "temperature": main.get("temp"),
        "feelsLike": main.get("feels_like"),
        "humidity": main.get("humidity"),
        "windSpeed": round((wind.get("speed") or 0) * 3.6),
        "condition": weather.get("description") or weather.get("main") or "",
        "isForecast": forecast,
        "providerName": "OpenWeather",
        "retrievedAt": _now_iso(),
    }
    cache.set(cache_key, result, ttl_seconds=600)
    return result
