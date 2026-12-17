# Haryana Sensors -> AWS DynamoDB Ingestion Pipeline

Automated serverless pipeline that pulls raw CSV sensor readings (`mode=download`) from the Haryana Sensors API and stores them in Amazon DynamoDB (`Lenovo_AWS_Haryana_Data`, `ap-south-1`).

## Architecture

- **Source API**: `https://gtk47vexob.execute-api.us-east-1.amazonaws.com/annam0426data` (`mode=download`, 35 sensors)
- **Trigger**: Amazon EventBridge Rule `HaryanaSensorsEvery15Min` (`rate(15 minutes)`)
- **Compute**: AWS Lambda `HaryanaSensorsIngest` (`python3.12`, 256 MB, 120s timeout)
- **Storage**: Amazon DynamoDB table `Lenovo_AWS_Haryana_Data` (`ap-south-1`, `PAY_PER_REQUEST`)
  - **Partition Key**: `DeviceId` (`S`)
  - **Sort Key**: `TimeStamp` (`S`, e.g., `2026-12-05 00:00:21`)
  - **GSI**: `RecordDate-TimeStamp-index` (`RecordDate` `S` PK, `TimeStamp` `S` SK)

## Files

- `lambda_ingest/handler.py`: AWS Lambda handler and core CSV fetch/parse/DynamoDB batch writer.
- `deploy.py`: Idempotent script to create/update the DynamoDB table, IAM role, Lambda function, and EventBridge rule.
- `backfill.py`: Local CLI tool to backfill historical dates day-by-day.
- `setup_cross_account.py`: Configures cross-account `PutItem`/`BatchWriteItem` access for an external AWS role.

## Usage

### Deploy / Update Infrastructure
```powershell
python deploy.py
```

### Backfill Historical Dates
```powershell
python backfill.py --startdate 1-12-2026 --enddate 5-12-2026
```

To test a single device first:
```powershell
python backfill.py --startdate 5-12-2026 --enddate 5-12-2026 --devices 589
```

### Cross-Account Push Setup (`CloudSense-role-z2uk9ja3`)
```powershell
python setup_cross_account.py --principal-arn arn:aws:iam::975048338421:role/service-role/CloudSense-role-z2uk9ja3
```
This configures:
- **DynamoDB Resource Policy** on `arn:aws:dynamodb:ap-south-1:946498166697:table/Lenovo_AWS_Haryana_Data` allowing `PutItem` and `BatchWriteItem`
- **IAM Role** `arn:aws:iam::946498166697:role/HaryanaCrossAccountDynamoWriter` assumable by `arn:aws:iam::975048338421:role/service-role/CloudSense-role-z2uk9ja3`

## Security Note

Do not commit `Gujranwala_accessKeys.csv` or `Gujranwala_credentials.csv` to version control.
