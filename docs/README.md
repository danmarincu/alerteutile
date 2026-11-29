# Documentation

Welcome to the **Urbanism Bucuresti** documentation.

## Contents

1. **[Concept (`concept.md`)](concept.md)**
   - Problem statement and B2B value proposition
   - Target customer segments
   - Monitored Bucharest municipal sources and feed details
   - MVP scope, deliberate exclusions, and roadmap

2. **[Architecture (`architecture.md`)](architecture.md)**
   - High-level AWS serverless architecture diagram
   - Component responsibilities (`CollectorFunction`, `NotifierFunction`, EventBridge Scheduler, Bedrock, SES, DynamoDB)
   - DynamoDB table schemas and access patterns
   - IAM least-privilege boundaries, privacy, and observability
   - Approximate monthly cost breakdown in `eu-central-1`

3. **[Main Flows (`flows.md`)](flows.md)**
   - Scheduled collection and change detection flow
   - First-run source baselining flow
   - Amazon Bedrock structured extraction and fallback flow
   - Subscriber matching and SES HTML digest delivery flow
   - Manual preview mode flow
   - Subscriber management and failure/DLQ handling flows
