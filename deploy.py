"""Idempotent AWS deployment script for Haryana Sensors -> DynamoDB (ap-south-1)."""

from __future__ import annotations

import io
import json
import os
import time
import zipfile

from botocore.exceptions import ClientError

from backfill import DEFAULT_KEYS_CSV, load_boto3_session
from lambda_ingest.handler import (
    DEFAULT_API_BASE_URL,
    DEFAULT_API_KEY,
    DEFAULT_DEVICE_IDS,
    DEFAULT_REGION,
    DEFAULT_TABLE_NAME,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
HANDLER_PATH = os.path.join(BASE_DIR, "lambda_ingest", "handler.py")

ROLE_NAME = "HaryanaSensorsIngestRole"
FUNCTION_NAME = "HaryanaSensorsIngest"
RULE_NAME = "HaryanaSensorsEvery15Min"
SCHEDULE_EXPRESSION = "rate(15 minutes)"


def ensure_dynamodb_table(session) -> str:
    """Create Lenovo_AWS_Haryana_Data in ap-south-1 if it does not exist."""
    ddb = session.client("dynamodb")
    try:
        desc = ddb.describe_table(TableName=DEFAULT_TABLE_NAME)["Table"]
        print(f"[DynamoDB] Table '{DEFAULT_TABLE_NAME}' already exists (status={desc['TableStatus']}).")
        return desc["TableArn"]
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ResourceNotFoundException":
            raise

    print(f"[DynamoDB] Creating table '{DEFAULT_TABLE_NAME}' in {DEFAULT_REGION}...")
    resp = ddb.create_table(
        TableName=DEFAULT_TABLE_NAME,
        AttributeDefinitions=[
            {"AttributeName": "DeviceId", "AttributeType": "S"},
            {"AttributeName": "TimeStamp", "AttributeType": "S"},
            {"AttributeName": "RecordDate", "AttributeType": "S"},
        ],
        KeySchema=[
            {"AttributeName": "DeviceId", "KeyType": "HASH"},
            {"AttributeName": "TimeStamp", "KeyType": "RANGE"},
        ],
        GlobalSecondaryIndexes=[
            {
                "IndexName": "RecordDate-TimeStamp-index",
                "KeySchema": [
                    {"AttributeName": "RecordDate", "KeyType": "HASH"},
                    {"AttributeName": "TimeStamp", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            }
        ],
        BillingMode="PAY_PER_REQUEST",
    )
    ddb.get_waiter("table_exists").wait(TableName=DEFAULT_TABLE_NAME)
    print(f"[DynamoDB] Table '{DEFAULT_TABLE_NAME}' is ACTIVE.")
    return resp["TableDescription"]["TableArn"]


def ensure_iam_role(session, table_arn: str) -> str:
    """Create or update the Lambda execution role with least-privilege DynamoDB access."""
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
        role_arn = iam.get_role(RoleName=ROLE_NAME)["Role"]["Arn"]
        print(f"[IAM] Role '{ROLE_NAME}' already exists.")
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "NoSuchEntity":
            raise
        print(f"[IAM] Creating role '{ROLE_NAME}'...")
        role_arn = iam.create_role(
            RoleName=ROLE_NAME,
            AssumeRolePolicyDocument=json.dumps(trust_policy),
            Description="Execution role for HaryanaSensorsIngest Lambda",
        )["Role"]["Arn"]
        created = True

    iam.attach_role_policy(
        RoleName=ROLE_NAME,
        PolicyArn="arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole",
    )

    inline_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": [
                    "dynamodb:BatchWriteItem",
                    "dynamodb:PutItem",
                    "dynamodb:UpdateItem",
                    "dynamodb:DescribeTable",
                    "dynamodb:Query",
                ],
                "Resource": [table_arn, f"{table_arn}/index/*"],
            }
        ],
    }
    iam.put_role_policy(
        RoleName=ROLE_NAME,
        PolicyName="DynamoDBWriteHaryanaSensors",
        PolicyDocument=json.dumps(inline_policy),
    )

    if created:
        print("[IAM] Waiting 10s for IAM role propagation...")
        time.sleep(10)

    return role_arn


def build_lambda_zip() -> bytes:
    """Package lambda_ingest/handler.py into an in-memory zip archive."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(HANDLER_PATH, arcname="handler.py")
    return buf.getvalue()


def ensure_lambda_function(session, role_arn: str) -> str:
    """Create or update the HaryanaSensorsIngest Lambda function."""
    lam = session.client("lambda")
    zip_bytes = build_lambda_zip()

    api_key = DEFAULT_API_KEY
    existing_cfg = None
    try:
        existing_cfg = lam.get_function_configuration(FunctionName=FUNCTION_NAME)
        if not api_key:
            api_key = (existing_cfg.get("Environment") or {}).get("Variables", {}).get("API_KEY", "")
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ResourceNotFoundException":
            raise

    if not api_key:
        raise RuntimeError("API_KEY is not set. Set HARYANA_API_KEY environment variable before deploying.")

    env_vars = {
        "TABLE_NAME": DEFAULT_TABLE_NAME,
        "API_BASE_URL": DEFAULT_API_BASE_URL,
        "API_KEY": api_key,
        "DEVICE_IDS": ",".join(DEFAULT_DEVICE_IDS),
        "MAX_WORKERS": "5",
    }

    if existing_cfg is not None:
        print(f"[Lambda] Updating code & config for '{FUNCTION_NAME}'...")
        lam.update_function_code(FunctionName=FUNCTION_NAME, ZipFile=zip_bytes)
        lam.get_waiter("function_updated_v2").wait(FunctionName=FUNCTION_NAME)
        resp = lam.update_function_configuration(
            FunctionName=FUNCTION_NAME,
            Role=role_arn,
            Handler="handler.lambda_handler",
            Runtime="python3.12",
            Timeout=120,
            MemorySize=256,
            Environment={"Variables": env_vars},
        )
        lam.get_waiter("function_updated_v2").wait(FunctionName=FUNCTION_NAME)
        return resp["FunctionArn"]

    print(f"[Lambda] Creating function '{FUNCTION_NAME}'...")
    resp = lam.create_function(
        FunctionName=FUNCTION_NAME,
        Runtime="python3.12",
        Role=role_arn,
        Handler="handler.lambda_handler",
        Code={"ZipFile": zip_bytes},
        Description="Fetches Haryana sensors raw CSV data and writes to DynamoDB",
        Timeout=120,
        MemorySize=256,
        Environment={"Variables": env_vars},
    )
    lam.get_waiter("function_active_v2").wait(FunctionName=FUNCTION_NAME)
    print(f"[Lambda] Function '{FUNCTION_NAME}' is ACTIVE.")
    return resp["FunctionArn"]


def ensure_eventbridge_rule(session, lambda_arn: str) -> str:
    """Create or update the EventBridge scheduled rule triggering the Lambda."""
    events = session.client("events")
    lam = session.client("lambda")

    rule_arn = events.put_rule(
        Name=RULE_NAME,
        ScheduleExpression=SCHEDULE_EXPRESSION,
        State="ENABLED",
        Description="Periodic sync of Haryana sensors CSV data into DynamoDB",
    )["RuleArn"]

    try:
        lam.add_permission(
            FunctionName=FUNCTION_NAME,
            StatementId="AllowEventBridgeHaryanaSensors",
            Action="lambda:InvokeFunction",
            Principal="events.amazonaws.com",
            SourceArn=rule_arn,
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ResourceConflictException":
            raise

    events.put_targets(
        Rule=RULE_NAME,
        Targets=[{"Id": "HaryanaSensorsLambdaTarget", "Arn": lambda_arn}],
    )
    print(f"[EventBridge] Rule '{RULE_NAME}' enabled ({SCHEDULE_EXPRESSION}) -> {FUNCTION_NAME}.")
    return rule_arn


def main() -> int:
    session = load_boto3_session(DEFAULT_KEYS_CSV, DEFAULT_REGION)
    table_arn = ensure_dynamodb_table(session)
    role_arn = ensure_iam_role(session, table_arn)
    lambda_arn = ensure_lambda_function(session, role_arn)
    rule_arn = ensure_eventbridge_rule(session, lambda_arn)
    print("\nDeployment Summary:")
    print(f"  Region      : {DEFAULT_REGION}")
    print(f"  Table ARN   : {table_arn}")
    print(f"  Role ARN    : {role_arn}")
    print(f"  Lambda ARN  : {lambda_arn}")
    print(f"  Rule ARN    : {rule_arn}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
