from __future__ import annotations

import json
import os
from dataclasses import asdict
from typing import Any

from pydantic import BaseModel, Field

from .models import (
    BeneficiaryDetails,
    CaseStatus,
    CommunicationResult,
    DecisionAction,
    DecisionResult,
    DuplicateCheckResult,
    ExceptionCase,
    InvestigationBundle,
    PaymentEvent,
    ResolutionResult,
    TransactionStateResult,
    ValidationResult,
    ValidationStatus,
)
from .ollama_client import OllamaClient

try:
    from langchain_ollama import ChatOllama
except ImportError:  # pragma: no cover - optional dependency
    ChatOllama = None


class DecisionLLMOutput(BaseModel):
    action: str = Field(description="One allowed decision action.")
    rationale: str = Field(description="Short explanation for the selected action.")
    reason_codes: list[str] = Field(default_factory=list, description="Short machine-readable reason codes.")


class ExceptionEventIngestionAgent:
    def ingest(self, raw_event: dict[str, Any]) -> PaymentEvent:
        beneficiary = BeneficiaryDetails(**raw_event["beneficiary_details"]).normalized()
        return PaymentEvent(
            payment_id=raw_event["payment_id"],
            client_id=raw_event["client_id"],
            account_id=raw_event["account_id"],
            payment_rail=raw_event["payment_rail"],
            payment_type=raw_event["payment_type"],
            amount=float(raw_event["amount"]),
            currency=raw_event["currency"],
            beneficiary_details=beneficiary,
            submitted_timestamp=raw_event["submitted_timestamp"],
            exception_event_type=raw_event["exception_event_type"],
            exception_code=raw_event["exception_code"],
            current_transaction_status=raw_event["current_transaction_status"],
            prior_retry_events=raw_event.get("prior_retry_events", []),
            compliance_hold_status=raw_event.get("compliance_hold_status", "NONE"),
            network_acknowledgements=raw_event.get("network_acknowledgements", []),
            client_contact_history=raw_event.get("client_contact_history", []),
            event_id=raw_event.get("event_id"),
        )


class BeneficiaryValidationAgent:
    VALID_IFSC = {
        "HDFC0001234",
        "SBIN0004321",
        "ICIC0009876",
    }

    def validate(self, event: PaymentEvent) -> ValidationResult:
        details = event.beneficiary_details
        errors: list[str] = []
        suggested: dict[str, str] = {}

        if details.ifsc:
            normalized_guess = details.ifsc.replace(" ", "").upper()
            if normalized_guess in self.VALID_IFSC and normalized_guess != details.ifsc:
                errors.append("INVALID_IFSC_FORMAT")
                suggested["ifsc"] = normalized_guess
            elif len(details.ifsc) != 11 or not details.ifsc[:4].isalpha() or not details.ifsc[4:].isalnum():
                errors.append("INVALID_IFSC_FORMAT")
            elif details.ifsc not in self.VALID_IFSC:
                if normalized_guess in self.VALID_IFSC:
                    errors.append("INVALID_IFSC")
                    suggested["ifsc"] = normalized_guess
                else:
                    errors.append("INVALID_IFSC")

        if details.account_number:
            if not details.account_number.isdigit() or len(details.account_number) < 9:
                errors.append("INVALID_ACCOUNT_NUMBER")

        if details.upi_id:
            if "@" not in details.upi_id or details.upi_id.startswith("@") or details.upi_id.endswith("@"):
                errors.append("INVALID_UPI_ID")

        if not errors:
            return ValidationResult(
                status=ValidationStatus.VALID,
                confidence=0.99,
                summary="Beneficiary details passed validation checks.",
            )

        if suggested and len(errors) == 1 and errors[0] in {"INVALID_IFSC", "INVALID_IFSC_FORMAT"}:
            return ValidationResult(
                status=ValidationStatus.AUTO_CORRECTABLE,
                confidence=0.97,
                field_errors=errors,
                suggested_corrections=suggested,
                summary="Beneficiary details contain a safe IFSC normalization candidate.",
            )

        if any(error in {"INVALID_IFSC", "INVALID_IFSC_FORMAT", "INVALID_ACCOUNT_NUMBER", "INVALID_UPI_ID"} for error in errors):
            return ValidationResult(
                status=ValidationStatus.CUSTOMER_ACTION_REQUIRED,
                confidence=0.25,
                field_errors=errors,
                summary="Beneficiary details require customer correction.",
            )

        return ValidationResult(
            status=ValidationStatus.UNVERIFIABLE,
            confidence=0.1,
            field_errors=errors,
            summary="Beneficiary details could not be safely verified.",
        )


class TransactionStateAgent:
    def inspect(self, event: PaymentEvent) -> TransactionStateResult:
        status = event.current_transaction_status.upper()
        already_executed = status in {"DEBITED", "SUCCESS", "SETTLED"}
        safe_to_retry = status in {"VALIDATION_FAILED", "FAILED", "ON_HOLD", "PENDING_REPAIR"}
        ack_statuses = {str(item.get("network_status", "")).upper() for item in event.network_acknowledgements}
        conflicting_evidence = (
            ("PENDING" in ack_statuses or "SETTLED" in ack_statuses)
            and status in {"FAILED", "VALIDATION_FAILED", "ON_HOLD"}
        ) or ("FAILED" in ack_statuses and already_executed)
        downstream_unavailable = any(
            token in ack_statuses for token in {"TIMEOUT", "DOWN", "UNAVAILABLE", "OUTAGE"}
        ) or event.exception_code.upper() in {"NETWORK_OUTAGE", "VALIDATION_SERVICE_UNAVAILABLE"}
        summary = (
            f"Transaction state is {status}; already_executed={already_executed}; "
            f"safe_to_retry={safe_to_retry}; conflicting_evidence={conflicting_evidence}; "
            f"downstream_unavailable={downstream_unavailable}."
        )
        return TransactionStateResult(
            payment_state=status,
            already_executed=already_executed,
            safe_to_retry=safe_to_retry,
            conflicting_evidence=conflicting_evidence,
            downstream_unavailable=downstream_unavailable,
            summary=summary,
        )


class DuplicateDetectionAgent:
    def detect(self, event: PaymentEvent) -> DuplicateCheckResult:
        replayed = bool(event.prior_retry_events)
        duplicate_trigger = event.exception_code.upper() in {"DUPLICATE_EVENT", "REPLAYED_EXCEPTION_EVENT"}
        summary = "Duplicate trigger detected." if duplicate_trigger else "No duplicate trigger detected."
        if replayed:
            summary += " Prior retry history exists."
        return DuplicateCheckResult(
            duplicate_trigger=duplicate_trigger,
            replayed_event=replayed,
            summary=summary,
        )


class DecisionAgent:
    def __init__(self, ollama_client: OllamaClient | None = None) -> None:
        self.ollama_client = ollama_client or OllamaClient()
        self.use_langchain = os.getenv("OLLAMA_USE_LANGCHAIN", "true").lower() == "true"

    def decide(self, event: PaymentEvent, investigation: InvestigationBundle) -> DecisionResult:
        fallback = self._decide_with_rules(event, investigation)
        try:
            if self.use_langchain and ChatOllama is not None:
                llm_decision = self._decide_with_langchain(event, investigation)
            else:
                llm_decision = self._decide_with_ollama(event, investigation)
            return llm_decision
        except RuntimeError:
            return fallback

    def _decide_with_rules(self, event: PaymentEvent, investigation: InvestigationBundle) -> DecisionResult:
        validation = investigation.validation
        transaction = investigation.transaction_state
        duplicate = investigation.duplicate_check

        if event.compliance_hold_status.upper() != "NONE":
            return DecisionResult(
                action=DecisionAction.HOLD_AND_ESCALATE_TO_OPS,
                rationale="Payment is on compliance hold and cannot be auto-resolved until compliance review is completed.",
                reason_codes=["COMPLIANCE_HOLD"],
            )

        if transaction.downstream_unavailable:
            return DecisionResult(
                action=DecisionAction.HOLD_AND_ESCALATE_TO_OPS,
                rationale="A downstream validation or network dependency is unavailable, so the payment should be held for safe review.",
                reason_codes=["DOWNSTREAM_UNAVAILABLE"],
            )

        if transaction.conflicting_evidence:
            return DecisionResult(
                action=DecisionAction.HOLD_AND_ESCALATE_TO_OPS,
                rationale="Conflicting evidence exists across transaction and network state, so manual review is required.",
                reason_codes=["CONFLICTING_EVIDENCE"],
            )

        if transaction.already_executed:
            return DecisionResult(
                action=DecisionAction.HOLD_AND_ESCALATE_TO_OPS,
                rationale="Payment may already be executed; manual operations review is required to prevent unsafe reprocessing.",
                reason_codes=["PAYMENT_ALREADY_EXECUTED"],
            )

        if duplicate.duplicate_trigger:
            return DecisionResult(
                action=DecisionAction.HOLD_AND_ESCALATE_TO_OPS,
                rationale="A duplicate or replayed exception event was detected and has been merged into the same payment case for controlled handling.",
                reason_codes=["DUPLICATE_TRIGGER"],
            )

        if validation.status == ValidationStatus.VALID:
            return DecisionResult(
                action=DecisionAction.PROCEED,
                rationale="Beneficiary details are valid and the payment state allows normal processing.",
                reason_codes=["VALID_BENEFICIARY"],
            )

        if validation.status == ValidationStatus.AUTO_CORRECTABLE and validation.confidence >= 0.95:
            return DecisionResult(
                action=DecisionAction.AUTO_CORRECT_AND_PROCEED,
                rationale="A safe, high-confidence beneficiary correction is available and the payment has not executed.",
                reason_codes=["SAFE_AUTO_CORRECTION"],
            )

        if validation.status == ValidationStatus.CUSTOMER_ACTION_REQUIRED:
            return DecisionResult(
                action=DecisionAction.HOLD_AND_REQUEST_CUSTOMER_UPDATE,
                rationale="Beneficiary details are invalid and need corrected input from the customer before retry.",
                reason_codes=validation.field_errors or ["CUSTOMER_UPDATE_REQUIRED"],
            )

        return DecisionResult(
            action=DecisionAction.HOLD_AND_ESCALATE_TO_OPS,
            rationale="Beneficiary details cannot be verified safely; the case should be held for operations review.",
            reason_codes=["UNVERIFIABLE_BENEFICIARY"],
        )

    def _decide_with_ollama(self, event: PaymentEvent, investigation: InvestigationBundle) -> DecisionResult:
        prompt = self._build_prompt(event, investigation)
        result = self.ollama_client.generate_json(prompt)
        try:
            action = DecisionAction(result["action"])
            rationale = result["rationale"]
            reason_codes = list(result.get("reason_codes", []))
        except (KeyError, ValueError) as exc:
            raise RuntimeError(f"Invalid LLM decision payload: {result}") from exc

        return DecisionResult(
            action=action,
            rationale=rationale,
            reason_codes=reason_codes,
            used_llm=True,
            llm_raw_response=json.dumps(result),
        )

    def _decide_with_langchain(self, event: PaymentEvent, investigation: InvestigationBundle) -> DecisionResult:
        if not self.ollama_client.enabled:
            raise RuntimeError("Ollama is disabled.")
        if ChatOllama is None:
            raise RuntimeError("langchain_ollama is not installed.")

        llm = ChatOllama(
            model=self.ollama_client.model,
            base_url=self.ollama_client.base_url,
            timeout=self.ollama_client.timeout_seconds,
            temperature=0,
        )
        structured_llm = llm.with_structured_output(DecisionLLMOutput)
        prompt = self._build_prompt(event, investigation)
        try:
            response = structured_llm.invoke(prompt)
        except Exception as exc:  # pragma: no cover - network/model dependent
            raise RuntimeError(f"LangChain Ollama invocation failed: {exc}") from exc

        try:
            action = DecisionAction(response.action)
        except ValueError as exc:
            raise RuntimeError(f"LangChain returned invalid action: {response.action}") from exc

        return DecisionResult(
            action=action,
            rationale=response.rationale,
            reason_codes=response.reason_codes,
            used_llm=True,
            llm_raw_response=response.model_dump_json(),
        )

    def _build_prompt(self, event: PaymentEvent, investigation: InvestigationBundle) -> str:
        return f"""
You are the Decision Agent in a payment exception resolution system.

Your task is to decide the safest next action for the exception case:
"incorrect beneficiary details".

Allowed actions:
- PROCEED
- AUTO_CORRECT_AND_PROCEED
- HOLD_AND_REQUEST_CUSTOMER_UPDATE
- HOLD_AND_ESCALATE_TO_OPS
- REJECT

Rules:
- Prefer safety over speed.
- Never auto-correct an account number.
- Only auto-correct when confidence is high and the correction is formatting-safe.
- If payment may already have executed, escalate to ops.
- If beneficiary details are invalid, request customer update.

Return JSON only:
{{
  "action": "<one allowed action>",
  "rationale": "<short explanation>",
  "reason_codes": ["CODE1", "CODE2"]
}}

Payment event:
{json.dumps(asdict(event), default=str)}

Investigation:
{json.dumps(asdict(investigation), default=str)}
""".strip()


class ResolutionAgent:
    def resolve(self, event: PaymentEvent, decision: DecisionResult, investigation: InvestigationBundle) -> ResolutionResult:
        if decision.action == DecisionAction.PROCEED:
            return ResolutionResult(
                status="PAYMENT_RELEASED",
                next_steps=["Continue standard payment processing."],
            )

        if decision.action == DecisionAction.AUTO_CORRECT_AND_PROCEED:
            details = event.beneficiary_details
            updated = BeneficiaryDetails(
                beneficiary_name=details.beneficiary_name,
                account_number=details.account_number,
                ifsc=investigation.validation.suggested_corrections.get("ifsc", details.ifsc),
                upi_id=details.upi_id,
                bank_name=details.bank_name,
            )
            return ResolutionResult(
                status="CORRECTED_AND_RELEASED",
                next_steps=["Apply safe beneficiary correction.", "Retry payment."],
                updated_beneficiary_details=updated,
            )

        if decision.action == DecisionAction.HOLD_AND_REQUEST_CUSTOMER_UPDATE:
            return ResolutionResult(
                status="ON_HOLD_PENDING_CUSTOMER",
                next_steps=["Hold payment.", "Request corrected beneficiary details from customer."],
            )

        if decision.action == DecisionAction.HOLD_AND_ESCALATE_TO_OPS:
            return ResolutionResult(
                status="ON_HOLD_PENDING_OPS",
                next_steps=["Hold payment.", "Create operations review task."],
            )

        return ResolutionResult(
            status="REJECTED",
            next_steps=["Reject payment and notify customer/client."],
        )


class CommunicationAgent:
    def communicate(self, event: PaymentEvent, decision: DecisionResult, resolution: ResolutionResult) -> CommunicationResult:
        if decision.action == DecisionAction.HOLD_AND_REQUEST_CUSTOMER_UPDATE:
            return CommunicationResult(
                channel="email",
                recipient=event.client_id,
                message=(
                    "Your payment is on hold because the beneficiary details appear invalid. "
                    "Please update the account / IFSC / UPI details to continue."
                ),
            )

        if decision.action == DecisionAction.HOLD_AND_ESCALATE_TO_OPS:
            recipient = "compliance-team" if "COMPLIANCE_HOLD" in decision.reason_codes else "operations-team"
            return CommunicationResult(
                channel="ops_queue",
                recipient=recipient,
                message=(
                    f"Review required for payment {event.payment_id}: "
                    f"{decision.rationale}"
                ),
            )

        if decision.action == DecisionAction.AUTO_CORRECT_AND_PROCEED:
            return CommunicationResult(
                channel="audit_only",
                recipient=event.client_id,
                message="A safe beneficiary formatting correction was applied and the payment will continue.",
            )

        return CommunicationResult(
            channel="audit_only",
            recipient=event.client_id,
            message=f"Payment {event.payment_id} will continue without manual intervention.",
        )


class AuditReplayLayer:
    def record(self, case: ExceptionCase, stage: str, message: str, payload: dict[str, Any] | None = None) -> None:
        case.add_audit(stage, message, payload)
        if stage == "resolution":
            case.status = CaseStatus.RESOLVED
