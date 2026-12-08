# AGENTS.md — alerteutile.ro

Persistent project context for AI coding sessions. Automatically survives repository/folder renames.

## 1. Product Overview

- **Brand / Domain:** `alerteutile.ro` — automated alerts on Romanian public sources.
- **First active vertical:** **Urbanism Bucuresti** (monitoring municipal portals for PUD/PUZ public consultations, building permits AC/CU, and CGMB resolutions, AI-summarized via Amazon Bedrock and delivered via Amazon SES).
- **Future verticals:** public tenders (SEAP/SICAP), grants/funding, courts/insolvency, additional Romanian cities.
- **Conversation language:** Romanian with the user; keep AWS resource descriptions/names free of em dashes (`-` only) and avoid committing secrets or personal PII to the repo.

## 2. Repository Structure

```text
├── AGENTS.md                       # This file (persistent project context & roadmap)
├── infra/
│   ├── frontend/
│   │   ├── template.yaml           # Plain CloudFormation stack: alerteutile-frontend (eu-central-1)
│   │   └── samconfig.toml          # Frontend deploy parameters
│   └── backend/
│       ├── template.yaml           # AWS SAM stack: urbanism-bucuresti (eu-central-1)
│       └── samconfig.toml          # Backend deploy defaults
├── frontend/                       # Static site synced to S3 (index.html, error.html, styles.css, app.js, config.js, favicon.svg)
├── src/
│   ├── shared/                     # Config, dataclasses, DynamoDB repositories
│   ├── collector/                  # Scrapers (sources.py), Bedrock enricher (enricher.py), Collector Lambda
│   └── notifier/                   # Email renderer + Notifier Lambda (SES v2)
├── scripts/                        # Local scraper test + subscriber CLI helpers
├── tests/                          # pytest unit tests (run via .venv/bin/pytest -v)
└── docs/                           # English architecture, concept, and flow documentation
```

## 3. Current Live AWS State (`eu-central-1`)

### Frontend Stack: `alerteutile-frontend` (`infra/frontend/template.yaml`)
- Imported zero-downtime into CloudFormation (`DeletionPolicy: Retain` & `UpdateReplacePolicy: Retain` on all resources) and verified `IN_SYNC`.
- **Resources managed by stack:**
  - `FrontendBucket` (`AWS::S3::Bucket`, `alerteutile.ro`, fully private with Block Public Access all `true`, SSE-S3 `AES256`, `BucketOwnerEnforced`).
  - `FrontendOriginAccessControl` (`AWS::CloudFront::OriginAccessControl`, SigV4, `always`).
  - `FrontendDistribution` (`AWS::CloudFront::Distribution`, `DefaultRootObject: index.html`, `redirect-to-https`, `TLSv1.2_2021`, `CustomErrorResponses` mapping `403` and `404` -> `/error.html` with HTTP `404`).
  - `FrontendBucketPolicy` (`AWS::S3::BucketPolicy`, `s3:GetObject` scoped to the CloudFront distribution via `AWS:SourceArn`).
  - `FrontendAliasRecord` (`AWS::Route53::RecordSet`, apex `A` alias to CloudFront).
- **External parameters (not managed by this stack):**
  - `AcmCertificateArn` (`us-east-1`, covers `alerteutile.ro`).
  - `HostedZoneId` (Route 53 zone for `alerteutile.ro`).
  - `WebAclArn` (optional `us-east-1` WAFv2 WebACL attached to CloudFront).
- **Static deploy:** `aws s3 sync frontend/ s3://alerteutile.ro/ --delete`
- **Infra deploy:** `cd infra/frontend && sam deploy`

### Backend Stack: `urbanism-bucuresti` (`infra/backend/template.yaml`)
- Deployed via AWS SAM (`cd infra/backend && sam build && sam deploy`), Python 3.14 on `arm64`.
- **Resources:**
  - `CollectorFunction` (512 MB, 120s timeout; modes: `scheduled`, `baseline`, `preview`, `probe`).
  - `NotifierFunction` (256 MB, 60s timeout; sends 1 consolidated HTML + text email per active subscriber via SES v2).
  - `CollectorSchedule` (`cron(30 8,16 * * ? *)`, `Europe/Bucharest`, `ENABLED`) + `SchedulerDeadLetterQueue`.
  - `ProjectsTable` (`pk = source_id`, `sk = item_key`, `GSI1` on `gsi1pk = "PROJECT"` / `gsi1sk = discovered_at#source_id#item_key`, plus `META#<source_id>` / `STATE` rows).
  - `SubscribersTable` (`email` PK, `name`, `active`, `sectors`, `project_types`, `keywords`, `updated_at`). The template also writes `domain` and `city` once `ApiFunction` is deployed.
- **Cognito and HTTP API are deployed** (`eu-central-1`). A deploy must pass `GoogleClientId` together with `HostedZoneId`, otherwise CloudFormation deletes the Google IdP.
  - `UserPool` (Essentials, no identity pool, self-signup on). Username attribute is `email`. `given_name` and `family_name` are required, so managed login asks for them and the Google IdP maps the same attributes. The API writes both into the subscriber row. Public SPA app client (no secret, OAuth code, refresh rotation, token revocation, providers COGNITO and Google) + prefix domain `alerteutile` with managed login v2. Pool id `eu-central-1_Yd2KsiE8Z`, client id `2jv5kir5ft3kpb2g46ri2r481`. Previous pools `eu-central-1_VtNsnDTuP` and `eu-central-1_XmfwS8vYX` are retained and have no domain.
  - `GoogleIdentityProvider` is created only when `GoogleClientId` is non-empty. `client_secret` resolves from Secrets Manager secret `alerteutile/google-oauth` (`SecretString` JSON key `client_secret`). Attribute map: `email`, `name`, `email_verified`.
  - `HttpApi` (`api.alerteutile.ro`, regional ACM cert in `eu-central-1`, JWT authorizer, CORS for the SPA origin) and `ApiFunction` (`GET /alerts`, `PUT /subscription`). The signed-in email comes from the ID token claim, not the request body.
  - API hostname decision: `api.alerteutile.ro`, not CloudFront `/api/*`. The site distribution rewrites origin `403`/`404` to `/error.html` and its default behavior allows only `GET`/`HEAD`.
- **Bedrock Enricher (`src/collector/enricher.py`):**
  - Model: `global.amazon.ergo-1.0` inference profile.
  - Known constraints: do **not** pass `temperature` (unsupported by `amazon.ergo-1.0`), keep `maxTokens >= 1536`, and pass `additionalModelRequestFields={"reasoningConfig": {"type": "disabled"}}` for `ergo` models so reasoning tokens do not exhaust output tokens.
- **Urbanism Sources Status (from AWS `eu-central-1`):**
  - Working & baselined natively: `sector3_pud`, `sector3_ac`, `sector4_pud`, `pmb_cgmb`.
  - Blocked from AWS Frankfurt IPs: `sector1_pud` (Cloudflare Managed Challenge 403), `sector2_pud` & `sector2_cu_ac` (`public.ps2.ro` TCP connect timeout from AWS; works from Romanian residential IPs with `verify=False`).

## 4. Planned Next Steps (Active Roadmap)

Continue in this order unless the user directs otherwise:

1. **Cognito + HTTP API are live.** Further backend deploys: `cd infra/backend && sam build && sam deploy`, and keep `GoogleClientId` in the parameter overrides. Email is the Cognito username and `given_name` / `family_name` are required. Do not remove `UsernameAttributes` or those required attributes without replacing the pool. Google redirect URI stays `https://alerteutile.auth.eu-central-1.amazoncognito.com/oauth2/idpresponse`.
2. **Frontend auth is in `frontend/auth.js`.** Unauthenticated visits redirect to managed login (Google or sign-up). `apiBaseUrl` is `https://api.alerteutile.ro`. Static files still need `aws s3 sync` plus a CloudFront invalidation after each frontend change.

## 5. Working Conventions

- Always follow `.cursor/rules/aws-agent-toolkit.mdc` (use AWS MCP server for AWS inspection/actions and load relevant AWS skills first).
- Run `.venv/bin/pytest -v` after backend Python edits and `sam validate` after CloudFormation/SAM edits.
- Respect user deployment boundaries: when the user asks to edit templates only and deploy manually, do not run `sam deploy` or mutate AWS resources.
