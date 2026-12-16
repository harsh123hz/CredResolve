# AI Model Selection & Benchmarking

| Role | Selected Model | Alternative Considered | Trade-offs (Accuracy, Latency, Reliability, Cost) |
| :--- | :--- | :--- | :--- |
| **Primary Reasoning & Tool Calling** | `openai/gpt-4o-mini` (via GitHub Models) | `openai/gpt-4o` | `gpt-4o-mini` delivers ~850ms median latency, strict JSON tool-calling adherence, and ~15x lower token cost than `gpt-4o`, making it ideal for real-time sales chat. |
| **Automatic Failover Model** | `meta/Llama-3.3-70B-Instruct` | `mistral-large` | Strong open-weights reasoning and conversational fluency on the same GitHub Models endpoint, eliminating single-model outage risk. |
| **Lead Qualification Scorer** | Deterministic Weighted BANT Scorer | Standalone DeBERTa classifier | Sub-millisecond latency, zero hallucination risk, and 100% explainable probability weights for sales managers. |
| **Groundedness & Hallucination Guard** | Hybrid Rule + Config Verification | Second LLM-as-a-Judge call on every turn | Deterministic post-check catches unauthorized rate promises in <1ms without doubling live response latency. |
