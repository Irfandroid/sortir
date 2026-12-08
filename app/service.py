from __future__ import annotations

import json
import statistics
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from .db import connect, now_iso
from .llm import LLMClient
from .models import (
    Analysis,
    Decision,
    Draft,
    LeadIntake,
    OutputValidationError,
    Triage,
    detect_injection,
    parse_analysis,
    parse_draft,
)
from .prompts import (
    ANALYSIS_SYSTEM,
    DRAFT_SYSTEM,
    build_analysis_prompt,
    build_draft_prompt,
)
from .scoring import build_triage


class NotFoundError(LookupError):
    pass


class ConflictError(RuntimeError):
    pass


def _event(conn, lead_id: str, event_type: str, detail: dict | None = None) -> None:
    conn.execute(
        "INSERT INTO events (lead_id, type, detail_json, created_at) VALUES (?, ?, ?, ?)",
        (lead_id, event_type, json.dumps(detail or {}, ensure_ascii=False), now_iso()),
    )


def _row_to_lead(row) -> dict[str, Any]:
    data = dict(row)
    payload = json.loads(data.pop("analysis_json") or "null")
    data["analysis"] = payload.get("analysis") if payload else None
    data["triage"] = payload.get("triage") if payload else None
    data["injection_risk"] = bool(payload.get("injection_risk")) if payload else False
    data["draft"] = (
        {"subject": data["draft_subject"], "body": data["draft_body"]}
        if data.get("draft_subject") and data.get("draft_body")
        else None
    )
    data.pop("draft_subject", None)
    data.pop("draft_body", None)
    return data


def get_lead(conn, lead_id: str) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
    if not row:
        raise NotFoundError("Lead not found.")
    return _row_to_lead(row)


def list_leads(conn, status: str = "open", query: str = "") -> list[dict[str, Any]]:
    where = []
    params: list[Any] = []
    if status == "open":
        where.append("status IN ('new', 'analyzed', 'drafted')")
    elif status == "cleared":
        where.append("status = 'approved'")
    elif status in {"rejected", "spam"}:
        where.append("status = ?")
        params.append(status)
    if query.strip():
        like = f"%{query.strip()}%"
        where.append("(name LIKE ? OR company LIKE ? OR message LIKE ?)")
        params.extend([like, like, like])
    clause = f"WHERE {' AND '.join(where)}" if where else ""
    rows = conn.execute(
        f"""
        SELECT * FROM leads {clause}
        ORDER BY
            CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END,
            created_at DESC
        LIMIT 100
        """,
        params,
    ).fetchall()
    return [_row_to_lead(row) for row in rows]


def audit_events(conn, lead_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT id, type, detail_json, created_at FROM events WHERE lead_id = ? ORDER BY id ASC",
        (lead_id,),
    ).fetchall()
    return [
        {
            "id": row["id"],
            "type": row["type"],
            "detail": json.loads(row["detail_json"] or "{}"),
            "created_at": row["created_at"],
        }
        for row in rows
    ]


def stats(conn) -> dict[str, Any]:
    counts = {
        row["status"]: row["count"]
        for row in conn.execute("SELECT status, COUNT(*) AS count FROM leads GROUP BY status")
    }
    open_count = sum(counts.get(status, 0) for status in ("new", "analyzed", "drafted"))
    high = conn.execute(
        "SELECT COUNT(*) FROM leads WHERE priority = 'high' AND status IN ('new', 'analyzed', 'drafted')"
    ).fetchone()[0]
    review = conn.execute(
        "SELECT COUNT(*) FROM leads WHERE status IN ('analyzed', 'drafted')"
    ).fetchone()[0]
    today = datetime.now(UTC).date().isoformat()
    cleared_today = conn.execute(
        "SELECT COUNT(*) FROM leads WHERE status = 'approved' AND substr(decided_at, 1, 10) = ?",
        (today,),
    ).fetchone()[0]
    decided = conn.execute(
        "SELECT created_at, decided_at FROM leads WHERE decided_at IS NOT NULL"
    ).fetchall()
    minutes = []
    for row in decided:
        try:
            start = datetime.fromisoformat(row["created_at"])
            end = datetime.fromisoformat(row["decided_at"])
            minutes.append(max(0, int((end - start).total_seconds() // 60)))
        except (TypeError, ValueError):
            continue
    median_minutes = int(statistics.median(minutes)) if minutes else None
    return {
        "open": open_count,
        "high": high,
        "review": review,
        "cleared_today": cleared_today,
        "median_response_minutes": median_minutes,
        "total": sum(counts.values()),
    }


def create_lead(conn, intake: LeadIntake) -> dict[str, Any]:
    lead_id = f"ld_{uuid4().hex[:10]}"
    timestamp = now_iso()
    with conn:
        conn.execute(
            """
            INSERT INTO leads (id, created_at, updated_at, source, name, email, company, message)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                lead_id,
                timestamp,
                timestamp,
                intake.source,
                intake.name,
                intake.email,
                intake.company,
                intake.message,
            ),
        )
        _event(conn, lead_id, "received", {"source": intake.source})
    return get_lead(conn, lead_id)


def _call_with_repair(llm: LLMClient, system: str, prompt: str, parse):
    try:
        return parse(llm.generate_json(system, prompt))
    except OutputValidationError as first:
        retry_prompt = f"{prompt}\n\nYour previous reply was rejected: {first}\nFix that problem and return JSON only."
        return parse(llm.generate_json(system, retry_prompt))


def analyze_lead(conn, lead_id: str, llm: LLMClient) -> dict[str, Any]:
    lead = get_lead(conn, lead_id)
    if lead["status"] in {"approved", "rejected", "spam"}:
        raise ConflictError("This lead already has a final decision.")
    injection = detect_injection(lead["message"])
    prompt = build_analysis_prompt(lead)

    def parse(raw):
        return parse_analysis(raw, lead["message"])

    analysis: Analysis = _call_with_repair(llm, ANALYSIS_SYSTEM, prompt, parse)
    triage: Triage = build_triage(analysis, injection_risk=injection)
    payload = {
        "analysis": analysis.model_dump(),
        "triage": triage.model_dump(),
        "injection_risk": injection,
    }
    with conn:
        conn.execute(
            """
            UPDATE leads
            SET status = 'analyzed', score = ?, priority = ?, route = ?,
                analysis_json = ?, draft_subject = NULL, draft_body = NULL, updated_at = ?
            WHERE id = ?
            """,
            (
                triage.score,
                triage.priority,
                triage.route,
                json.dumps(payload, ensure_ascii=False),
                now_iso(),
                lead_id,
            ),
        )
        _event(conn, lead_id, "analyzed", {"score": triage.score, "route": triage.route})
    return get_lead(conn, lead_id)


def generate_draft(conn, lead_id: str, llm: LLMClient) -> dict[str, Any]:
    lead = get_lead(conn, lead_id)
    if lead["status"] in {"approved", "rejected", "spam"}:
        raise ConflictError("This lead already has a final decision.")
    if not lead["analysis"]:
        raise ConflictError("Analyse the lead before drafting a reply.")
    prompt = build_draft_prompt(lead, lead["analysis"], lead["triage"] or {})

    def parse(raw):
        return parse_draft(raw)

    draft: Draft = _call_with_repair(llm, DRAFT_SYSTEM, prompt, parse)
    with conn:
        conn.execute(
            "UPDATE leads SET status = 'drafted', draft_subject = ?, draft_body = ?, updated_at = ? WHERE id = ?",
            (draft.subject, draft.body, now_iso(), lead_id),
        )
        _event(conn, lead_id, "draft_generated", {"subject": draft.subject})
    return get_lead(conn, lead_id)


def save_draft(conn, lead_id: str, draft: Draft) -> dict[str, Any]:
    lead = get_lead(conn, lead_id)
    if lead["status"] in {"approved", "rejected", "spam"}:
        raise ConflictError("This lead already has a final decision.")
    with conn:
        conn.execute(
            "UPDATE leads SET status = 'drafted', draft_subject = ?, draft_body = ?, updated_at = ? WHERE id = ?",
            (draft.subject, draft.body, now_iso(), lead_id),
        )
        _event(conn, lead_id, "draft_edited", {})
    return get_lead(conn, lead_id)


def decide(conn, lead_id: str, decision: Decision) -> dict[str, Any]:
    lead = get_lead(conn, lead_id)
    if lead["status"] in {"approved", "rejected", "spam"}:
        raise ConflictError("This lead already has a final decision.")
    if decision.action == "approve" and not lead["draft"]:
        raise ConflictError("Generate or write a reply before approving.")
    status = {"approve": "approved", "reject": "rejected", "spam": "spam"}[decision.action]
    with conn:
        conn.execute(
            "UPDATE leads SET status = ?, decision_note = ?, decided_at = ?, updated_at = ? WHERE id = ?",
            (status, decision.note, now_iso(), now_iso(), lead_id),
        )
        _event(conn, lead_id, f"decided_{status}", {"note": decision.note})
    return get_lead(conn, lead_id)


def open_connection(path):
    return connect(path)
