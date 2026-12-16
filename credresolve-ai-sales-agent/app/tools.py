import json
import os
from datetime import datetime, timedelta
from typing import Any, Dict
from app.database import get_conn
from app.llm_client import CHAOS_STATE

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(BASE_DIR, "config")


def load_configs() -> Dict[str, Any]:
    with open(os.path.join(CONFIG_DIR, "products.json"), "r", encoding="utf-8") as f:
        products = json.load(f)
    with open(os.path.join(CONFIG_DIR, "competitors.json"), "r", encoding="utf-8") as f:
        competitors = json.load(f)
    with open(os.path.join(CONFIG_DIR, "policies.json"), "r", encoding="utf-8") as f:
        policies = json.load(f)
    return {"products": products, "competitors": competitors, "policies": policies}


TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "get_product_catalog",
            "description": "Retrieve verified Razorpay product offerings, official 2026 pricing, settlement speeds, and active promotional offers.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Product name or business need (e.g., 'Payment Gateway', 'Magic Checkout', 'RazorpayX', 'all')"}
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_competitor_battlecard",
            "description": "Retrieve factual comparison points when a prospect compares Razorpay with Cashfree, PayU, or Stripe.",
            "parameters": {
                "type": "object",
                "properties": {
                    "competitor_name": {"type": "string", "description": "Competitor name (cashfree, payu, stripe)"}
                },
                "required": ["competitor_name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "check_discount_policy",
            "description": "Evaluate whether a requested transaction fee discount is authorized based on monthly GMV (in INR).",
            "parameters": {
                "type": "object",
                "properties": {
                    "requested_rate_pct": {"type": "number", "description": "The TDR percentage the customer asked for (e.g., 1.5)"},
                    "monthly_gmv_inr": {"type": "number", "description": "Customer's verified monthly GMV in INR (e.g., 500000 for ₹5L)"}
                },
                "required": ["requested_rate_pct", "monthly_gmv_inr"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "update_lead_profile",
            "description": "Save or update extracted BANT details, business stage, objections, or detected contradictions for the lead.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "company": {"type": "string"},
                    "business_type": {"type": "string"},
                    "business_stage": {"type": "string", "description": "active, pre_launch, unregistered, scaling"},
                    "monthly_gmv_inr": {"type": "number"},
                    "current_gateway": {"type": "string"},
                    "recommended_product": {"type": "string"},
                    "objection": {"type": "string"},
                    "contradiction_note": {"type": "string"}
                }
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "book_sales_callback",
            "description": "Schedule a live onboarding/integration callback with a Razorpay Account Executive (Conversion Action).",
            "parameters": {
                "type": "object",
                "properties": {
                    "preferred_time": {"type": "string"},
                    "topic": {"type": "string"}
                },
                "required": ["preferred_time", "topic"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "generate_onboarding_link",
            "description": "Generate an instant self-serve KYC & onboarding activation link for a qualified merchant (Conversion Action).",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_bundle": {"type": "string"},
                    "applied_offer": {"type": "string"}
                },
                "required": ["product_bundle"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "schedule_autonomous_followup",
            "description": "Schedule a context-aware follow-up message for an undecided prospect.",
            "parameters": {
                "type": "object",
                "properties": {
                    "delay_hours": {"type": "integer"},
                    "channel": {"type": "string"},
                    "context_summary": {"type": "string"}
                },
                "required": ["delay_hours", "channel", "context_summary"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "escalate_to_human",
            "description": "Escalate the lead to a human Senior Account Executive.",
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {"type": "string"}
                },
                "required": ["reason"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "record_opt_out",
            "description": "Immediately enforce Do-Not-Contact (DNC) when a customer asks to stop messages or opt out.",
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {"type": "string"}
                },
                "required": ["reason"]
            }
        }
    }
]


def execute_tool(lead_id: str, tool_name: str, args: Dict[str, Any]) -> str:
    configs = load_configs()
    conn = get_conn()
    cur = conn.cursor()
    now = datetime.utcnow().isoformat()

    if tool_name == "get_product_catalog":
        q = args.get("query", "all").lower()
        catalog = configs["products"]
        if q == "all":
            result = catalog
        else:
            matched = [
                p for p in catalog["products"]
                if q in p["name"].lower() or q in p["category"].lower() or q in p["target_segment"].lower()
            ]
            result = {
                "gst_note": catalog["gst_note"],
                "promotional_offers": catalog["promotional_offers"],
                "products": matched if matched else catalog["products"],
            }
        conn.close()
        return json.dumps(result, ensure_ascii=False)

    elif tool_name == "get_competitor_battlecard":
        comp = args.get("competitor_name", "").lower().strip()
        cards = configs["competitors"]["competitors"]
        matched_key = next((k for k in cards if k in comp or comp in k), None)
        conn.close()
        if matched_key:
            return json.dumps(cards[matched_key], ensure_ascii=False)
        return json.dumps({"available_battlecards": list(cards.keys()), "note": "Focus on Razorpay's 2% transparent fee, zero AMC, Magic Checkout conversion lift, and unified RazorpayX ecosystem."})

    elif tool_name == "check_discount_policy":
        req_rate = float(args.get("requested_rate_pct", 2.0))
        gmv = float(args.get("monthly_gmv_inr", 0))
        guardrails = configs["policies"]["discount_guardrails"]
        matched_tier = guardrails["auto_approved_tiers"][0]
        for tier in guardrails["auto_approved_tiers"]:
            if tier["min_monthly_gmv_inr"] <= gmv <= tier["max_monthly_gmv_inr"]:
                matched_tier = tier
                break

        authorized = req_rate >= matched_tier["approved_rate_pct"]
        conn.close()
        return json.dumps({
            "authorized": authorized,
            "requested_rate_pct": req_rate,
            "verified_monthly_gmv_inr": gmv,
            "max_approved_rate_pct": matched_tier["approved_rate_pct"],
            "approved_perks": matched_tier["approved_perks"],
            "policy_guidance": guardrails["escalation_rule"],
        }, ensure_ascii=False)

    elif tool_name == "update_lead_profile":
        cur.execute("SELECT * FROM leads WHERE lead_id = ?", (lead_id,))
        row = cur.fetchone()
        if row:
            objections = json.loads(row["objections_json"] or "[]")
            if args.get("objection") and args["objection"] not in objections:
                objections.append(args["objection"])

            gmv = float(args["monthly_gmv_inr"]) if args.get("monthly_gmv_inr") is not None else float(row["monthly_gmv_inr"] or 0)
            stage = args.get("business_stage") or row["business_stage"]
            contradiction_note = args.get("contradiction_note") or row["contradiction_note"]
            contradiction_flag = 1 if contradiction_note else row["contradiction_flag"]

            if gmv >= 1000000 and stage in ("pre_launch", "unregistered"):
                contradiction_flag = 1
                contradiction_note = f"Claimed ₹{gmv:,.0f}/mo GMV while business stage is '{stage}'. Clarify current vs projected GMV."

            score = 0.20
            if gmv >= 2500000:
                score += 0.35
            elif gmv >= 500000:
                score += 0.25
            elif gmv > 0:
                score += 0.12
            if (args.get("business_type") or row["business_type"]):
                score += 0.12
            if (args.get("current_gateway") or row["current_gateway"]):
                score += 0.10
            if contradiction_flag:
                score -= 0.15
            score = max(0.05, min(0.95, round(score, 2)))

            qual_status = "Hot" if score >= 0.65 else ("Warm" if score >= 0.35 else "Cold")

            cur.execute(
                """
                UPDATE leads SET
                    name = COALESCE(?, name),
                    company = COALESCE(?, company),
                    business_type = COALESCE(?, business_type),
                    business_stage = ?,
                    monthly_gmv_inr = ?,
                    current_gateway = COALESCE(?, current_gateway),
                    recommended_product = COALESCE(?, recommended_product),
                    qualification_status = ?,
                    conversion_probability = ?,
                    objections_json = ?,
                    contradiction_flag = ?,
                    contradiction_note = ?,
                    updated_at = ?
                WHERE lead_id = ?
                """,
                (
                    args.get("name"), args.get("company"), args.get("business_type"),
                    stage, gmv, args.get("current_gateway"), args.get("recommended_product"),
                    qual_status, score, json.dumps(objections), contradiction_flag,
                    contradiction_note, now, lead_id
                ),
            )
            conn.commit()
        conn.close()
        return json.dumps({"status": "updated", "lead_id": lead_id})

    elif tool_name == "book_sales_callback":
        if CHAOS_STATE["simulate_calendar_api_failure"]:
            cur.execute(
                """
                INSERT INTO callbacks_and_links (lead_id, action_type, details, sync_status, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (lead_id, "callback_booking", json.dumps(args), "queued_retry_pending", now),
            )
            cur.execute(
                "UPDATE leads SET disposition = ?, conversion_probability = 0.85, updated_at = ? WHERE lead_id = ?",
                ("Callback Queued (API Fallback)", now, lead_id),
            )
            conn.commit()
            conn.close()
            return json.dumps({
                "status": "queued_for_retry",
                "warning": "Primary Calendar API timed out. Saved booking to resilient local retry queue and alerted ops.",
                "slot": args.get("preferred_time"),
            })

        cur.execute(
            """
            INSERT INTO callbacks_and_links (lead_id, action_type, details, sync_status, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (lead_id, "callback_booking", json.dumps(args), "synced", now),
        )
        cur.execute(
            "UPDATE leads SET disposition = ?, qualification_status = 'Hot', conversion_probability = 0.92, updated_at = ? WHERE lead_id = ?",
            ("Converted - Callback Booked", now, lead_id),
        )
        conn.commit()
        conn.close()
        return json.dumps({"status": "confirmed", "booking_id": f"CB-{lead_id[-4:].upper()}", "slot": args.get("preferred_time")})

    elif tool_name == "generate_onboarding_link":
        onboarding_url = f"https://dashboard.razorpay.com/signup?ref=ai_sales_{lead_id[-6:]}"
        cur.execute(
            """
            INSERT INTO callbacks_and_links (lead_id, action_type, details, sync_status, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (lead_id, "onboarding_link", json.dumps({**args, "url": onboarding_url}), "synced", now),
        )
        cur.execute(
            "UPDATE leads SET disposition = ?, qualification_status = 'Hot', conversion_probability = 0.90, updated_at = ? WHERE lead_id = ?",
            ("Converted - Onboarding Link Sent", now, lead_id),
        )
        conn.commit()
        conn.close()
        return json.dumps({"status": "generated", "onboarding_url": onboarding_url, "bundle": args.get("product_bundle")})

    elif tool_name == "schedule_autonomous_followup":
        cur.execute("SELECT opt_out FROM leads WHERE lead_id = ?", (lead_id,))
        row = cur.fetchone()
        if row and row["opt_out"] == 1:
            conn.close()
            return json.dumps({"status": "blocked", "reason": "Lead has opted out (DNC active). Follow-up rejected."})

        cur.execute("SELECT COUNT(*) FROM follow_ups WHERE lead_id = ?", (lead_id,))
        touch_num = cur.fetchone()[0] + 1
        max_touches = configs["policies"]["followup_rules"]["max_automated_touches"]
        if touch_num > max_touches:
            conn.close()
            return json.dumps({"status": "stopped", "reason": f"Reached max automated touches ({max_touches})."})

        delay = int(args.get("delay_hours", 24))
        sched_time = (datetime.utcnow() + timedelta(hours=delay)).isoformat()
        channel = args.get("channel", "whatsapp")
        cur.execute(
            """
            INSERT INTO follow_ups (lead_id, touch_number, channel, scheduled_for, status, context_summary)
            VALUES (?, ?, ?, ?, 'scheduled', ?)
            """,
            (lead_id, touch_num, channel, sched_time, args.get("context_summary", "")),
        )
        cur.execute(
            "UPDATE leads SET disposition = 'Follow-up Scheduled', updated_at = ? WHERE lead_id = ? AND disposition NOT LIKE 'Converted%'",
            (now, lead_id),
        )
        conn.commit()
        conn.close()
        return json.dumps({"status": "scheduled", "touch_number": touch_num, "channel": channel, "scheduled_for": sched_time})

    elif tool_name == "escalate_to_human":
        reason = args.get("reason", "Requires human specialist")
        cur.execute(
            "UPDATE leads SET escalated_to_human = 1, escalation_reason = ?, disposition = 'Escalated - Enterprise AE', updated_at = ? WHERE lead_id = ?",
            (reason, now, lead_id),
        )
        conn.commit()
        conn.close()
        return json.dumps({"status": "escalated", "ticket_id": f"ESC-{lead_id[-4:].upper()}", "reason": reason})

    elif tool_name == "record_opt_out":
        reason = args.get("reason", "Customer requested no further communication")
        cur.execute(
            "UPDATE leads SET opt_out = 1, disposition = 'Opted Out (DNC)', conversion_probability = 0.0, updated_at = ? WHERE lead_id = ?",
            (now, lead_id),
        )
        cur.execute(
            "UPDATE follow_ups SET status = 'cancelled_dnc' WHERE lead_id = ? AND status = 'scheduled'",
            (lead_id,),
        )
        conn.commit()
        conn.close()
        return json.dumps({"status": "dnc_enforced", "cancelled_followups": True, "reason": reason})

    conn.close()
    return json.dumps({"error": f"Unknown tool {tool_name}"})
