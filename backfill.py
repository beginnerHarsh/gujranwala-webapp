"""Local historical backfill script for Haryana Sensors -> DynamoDB (ap-south-1)."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta
import os
import sys

import boto3

from lambda_ingest.handler import (
    DEFAULT_API_BASE_URL,
    DEFAULT_API_KEY,
    DEFAULT_DEVICE_IDS,
    DEFAULT_REGION,
    DEFAULT_TABLE_NAME,
    format_api_date,
    ingest_date_range,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_KEYS_CSV = os.path.join(BASE_DIR, "Gujranwala_accessKeys.csv")


def load_boto3_session(keys_csv: str, region: str) -> boto3.Session:
    """Create a boto3 Session from Gujranwala_accessKeys.csv or default credential chain."""
    if os.path.exists(keys_csv):
        with open(keys_csv, "r", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        if rows:
            return boto3.Session(
                aws_access_key_id=rows[0]["Access key ID"].strip(),
                aws_secret_access_key=rows[0]["Secret access key"].strip(),
                region_name=region,
            )
    return boto3.Session(region_name=region)


def parse_dd_mm_yyyy(value: str) -> datetime:
    """Parse D-M-YYYY or DD-MM-YYYY date string."""
    return datetime.strptime(value.strip(), "%d-%m-%Y")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Backfill historical Haryana sensor CSV data day-by-day into DynamoDB."
    )
    parser.add_argument("--startdate", required=True, help="Start date in DD-MM-YYYY (e.g., 1-12-2026)")
    parser.add_argument("--enddate", required=True, help="End date in DD-MM-YYYY (e.g., 5-12-2026)")
    parser.add_argument(
        "--devices",
        default="",
        help="Optional comma-separated device IDs (default: all 35 Haryana sensors)",
    )
    parser.add_argument("--table", default=DEFAULT_TABLE_NAME, help="Target DynamoDB table name")
    parser.add_argument("--region", default=DEFAULT_REGION, help="AWS region (default: ap-south-1)")
    parser.add_argument("--workers", type=int, default=5, help="Concurrent API workers (default: 5)")
    parser.add_argument("--keys-csv", default=DEFAULT_KEYS_CSV, help="Path to AWS accessKeys CSV")
    parser.add_argument("--force", action="store_true", help="Overwrite existing rows instead of incremental sync")
    args = parser.parse_args()

    start_dt = parse_dd_mm_yyyy(args.startdate)
    end_dt = parse_dd_mm_yyyy(args.enddate)
    if end_dt < start_dt:
        print("Error: --enddate cannot be earlier than --startdate", file=sys.stderr)
        return 1

    device_ids = (
        [d.strip() for d in args.devices.split(",") if d.strip()]
        if args.devices.strip()
        else list(DEFAULT_DEVICE_IDS)
    )

    session = load_boto3_session(args.keys_csv, args.region)
    table = session.resource("dynamodb").Table(args.table)

    total_written = 0
    current = start_dt
    while current <= end_dt:
        date_str = format_api_date(current)
        summary = ingest_date_range(
            table=table,
            device_ids=device_ids,
            startdate=date_str,
            enddate=date_str,
            api_base_url=DEFAULT_API_BASE_URL,
            api_key=DEFAULT_API_KEY,
            max_workers=args.workers,
            incremental=not args.force,
        )
        total_written += summary["records_written"]
        print(
            f"[{date_str}] written={summary['records_written']} "
            f"skipped={summary['records_skipped_existing']} "
            f"no_data={len(summary['no_data_devices'])} "
            f"failed={len(summary['failed_devices'])}"
        )
        if summary["failed_devices"]:
            print(f"  Failures: {summary['failed_devices']}")
        current += timedelta(days=1)

    print(f"Backfill complete. Total records written: {total_written}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
