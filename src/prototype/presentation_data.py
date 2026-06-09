from __future__ import annotations


ARCHITECTURE_DOT = r"""
digraph PaymentExceptionFlow {
  rankdir=TB;
  node [shape=box style="rounded,filled" fillcolor="#F8F9FA" color="#4C6EF5" fontname="Helvetica"];
  edge [color="#495057"];

  ingest [label="Exception Event\nIngestion Agent"];
  orchestrator [label="Case Manager /\nOrchestrator"];
  validation [label="Beneficiary\nValidation Agent"];
  state [label="Transaction\nState Agent"];
  duplicate [label="Duplicate\nDetection Agent"];
  decision [label="Decision Agent\n(LangChain + Ollama)"];
  resolution [label="Resolution Agent"];
  communication [label="Communication Agent"];
  audit [label="Audit / Replay /\nMonitoring Layer"];

  ingest -> orchestrator;
  orchestrator -> validation;
  orchestrator -> state;
  orchestrator -> duplicate;
  validation -> decision;
  state -> decision;
  duplicate -> decision;
  decision -> resolution;
  resolution -> communication;
  communication -> audit;
  resolution -> audit;
}
"""


REQUIREMENT_COVERAGE = [
    {
        "section": "7. End-to-End Flow",
        "status": "Covered",
        "details": "The app demonstrates ingress, orchestration, investigation, decision, resolution, communication, and audit replay logging.",
    },
    {
        "section": "8. Inputs the System Receives",
        "status": "Covered",
        "details": "Each mock scenario includes the required payment, beneficiary, status, retry, and communication fields.",
    },
    {
        "section": "9. Tools and Data Sources Available",
        "status": "Mocked",
        "details": "Beneficiary validation, transaction state, duplicate checks, and communication are stubbed but explicit in the architecture.",
    },
    {
        "section": "10. Multi-Agent Design Requirements",
        "status": "Covered",
        "details": "The prototype uses separate agents with clear contracts and a central orchestrator.",
    },
    {
        "section": "11. Production-Grade Requirements",
        "status": "Partially Covered",
        "details": "Idempotent case IDs, audit trail, safe fallback, deterministic rules, and timeout handling are implemented. Full auth, persistence, and deployment controls are mocked.",
    },
    {
        "section": "12. Functional Behaviors the Solution Must Address",
        "status": "Covered",
        "details": "Scenarios cover auto-resolve, client outreach, conflicting evidence, compliance hold, uncertain retry state, network outage, duplicate trigger, and escalation to internal queues.",
    },
    {
        "section": "13. Out of Scope",
        "status": "Explicit",
        "details": "Real rail integrations, full ledger, customer portal, and full compliance engine are deliberately not implemented.",
    },
    {
        "section": "14. Expected Deliverables",
        "status": "Covered",
        "details": "The prototype includes architecture, agent catalogue in code, working implementation, sample traces, and readiness/constraint notes.",
    },
]


PROTOTYPE_CONSTRAINTS = [
    "Mock data sources only; no real bank or payment-rail integration.",
    "Customer outreach is simulated as generated communication, not a live email/SMS send.",
    "Audit and replay are in-memory for demo purposes.",
    "Decisioning uses Ollama locally and falls back to deterministic rules if the model is unavailable.",
    "Auto-correction is intentionally narrow and only demonstrates safe formatting fixes.",
]


POINT_12_BEHAVIORS = [
    ("Auto-resolved with no client involvement", "valid_beneficiary or safe_ifsc_normalization"),
    ("Requires client outreach before further action", "invalid_ifsc"),
    ("Conflicting evidence across systems", "conflicting_evidence"),
    ("Compliance hold cannot be auto-resolved", "compliance_hold"),
    ("Prior failed retries with uncertain execution status", "already_executed_conflict"),
    ("Affected by network or downstream outages", "network_outage"),
    ("Duplicate trigger or replayed exception event", "duplicate_trigger"),
    ("Escalation to operations/compliance/internal queue", "already_executed_conflict and compliance_hold"),
]


JUDGE_TALK_TRACK = [
    "Start with the architecture diagram and explain how each agent has one responsibility.",
    "Run the invalid IFSC scenario to show safe customer hold behavior.",
    "Run the safe normalization scenario to show controlled automation.",
    "Run one or two extra point-12 scenarios such as compliance_hold and duplicate_trigger.",
    "Finish on the constraints panel to show you understand what is mocked versus production-grade.",
]
