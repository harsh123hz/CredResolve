from typing import Optional
from fastapi import FastAPI
from pydantic import BaseModel
from app.database import init_db, get_conn
from app.agent import run_sales_turn
from app.scheduler import start_scheduler, process_due_followups
from app.reporting import compute_bi_metrics, generate_daily_management_report
from app.llm_client import CHAOS_STATE
from app.tools import load_configs, CONFIG_DIR
import json
import os

app = FastAPI(title="Razorpay AI Sales Agent - CredResolve FDE Assignment", version="1.0.0")


@app.on_event("startup")
def startup_event():
    init_db()
    start_scheduler()


class ChatRequest(BaseModel):
    message: str
    lead_id: Optional[str] = None
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    channel: str = "web_chat"


class ChaosUpdate(BaseModel):
    simulate_primary_llm_failure: bool
    simulate_calendar_api_failure: bool


class ConfigUpdate(BaseModel):
    products_json: str


@app.get("/health")
def health():
    return {"status": "ok", "chaos_state": CHAOS_STATE}


@app.post("/chat")
def chat_endpoint(req: ChatRequest):
    return run_sales_turn(
        user_message=req.message,
        lead_id=req.lead_id,
        name=req.name,
        email=req.email,
        phone=req.phone,
        channel=req.channel,
    )


@app.get("/leads/{lead_id}/messages")
def get_lead_messages(lead_id: str):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM messages WHERE lead_id = ? ORDER BY id ASC", (lead_id,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return {"lead_id": lead_id, "messages": rows}


@app.post("/followups/fast-forward")
def fast_forward_followups():
    executed = process_due_followups(force_all_pending=True)
    return {"triggered_count": len(executed), "executed_followups": executed}


@app.get("/chaos")
def get_chaos():
    return CHAOS_STATE


@app.post("/chaos")
def set_chaos(payload: ChaosUpdate):
    CHAOS_STATE["simulate_primary_llm_failure"] = payload.simulate_primary_llm_failure
    CHAOS_STATE["simulate_calendar_api_failure"] = payload.simulate_calendar_api_failure
    return {"status": "updated", "chaos_state": CHAOS_STATE}


@app.get("/bi/metrics")
def bi_metrics():
    return compute_bi_metrics()


@app.post("/bi/daily-report")
def daily_report():
    report_md = generate_daily_management_report()
    return {"report_markdown": report_md}


@app.get("/config")
def get_config():
    return load_configs()


@app.post("/config/products")
def update_products_config(payload: ConfigUpdate):
    parsed = json.loads(payload.products_json)
    with open(os.path.join(CONFIG_DIR, "products.json"), "w", encoding="utf-8") as f:
        json.dump(parsed, f, indent=2, ensure_ascii=False)
    return {"status": "hot_reloaded"}
