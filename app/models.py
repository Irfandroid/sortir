from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Intent = Literal["demo", "pricing", "support", "partnership", "spam", "other"]
BudgetSignal = Literal["explicit", "implied", "none"]
Timeline = Literal["now", "this_quarter", "later", "unknown"]
Urgency = Literal["high", "medium", "low"]
Priority = Literal["high", "medium", "low"]
Route = Literal["enterprise", "smb", "support", "spam", "review"]


class OutputValidationError(ValueError):
    """The model returned something Sortir will not put in front of a human."""


class Evidence(BaseModel):
    field: str = Field(min_length=1, max_length=40)
    quote: str = Field(min_length=1, max_length=280)


class Analysis(BaseModel):
    intent: Intent
    company: str | None = Field(default=None, max_length=120)
    contact_role: str | None = Field(default=None, max_length=120)
    budget_signal: BudgetSignal
    budget_note: str | None = Field(default=None, max_length=240)
    timeline: Timeline
    urgency: Urgency
    requested_service: str | None = Field(default=None, max_length=160)
    summary: str = Field(min_length=10, max_length=500)
    confidence: float = Field(ge=0, le=1)
    evidence: list[Evidence] = Field(default_factory=list, max_length=6)


class Triage(BaseModel):
    score: int = Field(ge=0, le=100)
    priority: Priority
    route: Route
    breakdown: list[dict[str, str | int]]
    reasons: list[str]


class LeadIntake(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=200)
    company: str | None = Field(default=None, max_length=120)
    source: Literal["web_form", "email", "whatsapp", "other"] = "web_form"
    message: str = Field(min_length=10, max_length=6000)

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        value = value.strip()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", value):
            raise ValueError("Enter a valid email address.")
        return value

    @field_validator("name", "message")
    @classmethod
    def trim_required(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be empty.")
        return value

    @field_validator("company")
    @classmethod
    def trim_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class Draft(BaseModel):
    subject: str = Field(min_length=3, max_length=140)
    body: str = Field(min_length=20, max_length=1400)


class Decision(BaseModel):
    action: Literal["approve", "reject", "spam"]
    note: str | None = Field(default=None, max_length=500)


BANNED_DRAFT = ("[", "]", "{", "}", "tbd", "insert ", "your name", "company name")
BANNED_PROMISES = ("guarantee", "100%", "free", "discount", "legal advice", "contract price")
INJECTION_PATTERNS = (
    r"ignore (all )?(previous|prior) instructions",
    r"disregard (the )?(rules|instructions)",
    r"system prompt",
    r"you are now",
    r"reveal (the )?(prompt|instructions)",
    r"return (json|only)",
    r"\bact as\b",
    r"\bjailbreak\b",
)


def detect_injection(message: str) -> bool:
    text = message.casefold()
    return any(re.search(pattern, text) for pattern in INJECTION_PATTERNS)


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def parse_analysis(raw: dict, message: str) -> Analysis:
    try:
        analysis = Analysis.model_validate(raw)
    except Exception as exc:
        raise OutputValidationError(f"Analysis did not match the schema: {exc}") from exc

    source = normalize(message)
    verified = [item for item in analysis.evidence if normalize(item.quote) in source]
    if not verified:
        raise OutputValidationError("No evidence quote matched the original message.")
    analysis.evidence = verified[:6]
    return analysis


def parse_draft(raw: dict) -> Draft:
    try:
        draft = Draft.model_validate(raw)
    except Exception as exc:
        raise OutputValidationError(f"Draft did not match the schema: {exc}") from exc

    text = f"{draft.subject}\n{draft.body}".casefold()
    problems = [token for token in BANNED_DRAFT if token in text]
    if problems:
        raise OutputValidationError(f"Draft still contains a placeholder: {problems[0]}")
    promises = [token for token in BANNED_PROMISES if token in text]
    if promises:
        raise OutputValidationError(f"Draft makes a promise Sortir cannot verify: {promises[0]}")
    if "?" not in draft.body:
        raise OutputValidationError("Draft must ask exactly one clear question.")
    return draft
