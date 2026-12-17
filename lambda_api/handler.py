"""Read-only AWS Lambda API handler serving Haryana Sensors data from DynamoDB."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import os
import time
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key

IST = timezone(timedelta(hours=5, minutes=30))

TABLE_NAME = os.environ.get("TABLE_NAME", "Lenovo_AWS_Haryana_Data")
REGION = os.environ.get("AWS_REGION", "ap-south-1")
CACHE_TTL_SECONDS = int(os.environ.get("CACHE_TTL_SECONDS", "60"))

DEFAULT_DEVICE_IDS = [
    "579", "580", "581", "582", "583", "584", "585", "586", "587", "588",
    "589", "590", "591", "593", "594", "595", "596", "597", "598", "599",
    "601", "602", "603", "604", "605", "606", "607", "608", "609", "610",
    "611", "612", "613", "614", "702",
]

_LATEST_CACHE: dict[str, Any] = {"expires_at": 0.0, "payload": None}


def _get_table():
    return boto3.resource("dynamodb", region_name=REGION).Table(TABLE_NAME)


def _to_json_safe(obj: Any) -> Any:
    if isinstance(obj, Decimal):
        f = float(obj)
        return int(f) if f.is_integer() else f
    if isinstance(obj, dict):
        return {k: _to_json_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_to_json_safe(v) for v in obj]
    return obj


def _json_response(status_code: int, body: Any) -> dict[str, Any]:
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET,OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type",
            "Cache-Control": "public, max-age=30",
        },
        "body": json.dumps(_to_json_safe(body)),
    }


def _compute_station_status(ts_str: str | None, now_ist: datetime) -> tuple[str, int | None]:
    if not ts_str:
        return "offline", None
    try:
        dt = datetime.strptime(ts_str[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=IST)
        age_min = max(0, int((now_ist - dt).total_seconds() // 60))
        if age_min <= 60:
            return "online", age_min
        if age_min <= 24 * 60:
            return "stale", age_min
        return "offline", age_min
    except ValueError:
        return "unknown", None


def _fetch_station_latest(table: Any, device_id: str, now_ist: datetime) -> dict[str, Any]:
    resp = table.query(
        KeyConditionExpression=Key("DeviceId").eq(device_id),
        ScanIndexForward=False,
        Limit=1,
    )
    items = resp.get("Items", [])
    if not items:
        return {
            "DeviceId": device_id,
            "status": "offline",
            "ageMinutes": None,
        }

    latest = dict(items[0])
    # Fallback to recent rows if the newest packet dropped GPS coordinates
    if latest.get("Latitude") is None or latest.get("Longitude") is None:
        fallback = table.query(
            KeyConditionExpression=Key("DeviceId").eq(device_id),
            ScanIndexForward=False,
            Limit=25,
            ProjectionExpression="Latitude, Longitude",
        )
        for row in fallback.get("Items", []):
            if row.get("Latitude") is not None and row.get("Longitude") is not None:
                latest["Latitude"] = row["Latitude"]
                latest["Longitude"] = row["Longitude"]
                break

    status, age_min = _compute_station_status(str(latest.get("TimeStamp", "")), now_ist)
    latest["status"] = status
    latest["ageMinutes"] = age_min
    return latest


def get_latest_stations() -> dict[str, Any]:
    now_mono = time.monotonic()
    if _LATEST_CACHE["payload"] is not None and now_mono < _LATEST_CACHE["expires_at"]:
        return _LATEST_CACHE["payload"]

    table = _get_table()
    now_ist = datetime.now(IST)
    device_ids = [
        d.strip()
        for d in os.environ.get("DEVICE_IDS", ",".join(DEFAULT_DEVICE_IDS)).split(",")
        if d.strip()
    ]

    with ThreadPoolExecutor(max_workers=10) as executor:
        stations = list(executor.map(lambda d: _fetch_station_latest(table, d, now_ist), device_ids))

    temps = [float(s["Temperature"]) for s in stations if s.get("Temperature") is not None and s.get("status") != "offline"]
    hums = [float(s["Humidity"]) for s in stations if s.get("Humidity") is not None and s.get("status") != "offline"]
    online_count = sum(1 for s in stations if s.get("status") == "online")
    stale_count = sum(1 for s in stations if s.get("status") == "stale")
    rain_count = sum(
        1
        for s in stations
        if s.get("status") != "offline"
        and str(s.get("RainIntensityCategory", "No Rain")).lower() not in ("no rain", "", "none")
    )

    payload = {
        "generatedAtIst": now_ist.strftime("%Y-%m-%d %H:%M:%S"),
        "summary": {
            "totalStations": len(stations),
            "onlineStations": online_count,
            "staleStations": stale_count,
            "offlineStations": len(stations) - online_count - stale_count,
            "activeRainStations": rain_count,
            "avgTemperature": round(sum(temps) / len(temps), 1) if temps else None,
            "minTemperature": round(min(temps), 1) if temps else None,
            "maxTemperature": round(max(temps), 1) if temps else None,
            "avgHumidity": round(sum(hums) / len(hums), 1) if hums else None,
        },
        "stations": stations,
    }

    _LATEST_CACHE["payload"] = payload
    _LATEST_CACHE["expires_at"] = now_mono + CACHE_TTL_SECONDS
    return payload


def get_station_readings(device_id: str, query_params: dict[str, str]) -> dict[str, Any]:
    now_ist = datetime.now(IST)
    hours_raw = query_params.get("hours")
    days_raw = query_params.get("days")

    if hours_raw is not None:
        hours = min(max(int(hours_raw), 1), 24 * 30)
        start_dt = now_ist - timedelta(hours=hours)
    elif days_raw is not None:
        days = min(max(int(days_raw), 1), 30)
        start_dt = now_ist - timedelta(days=days)
    else:
        start_dt = now_ist - timedelta(hours=24)

    start_ts = query_params.get("start") or start_dt.strftime("%Y-%m-%d %H:%M:%S")
    end_ts = query_params.get("end") or now_ist.strftime("%Y-%m-%d %H:%M:%S")

    table = _get_table()
    items: list[dict[str, Any]] = []
    kwargs: dict[str, Any] = {
        "KeyConditionExpression": Key("DeviceId").eq(device_id) & Key("TimeStamp").between(start_ts, end_ts),
        "ScanIndexForward": True,
    }
    while True:
        resp = table.query(**kwargs)
        items.extend(resp.get("Items", []))
        if "LastEvaluatedKey" not in resp or len(items) >= 5000:
            break
        kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]

    return {
        "deviceId": device_id,
        "start": start_ts,
        "end": end_ts,
        "count": len(items),
        "readings": items,
    }


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Handle HTTP API v2 requests."""
    http = (event.get("requestContext") or {}).get("http") or {}
    method = http.get("method", event.get("httpMethod", "GET")).upper()
    raw_path = event.get("rawPath") or event.get("path") or "/"
    query_params = event.get("queryStringParameters") or {}

    if method == "OPTIONS":
        return _json_response(200, {"ok": True})

    try:
        if raw_path == "/health":
            return _json_response(200, {"status": "ok", "table": TABLE_NAME, "region": REGION})

        if raw_path == "/stations/latest":
            return _json_response(200, get_latest_stations())

        if raw_path.startswith("/stations/") and raw_path.endswith("/readings"):
            parts = [p for p in raw_path.split("/") if p]
            if len(parts) == 3 and parts[0] == "stations" and parts[2] == "readings":
                device_id = parts[1].strip()
                if device_id not in DEFAULT_DEVICE_IDS:
                    return _json_response(404, {"error": f"Unknown deviceId: {device_id}"})
                return _json_response(200, get_station_readings(device_id, query_params))

        return _json_response(404, {"error": f"Route not found: {method} {raw_path}"})
    except ValueError as exc:
        return _json_response(400, {"error": str(exc)})
    except Exception as exc:  # noqa: BLE001
        print(f"API error on {method} {raw_path}: {exc}")
        return _json_response(500, {"error": "Internal server error"})
