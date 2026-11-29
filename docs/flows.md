# Main Flows

This document describes the core execution flows of **Urbanism Bucuresti**.

---

## 1. Scheduled Collection & Alerting Flow

Triggered twice daily (`08:30` and `16:30` `Europe/Bucharest`) by `CollectorSchedule` with payload `{"mode": "scheduled"}`.

```mermaid
sequenceDiagram
    participant Sched as EventBridge Scheduler
    participant Col as CollectorFunction
    participant Sites as Municipal Portals - 7 feeds
    participant DDB as DynamoDB ProjectsTable
    participant BR as Amazon Bedrock
    participant Notif as NotifierFunction
    participant Subs as DynamoDB SubscribersTable
    participant SES as Amazon SES v2

    Sched->>Col: Invoke mode=scheduled
    Col->>Sites: HTTP GET each source (isolated try/except)
    Sites-->>Col: HTML and HFS JSON responses

    loop For each source
        Col->>DDB: GetItem META#source_id / STATE
        alt Source not baselined yet
            Col->>DDB: BatchWrite current items (no Bedrock)
            Col->>DDB: PutItem META#source_id (baselined=true)
        else Source already baselined
            Col->>DDB: Query existing item keys (Projection sk)
            loop For each unseen item
                Col->>BR: Converse eu.amazon.nova-lite-v1:0 (maxTokens=512)
                BR-->>Col: Structured tool output or fallback
                Col->>DDB: Conditional PutItem if not exists
            end
            Col->>DDB: Update META#source_id (last_checked_at, count)
        end
    end

    alt One or more new projects found
        Col->>Notif: Async Invoke Event with project_keys
        Notif->>DDB: BatchGetItem for project_keys
        Notif->>Subs: Scan active subscribers
        loop For each subscriber with at least 1 matched project
            Notif->>SES: SendEmail 1 consolidated HTML + Text digest
        end
    end
```

### Key Properties
- **Per-source isolation:** If one municipality portal times out or returns HTTP 5xx, its error is recorded on `META#<source_id>.last_error` while all other sources continue normally.
- **Idempotency:** New items are written using `ConditionExpression=Attr("pk").not_exists() & Attr("sk").not_exists()`, preventing duplicate notifications even if two runs overlap.
- **Cost guardrail:** Bedrock enrichment per execution is capped at `BEDROCK_MAX_ITEMS_PER_RUN` (default `25`). Any overflow items still get regex height-regime extraction and are saved and notified cleanly.

---

## 2. First-Run Baseline Flow

When a stack is freshly deployed (or a new source parser is added later), `ProjectsTable` has no `META#<source_id>` record with `baselined: true`.

1. `CollectorFunction` can be triggered explicitly with `{"mode": "baseline"}` or automatically on its first scheduled run.
2. For each unbaselined source, all currently listed items are written via `batch_writer()` with `enriched = False` and regex height-regime hints.
3. **No Bedrock calls are made and no emails are sent** during baselining, avoiding both unnecessary inference spend and flooding subscribers with historical filings.
4. `META#<source_id>` is marked `baselined = True`. Subsequent runs detect only genuinely new publications.

---

## 3. Bedrock AI Enrichment & Fallback Flow

For each newly detected project (when `BEDROCK_ENABLED=true`):

```mermaid
flowchart TD
    Raw["Parsed ProjectItem"] --> Regex["Extract regex height hint<br/>e.g. 2S+P+20E, S+P+4E"]
    Regex --> Converse["Call Bedrock Converse API<br/>Tool: record_urbanism_project<br/>maxTokens=512, temperature=0.0"]
    Converse -->|"Success"| Parse["Extract toolUse.input<br/>fallback: JSON in text block"]
    Parse --> Validate["Validate fields defensively:<br/>allowed project_type enum,<br/>string lengths, max 6 tags"]
    Validate --> Enriched["enriched = True<br/>Structured address, height,<br/>function, deadline, summary, tags"]
    Converse -->|"ClientError / BotoCoreError / Timeout"| Fallback["Log warning<br/>enriched = False<br/>Keep parsed + regex fields"]
```

This guarantees that a transient Bedrock error (such as throttling or model access issues) never drops a municipal alert.

---

## 4. Subscriber Matching & Digest Rendering Flow

Inside `NotifierFunction` (`src/notifier/handler.py` and `src/notifier/email_renderer.py`):

1. **Load projects:** Hydrates full `ProjectItem` records from `ProjectsTable` using `project_keys` (or uses inline `projects` if provided directly for testing).
2. **Resolve recipients:**
   - If `force_recipient` is passed in the event (e.g., admin preview test), sends only to that address with unrestricted filters.
   - Otherwise scans `SubscribersTable` for `active = True`.
   - If `SubscribersTable` has no active rows yet, falls back to `DefaultRecipientEmail` so the MVP works out-of-the-box on Day 1.
3. **Filter per subscriber (`Subscriber.matches`):**
   - `sectors`: `"ALL"` or exact case/diacritic-insensitive match against `project.sector`.
   - `project_types`: `"ALL"` or match against `project.project_type` (`PUD`, `PUZ`, `PUG`, `Autorizatie`, `Hotarare CGMB`, `Altele`).
   - `keywords`: optional list; if non-empty, at least one keyword must appear in the normalized concatenation of title, address, description, height regime, function, summary, and tags.
4. **Render & Deliver:**
   - Groups matched projects by sector in canonical order (`Sector 1` -> `Sector 6` -> `PMB`).
   - Escapes all scraped/AI text with `html.escape()` before injecting into the HTML template.
   - Sends a single consolidated email (HTML + plain-text fallback) per subscriber via `sesv2.send_email()`.

---

## 5. Manual Preview Flow (End-to-End Test)

To verify Bedrock extraction and SES HTML rendering immediately after deployment without waiting for a new municipal posting:

1. Invoke `CollectorFunction` with `{"mode": "preview", "limit": 5}` (optionally adding `"recipient": "you@danmarincu.com"`).
2. `CollectorFunction` queries `GSI1` (`gsi1pk = "PROJECT"`, descending) for up to `limit` recent projects (or scrapes live if the table is empty).
3. Enriches any unenriched sample projects via Bedrock and updates them in `ProjectsTable`.
4. Asynchronously triggers `NotifierFunction` with `subject_prefix: "[PREVIEW] "`, delivering a real HTML digest bannered as a test preview.

---

## 6. Subscriber Management Flow

Subscribers are managed via CLI without a web UI in the MVP:

- **Add / update subscriber:** `scripts/manage_subscribers.py --table <SubscribersTableName> add --email ... --sectors ... --types ... --keywords ...`
- **Pause subscriber:** Pass `--inactive` on the same email (upserts `active = False`).
- **List active subscribers:** `scripts/manage_subscribers.py --table <SubscribersTableName> list`.

---

## 7. Failure & Recovery Flow

- **Single portal outage:** Caught per source in `collect_sources()`; error string stored in `META#<source_id>.last_error` in `ProjectsTable` and logged to `CollectorLogGroup`. Other portals still succeed.
- **Bedrock failure:** Caught in `BedrockEnricher.enrich()`; item is still persisted and delivered using parsed HTML/JSON fields + regex height hint.
- **Single SES send failure:** Caught per subscriber in `NotifierFunction`; error code logged (without logging recipient email PII) and delivery continues for remaining subscribers.
- **Scheduled Lambda invocation failure:** EventBridge Scheduler retries up to 2 times within 1 hour, then pushes the failed event payload into `SchedulerDeadLetterQueue` (SQS) for inspection.
