# Urbanism Bucuresti

Serverless monitoring and AI-enriched email alert pipeline for public urbanism portals in Bucharest, Romania (PMB / CGMB and Sectors 1-4), built on AWS SAM, Python 3.12, Amazon DynamoDB, Amazon Bedrock, and Amazon SES.

## What It Does

Municipal urbanism notices in Bucharest (PUD/PUZ public consultations, building permit lists, and CGMB resolutions) are scattered across separate websites with inconsistent HTML structures and short 15-day public consultation windows.

This service automatically:

1. Scrapes **7 public feeds across 5 Bucharest municipal sources** twice a day (`08:30` and `16:30` `Europe/Bucharest`).
2. Detects newly published items against state stored in **Amazon DynamoDB** (with automatic first-run baselining to prevent historical email floods).
3. Normalizes and summarizes new items using **Amazon Bedrock Converse API** (`amazon.ergo-1.0`) into structured fields (address, project type, height regime, function, consultation deadline, summary, tags).
4. Matches new projects against each subscriber's filters (sectors, project types, keywords) and sends **one clean HTML digest email per subscriber** via **Amazon SES v2**.

## Documentation

Full English documentation lives in [`docs/`](docs/README.md):

- [`docs/concept.md`](docs/concept.md) - Product concept, target audience, monitored sources, and MVP scope.
- [`docs/architecture.md`](docs/architecture.md) - AWS serverless architecture, DynamoDB schema, IAM security boundaries, and cost estimates.
- [`docs/flows.md`](docs/flows.md) - Core runtime flows (scheduled collection, baselining, Bedrock enrichment, preview mode, notification delivery, and error handling).

## Repository Layout

```text
urbanism-bucuresti/
├── infra/
│   ├── backend/
│   │   ├── template.yaml         # AWS SAM backend stack (urbanism-bucuresti)
│   │   └── samconfig.toml        # Backend SAM deploy defaults (eu-central-1)
│   └── frontend/
│       ├── template.yaml         # CloudFormation frontend stack (alerteutile-frontend)
│       └── samconfig.toml        # Frontend deploy defaults (eu-central-1)
├── frontend/                     # Static site assets synced to S3 (alerteutile.ro)
├── pyproject.toml                # Local dev & test configuration
├── docs/                         # English documentation
│   ├── README.md
│   ├── concept.md
│   ├── architecture.md
│   └── flows.md
├── src/
│   ├── requirements.txt          # Lambda runtime dependencies
│   ├── shared/                   # Config, dataclasses, DynamoDB repositories
│   ├── collector/                # Scrapers, Bedrock enricher, Collector Lambda
│   └── notifier/                 # HTML/text email renderer, Notifier Lambda
├── scripts/
│   ├── run_local_collect.py      # Local live scraper test + HTML digest preview
│   └── manage_subscribers.py     # CLI helper for SubscribersTable
└── tests/                        # Unit tests (pytest)
```

## Quick Start

### 1. Local Setup & Verification

```bash
uv venv .venv
uv pip install --python .venv/bin/python -e ".[dev]"

# Run unit tests
.venv/bin/pytest -v

# Scrape live municipal sources locally and render preview_digest.html
.venv/bin/python scripts/run_local_collect.py
```

### 2. Build & Deploy to AWS (`eu-central-1`)

**Backend (`urbanism-bucuresti`):**
```bash
cd infra/backend
sam validate
sam build
sam deploy --parameter-overrides \
  SenderEmail=alerte@danmarincu.com \
  DefaultRecipientEmail=you@danmarincu.com
```

**Frontend (`alerteutile-frontend`):**
```bash
cd infra/frontend
sam validate
sam deploy
```

### 3. Baseline & End-to-End Preview Test

Seed DynamoDB with current items (no emails sent, no Bedrock calls):

```bash
COLLECTOR_FN=$(aws cloudformation describe-stacks \
  --region eu-central-1 \
  --stack-name urbanism-bucuresti \
  --query "Stacks[0].Outputs[?OutputKey=='CollectorFunctionName'].OutputValue" \
  --output text)

aws lambda invoke \
  --region eu-central-1 \
  --function-name "$COLLECTOR_FN" \
  --payload '{"mode":"baseline"}' \
  --cli-binary-format raw-in-base64-out \
  /tmp/baseline_out.json && cat /tmp/baseline_out.json
```

Run a live Bedrock + SES HTML digest preview on 5 recent items:

```bash
aws lambda invoke \
  --region eu-central-1 \
  --function-name "$COLLECTOR_FN" \
  --payload '{"mode":"preview","limit":5}' \
  --cli-binary-format raw-in-base64-out \
  /tmp/preview_out.json && cat /tmp/preview_out.json
```

### 4. Manage Subscribers

```bash
SUBSCRIBERS_TABLE=$(aws cloudformation describe-stacks \
  --region eu-central-1 \
  --stack-name urbanism-bucuresti \
  --query "Stacks[0].Outputs[?OutputKey=='SubscribersTableName'].OutputValue" \
  --output text)

.venv/bin/python scripts/manage_subscribers.py \
  --table "$SUBSCRIBERS_TABLE" \
  add \
  --email client@danmarincu.com \
  --name "Architecture Studio" \
  --sectors "Sector 1" "Sector 2" "PMB" \
  --types PUD PUZ
```
