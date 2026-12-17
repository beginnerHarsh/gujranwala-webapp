"""Deploy the read-only Haryana Sensors HTTP API (Lambda + API Gateway v2) in ap-south-1."""

from __future__ import annotations

import io
import json
import os
import time
import zipfile

from botocore.exceptions import ClientError

from backfill import DEFAULT_KEYS_CSV, load_boto3_session
from lambda_ingest.handler import DEFAULT_DEVICE_IDS, DEFAULT_REGION, DEFAULT_TABLE_NAME

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
API_HANDLER_PATH = os.path.join(BASE_DIR, "lambda_api", "handler.py")

API_ROLE_NAME = "HaryanaSensorsApiRole"
API_FUNCTION_NAME = "HaryanaSensorsReadApi"
HTTP_API_NAME = "HaryanaSensorsPublicApi"


def ensure_api_iam_role(session, table_arn: str) -> str:
    """Create or update least-privilege read-only IAM role for the API Lambda."""
    iam = session.client("iam")
    trust_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"Service": "lambda.amazonaws.com"},
                "Action": "sts:AssumeRole",
            }
        ],
    }

    created = False
    try:
        role_arn = iam.get_role(RoleName=API_ROLE_NAME)["Role"]["Arn"]
        print(f"[IAM] Role '{API_ROLE_NAME}' already exists.")
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "NoSuchEntity":
            raise
        role_arn = iam.create_role(
            RoleName=API_ROLE_NAME,
            AssumeRolePolicyDocument=json.dumps(trust_policy),
            Description="Read-only DynamoDB Query role for HaryanaSensorsReadApi",
        )["Role"]["Arn"]
        created = True
        print(f"[IAM] Created role '{API_ROLE_NAME}'.")

    iam.attach_role_policy(
        RoleName=API_ROLE_NAME,
        PolicyArn="arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole",
    )

    read_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": ["dynamodb:Query"],
                "Resource": [table_arn, f"{table_arn}/index/*"],
            }
        ],
    }
    iam.put_role_policy(
        RoleName=API_ROLE_NAME,
        PolicyName="DynamoDBReadOnlyHaryanaSensors",
        PolicyDocument=json.dumps(read_policy),
    )

    if created:
        print("[IAM] Waiting 10s for IAM role propagation...")
        time.sleep(10)

    return role_arn


def build_api_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(API_HANDLER_PATH, arcname="handler.py")
    return buf.getvalue()


def ensure_api_lambda(session, role_arn: str) -> str:
    """Create or update HaryanaSensorsReadApi Lambda."""
    lam = session.client("lambda")
    zip_bytes = build_api_zip()
    env_vars = {
        "TABLE_NAME": DEFAULT_TABLE_NAME,
        "DEVICE_IDS": ",".join(DEFAULT_DEVICE_IDS),
        "CACHE_TTL_SECONDS": "60",
    }

    try:
        lam.get_function(FunctionName=API_FUNCTION_NAME)
        print(f"[Lambda] Updating '{API_FUNCTION_NAME}'...")
        lam.update_function_code(FunctionName=API_FUNCTION_NAME, ZipFile=zip_bytes)
        lam.get_waiter("function_updated_v2").wait(FunctionName=API_FUNCTION_NAME)
        resp = lam.update_function_configuration(
            FunctionName=API_FUNCTION_NAME,
            Role=role_arn,
            Handler="handler.lambda_handler",
            Runtime="python3.12",
            Timeout=30,
            MemorySize=256,
            Environment={"Variables": env_vars},
        )
        lam.get_waiter("function_updated_v2").wait(FunctionName=API_FUNCTION_NAME)
        return resp["FunctionArn"]
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ResourceNotFoundException":
            raise

    print(f"[Lambda] Creating '{API_FUNCTION_NAME}'...")
    resp = lam.create_function(
        FunctionName=API_FUNCTION_NAME,
        Runtime="python3.12",
        Role=role_arn,
        Handler="handler.lambda_handler",
        Code={"ZipFile": zip_bytes},
        Description="Read-only HTTP API for Haryana Weather Map web app",
        Timeout=30,
        MemorySize=256,
        Environment={"Variables": env_vars},
    )
    lam.get_waiter("function_active_v2").wait(FunctionName=API_FUNCTION_NAME)
    return resp["FunctionArn"]


def ensure_http_api(session, account_id: str, lambda_arn: str) -> str:
    """Create or update API Gateway HTTP API (v2) with CORS, throttling, and routes."""
    apigw = session.client("apigatewayv2")
    lam = session.client("lambda")

    apis = apigw.get_apis().get("Items", [])
    existing = next((a for a in apis if a["Name"] == HTTP_API_NAME), None)

    cors_cfg = {
        "AllowOrigins": ["*"],
        "AllowMethods": ["GET", "OPTIONS"],
        "AllowHeaders": ["Content-Type"],
        "MaxAge": 3600,
    }

    if existing:
        api_id = existing["ApiId"]
        api_endpoint = existing["ApiEndpoint"]
        apigw.update_api(ApiId=api_id, CorsConfiguration=cors_cfg)
        print(f"[API Gateway] Updating existing HTTP API '{HTTP_API_NAME}' ({api_id})...")
    else:
        resp = apigw.create_api(
            Name=HTTP_API_NAME,
            ProtocolType="HTTP",
            CorsConfiguration=cors_cfg,
            Description="Public read-only API for Haryana Weather Map & Station Explorer",
        )
        api_id = resp["ApiId"]
        api_endpoint = resp["ApiEndpoint"]
        print(f"[API Gateway] Created HTTP API '{HTTP_API_NAME}' ({api_id}).")

    # Integration
    integrations = apigw.get_integrations(ApiId=api_id).get("Items", [])
    if integrations:
        integration_id = integrations[0]["IntegrationId"]
        apigw.update_integration(
            ApiId=api_id,
            IntegrationId=integration_id,
            IntegrationType="AWS_PROXY",
            IntegrationUri=lambda_arn,
            PayloadFormatVersion="2.0",
        )
    else:
        integration_id = apigw.create_integration(
            ApiId=api_id,
            IntegrationType="AWS_PROXY",
            IntegrationUri=lambda_arn,
            PayloadFormatVersion="2.0",
        )["IntegrationId"]

    # Routes
    existing_routes = {r["RouteKey"]: r["RouteId"] for r in apigw.get_routes(ApiId=api_id).get("Items", [])}
    target = f"integrations/{integration_id}"
    for route_key in [
        "GET /health",
        "GET /stations/latest",
        "GET /stations/{deviceId}/readings",
    ]:
        if route_key not in existing_routes:
            apigw.create_route(ApiId=api_id, RouteKey=route_key, Target=target)
        else:
            apigw.update_route(ApiId=api_id, RouteId=existing_routes[route_key], Target=target)

    # $default stage with auto-deploy and throttling
    stage_cfg = {
        "ApiId": api_id,
        "StageName": "$default",
        "AutoDeploy": True,
        "DefaultRouteSettings": {
            "ThrottlingBurstLimit": 50,
            "ThrottlingRateLimit": 25.0,
        },
    }
    try:
        apigw.get_stage(ApiId=api_id, StageName="$default")
        apigw.update_stage(**stage_cfg)
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "NotFoundException":
            raise
        apigw.create_stage(**stage_cfg)

    # Lambda invoke permission for API Gateway
    source_arn = f"arn:aws:execute-api:{DEFAULT_REGION}:{account_id}:{api_id}/*/*"
    try:
        lam.add_permission(
            FunctionName=API_FUNCTION_NAME,
            StatementId="AllowHttpApiInvokeHaryanaRead",
            Action="lambda:InvokeFunction",
            Principal="apigateway.amazonaws.com",
            SourceArn=source_arn,
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ResourceConflictException":
            raise

    return api_endpoint


def main() -> int:
    session = load_boto3_session(DEFAULT_KEYS_CSV, DEFAULT_REGION)
    account_id = session.client("sts").get_caller_identity()["Account"]
    table_arn = session.client("dynamodb").describe_table(TableName=DEFAULT_TABLE_NAME)["Table"]["TableArn"]

    role_arn = ensure_api_iam_role(session, table_arn)
    lambda_arn = ensure_api_lambda(session, role_arn)
    api_endpoint = ensure_http_api(session, account_id, lambda_arn)

    print("\nRead API Deployment Summary:")
    print(f"  Region       : {DEFAULT_REGION}")
    print(f"  Lambda ARN   : {lambda_arn}")
    print(f"  API Endpoint : {api_endpoint}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
