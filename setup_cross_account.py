"""Configure least-privilege cross-account DynamoDB PutItem access on Lenovo_AWS_Haryana_Data."""

from __future__ import annotations

import argparse
import json

from botocore.exceptions import ClientError

from backfill import DEFAULT_KEYS_CSV, load_boto3_session
from lambda_ingest.handler import DEFAULT_REGION, DEFAULT_TABLE_NAME

DEFAULT_EXTERNAL_ROLE_ARN = "arn:aws:iam::975048338421:role/service-role/CloudSense-role-z2uk9ja3"
CROSS_ACCOUNT_ROLE_NAME = "HaryanaCrossAccountDynamoWriter"


def ensure_cross_account_iam_role(session, table_arn: str, external_role_arn: str) -> str:
    """Create or update an IAM role assumable only by external_role_arn for DynamoDB writes."""
    iam = session.client("iam")
    trust_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Sid": "AllowCloudSenseRoleAssume",
                "Effect": "Allow",
                "Principal": {"AWS": external_role_arn},
                "Action": "sts:AssumeRole",
            }
        ],
    }

    try:
        role_arn = iam.get_role(RoleName=CROSS_ACCOUNT_ROLE_NAME)["Role"]["Arn"]
        iam.update_assume_role_policy(
            RoleName=CROSS_ACCOUNT_ROLE_NAME,
            PolicyDocument=json.dumps(trust_policy),
        )
        print(f"[IAM] Updated trust policy on '{CROSS_ACCOUNT_ROLE_NAME}'.")
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "NoSuchEntity":
            raise
        role_arn = iam.create_role(
            RoleName=CROSS_ACCOUNT_ROLE_NAME,
            AssumeRolePolicyDocument=json.dumps(trust_policy),
            Description=f"Cross-account DynamoDB PutItem role for {external_role_arn}",
        )["Role"]["Arn"]
        print(f"[IAM] Created role '{CROSS_ACCOUNT_ROLE_NAME}'.")

    write_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Sid": "AllowPutItemOnly",
                "Effect": "Allow",
                "Action": [
                    "dynamodb:PutItem",
                    "dynamodb:BatchWriteItem",
                ],
                "Resource": table_arn,
            }
        ],
    }
    iam.put_role_policy(
        RoleName=CROSS_ACCOUNT_ROLE_NAME,
        PolicyName="AllowDynamoDBPutItemOnly",
        PolicyDocument=json.dumps(write_policy),
    )
    print(f"[IAM] Attached PutItem/BatchWriteItem policy for {table_arn}.")
    return role_arn


def ensure_table_resource_policy(session, table_arn: str, external_role_arn: str) -> None:
    """Attach a DynamoDB resource-based policy allowing external_role_arn direct PutItem."""
    ddb = session.client("dynamodb")
    policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Sid": "AllowCloudSenseDirectPutItem",
                "Effect": "Allow",
                "Principal": {"AWS": external_role_arn},
                "Action": [
                    "dynamodb:PutItem",
                    "dynamodb:BatchWriteItem",
                ],
                "Resource": table_arn,
            }
        ],
    }
    ddb.put_resource_policy(
        ResourceArn=table_arn,
        Policy=json.dumps(policy),
    )
    print(f"[DynamoDB] Attached resource-based policy on '{DEFAULT_TABLE_NAME}'.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Grant cross-account PutItem/BatchWriteItem access on Lenovo_AWS_Haryana_Data."
    )
    parser.add_argument(
        "--principal-arn",
        default=DEFAULT_EXTERNAL_ROLE_ARN,
        help="External IAM Role ARN to allow",
    )
    args = parser.parse_args()

    session = load_boto3_session(DEFAULT_KEYS_CSV, DEFAULT_REGION)
    ddb = session.client("dynamodb")
    table_arn = ddb.describe_table(TableName=DEFAULT_TABLE_NAME)["Table"]["TableArn"]

    role_arn = ensure_cross_account_iam_role(session, table_arn, args.principal_arn)
    ensure_table_resource_policy(session, table_arn, args.principal_arn)

    print("\nCross-Account Setup Complete:")
    print(f"  Table Name          : {DEFAULT_TABLE_NAME}")
    print(f"  Table ARN           : {table_arn}")
    print(f"  Region              : {DEFAULT_REGION}")
    print(f"  Allowed Principal   : {args.principal_arn}")
    print(f"  Cross-Account Role  : {role_arn}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
