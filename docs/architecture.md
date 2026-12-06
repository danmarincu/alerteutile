# Architecture

## Overview

**Urbanism Bucuresti** is a 100% serverless, event-driven application deployed in `eu-central-1` (Frankfurt) via **AWS SAM** (`infra/backend/template.yaml`). It uses **AWS Lambda Event Functions (On-Demand)** on Python 3.14 (`arm64`), **Amazon EventBridge Scheduler**, **Amazon DynamoDB**, **Amazon Bedrock (Converse API)**, **Amazon SES v2**. The backend template also defines **Amazon Cognito** (user pool only) and an **API Gateway HTTP API** at `https://api.alerteutile.ro`; that change is not live until `sam deploy`. Static web hosting for `alerteutile.ro` is managed in a dedicated CloudFormation stack (`infra/frontend/template.yaml` → `alerteutile-frontend`). The API is a separate hostname, not a path on the site distribution.

```mermaid
flowchart LR
    Sched["EventBridge Scheduler<br/>08:30 &amp; 16:30 Europe/Bucharest"] -->|"Invoke"| Collector["CollectorFunction<br/>Python 3.14 / arm64 / 512 MB"]
    Sched -.->|"On failure"| DLQ["SchedulerDeadLetterQueue<br/>Amazon SQS"]

    Web["5 Bucharest Municipal Portals<br/>7 HTTP/JSON Feeds"] -->|"HTTP GET"| Collector
    Collector <-->|"Read keys &amp; Save items"| ProjectsDB[("DynamoDB<br/>ProjectsTable + GSI1")]
    Collector <-->|"Converse API<br/>amazon.ergo-1.0"| Bedrock["Amazon Bedrock<br/>EU Inference Profile"]

    Collector -->|"Async Invoke - Event<br/>New project keys"| Notifier["NotifierFunction<br/>Python 3.14 / arm64 / 256 MB"]
    ProjectsDB -->|"BatchGetItem"| Notifier
    SubsDB[("DynamoDB<br/>SubscribersTable")] -->|"Scan active"| Notifier
    Notifier -->|"SendEmail HTML + Text"| SES["Amazon SES v2<br/>Verified domain"]
    SES --> Inbox["Subscriber Inbox"]
```

The signed-in read path is separate from collection:

```mermaid
flowchart LR
    Browser["SPA alerteutile.ro"] -->|"Authorization code + PKCE"| Cognito["Cognito managed login v2<br/>Google IdP"]
    Cognito -->|"ID token"| Browser
    Browser -->|"GET /alerts and PUT /subscription"| Api["HTTP API<br/>api.alerteutile.ro"]
    Api -->|"JWT authorizer"| ApiFn["ApiFunction<br/>Python 3.14 / arm64 / 256 MB"]
    ApiFn -->|"Query GSI1"| ProjectsDB
    ApiFn -->|"GetItem / PutItem own row"| SubsDB
```

## Components

### 1. EventBridge Scheduler (`CollectorSchedule`)
- **Schedule:** `cron(30 8,16 * * ? *)` in `Europe/Bucharest` timezone (configurable via `ScheduleExpression`, `ScheduleTimezone`, and `ScheduleState` parameters).
- **Flexible Time Window:** `15` minutes (`FLEXIBLE`) to smooth invocation timing.
- **Resilience:** Retries up to 2 times (`MaximumEventAgeInSeconds: 3600`) and routes exhausted failures to `SchedulerDeadLetterQueue` (SQS with SSE enabled, 14-day retention).
- **Security:** Uses a dedicated `CollectorScheduleRole` with `aws:SourceAccount` confused-deputy protection and permissions restricted to invoking `CollectorFunction` and sending to `SchedulerDeadLetterQueue`.

### 2. Collector Lambda (`CollectorFunction`)
- **Entrypoint:** `src/collector/handler.py` (`collector.handler.lambda_handler`)
- **Runtime:** Python 3.14, `arm64`, 512 MB memory, 120s timeout, X-Ray active tracing.
- **Responsibilities:**
  - Scrapes all enabled municipal feeds with per-source error isolation (`src/collector/sources.py`).
  - Handles automatic first-run baselining per source using `META#<source_id>` metadata items.
  - Compares scraped keys against existing `ProjectsTable` keys.
  - Enriches truly new items via Amazon Bedrock Converse API (`src/collector/enricher.py`), capped by `BEDROCK_MAX_ITEMS_PER_RUN` (default `25`).
  - Persists items idempotently with conditional writes (`Attr("pk").not_exists() & Attr("sk").not_exists()`).
  - Asynchronously invokes `NotifierFunction` (`InvocationType="Event"`) with the list of newly discovered `{pk, sk}` keys.

### 3. Bedrock Enricher (`src/collector/enricher.py`)
- Uses `boto3.client("bedrock-runtime")` with adaptive retries (`Config(retries={"max_attempts": 5, "mode": "adaptive"})`).
- Invokes the **Converse API** with `maxTokens: 512` set explicitly (preventing unintended token-quota over-reservation) and `temperature: 0.0`.
- Default model: `amazon.ergo-1.0` (EU geographic cross-region inference profile, keeping inference data within EU regions). Configurable via `BedrockModelId`.
- Uses forced tool calling (`record_urbanism_project`) to produce typed JSON fields (`adresa`, `tip_proiect`, `regim_inaltime`, `functiune`, `termen_observatii`, `rezumat`, `etichete`), with defensive field validation and automatic fallback to regex/scraped data if Bedrock is unavailable or throttled.

### 4. Notifier Lambda (`NotifierFunction`)
- **Entrypoint:** `src/notifier/handler.py` (`notifier.handler.lambda_handler`)
- **Runtime:** Python 3.14, `arm64`, 256 MB memory, 60s timeout, X-Ray active tracing.
- **Responsibilities:**
  - Fetches full project records from `ProjectsTable` via `BatchGetItem`.
  - Loads active subscribers from `SubscribersTable` (falling back to `DefaultRecipientEmail` if no subscribers exist yet).
  - Evaluates per-subscriber filters (sectors, project types, diacritic-insensitive keywords).
  - Renders a responsive HTML digest (`html.escape` on all dynamic fields) + plain-text fallback (`src/notifier/email_renderer.py`), grouped by sector.
  - Sends one consolidated email per matching subscriber via `boto3.client("sesv2").send_email()`.
  - Supports `SES_DRY_RUN=true` for safe testing without dispatching emails.

### 5. Amazon DynamoDB Tables

Both tables use `PAY_PER_REQUEST` billing, server-side encryption (`SSEEnabled: true`), and Point-in-Time Recovery (`PointInTimeRecoveryEnabled: true`).

#### `ProjectsTable`
- **Primary Key:** `pk` (String, HASH), `sk` (String, RANGE)
- **GSI `GSI1`:** `gsi1pk` (String, HASH), `gsi1sk` (String, RANGE), `ProjectionType: ALL`
- **Item Types:**
  1. **Project item:**
     - `pk`: `<source_id>` (e.g., `sector1_pud`, `pmb_cgmb`)
     - `sk`: `<item_key>` (20-char SHA-256 stable hash)
     - `gsi1pk`: `"PROJECT"`
     - `gsi1sk`: `<discovered_at>#<source_id>#<item_key>` (supports descending chronological queries for preview/digest workflows)
     - Attributes: `source_name`, `sector`, `title`, `address`, `description`, `project_type`, `height_regime`, `function_type`, `published_date`, `deadline_date`, `summary`, `tags`, `registration_no`, `source_url`, `documents` (list of `{label, url}`), `raw_text` (truncated to 4,000 chars), `discovered_at`, `enriched`.
  2. **Source metadata item:**
     - `pk`: `"META#<source_id>"`, `sk`: `"STATE"`
     - Attributes: `source_id`, `baselined` (bool), `last_item_count`, `last_error`, `last_checked_at`.

#### `SubscribersTable`
- **Primary Key:** `email` (String, HASH, normalized lowercase)
- **Attributes:** `name`, `active` (bool), `sectors` (list, e.g. `["ALL"]` or `["Sector 1", "PMB"]`), `project_types` (list, e.g. `["ALL"]` or `["PUD", "PUZ"]`), `keywords` (list of strings), `domain` (default `urbanism`), `city` (default `bucuresti`), `updated_at`.

### 6. Cognito and HTTP API
- **User pool only.** No identity pool. Feature plan `ESSENTIALS`. Self-service sign-up is enabled, with email verification through the Cognito default sender. Google federation still creates the user on first sign-in. The managed login page lists both Google and the Cognito sign-up form because the app client allows `COGNITO` and `Google`.
- **SPA app client:** `GenerateSecret: false`, OAuth flow `code` (PKCE), scopes `openid email profile`, token revocation on, refresh token rotation on (10s retry grace). Access and ID tokens last 60 minutes. Refresh tokens last 30 days.
- **Managed login v2** on prefix domain `alerteutile` (`https://alerteutile.auth.eu-central-1.amazoncognito.com`). A `ManagedLoginBranding` resource with `UseCognitoProvidedValues: true` is required; the console would create that style automatically, CloudFormation does not.
- **Google IdP** maps `email`, `name`, and `email_verified`. The client secret is `{{resolve:secretsmanager:alerteutile/google-oauth:SecretString:client_secret}}`. The resource is omitted until parameter `GoogleClientId` is set, so the first deploy can create the pool and print `GoogleIdpRedirectUri` before the Google client exists.
- **HTTP API** (`AWS::Serverless::HttpApi`) in front of `ApiFunction` (Event Functions, On-Demand). A Function URL was not used because the API has two routes and needs a native JWT authorizer. REST API was not used because this API does not need WAF, usage plans, or request validators; HTTP API is the lower-cost choice. Stage throttle is 10 rps, burst 20.
- **JWT authorizer:** issuer `https://cognito-idp.eu-central-1.amazonaws.com/<userPoolId>`, audience = app client id. The Lambda reads `email` from the **ID token**. An access token has no email claim.
- **Routes:** `GET /alerts` returns the caller profile, recent projects (no `raw_text`), and the sector catalog. `PUT /subscription` writes only the row whose key is the verified email claim.
- **Custom domain:** `api.alerteutile.ro` with a regional ACM certificate in `eu-central-1` and a Route 53 alias. The site CloudFront distribution is not an API origin: its custom error responses turn `403` and `404` into `/error.html`, and the default cache behavior allows only `GET` and `HEAD`.

### 7. Deployment Storage (Amazon S3)
The application does **not** use S3 at runtime (no PDFs or HTML snapshots are archived in S3). `samconfig.toml` sets `resolve_s3 = true` purely so AWS SAM CLI can upload the packaged Lambda `.zip` artifact and transformed CloudFormation template during `sam deploy`.

## Security & Observability

- **Least-privilege IAM:**
  - `CollectorFunction`: DynamoDB CRUD on `ProjectsTable` only; `lambda:InvokeFunction` on `NotifierFunction` only; `bedrock:InvokeModel` scoped to the account's inference profiles and EU foundation model ARNs (`eu-central-1`, `eu-west-1`, `eu-west-3`, `eu-north-1`) for `amazon.nova-*` and `anthropic.claude-*`.
  - `NotifierFunction`: DynamoDB Read on `ProjectsTable` and `SubscribersTable` only; `ses:SendEmail` / `ses:SendRawEmail` scoped to account SES identities and configuration sets.
  - `ApiFunction`: DynamoDB read on `ProjectsTable`; `dynamodb:GetItem` and `dynamodb:PutItem` on `SubscribersTable` only. The function can address any email key, so the handler must keep using the JWT email.
- **No PII in Logs:** `NotifierFunction` never logs email addresses or message bodies to CloudWatch Logs; only counts, message IDs, and error codes are logged.
- **Log Retention:** Lambda and HTTP API access log groups set `RetentionInDays: 30`. `ApiFunction` logs the route and status code only, not the email or token.
- **SES Sandbox Behavior:** While `ProductionAccessEnabled` is `false` on the AWS account, SES can only deliver to (1) individually verified email identities, (2) the Amazon SES mailbox simulator, or (3) any email address at a verified domain in the account (e.g., `*@danmarincu.com` in `eu-central-1`).

## Estimated Monthly Cost (`eu-central-1`)

Assuming 2 scheduled runs/day (~60 runs/month), ~50-100 new projects/month, and up to ~50 subscribers:

| Service | Usage Estimate | Est. Monthly Cost |
|---|---|---|
| **AWS Lambda** | ~60-120 invocations/mo, < 10s avg | $0.00 (Free Tier) |
| **EventBridge Scheduler** | ~60 scheduled invocations/mo | $0.00 (Free Tier) |
| **Amazon DynamoDB** | < 10 MB storage + PITR, ~2,500 RRUs, ~1,000 WRUs | < $0.01 |
| **Amazon Bedrock** | ~100 Converse calls/mo (`amazon.ergo-1.0`) | < $0.05 |
| **Amazon SES** | ~1,000-2,000 emails/mo | ~$0.10-$0.20 |
| **CloudWatch Logs / SQS** | Minimal JSON logs (30d retention), empty DLQ | < $0.05 |
| **Total** | | **< $0.50 / month** |
