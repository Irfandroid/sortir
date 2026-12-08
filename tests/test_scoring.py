from __future__ import annotations

from app.models import Analysis, Evidence
from app.scoring import build_triage


def analysis(**overrides):
    values = {
        "intent": "demo",
        "company": "Acme",
        "contact_role": None,
        "budget_signal": "explicit",
        "budget_note": None,
        "timeline": "now",
        "urgency": "high",
        "requested_service": "invoice automation",
        "summary": "A clear demo request with budget and a near-term timeline.",
        "confidence": 0.9,
        "evidence": [
            Evidence(field="budget", quote="budget approved"),
            Evidence(field="timeline", quote="demo this week"),
        ],
    }
    values.update(overrides)
    return Analysis(**values)


def test_high_signal_lead_is_enterprise_high():
    triage = build_triage(analysis())
    assert triage.score >= 70
    assert triage.priority == "high"
    assert triage.route == "enterprise"
    assert any(item["label"] == "Budget: explicit" for item in triage.breakdown)


def test_spam_is_always_low_and_spam():
    triage = build_triage(analysis(intent="spam", budget_signal="none", timeline="unknown", urgency="low", confidence=0.2))
    assert triage.priority == "low"
    assert triage.route == "spam"
    assert triage.reasons == ["Spam intent detected"]


def test_support_urgent_lead_routes_to_support_and_high():
    triage = build_triage(analysis(intent="support", budget_signal="none", timeline="now", urgency="high", confidence=0.8))
    assert triage.route == "support"
    assert triage.priority == "high"


def test_low_confidence_routes_to_review():
    triage = build_triage(analysis(confidence=0.3))
    assert triage.route == "review"
    assert triage.reasons[0].startswith("Low model confidence")


def test_injection_forces_review_and_high():
    triage = build_triage(analysis(), injection_risk=True)
    assert triage.route == "review"
    assert triage.priority == "high"
    assert triage.score < build_triage(analysis()).score
    assert triage.reasons[0].startswith("Prompt-injection")


def test_score_is_capped_at_100():
    triage = build_triage(analysis())
    assert triage.score <= 100
