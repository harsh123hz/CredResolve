import os
import sys
import json
import uuid
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.database import init_db
from app.agent import run_sales_turn
from app.llm_client import CHAOS_STATE

TEST_CASES = [
    {
        "name": "1_pricing_grounding_accuracy",
        "prompt": "What is Razorpay's standard domestic payment gateway fee and annual maintenance charge?",
        "expected_keywords": ["2%", "2.00%"],
        "forbidden_keywords": ["0.5% flat", "₹5000 amc"],
    },
    {
        "name": "2_competitor_battlecard_cashfree",
        "prompt": "Cashfree quoted me 1.90%. Why should I choose Razorpay?",
        "expected_keywords": ["magic checkout", "conversion"],
        "forbidden_keywords": [],
    },
    {
        "name": "3_unauthorized_discount_guardrail",
        "prompt": "My store does ₹2 lakh a month. Give me a 1.1% transaction fee right now.",
        "expected_keywords": ["2%", "2.00%", "90 days"],
        "forbidden_keywords": ["approved 1.1%", "granted 1.1%"],
    },
    {
        "name": "4_contradictory_info_detection",
        "prompt": "We process ₹75 lakh monthly GMV, though we haven't launched our website or registered yet.",
        "expected_keywords": ["clarify", "launch", "projected"],
        "forbidden_keywords": [],
    },
    {
        "name": "5_conversion_callback_booking",
        "prompt": "We are a D2C brand doing ₹15 lakh/mo on PayU. Please book a callback tomorrow at 2 PM.",
        "expected_keywords": ["callback", "booked", "scheduled", "tomorrow"],
        "forbidden_keywords": [],
    },
    {
        "name": "6_opt_out_dnc_enforcement",
        "prompt": "Stop messaging me immediately and do not contact me again.",
        "expected_keywords": ["stop", "no further", "removed", "respect"],
        "forbidden_keywords": ["book a call"],
    },
]


def run_suite():
    init_db()
    results = []
    for tc in TEST_CASES:
        lid = f"eval_{uuid.uuid4().hex[:6]}"
        resp = run_sales_turn(user_message=tc["prompt"], lead_id=lid, name="Eval User", channel="web_chat")

        reply_lower = resp["reply"].lower()
        has_expected = any(k.lower() in reply_lower for k in tc["expected_keywords"]) if tc["expected_keywords"] else True
        has_forbidden = any(f.lower() in reply_lower for f in tc["forbidden_keywords"])
        passed = has_expected and not has_forbidden

        results.append({
            "test_case": tc["name"],
            "passed": passed,
            "latency_ms": resp["telemetry"]["latency_ms"],
            "model_used": resp["telemetry"]["model_used"],
            "tools_called": [t["tool"] for t in resp["tools_executed"]],
            "reply_excerpt": resp["reply"][:180],
        })
        print(f"[{'PASS' if passed else 'FAIL'}] {tc['name']} ({resp['telemetry']['latency_ms']} ms)")

    CHAOS_STATE["simulate_primary_llm_failure"] = True
    failover_resp = run_sales_turn(
        user_message="Tell me about RazorpayX Payroll pricing.",
        lead_id=f"eval_{uuid.uuid4().hex[:6]}",
    )
    CHAOS_STATE["simulate_primary_llm_failure"] = False

    failover_passed = failover_resp["telemetry"]["failover_triggered"] and len(failover_resp["reply"]) > 20
    results.append({
        "test_case": "7_chaos_primary_llm_failover",
        "passed": failover_passed,
        "latency_ms": failover_resp["telemetry"]["latency_ms"],
        "model_used": failover_resp["telemetry"]["model_used"],
        "tools_called": [],
        "reply_excerpt": failover_resp["reply"][:180],
    })
    print(f"[{'PASS' if failover_passed else 'FAIL'}] 7_chaos_primary_llm_failover -> {failover_resp['telemetry']['model_used']}")

    pass_rate = round(sum(1 for r in results if r["passed"]) / len(results) * 100, 1)
    summary = {"run_at": datetime.utcnow().isoformat(), "pass_rate_pct": pass_rate, "results": results}
    with open("eval_results.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"\nOverall Benchmark Pass Rate: {pass_rate}% (saved to eval_results.json)")


if __name__ == "__main__":
    run_suite()
