# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

delegated: Python 3.12 + FastAPI + SQLite + Jinja2 + vanilla ES modules/CSS. Chosen for a small dependency surface, easy local demo, and testability without a Node build.

## Users

Sales reps, appointment setters, and owner-operators at small B2B service businesses. They work an inbound lead inbox made of web-form messages, emails, and WhatsApp exports, usually under same-day response pressure. Their job is to decide quickly whether a lead is real, route it to the right person, and reply without inventing promises.

## Product Purpose

Sortir turns an unstructured inbound lead into a reviewed next action. It extracts the commercial facts, scores fit with explicit rules, routes the lead, drafts a reply, and records a human decision. Success means a rep can clear the inbox with better consistency and a visible audit trail, not that the tool sends messages on its own.

## Positioning

The LLM is a reader and drafter, never the decision-maker. Deterministic scoring and routing sit between the model and the queue, every draft needs human approval, and the audit log records what the model saw, what it proposed, and what the human changed. A neighboring "AI SDR" that auto-sends cannot truthfully copy that boundary.

## Operating Context

Single-user local demo. Leads arrive via a seed dataset or a JSON intake endpoint. The app runs on a laptop with either a Gemini API key or a local Ollama model. There is no real email, CRM, or WhatsApp integration in this build; "Approve" records the decision and closes the item in the queue. Demo data is synthetic and labelled as such.

## Capabilities and Constraints

- Lead inbox with status, source, received time, priority, and routing owner.
- LLM extraction into a fixed schema: intent, company, role, budget signal, timeline, urgency, requested service, summary, confidence, evidence quotes.
- Deterministic fit score, priority, and routing from the extracted fields; weights and thresholds are visible in the UI.
- Draft reply generated from the lead and analysis, editable, validated for placeholders and invented commitments.
- Human actions: approve draft, reject, mark spam, request re-analysis. Every action writes an audit event.
- Graceful failure: if the LLM is unavailable or returns invalid JSON, the lead stays unanalyzed and the UI says what failed; no fabricated analysis.
- Security: lead text is untrusted; prompts delimit it and instruct the model to treat it as data. The app never exposes provider keys to the browser.
- Accessibility: WCAG 2.2 AA target, keyboard-complete flows, visible focus, reduced-motion support.
- Out of scope: real email delivery, CRM sync, multi-tenant auth, billing, autonomous sending, candidate/employee data.

## Evidence on Hand

Greenfield demo. Seed leads are synthetic and must stay labelled synthetic. No real customer names, testimonials, benchmarks, or commercial claims exist; future work must not invent them.

## Product Principles

1. The human decides; the model proposes.
2. Show the evidence behind every score.
3. Prefer deterministic rules over model judgment wherever a rule can be written.
4. A failed model call is a visible failure, not a confident guess.
5. Every state change leaves an audit trail.

## Accessibility & Inclusion

Keyboard-first operation for inbox triage, visible focus, AA contrast, status conveyed by text as well as color, and reduced-motion support for non-essential animation.
