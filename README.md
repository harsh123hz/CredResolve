# Razorpay Autonomous AI Sales Agent (CredResolve FDE Assignment)

An end-to-end, production-oriented AI Sales Agent built for **Razorpay India (Payment Gateway, Magic Checkout & RazorpayX)**. Designed from a Forward Deployed Engineering (FDE) perspective: hot-reloadable pricing/policy configs, multi-model circuit-breaker failover, persistent cross-channel CRM memory, deterministic BANT lead scoring, consent-enforced autonomous follow-ups, and automated executive BI reporting.

## Quickstart

### Option A: One-Command Launch (Unified Streamlit Control Center)
```bash
pip install -r requirements.txt
export GITHUB_TOKEN="your_new_github_token"   # Windows PowerShell: $env:GITHUB_TOKEN="your_new_github_token"
streamlit run app.py
```

### Option B: Split FastAPI Backend + Streamlit Frontend
```bash
# Terminal 1 (Backend API)
uvicorn app.main:app --reload --port 8000

# Terminal 2 (Frontend UI)
streamlit run ui/app.py

# Terminal 3 (Automated Evaluation & Chaos Benchmark Suite)
python eval/run_eval.py
```

## Documentation Deliverables
- [Business Understanding & Funnel Analysis](docs/BUSINESS_CASE.md)
- [System Architecture & Resilience Design](docs/ARCHITECTURE.md)
- [AI Model Selection & Trade-off Benchmarks](docs/MODEL_BENCHMARKS.md)
- [Evaluation Framework, Unit Economics & Limitations](docs/EVALUATION_AND_ECONOMICS.md)
