"""AWS Lambda handler and core ingestion logic for Haryana Sensors -> DynamoDB."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import io
import json
import logging
import math
import os
import time
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

import boto3
from boto3.dynamodb.conditions import Key

logger = logging.getLogger()
logger.setLevel(logging.INFO)

IST = timezone(timedelta(hours=5, minutes=30))

DEFAULT_API_BASE_URL = "https://gtk47vexob.execute-api.us-east-1.amazonaws.com/annam0426data"
DEFAULT_API_KEY = os.environ.get("API_KEY") or os.environ.get("HARYANA_API_KEY", "")
DEFAULT_TABLE_NAME = "Lenovo_AWS_Haryana_Data"
DEFAULT_REGION = "ap-south-1"

DEFAULT_DEVICE_IDS = [
    "579", "580", "581", "582", "583", "584", "585", "586", "587", "588",
    "589", "590", "591", "593", "594", "595", "596", "597", "598", "599",
    "601", "602", "603", "604", "605", "606", "607", "608", "609", "610",
    "611", "612", "613", "614", "702",
]

STRING_FIELDS = {
    "DeviceId",
    "TimeStamp",
    "FirmwareVersion",
    "PcbVersion",
    "SDcardStatus",
    "IMEINumber",
    "Topic",
    "CompassDirection",
    "WindBeaufortDescription",
    "RainIntensityCategory",
}


def format_api_date(dt: datetime) -> str:
    """Format date as D-M-YYYY (e.g., 5-12-2026) as expected by the API."""
    return f"{dt.day}-{dt.month}-{dt.year}"


def api_date_to_iso(date_str: str) -> str:
    """Convert D-M-YYYY or DD-MM-YYYY to YYYY-MM-DD."""
    return datetime.strptime(date_str.strip(), "%d-%m-%Y").strftime("%Y-%m-%d")


def parse_csv_value(field_name: str, raw_value: str | None) -> Any:
    """Convert raw CSV field into DynamoDB-safe str or Decimal; return None if empty."""
    if raw_value is None:
        return None
    val = raw_value.strip()
    if val == "":
        return None
    if field_name in STRING_FIELDS:
        return val

    try:
        num = float(val)
    except ValueError:
        return val

    if math.isnan(num) or math.isinf(num):
        return None

    rounded = round(num, 8)
    if rounded.is_integer() and "." not in val and "e" not in val.lower():
        return Decimal(str(int(rounded)))

    try:
        return Decimal(str(rounded))
    except InvalidOperation:
        return val


def get_existing_timestamps_for_range(
    table: Any,
    device_id: str,
    start_iso: str,
    end_iso: str,
) -> set[str]:
    """Return all saved TimeStamp strings for device_id within [start_iso, end_iso]."""
    timestamps: set[str] = set()
    kwargs: dict[str, Any] = {
        "KeyConditionExpression": Key("DeviceId").eq(device_id)
        & Key("TimeStamp").between(f"{start_iso} 00:00:00", f"{end_iso} 23:59:59"),
        "ProjectionExpression": "#ts",
        "ExpressionAttributeNames": {"#ts": "TimeStamp"},
    }
    while True:
        resp = table.query(**kwargs)
        for item in resp.get("Items", []):
            ts = item.get("TimeStamp")
            if ts is not None:
                timestamps.add(str(ts))
        if "LastEvaluatedKey" not in resp:
            break
        kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]
    return timestamps


def fetch_device_records(
    device_id: str,
    startdate: str,
    enddate: str,
    api_base_url: str,
    api_key: str,
    ingested_at: str,
    timeout: int = 25,
    max_retries: int = 3,
) -> list[dict[str, Any]]:
    """Fetch and parse raw CSV records for a single device and date range."""
    query = urllib.parse.urlencode(
        {
            "deviceid": device_id,
            "startdate": startdate,
            "enddate": enddate,
            "mode": "download",
            "key": api_key,
        }
    )
    url = f"{api_base_url}?{query}"

    last_err: Exception | None = None
    csv_text: str | None = None

    for attempt in range(max_retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "HaryanaSensorsIngest/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                csv_text = resp.read().decode("utf-8", errors="replace")
            break
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return []
            last_err = exc
            if exc.code in (429, 500, 502, 503, 504) and attempt < max_retries - 1:
                time.sleep(2**attempt)
                continue
            raise
        except (urllib.error.URLError, TimeoutError) as exc:
            last_err = exc
            if attempt < max_retries - 1:
                time.sleep(2**attempt)
                continue
            raise

    if csv_text is None:
        if last_err:
            raise last_err
        return []

    records: list[dict[str, Any]] = []
    reader = csv.DictReader(io.StringIO(csv_text))
    for row in reader:
        item: dict[str, Any] = {}
        for key, raw_val in row.items():
            if not key:
                continue
            parsed = parse_csv_value(key.strip(), raw_val)
            if parsed is not None:
                item[key.strip()] = parsed

        if not item.get("DeviceId") or not item.get("TimeStamp"):
            continue

        item["RecordDate"] = str(item["TimeStamp"])[:10]
        item["IngestedAt"] = ingested_at
        records.append(item)

    return records


def _fetch_device_incremental(
    table: Any,
    device_id: str,
    startdate: str,
    enddate: str,
    start_iso: str,
    end_iso: str,
    api_base_url: str,
    api_key: str,
    ingested_at: str,
    incremental: bool,
) -> tuple[list[dict[str, Any]], int, bool]:
    """Fetch CSV rows for a device and filter out records already in DynamoDB."""
    rows = fetch_device_records(
        device_id=device_id,
        startdate=startdate,
        enddate=enddate,
        api_base_url=api_base_url,
        api_key=api_key,
        ingested_at=ingested_at,
    )
    if not rows:
        return [], 0, True

    if not incremental:
        return rows, 0, False

    existing_ts = get_existing_timestamps_for_range(table, device_id, start_iso, end_iso)
    if not existing_ts:
        return rows, 0, False

    new_rows = [r for r in rows if str(r["TimeStamp"]) not in existing_ts]
    skipped = len(rows) - len(new_rows)
    return new_rows, skipped, False


def write_records_to_dynamodb(table: Any, records: list[dict[str, Any]]) -> int:
    """Batch-write records to DynamoDB, deduplicating by primary key within the batch."""
    if not records:
        return 0

    written = 0
    with table.batch_writer(overwrite_by_pkeys=["DeviceId", "TimeStamp"]) as batch:
        for item in records:
            batch.put_item(Item=item)
            written += 1
    return written


def ingest_date_range(
    table: Any,
    device_ids: list[str],
    startdate: str,
    enddate: str,
    api_base_url: str = DEFAULT_API_BASE_URL,
    api_key: str = DEFAULT_API_KEY,
    max_workers: int = 5,
    incremental: bool = True,
) -> dict[str, Any]:
    """Fetch all specified devices for [startdate, enddate] and write new rows to DynamoDB."""
    ingested_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    start_iso = api_date_to_iso(startdate)
    end_iso = api_date_to_iso(enddate)

    all_records: list[dict[str, Any]] = []
    no_data_devices: list[str] = []
    failed_devices: dict[str, str] = {}
    total_skipped = 0

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {
            executor.submit(
                _fetch_device_incremental,
                table,
                dev_id,
                startdate,
                enddate,
                start_iso,
                end_iso,
                api_base_url,
                api_key,
                ingested_at,
                incremental,
            ): dev_id
            for dev_id in device_ids
        }
        for future in as_completed(future_map):
            dev_id = future_map[future]
            try:
                rows, skipped, had_no_data = future.result()
                total_skipped += skipped
                if had_no_data:
                    no_data_devices.append(dev_id)
                elif rows:
                    all_records.extend(rows)
            except Exception as exc:  # noqa: BLE001
                failed_devices[dev_id] = f"{type(exc).__name__}: {exc}"
                logger.error("Device %s failed for %s..%s: %s", dev_id, startdate, enddate, exc)

    written = write_records_to_dynamodb(table, all_records)
    return {
        "startdate": startdate,
        "enddate": enddate,
        "incremental": incremental,
        "devices_requested": len(device_ids),
        "records_written": written,
        "records_skipped_existing": total_skipped,
        "no_data_devices": sorted(no_data_devices),
        "failed_devices": failed_devices,
    }


def _resolve_device_ids(event: dict[str, Any]) -> list[str]:
    if isinstance(event, dict) and event.get("device_ids"):
        return [str(d).strip() for d in event["device_ids"] if str(d).strip()]
    env_ids = os.environ.get("DEVICE_IDS", "").strip()
    if env_ids:
        return [d.strip() for d in env_ids.split(",") if d.strip()]
    return list(DEFAULT_DEVICE_IDS)


def _resolve_date_windows(event: dict[str, Any]) -> list[tuple[str, str]]:
    if isinstance(event, dict) and event.get("startdate"):
        start = str(event["startdate"]).strip()
        end = str(event.get("enddate") or start).strip()
        return [(start, end)]

    now_ist = datetime.now(IST)
    today_str = format_api_date(now_ist)
    windows = [(today_str, today_str)]

    # Re-sync yesterday during the first 45 minutes after midnight IST so late records aren't missed.
    if now_ist.hour == 0 and now_ist.minute < 45:
        yesterday_str = format_api_date(now_ist - timedelta(days=1))
        windows.insert(0, (yesterday_str, yesterday_str))

    return windows


def lambda_handler(event: dict[str, Any] | None, context: Any) -> dict[str, Any]:
    """AWS Lambda entry point triggered by EventBridge or manual invocation."""
    event = event or {}
    region = os.environ.get("AWS_REGION", DEFAULT_REGION)
    table_name = os.environ.get("TABLE_NAME", DEFAULT_TABLE_NAME)
    api_base_url = os.environ.get("API_BASE_URL", DEFAULT_API_BASE_URL)
    api_key = os.environ.get("API_KEY", DEFAULT_API_KEY)
    max_workers = int(os.environ.get("MAX_WORKERS", "5"))
    incremental = not bool(event.get("force", False))

    device_ids = _resolve_device_ids(event)
    windows = _resolve_date_windows(event)

    dynamodb = boto3.resource("dynamodb", region_name=region)
    table = dynamodb.Table(table_name)

    results = []
    total_written = 0
    total_skipped = 0
    total_failures = 0

    for startdate, enddate in windows:
        summary = ingest_date_range(
            table=table,
            device_ids=device_ids,
            startdate=startdate,
            enddate=enddate,
            api_base_url=api_base_url,
            api_key=api_key,
            max_workers=max_workers,
            incremental=incremental,
        )
        results.append(summary)
        total_written += summary["records_written"]
        total_skipped += summary["records_skipped_existing"]
        total_failures += len(summary["failed_devices"])

    response = {
        "table_name": table_name,
        "region": region,
        "incremental": incremental,
        "total_records_written": total_written,
        "total_records_skipped_existing": total_skipped,
        "total_failed_device_calls": total_failures,
        "windows": results,
    }
    logger.info("Ingestion run summary: %s", json.dumps(response))

    if total_failures == len(device_ids) * len(windows) and total_failures > 0:
        raise RuntimeError(f"All device fetches failed: {json.dumps(response)}")

    return response
