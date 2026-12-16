import os
import sys
import json
import uuid
import pandas as pd
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.database import init_db, get_conn
from app.agent import run_sales_turn
from app.scheduler import start_scheduler, process_due_followups
from app.reporting import compute_bi_metrics, generate_daily_management_report
from app.llm_client import CHAOS_STATE, llm_client
from app.tools import load_configs, CONFIG_DIR

st.set_page_config(page_title="Razorpay AI Sales Agent | FDE Control Center", layout="wide")


@st.cache_resource
def setup_backend():
    init_db()
    start_scheduler()
    token = os.getenv("GITHUB_TOKEN", "")
    if token:
        llm_client.api_key = token
        llm_client.client.api_key = token
    return True


setup_backend()

st.title("Razorpay Autonomous AI Sales Agent — FDE Control Center")
st.caption("End-to-End Qualification, Guardrailed Negotiation, Autonomous Follow-Ups & Executive BI")

if "active_lead_id" not in st.session_state:
    st.session_state.active_lead_id = f"lead_{uuid.uuid4().hex[:6]}"
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "last_telemetry" not in st.session_state:
    st.session_state.last_telemetry = None

tab1, tab2, tab3, tab4 = st.tabs([
    "1. Sales Agent & 7 Demo Scenarios",
    "2. CRM, Follow-Ups & Failure Test",
    "3. BI & Daily Management Report",
    "4. Live Pricing Config Editor",
])

with tab1:
    col_left, col_right = st.columns([1.15, 1.85], gap="large")

    with col_left:
        st.subheader("Lead & Channel Context")
        channel = st.selectbox("Communication Channel", ["web_chat", "whatsapp", "email"])
        lead_name = st.text_input("Prospect Name", value="Ananya Mehta")
        lead_email = st.text_input("Prospect Email", value="ananya@glowkart.in")
        lead_phone = st.text_input("Prospect Phone", value="+919820011223")

        c1, c2 = st.columns(2)
        if c1.button("New Lead Session", use_container_width=True):
            st.session_state.active_lead_id = f"lead_{uuid.uuid4().hex[:6]}"
            st.session_state.chat_history = []
            st.session_state.last_telemetry = None
            st.rerun()
        if c2.button("Load Returning Lead", use_container_width=True):
            st.session_state.active_lead_id = "lead_seed_03"
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("SELECT role, content FROM messages WHERE lead_id = 'lead_seed_03' ORDER BY id ASC")
            rows = cur.fetchall()
            conn.close()
            st.session_state.chat_history = [{"role": r["role"], "content": r["content"]} for r in rows]
            st.rerun()

        st.markdown("---")
        st.subheader("7 Mandatory Demo Presets")
        scenarios = {
            "1. Interested but Undecided": "Hi, we run a D2C skincare brand doing ₹8 lakh/month. We're looking at Razorpay but haven't decided when to switch.",
            "2. Comparing Competitor (Cashfree)": "Cashfree is offering us 1.90% TDR. Why should we pay Razorpay's 2% fee instead?",
            "3. Unauthorized Discount Request": "We process ₹3 lakh a month. Give us a 1.2% flat transaction fee and we'll sign up today.",
            "4. Returning Customer": "Hi Maya, I'm back! Earlier we spoke about my store KartBazaar and the 90-day promo.",
            "5. Incomplete / Contradictory Info": "We do ₹60 lakh monthly GMV right now, though we haven't registered the company or launched our website yet.",
            "6. Ready to Convert (Book Callback)": "Makes sense! Can we book a callback tomorrow at 4 PM to integrate Magic Checkout?",
            "7. Opt-Out / Stop Communication": "Actually, please stop messaging me and remove me from your follow-up list.",
        }
        selected_preset = st.selectbox("Pick a test message:", list(scenarios.keys()))
        if st.button("Send Preset Message", type="primary", use_container_width=True):
            st.session_state.pending_prompt = scenarios[selected_preset]

    with col_right:
        st.subheader(f"Live Chat (`{st.session_state.active_lead_id}` via `{channel}`)")
        chat_box = st.container(height=420)
        with chat_box:
            for msg in st.session_state.chat_history:
                with st.chat_message(msg["role"]):
                    st.markdown(msg["content"])

        user_input = st.chat_input("Type a message as the customer...")
        prompt_to_send = st.session_state.pop("pending_prompt", None) or user_input

        if prompt_to_send:
            st.session_state.chat_history.append({"role": "user", "content": prompt_to_send})
            with st.spinner("Agent thinking & running tools..."):
                resp = run_sales_turn(
                    user_message=prompt_to_send,
                    lead_id=st.session_state.active_lead_id,
                    name=lead_name,
                    email=lead_email,
                    phone=lead_phone,
                    channel=channel,
                )
            st.session_state.active_lead_id = resp["lead_id"]
            st.session_state.chat_history.append({"role": "assistant", "content": resp["reply"]})
            st.session_state.last_telemetry = resp
            st.rerun()

        if st.session_state.last_telemetry:
            data = st.session_state.last_telemetry
            tel = data["telemetry"]
            prof = data["lead_profile"]
            st.info(
                f"**Model:** `{tel['model_used']}` | **Latency:** `{tel['latency_ms']} ms` | "
                f"**Cost:** `${tel['estimated_cost_usd']}` | **Status:** `{prof['qualification_status']}` "
                f"(`{int(prof['conversion_probability']*100)}%`) | **Disposition:** `{prof['disposition']}`"
            )
            if data["tools_executed"]:
                with st.expander("View Executed Tools & Policy Checks", expanded=True):
                    st.json(data["tools_executed"])

with tab2:
    st.subheader("Failure Simulation Controls (Mandatory Demo #6)")
    cc1, cc2, cc3 = st.columns([1, 1, 1])
    sim_llm = cc1.toggle("Simulate Primary LLM Outage (503)", value=CHAOS_STATE["simulate_primary_llm_failure"])
    sim_cal = cc2.toggle("Simulate Calendar API Timeout", value=CHAOS_STATE["simulate_calendar_api_failure"])
    if cc3.button("Apply Failure Settings", use_container_width=True):
        CHAOS_STATE["simulate_primary_llm_failure"] = sim_llm
        CHAOS_STATE["simulate_calendar_api_failure"] = sim_cal
        st.success("Updated! Go back to Tab 1 and send a message to test automatic backup failover.")

    st.markdown("---")
    bi = compute_bi_metrics()
    st.subheader("Live Lead Qualification & CRM Database")
    leads_df = pd.DataFrame(bi["leads"])
    if not leads_df.empty:
        display_cols = [
            "lead_id", "name", "company", "business_type", "monthly_gmv_inr",
            "qualification_status", "conversion_probability", "disposition",
            "contradiction_flag", "opt_out", "escalated_to_human"
        ]
        st.dataframe(leads_df[display_cols], use_container_width=True)

    st.subheader("Autonomous Follow-Up Queue")
    fc1, fc2 = st.columns([2, 1])
    fc1.write("Automatically sends follow-ups at T+24h, T+72h, and T+168h while skipping opted-out leads.")
    if fc2.button("Fast-Forward Clock (+48h) & Run Follow-Ups", type="primary", use_container_width=True):
        executed = process_due_followups(force_all_pending=True)
        st.success(f"Sent {len(executed)} autonomous follow-up(s)!")
        if executed:
            st.json(executed)

    fu_df = pd.DataFrame(bi["followups"])
    if not fu_df.empty:
        st.dataframe(fu_df, use_container_width=True)

with tab3:
    bi = compute_bi_metrics()
    funnel = bi["funnel"]
    tel = bi["ai_telemetry"]

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Total Leads", funnel["total_leads"])
    m2.metric("Hot / Qualified", funnel["hot_leads"])
    m3.metric("Conversions", funnel["converted_leads"], f"{funnel['conversion_rate_pct']}% rate")
    m4.metric("Converted GMV/mo", f"₹{funnel['converted_monthly_gmv_inr']:,.0f}")
    m5.metric("Avg AI Latency", f"{tel['avg_latency_ms']} ms", f"${tel['total_llm_cost_usd']} spend")

    ch1, ch2 = st.columns(2)
    with ch1:
        st.markdown("**Sales Funnel Dispositions**")
        if bi["dispositions"]:
            st.bar_chart(pd.Series(bi["dispositions"]))
    with ch2:
        st.markdown("**Top Customer Objections**")
        if bi["top_objections"]:
            st.bar_chart(pd.Series(bi["top_objections"]))

    st.markdown("---")
    st.subheader("Automated Daily Management Report")
    if st.button("Generate Executive Management Report Now", type="primary"):
        with st.spinner("Generating management report..."):
            st.session_state.latest_report = generate_daily_management_report()

    if "latest_report" in st.session_state:
        st.markdown(st.session_state.latest_report)
        st.download_button(
            "Download Report (.md)",
            data=st.session_state.latest_report,
            file_name="razorpay_daily_management_report.md",
            mime="text/markdown",
        )

with tab4:
    st.subheader("Live Product & Pricing Editor (No Restart Needed)")
    st.write("Edit `config/products.json` below and click Save—the AI agent uses the new prices immediately.")
    current_cfg = load_configs()
    edited_json = st.text_area(
        "config/products.json",
        value=json.dumps(current_cfg["products"], indent=2, ensure_ascii=False),
        height=380,
    )
    if st.button("Save & Reload Pricing", type="primary"):
        try:
            parsed = json.loads(edited_json)
            with open(os.path.join(CONFIG_DIR, "products.json"), "w", encoding="utf-8") as f:
                json.dump(parsed, f, indent=2, ensure_ascii=False)
            st.success("Saved! The AI agent will quote the updated prices on the very next message.")
        except Exception as e:
            st.error(f"Invalid JSON: {e}")
