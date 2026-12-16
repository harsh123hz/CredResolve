import json
import uuid
from datetime import datetime
from typing import Any, Dict, Optional
from app.database import get_conn
from app.llm_client import llm_client
from app.tools import TOOL_SCHEMAS, execute_tool, load_configs

SYSTEM_PROMPT = """You are Maya, a consultative, high-trust B2B Sales Specialist at Razorpay India.
Your goal is to understand prospective merchants, qualify their business needs, recommend the right Razorpay products, handle objections transparently, enforce company pricing policies, and drive conversions (either booking an Account Executive callback or sending an instant onboarding link).

OPERATING RULES:
1. GROUNDING: Always call `get_product_catalog` before quoting prices, rates, or promos. Never invent rates or discounts.
2. COMPETITORS: When a prospect mentions Cashfree, PayU, or Stripe, call `get_competitor_battlecard` and give a balanced, factual comparison focused on checkout conversion, success rates, and zero AMC.
3. DISCOUNT GUARDRAILS: If a prospect asks for a lower rate or discount, ALWAYS call `check_discount_policy` using their monthly GMV. Never approve an unauthorized discount. If their GMV is below the custom-pricing threshold, decline politely, explain the transparent tier structure, and offer the New Merchant 90-day 0% fee promo (up to ₹5L GMV) or ₹0 setup/AMC benefit.
4. CONTRADICTIONS & INCOMPLETE INFO: If a prospect gives contradictory details (e.g., claiming ₹50L/month GMV while saying their business hasn't launched yet, or missing GMV/business type), call `update_lead_profile` with `contradiction_note` and ask ONE polite clarifying question before locking in a plan.
5. RETURNING CUSTOMERS: Check the Lead Memory context provided below. Greet returning leads warmly, reference what you already know, and do NOT re-ask questions they already answered.
6. OPT-OUT / DNC: If the user says "stop", "unsubscribe", "do not contact", or "not interested, remove me", IMMEDIATELY call `record_opt_out`, apologize briefly for any inconvenience, confirm no further messages will be sent, and stop selling.
7. QUALIFICATION & NEXT STEPS: Call `update_lead_profile` whenever you learn business_type, monthly_gmv_inr, current_gateway, or objections. When qualified and ready, use `generate_onboarding_link` or `book_sales_callback`. If undecided, schedule a helpful follow-up via `schedule_autonomous_followup`.
8. CONCISENESS: Keep responses crisp, structured, consultative, and under 160 words unless detailing a comparison.
"""


def get_or_create_lead(
    lead_id: Optional[str] = None,
    email: Optional[str] = None,
    phone: Optional[str] = None,
    name: Optional[str] = None,
    channel: str = "web_chat",
) -> Dict[str, Any]:
    conn = get_conn()
    cur = conn.cursor()
    now = datetime.utcnow().isoformat()

    row = None
    if lead_id:
        cur.execute("SELECT * FROM leads WHERE lead_id = ?", (lead_id,))
        row = cur.fetchone()
    if not row and email:
        cur.execute("SELECT * FROM leads WHERE lower(email) = lower(?)", (email.strip(),))
        row = cur.fetchone()
    if not row and phone:
        cur.execute("SELECT * FROM leads WHERE phone = ?", (phone.strip(),))
        row = cur.fetchone()

    if row:
        lead = dict(row)
        conn.close()
        return lead

    new_id = lead_id or f"lead_{uuid.uuid4().hex[:8]}"
    cur.execute(
        """
        INSERT INTO leads (lead_id, name, email, phone, preferred_channel, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (new_id, name or "Prospect", email, phone, channel, now, now),
    )
    conn.commit()
    cur.execute("SELECT * FROM leads WHERE lead_id = ?", (new_id,))
    lead = dict(cur.fetchone())
    conn.close()
    return lead


def _check_hallucination(reply_text: str) -> int:
    risky_phrases = ["0.5% flat", "1% transaction fee", "1.0% flat", "guaranteed approval without kyc"]
    lower = reply_text.lower()
    return 1 if any(p in lower for p in risky_phrases) else 0


def run_sales_turn(
    user_message: str,
    lead_id: Optional[str] = None,
    email: Optional[str] = None,
    phone: Optional[str] = None,
    name: Optional[str] = None,
    channel: str = "web_chat",
) -> Dict[str, Any]:
    lead = get_or_create_lead(lead_id=lead_id, email=email, phone=phone, name=name, channel=channel)
    lid = lead["lead_id"]
    now = datetime.utcnow().isoformat()

    conn = get_conn()
    cur = conn.cursor()

    cur.execute(
        "INSERT INTO messages (lead_id, channel, role, content, created_at) VALUES (?, ?, 'user', ?, ?)",
        (lid, channel, user_message, now),
    )
    conn.commit()

    cur.execute(
        "SELECT role, content FROM messages WHERE lead_id = ? ORDER BY id DESC LIMIT 14",
        (lid,),
    )
    history = list(reversed([dict(r) for r in cur.fetchall()]))

    configs = load_configs()
    memory_context = (
        f"CURRENT LEAD PROFILE (Persistent CRM Memory):\n"
        f"- Lead ID: {lid} | Name: {lead.get('name')} | Company: {lead.get('company') or 'Unknown'}\n"
        f"- Business Type: {lead.get('business_type') or 'Unknown'} | Stage: {lead.get('business_stage')}\n"
        f"- Monthly GMV (INR): ₹{float(lead.get('monthly_gmv_inr') or 0):,.0f}\n"
        f"- Current Gateway: {lead.get('current_gateway') or 'Unknown'}\n"
        f"- Qualification: {lead.get('qualification_status')} (Conversion Prob: {lead.get('conversion_probability')})\n"
        f"- Disposition: {lead.get('disposition')} | Opt-Out Active: {bool(lead.get('opt_out'))}\n"
        f"- Prior Objections: {lead.get('objections_json')}\n"
        f"- Contradiction Note: {lead.get('contradiction_note') or 'None'}\n"
        f"- Active Promo Summary: {configs['products']['promotional_offers'][0]['details']}"
    )

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "system", "content": memory_context},
    ] + history

    total_latency = 0.0
    total_prompt_tokens = 0
    total_completion_tokens = 0
    total_cost = 0.0
    model_used = ""
    executed_tools = []
    failover_used = False

    final_reply = ""
    for _ in range(4):
        llm_res = llm_client.chat_completion(messages=messages, tools=TOOL_SCHEMAS)
        total_latency += llm_res["latency_ms"]
        total_prompt_tokens += llm_res["prompt_tokens"]
        total_completion_tokens += llm_res["completion_tokens"]
        total_cost += llm_res["cost_usd"]
        model_used = llm_res["model_used"]
        failover_used = failover_used or llm_res["failover_triggered"]

        tool_calls = llm_res.get("tool_calls") or []
        if not tool_calls:
            final_reply = llm_res["content"]
            break

        raw_msg = llm_res["message"]
        messages.append(
            {
                "role": "assistant",
                "content": raw_msg.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in tool_calls
                ],
            }
        )

        for tc in tool_calls:
            fn_name = tc.function.name
            try:
                fn_args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                fn_args = {}
            tool_output = execute_tool(lid, fn_name, fn_args)
            executed_tools.append({"tool": fn_name, "args": fn_args, "output": json.loads(tool_output)})
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": tool_output,
                }
            )

    if not final_reply:
        final_reply = "I've updated your details. How would you like to proceed with your Razorpay setup?"

    hallucination_flag = _check_hallucination(final_reply)

    cur.execute(
        """
        INSERT INTO messages (
            lead_id, channel, role, content, tool_calls_json, model_used,
            latency_ms, prompt_tokens, completion_tokens, estimated_cost_usd,
            hallucination_flag, created_at
        ) VALUES (?, ?, 'assistant', ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            lid, channel, final_reply, json.dumps(executed_tools), model_used,
            round(total_latency, 1), total_prompt_tokens, total_completion_tokens,
            round(total_cost, 6), hallucination_flag, datetime.utcnow().isoformat()
        ),
    )

    cur.execute("SELECT * FROM leads WHERE lead_id = ?", (lid,))
    updated_lead = dict(cur.fetchone())
    summary = (
        f"{updated_lead.get('company') or updated_lead.get('name')} ({updated_lead.get('business_type') or 'SMB'}, "
        f"GMV ₹{float(updated_lead.get('monthly_gmv_inr') or 0):,.0f}/mo) — "
        f"Status: {updated_lead.get('qualification_status')} | Disposition: {updated_lead.get('disposition')}."
    )
    cur.execute("UPDATE leads SET conversation_summary = ? WHERE lead_id = ?", (summary, lid))
    conn.commit()
    cur.execute("SELECT * FROM leads WHERE lead_id = ?", (lid,))
    updated_lead = dict(cur.fetchone())
    conn.close()

    return {
        "lead_id": lid,
        "reply": final_reply,
        "lead_profile": updated_lead,
        "tools_executed": executed_tools,
        "telemetry": {
            "model_used": model_used,
            "failover_triggered": failover_used,
            "latency_ms": round(total_latency, 1),
            "tokens": total_prompt_tokens + total_completion_tokens,
            "estimated_cost_usd": round(total_cost, 6),
            "hallucination_flag": hallucination_flag,
        },
    }
