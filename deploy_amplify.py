"""Deploy built web/dist/ static bundle to AWS Amplify Hosting (ap-south-1)."""

from __future__ import annotations

import io
import os
import time
import urllib.request
import zipfile

from backfill import DEFAULT_KEYS_CSV, load_boto3_session
from lambda_ingest.handler import DEFAULT_REGION

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DIST_DIR = os.path.join(BASE_DIR, "web", "dist")
AMPLIFY_APP_NAME = "HaryanaWeatherMap"
BRANCH_NAME = "main"


def zip_dist_directory(dist_dir: str) -> bytes:
    """Create an in-memory zip of web/dist/ contents with relative root paths."""
    if not os.path.isdir(dist_dir) or not os.path.exists(os.path.join(dist_dir, "index.html")):
        raise FileNotFoundError(f"Built web bundle not found in {dist_dir}. Run 'npm run build' first.")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for root, _, files in os.walk(dist_dir):
            for fname in files:
                full_path = os.path.join(root, fname)
                rel_path = os.path.relpath(full_path, dist_dir).replace("\\", "/")
                zf.write(full_path, arcname=rel_path)
    return buf.getvalue()


def ensure_amplify_app(amplify) -> tuple[str, str]:
    """Get or create the Amplify app and production branch."""
    apps = amplify.list_apps().get("apps", [])
    app = next((a for a in apps if a["name"] == AMPLIFY_APP_NAME), None)

    custom_rules = [
        {"source": "/<*>", "target": "/index.html", "status": "404-200"},
    ]

    if app:
        app_id = app["appId"]
        default_domain = app["defaultDomain"]
        amplify.update_app(appId=app_id, customRules=custom_rules)
        print(f"[Amplify] Found existing app '{AMPLIFY_APP_NAME}' ({app_id}).")
    else:
        resp = amplify.create_app(
            name=AMPLIFY_APP_NAME,
            platform="WEB",
            description="Live Haryana Weather Map & Station Explorer",
            customRules=custom_rules,
        )["app"]
        app_id = resp["appId"]
        default_domain = resp["defaultDomain"]
        print(f"[Amplify] Created app '{AMPLIFY_APP_NAME}' ({app_id}).")

    branches = amplify.list_branches(appId=app_id).get("branches", [])
    if not any(b["branchName"] == BRANCH_NAME for b in branches):
        amplify.create_branch(
            appId=app_id,
            branchName=BRANCH_NAME,
            stage="PRODUCTION",
        )
        print(f"[Amplify] Created branch '{BRANCH_NAME}'.")

    return app_id, default_domain


def deploy_bundle(amplify, app_id: str, zip_bytes: bytes) -> str:
    """Upload zip bundle and trigger Amplify manual deployment."""
    dep = amplify.create_deployment(appId=app_id, branchName=BRANCH_NAME)
    job_id = dep["jobId"]
    upload_url = dep["zipUploadUrl"]

    req = urllib.request.Request(upload_url, data=zip_bytes, method="PUT")
    with urllib.request.urlopen(req, timeout=60) as resp:
        if resp.status not in (200, 201, 204):
            raise RuntimeError(f"Zip upload failed with status {resp.status}")

    amplify.start_deployment(appId=app_id, branchName=BRANCH_NAME, jobId=job_id)
    print(f"[Amplify] Started deployment job {job_id}...")

    for _ in range(40):
        job = amplify.get_job(appId=app_id, branchName=BRANCH_NAME, jobId=job_id)["job"]
        status = job["summary"]["status"]
        if status == "SUCCEED":
            print("[Amplify] Deployment SUCCEEDED.")
            return job_id
        if status in ("FAILED", "CANCELLED"):
            raise RuntimeError(f"Amplify deployment {status}: {job['summary']}")
        time.sleep(3)

    raise TimeoutError(f"Amplify deployment job {job_id} did not finish in time.")


def main() -> int:
    zip_bytes = zip_dist_directory(DIST_DIR)
    print(f"[Build] Zipped web/dist ({len(zip_bytes)} bytes).")

    session = load_boto3_session(DEFAULT_KEYS_CSV, DEFAULT_REGION)
    amplify = session.client("amplify")
    app_id, default_domain = ensure_amplify_app(amplify)
    deploy_bundle(amplify, app_id, zip_bytes)

    live_url = f"https://{BRANCH_NAME}.{default_domain}"
    print("\nAmplify Deployment Summary:")
    print(f"  Region   : {DEFAULT_REGION}")
    print(f"  App ID   : {app_id}")
    print(f"  Live URL : {live_url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
