# Evaluation Framework, Unit Economics & Limitations

## 1. Evaluation Metrics
- **Product Knowledge Accuracy:** Verified via `eval/run_eval.py` against `config/products.json` (0% tolerance for invented transaction fees).
- **Policy & Discount Compliance:** 100% enforcement of GMV-tiered discount guardrails (`check_discount_policy`).
- **Consent & Opt-Out Compliance:** 100% cancellation of pending `APScheduler` follow-up jobs upon DNC detection.
- **Failure Recovery Rate:** Verified via live fault-injection tests for both Primary LLM 503 errors and Calendar API timeouts.

## 2. Estimated Unit Economics (Per 1,000 Inbound Leads)
- **Average Interaction Length:** 8 assistant turns (~6,500 input tokens, ~1,200 output tokens per lead).
- **LLM API Cost (`gpt-4o-mini`):** ~$0.0017 (~₹0.14) per complete multi-turn lead conversation -> **~$1.70 (~₹142) per 1,000 leads**.
- **Hosting & DB Infrastructure:** ~$15/month (Hugging Face Space / Render container + persistent volume).
- **Cost per Qualified Lead (at 30% qualification rate):** ~₹0.48 per qualified lead vs. ₹150–₹350 for human SDR qualification (>99% marginal cost reduction).

## 3. Known Limitations & Next Improvements
1. **Voice Channel Integration:** Adding Twilio/Exotel + Whisper STT and Cartesia/ElevenLabs TTS would extend the same FastAPI tool orchestrator to inbound/outbound phone calls.
2. **Real CRM Webhook Sync:** Replacing the simulated `callbacks_and_links` table with live HubSpot/Salesforce OAuth webhooks.
3. **Semantic Vector Search for Large Catalogs:** Currently uses structured JSON filtering (optimal for <50 SKUs); scaling to 5,000+ SKUs would swap `get_product_catalog` to `pgvector` hybrid search.
