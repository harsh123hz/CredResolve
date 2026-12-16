import json
from collections import Counter
from datetime import datetime
from typing import Any, Dict
from app.database import get_conn
from app.llm_client import llm_client


def compute_bi_metrics() -> Dict[str, Any]:
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("SELECT * FROM leads ORDER BY updated_at DESC")
    leads = [dict(r) for r in cur.fetchall()]

    cur.execute("SELECT * FROM messages WHERE role = 'assistant'")
    ai_msgs = [dict(r) for r in cur.fetchall()]

    cur.execute("SELECT * FROM follow_ups ORDER BY id DESC")
    followups = [dict(r) for r in cur.fetchall()]
    conn.close()

    total_leads = len(leads)
    qualified_hot = sum(1 for l in leads if l["qualification_status"] == "Hot")
    qualified_warm = sum(1 for l in leads if l["qualification_status"] == "Warm")
    converted = sum(1 for l in leads if str(l["disposition"]).startswith("Converted"))
    lost = sum(1 for l in leads if str(l["disposition"]).startswith("Lost"))
    opted_out = sum(1 for l in leads if l["opt_out"] == 1)
    escalated = sum(1 for l in leads if l["escalated_to_human"] == 1)

    pipeline_gmv = sum(float(l["monthly_gmv_inr"] or 0) for l in leads if l["opt_out"] == 0)
    converted_gmv = sum(float(l["monthly_gmv_inr"] or 0) for l in leads if str(l["disposition"]).startswith("Converted"))

    objection_counter: Counter = Counter()
    product_counter: Counter = Counter()
    disposition_counter: Counter = Counter()
    lost_reasons = []

    for l in leads:
        disposition_counter[l["disposition"]] += 1
        if l.get("recommended_product"):
            product_counter[l["recommended_product"]] += 1
        objs = json.loads(l.get("objections_json") or "[]")
        for o in objs:
            objection_counter[o] += 1
        if str(l["disposition"]).startswith("Lost"):
            lost_reasons.append(f"{l.get('company') or l.get('name')}: {', '.join(objs) or 'Unresolved hesitation'}")

    avg_latency = round(sum(m["latency_ms"] for m in ai_msgs) / len(ai_msgs), 1) if ai_msgs else 0.0
    total_cost_usd = round(sum(m["estimated_cost_usd"] for m in ai_msgs), 5)
    hallucinations = sum(m["hallucination_flag"] for m in ai_msgs)
    conversion_rate = round((converted / total_leads) * 100, 1) if total_leads else 0.0

    return {
        "generated_at": datetime.utcnow().isoformat(),
        "funnel": {
            "total_leads": total_leads,
            "hot_leads": qualified_hot,
            "warm_leads": qualified_warm,
            "converted_leads": converted,
            "lost_leads": lost,
            "opted_out_dnc": opted_out,
            "escalated_to_human": escalated,
            "conversion_rate_pct": conversion_rate,
            "total_pipeline_monthly_gmv_inr": pipeline_gmv,
            "converted_monthly_gmv_inr": converted_gmv,
        },
        "dispositions": dict(disposition_counter),
        "top_objections": dict(objection_counter.most_common(5)),
        "product_demand": dict(product_counter.most_common(5)),
        "lost_deals_detail": lost_reasons,
        "ai_telemetry": {
            "total_ai_turns": len(ai_msgs),
            "avg_latency_ms": avg_latency,
            "total_llm_cost_usd": total_cost_usd,
            "cost_per_conversion_usd": round(total_cost_usd / max(converted, 1), 5),
            "hallucination_flags": hallucinations,
        },
        "leads": leads,
        "followups": followups,
    }


def generate_daily_management_report() -> str:
    metrics = compute_bi_metrics()
    prompt = [
        {
            "role": "system",
            "content": (
                "You are a Revenue Operations & AI Strategy Analyst at Razorpay. "
                "Generate a crisp, executive Daily Sales & AI Performance Management Report in Markdown. "
                "Go beyond repeating numbers: identify patterns in objections/lost sales, highlight risks, "
                "and give 3 concrete, actionable recommendations to improve conversion rates."
            ),
        },
        {
            "role": "user",
            "content": f"Here is today's live sales & AI telemetry JSON:\n{json.dumps(metrics, default=str)}",
        },
    ]
    res = llm_client.chat_completion(messages=prompt, temperature=0.25)
    return res["content"]
