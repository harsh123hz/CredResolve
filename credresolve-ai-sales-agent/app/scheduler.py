from datetime import datetime
from typing import Any, Dict, List
from apscheduler.schedulers.background import BackgroundScheduler
from app.database import get_conn
from app.llm_client import llm_client

scheduler = BackgroundScheduler()


def process_due_followups(force_all_pending: bool = False) -> List[Dict[str, Any]]:
    conn = get_conn()
    cur = conn.cursor()
    now = datetime.utcnow().isoformat()

    if force_all_pending:
        cur.execute("SELECT * FROM follow_ups WHERE status = 'scheduled'")
    else:
        cur.execute("SELECT * FROM follow_ups WHERE status = 'scheduled' AND scheduled_for <= ?", (now,))

    due_jobs = [dict(r) for r in cur.fetchall()]
    executed_results = []

    for job in due_jobs:
        lid = job["lead_id"]
        cur.execute("SELECT * FROM leads WHERE lead_id = ?", (lid,))
        lead_row = cur.fetchone()
        if not lead_row:
            continue
        lead = dict(lead_row)

        if lead.get("opt_out") == 1:
            cur.execute("UPDATE follow_ups SET status = 'cancelled_dnc' WHERE id = ?", (job["id"],))
            conn.commit()
            continue

        if str(lead.get("disposition", "")).startswith("Converted"):
            cur.execute("UPDATE follow_ups SET status = 'cancelled_converted' WHERE id = ?", (job["id"],))
            conn.commit()
            continue

        prompt = [
            {
                "role": "system",
                "content": (
                    "You are Maya from Razorpay India writing a concise, helpful follow-up message "
                    f"for channel '{job['channel']}'. Carry forward the exact prior context without being pushy. "
                    "Include a clear, low-friction call to action. Keep it under 75 words."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Lead: {lead.get('name')} ({lead.get('company') or 'Merchant'})\n"
                    f"Business: {lead.get('business_type')}, GMV: ₹{float(lead.get('monthly_gmv_inr') or 0):,.0f}/mo\n"
                    f"Touch #: {job['touch_number']}\n"
                    f"Context to carry forward: {job['context_summary']}"
                ),
            },
        ]
        res = llm_client.chat_completion(messages=prompt, temperature=0.3)
        followup_msg = res["content"]

        cur.execute(
            """
            UPDATE follow_ups
            SET status = 'sent', generated_message = ?, executed_at = ?
            WHERE id = ?
            """,
            (followup_msg, now, job["id"]),
        )
        cur.execute(
            """
            INSERT INTO messages (
                lead_id, channel, role, content, model_used, latency_ms,
                prompt_tokens, completion_tokens, estimated_cost_usd, created_at
            ) VALUES (?, ?, 'assistant', ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                lid, job["channel"], f"[Autonomous Follow-Up #{job['touch_number']}] {followup_msg}",
                res["model_used"], res["latency_ms"], res["prompt_tokens"],
                res["completion_tokens"], res["cost_usd"], now
            ),
        )
        conn.commit()
        executed_results.append(
            {
                "followup_id": job["id"],
                "lead_id": lid,
                "lead_name": lead.get("name"),
                "channel": job["channel"],
                "touch_number": job["touch_number"],
                "message": followup_msg,
            }
        )

    conn.close()
    return executed_results


def start_scheduler() -> None:
    if not scheduler.running:
        scheduler.add_job(process_due_followups, "interval", minutes=5, id="autonomous_followup_worker", replace_existing=True)
        scheduler.start()
