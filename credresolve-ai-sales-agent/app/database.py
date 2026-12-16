import os
import sqlite3
import json
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()
DB_PATH = os.getenv("DATABASE_PATH", "sales_agent.db")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_conn()
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS leads (
            lead_id TEXT PRIMARY KEY,
            name TEXT,
            email TEXT,
            phone TEXT,
            company TEXT,
            business_type TEXT,
            business_stage TEXT DEFAULT 'active',
            monthly_gmv_inr REAL DEFAULT 0,
            current_gateway TEXT,
            preferred_channel TEXT DEFAULT 'web_chat',
            recommended_product TEXT,
            qualification_status TEXT DEFAULT 'New',
            conversion_probability REAL DEFAULT 0.15,
            disposition TEXT DEFAULT 'In Progress',
            objections_json TEXT DEFAULT '[]',
            contradiction_flag INTEGER DEFAULT 0,
            contradiction_note TEXT,
            opt_out INTEGER DEFAULT 0,
            escalated_to_human INTEGER DEFAULT 0,
            escalation_reason TEXT,
            conversation_summary TEXT DEFAULT '',
            created_at TEXT,
            updated_at TEXT
        );

        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lead_id TEXT,
            channel TEXT,
            role TEXT,
            content TEXT,
            tool_calls_json TEXT DEFAULT '[]',
            model_used TEXT,
            latency_ms REAL DEFAULT 0,
            prompt_tokens INTEGER DEFAULT 0,
            completion_tokens INTEGER DEFAULT 0,
            estimated_cost_usd REAL DEFAULT 0,
            hallucination_flag INTEGER DEFAULT 0,
            created_at TEXT
        );

        CREATE TABLE IF NOT EXISTS follow_ups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lead_id TEXT,
            touch_number INTEGER DEFAULT 1,
            channel TEXT,
            scheduled_for TEXT,
            status TEXT DEFAULT 'scheduled',
            context_summary TEXT,
            generated_message TEXT,
            executed_at TEXT
        );

        CREATE TABLE IF NOT EXISTS callbacks_and_links (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lead_id TEXT,
            action_type TEXT,
            details TEXT,
            sync_status TEXT DEFAULT 'synced',
            created_at TEXT
        );

        CREATE TABLE IF NOT EXISTS eval_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_timestamp TEXT,
            scenario_name TEXT,
            passed INTEGER,
            score REAL,
            details TEXT
        );
        """
    )
    conn.commit()

    cur.execute("SELECT COUNT(*) FROM leads")
    if cur.fetchone()[0] == 0:
        _seed_initial_data(conn)

    conn.close()


def _seed_initial_data(conn: sqlite3.Connection) -> None:
    now = datetime.utcnow()
    seed_leads = [
        (
            "lead_seed_01", "Aarav Sharma", "aarav@urbanthreads.in", "+919811100001",
            "UrbanThreads D2C", "D2C Apparel", "active", 1800000, "Cashfree",
            "whatsapp", "Magic Checkout + Payment Gateway", "Hot", 0.86,
            "Converted - Onboarding Link Sent", json.dumps(["Competitor rate comparison"]),
            0, None, 0, 0, None,
            "D2C brand doing ₹18L/mo on Cashfree. Pitched Magic Checkout RTO reduction + 1.85% custom tier. Converted via onboarding link.",
            (now - timedelta(days=2)).isoformat(), (now - timedelta(hours=5)).isoformat()
        ),
        (
            "lead_seed_02", "Priya Nair", "priya@cloudpulse.io", "+919811100002",
            "CloudPulse SaaS", "B2B SaaS", "active", 3200000, "Stripe",
            "email", "Payment Gateway + Subscriptions + RazorpayX", "Hot", 0.91,
            "Converted - Callback Booked", json.dumps(["International card FX fees"]),
            0, None, 0, 0, None,
            "SaaS startup doing ₹32L/mo moving from Stripe India for UPI Autopay & domestic cards. Booked AE callback.",
            (now - timedelta(days=3)).isoformat(), (now - timedelta(hours=8)).isoformat()
        ),
        (
            "lead_seed_03", "Rohan Verma", "rohan@kartbazaar.com", "+919811100003",
            "KartBazaar", "E-commerce", "active", 400000, "PayU",
            "web_chat", "Razorpay Payment Gateway", "Warm", 0.52,
            "Follow-up Scheduled", json.dumps(["Unauthorized discount request", "2% TDR feels high"]),
            0, None, 0, 0, None,
            "Requested 1.3% rate at ₹4L/mo GMV. Declined unauthorized discount per policy; offered 90-day 0% new merchant promo. Follow-up queued.",
            (now - timedelta(days=1)).isoformat(), (now - timedelta(hours=3)).isoformat()
        ),
        (
            "lead_seed_04", "Sneha Kulkarni", "sneha@freshbox.in", "+919811100004",
            "FreshBox Foods", "D2C Food", "active", 950000, "Cashfree",
            "whatsapp", "Magic Checkout", "Warm", 0.44,
            "Lost - Competitor Pricing", json.dumps(["Competitor rate comparison", "Switching effort"]),
            0, None, 0, 0, None,
            "Stayed with Cashfree due to existing ERP plugin lock-in despite Magic Checkout demo.",
            (now - timedelta(days=4)).isoformat(), (now - timedelta(days=1)).isoformat()
        ),
        (
            "lead_seed_05", "Vikram Malhotra", "vikram@finbridge.co", "+919811100005",
            "FinBridge Marketplace", "Marketplace", "active", 15000000, "PayU",
            "email", "Optimizer + Route + RazorpayX", "Hot", 0.89,
            "Escalated - Enterprise AE", json.dumps(["Interchange-plus custom pricing"]),
            0, None, 0, 1, "Enterprise GMV ₹1.5Cr/mo requesting custom Interchange-Plus contract.",
            "High-value marketplace processing ₹1.5Cr/mo. Qualified and escalated to Senior Enterprise AE.",
            (now - timedelta(days=1)).isoformat(), (now - timedelta(hours=2)).isoformat()
        ),
        (
            "lead_seed_06", "Kabir Das", "kabir@solostudio.in", "+919811100006",
            "SoloStudio Design", "Freelancer", "active", 120000, "None",
            "whatsapp", "Payment Links + PG Standard", "Cold", 0.12,
            "Opted Out (DNC)", json.dumps(["Not ready right now"]),
            0, None, 1, 0, None,
            "Freelancer requested no further messages. DNC flag enabled and all follow-ups cancelled.",
            (now - timedelta(days=2)).isoformat(), (now - timedelta(hours=12)).isoformat()
        )
    ]

    cur = conn.cursor()
    cur.executemany(
        """
        INSERT INTO leads (
            lead_id, name, email, phone, company, business_type, business_stage,
            monthly_gmv_inr, current_gateway, preferred_channel, recommended_product,
            qualification_status, conversion_probability, disposition, objections_json,
            contradiction_flag, contradiction_note, opt_out, escalated_to_human,
            escalation_reason, conversation_summary, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        seed_leads,
    )

    sample_msgs = [
        ("lead_seed_01", "whatsapp", "assistant", "Switched to Magic Checkout pitch.", "[]", "openai/gpt-4o-mini", 840.0, 920, 165, 0.00024, 0, now.isoformat()),
        ("lead_seed_02", "email", "assistant", "Booked AE callback for tomorrow 3 PM.", "[]", "openai/gpt-4o-mini", 910.0, 1050, 190, 0.00027, 0, now.isoformat()),
        ("lead_seed_03", "web_chat", "assistant", "Explained volume tiers and 90-day 0% promo.", "[]", "meta/Llama-3.3-70B-Instruct", 1120.0, 980, 210, 0.00031, 0, now.isoformat()),
        ("lead_seed_05", "email", "assistant", "Escalated ₹1.5Cr GMV lead to Enterprise AE.", "[]", "openai/gpt-4o-mini", 790.0, 890, 150, 0.00022, 0, now.isoformat()),
    ]
    cur.executemany(
        """
        INSERT INTO messages (
            lead_id, channel, role, content, tool_calls_json, model_used,
            latency_ms, prompt_tokens, completion_tokens, estimated_cost_usd,
            hallucination_flag, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        sample_msgs,
    )

    cur.execute(
        """
        INSERT INTO follow_ups (lead_id, touch_number, channel, scheduled_for, status, context_summary)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            "lead_seed_03", 1, "web_chat",
            (now + timedelta(hours=24)).isoformat(), "scheduled",
            "Follow up with KartBazaar (₹4L GMV) on activating the 90-day 0% platform fee promo."
        ),
    )
    conn.commit()
