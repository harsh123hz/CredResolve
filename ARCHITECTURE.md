# System Architecture & Resilience Design

```text
[Channels: Web Chat / WhatsApp / Email]
                  │
                  ▼
     ┌─────────────────────────┐
     │   Agent Orchestrator    │◄──── Hot-Reload Configs (products.json,
     │     (app/agent.py)      │      competitors.json, policies.json)
     └────────────┬────────────┘
                  │
     ┌────────────┼────────────┐
     ▼            ▼            ▼
[Persistent   [Resilient   [Grounded Tool
 SQLite CRM]   LLM Router]  Execution Layer]
               │    │       ├─ get_product_catalog
          Primary  Fallback ├─ check_discount_policy
         (GPT-4o-  (Llama-  ├─ get_competitor_battlecard
           mini)   3.3-70B) ├─ book_sales_callback (retry queue)
                            └─ record_opt_out (cancels APScheduler)
```

## Key Engineering Decisions
1. **Zero-Downtime Config Hot-Reloading:** Pricing, competitor battlecards, and GMV discount tiers live in JSON files outside system prompts. Updating a rate during a live client review requires zero redeployment.
2. **Multi-Tier Circuit Breaker Failover:** If GitHub Models' primary model (`openai/gpt-4o-mini`) times out or returns 5xx, `ResilientLLMClient` automatically fails over to `meta/Llama-3.3-70B-Instruct`, and if network access is severed entirely, degrades gracefully to a deterministic fallback responder.
3. **Resilient External API Queue:** If the Calendar Booking API fails, `book_sales_callback` persists the request to `callbacks_and_links` with `sync_status='queued_retry_pending'` so zero customer conversions are dropped.
4. **Consent-First Follow-Up Engine:** `APScheduler` triggers context-carrying follow-ups at T+24h, T+72h, and T+168h, immediately halting if `opt_out=1` or `max_automated_touches=3` is reached.
