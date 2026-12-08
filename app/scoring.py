from __future__ import annotations

from .models import Analysis, Triage

INTENT_POINTS = {
    "demo": 30,
    "pricing": 24,
    "partnership": 12,
    "other": 8,
    "support": 6,
    "spam": 0,
}
BUDGET_POINTS = {"explicit": 22, "implied": 12, "none": 0}
TIMELINE_POINTS = {"now": 20, "this_quarter": 12, "later": 4, "unknown": 0}
URGENCY_POINTS = {"high": 16, "medium": 8, "low": 0}


def build_triage(analysis: Analysis, injection_risk: bool = False) -> Triage:
    breakdown: list[dict[str, str | int]] = [
        {"label": f"Intent: {analysis.intent}", "points": INTENT_POINTS[analysis.intent]},
        {"label": f"Budget: {analysis.budget_signal}", "points": BUDGET_POINTS[analysis.budget_signal]},
        {"label": f"Timeline: {analysis.timeline}", "points": TIMELINE_POINTS[analysis.timeline]},
        {"label": f"Urgency: {analysis.urgency}", "points": URGENCY_POINTS[analysis.urgency]},
    ]
    if analysis.company:
        breakdown.append({"label": "Company identified", "points": 6})
    if analysis.contact_role:
        breakdown.append({"label": "Contact role identified", "points": 2})
    if analysis.confidence >= 0.7:
        breakdown.append({"label": "High model confidence", "points": 4})
    if len(analysis.evidence) >= 2:
        breakdown.append({"label": "Multiple verified quotes", "points": 4})
    if injection_risk:
        breakdown.append({"label": "Injection pattern", "points": -25})

    score = max(0, min(100, sum(int(item["points"]) for item in breakdown)))

    if analysis.intent == "spam":
        priority = "low"
    elif injection_risk:
        priority = "high"
    elif analysis.intent == "support" and analysis.urgency == "high":
        priority = "high"
    elif score >= 70:
        priority = "high"
    elif score >= 45:
        priority = "medium"
    else:
        priority = "low"

    if analysis.intent == "spam":
        route = "spam"
    elif injection_risk or analysis.confidence < 0.45:
        route = "review"
    elif analysis.intent == "support":
        route = "support"
    elif score >= 70:
        route = "enterprise"
    else:
        route = "smb"

    reasons = [str(item["label"]) for item in breakdown if int(item["points"]) > 0]
    if injection_risk:
        reasons.insert(0, "Prompt-injection pattern detected; manual review required")
    if analysis.confidence < 0.45:
        reasons.insert(0, "Low model confidence; route to manual review")
    if analysis.intent == "spam":
        reasons = ["Spam intent detected"]

    return Triage(
        score=score,
        priority=priority,
        route=route,
        breakdown=breakdown,
        reasons=reasons[:6],
    )
