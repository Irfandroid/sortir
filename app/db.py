from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS leads (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    source TEXT NOT NULL,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    company TEXT,
    message TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new',
    score INTEGER,
    priority TEXT,
    route TEXT,
    analysis_json TEXT,
    draft_subject TEXT,
    draft_body TEXT,
    decision_note TEXT,
    decided_at TEXT
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_id TEXT NOT NULL,
    type TEXT NOT NULL,
    detail_json TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (lead_id) REFERENCES leads (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_leads_status ON leads(status);
CREATE INDEX IF NOT EXISTS idx_events_lead ON events(lead_id, id);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(path: Path) -> None:
    with connect(path) as conn:
        conn.executescript(SCHEMA)


SEED_LEADS = [
    {
        "id": "ld_northstar",
        "minutes_ago": 14,
        "source": "web_form",
        "name": "Maya Chen",
        "email": "maya@northstarlogistics.example",
        "company": "Northstar Logistics",
        "message": (
            "We are a 40-person freight forwarder and our AP team spends two days a week "
            "keying invoices into NetSuite. We have budget approved for a Q1 project and "
            "want a demo this week. Can you support a three-way match against purchase orders?"
        ),
    },
    {
        "id": "ld_rizky",
        "minutes_ago": 38,
        "source": "whatsapp",
        "name": "Rizky Pratama",
        "email": "rizky@kopinusantara.example",
        "company": "Kopi Nusantara",
        "message": (
            "Halo, kami punya 12 outlet kopi dan admin masih membalas WhatsApp satu per satu. "
            "Kami mau otomatiskan jawaban menu, jam buka, dan reservasi. Budget sekitar 30 juta "
            "IDR, bisa mulai bulan ini. Bisa dibantu?"
        ),
    },
    {
        "id": "ld_larkspur",
        "minutes_ago": 61,
        "source": "email",
        "name": "Priya Nair",
        "email": "priya@larkspurstudio.example",
        "company": "Larkspur Studio",
        "message": (
            "Our current vendor's sync has been broken since Friday. Orders are not reaching "
            "our fulfilment sheet and we are manually copying them today. This is urgent. "
            "Can someone look at it this morning?"
        ),
    },
    {
        "id": "ld_cobalt",
        "minutes_ago": 95,
        "source": "web_form",
        "name": "Elena Rossi",
        "email": "elena@cobaltfreight.example",
        "company": "Cobalt Freight",
        "message": (
            "We are evaluating tools that extract line items from PDF invoices. We do not have "
            "a budget yet and are comparing three options over the next few months. What makes "
            "your approach different?"
        ),
    },
    {
        "id": "ld_brightline",
        "minutes_ago": 140,
        "source": "email",
        "name": "Daniel Okafor",
        "email": "daniel@brightlinedental.example",
        "company": "Brightline Dental",
        "message": (
            "We run three dental clinics and miss a lot of after-hours appointment requests. "
            "How much would a website chat assistant cost? We are planning for next quarter, "
            "so this is early pricing research."
        ),
    },
    {
        "id": "ld_meridian",
        "minutes_ago": 190,
        "source": "email",
        "name": "Sarah Kim",
        "email": "sarah@meridianlegal.example",
        "company": "Meridian Legal",
        "message": (
            "Before we book a call, can you complete our supplier security questionnaire? "
            "We are also interested in contract review automation, but the questionnaire is "
            "the gate for procurement."
        ),
    },
    {
        "id": "ld_halcyon",
        "minutes_ago": 260,
        "source": "email",
        "name": "Tom Becker",
        "email": "tom@halcyonventures.example",
        "company": "Halcyon Ventures",
        "message": (
            "We advise early-stage founders and could refer clients who need AI builds. "
            "Would you offer a referral fee? This is not urgent, just exploring a partnership "
            "for later this year."
        ),
    },
    {
        "id": "ld_spam",
        "minutes_ago": 310,
        "source": "web_form",
        "name": "Growth Team",
        "email": "offers@growthblast.example",
        "company": "GrowthBlast",
        "message": (
            "Congratulations! You have been selected for a guaranteed first-page ranking. "
            "Reply now to claim your free SEO audit and a limited-time 80% discount."
        ),
    },
]


def seed_demo(path: Path) -> int:
    with connect(path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
        if count:
            return 0
        now = datetime.now(timezone.utc)
        for item in SEED_LEADS:
            created = (now - timedelta(minutes=item["minutes_ago"])).isoformat(timespec="seconds")
            conn.execute(
                """
                INSERT INTO leads (id, created_at, updated_at, source, name, email, company, message)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["id"],
                    created,
                    created,
                    item["source"],
                    item["name"],
                    item["email"],
                    item["company"],
                    item["message"],
                ),
            )
        return len(SEED_LEADS)
