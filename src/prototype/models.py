from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ValidationStatus(str, Enum):
    VALID = "VALID"
    AUTO_CORRECTABLE = "AUTO_CORRECTABLE"
    CUSTOMER_ACTION_REQUIRED = "CUSTOMER_ACTION_REQUIRED"
    UNVERIFIABLE = "UNVERIFIABLE"


class CaseStatus(str, Enum):
    NEW = "NEW"
    INVESTIGATING = "INVESTIGATING"
    ACTION_PENDING = "ACTION_PENDING"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"


class DecisionAction(str, Enum):
    PROCEED = "PROCEED"
    AUTO_CORRECT_AND_PROCEED = "AUTO_CORRECT_AND_PROCEED"
    HOLD_AND_REQUEST_CUSTOMER_UPDATE = "HOLD_AND_REQUEST_CUSTOMER_UPDATE"
    HOLD_AND_ESCALATE_TO_OPS = "HOLD_AND_ESCALATE_TO_OPS"
    REJECT = "REJECT"


@dataclass
class BeneficiaryDetails:
    beneficiary_name: str | None = None
    account_number: str | None = None
    ifsc: str | None = None
    upi_id: str | None = None
    bank_name: str | None = None

    def normalized(self) -> "BeneficiaryDetails":
        return BeneficiaryDetails(
            beneficiary_name=self.beneficiary_name.strip() if self.beneficiary_name else None,
            account_number=self.account_number.replace(" ", "") if self.account_number else None,
            ifsc=self.ifsc.strip().upper() if self.ifsc else None,
            upi_id=self.upi_id.strip().lower() if self.upi_id else None,
            bank_name=self.bank_name.strip() if self.bank_name else None,
        )


@dataclass
class PaymentEvent:
    payment_id: str
    client_id: str
    account_id: str
    payment_rail: str
    payment_type: str
    amount: float
    currency: str
    beneficiary_details: BeneficiaryDetails
    submitted_timestamp: str
    exception_event_type: str
    exception_code: str
    current_transaction_status: str
    prior_retry_events: list[dict[str, Any]] = field(default_factory=list)
    compliance_hold_status: str = "NONE"
    network_acknowledgements: list[dict[str, Any]] = field(default_factory=list)
    client_contact_history: list[dict[str, Any]] = field(default_factory=list)
    event_id: str | None = None


@dataclass
class ValidationResult:
    status: ValidationStatus
    confidence: float
    field_errors: list[str] = field(default_factory=list)
    suggested_corrections: dict[str, str] = field(default_factory=dict)
    summary: str = ""


@dataclass
class TransactionStateResult:
    payment_state: str
    already_executed: bool
    safe_to_retry: bool
    conflicting_evidence: bool
    downstream_unavailable: bool
    summary: str


@dataclass
class DuplicateCheckResult:
    duplicate_trigger: bool
    replayed_event: bool
    summary: str


@dataclass
class InvestigationBundle:
    validation: ValidationResult
    transaction_state: TransactionStateResult
    duplicate_check: DuplicateCheckResult
    context: dict[str, Any] = field(default_factory=dict)


@dataclass
class DecisionResult:
    action: DecisionAction
    rationale: str
    reason_codes: list[str]
    used_llm: bool = False
    llm_raw_response: str | None = None


@dataclass
class ResolutionResult:
    status: str
    next_steps: list[str]
    updated_beneficiary_details: BeneficiaryDetails | None = None


@dataclass
class CommunicationResult:
    channel: str
    recipient: str
    message: str


@dataclass
class AuditEvent:
    stage: str
    message: str
    payload: dict[str, Any] = field(default_factory=dict)
    timestamp: str = field(default_factory=utc_now_iso)


@dataclass
class ExceptionCase:
    case_id: str
    payment_event: PaymentEvent
    status: CaseStatus = CaseStatus.NEW
    investigation: InvestigationBundle | None = None
    decision: DecisionResult | None = None
    resolution: ResolutionResult | None = None
    communication: CommunicationResult | None = None
    audit_log: list[AuditEvent] = field(default_factory=list)
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def add_audit(self, stage: str, message: str, payload: dict[str, Any] | None = None) -> None:
        self.audit_log.append(AuditEvent(stage=stage, message=message, payload=payload or {}))
        self.updated_at = utc_now_iso()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
