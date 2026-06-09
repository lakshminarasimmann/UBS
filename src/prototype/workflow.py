from __future__ import annotations

from .agents import (
    AuditReplayLayer,
    BeneficiaryValidationAgent,
    CommunicationAgent,
    DecisionAgent,
    DuplicateDetectionAgent,
    ExceptionEventIngestionAgent,
    ResolutionAgent,
    TransactionStateAgent,
)
from .models import CaseStatus, ExceptionCase, InvestigationBundle
from .repository import CaseRepository


class CaseManagerOrchestrator:
    def __init__(self, repository: CaseRepository | None = None) -> None:
        self.ingestion_agent = ExceptionEventIngestionAgent()
        self.validation_agent = BeneficiaryValidationAgent()
        self.transaction_state_agent = TransactionStateAgent()
        self.duplicate_detection_agent = DuplicateDetectionAgent()
        self.decision_agent = DecisionAgent()
        self.resolution_agent = ResolutionAgent()
        self.communication_agent = CommunicationAgent()
        self.audit_layer = AuditReplayLayer()
        self.repository = repository

    def run_case(self, raw_event: dict, scenario_name: str | None = None) -> ExceptionCase:
        payment_event = self.ingestion_agent.ingest(raw_event)
        case = ExceptionCase(case_id=f"CASE-{payment_event.payment_id}", payment_event=payment_event)
        self.audit_layer.record(case, "ingress", "Exception event ingested and normalized.")
        case.status = CaseStatus.INVESTIGATING

        validation = self.validation_agent.validate(payment_event)
        transaction_state = self.transaction_state_agent.inspect(payment_event)
        duplicate_check = self.duplicate_detection_agent.detect(payment_event)

        case.investigation = InvestigationBundle(
            validation=validation,
            transaction_state=transaction_state,
            duplicate_check=duplicate_check,
            context={
                "client_contact_count": len(payment_event.client_contact_history),
                "retry_count": len(payment_event.prior_retry_events),
                "compliance_hold_status": payment_event.compliance_hold_status,
            },
        )
        self.audit_layer.record(case, "investigation", "Investigation agents completed.", case.investigation.context)
        if duplicate_check.duplicate_trigger or duplicate_check.replayed_event:
            self.audit_layer.record(
                case,
                "deduplication",
                "Duplicate or replayed trigger merged into the existing payment case.",
                {
                    "duplicate_trigger": duplicate_check.duplicate_trigger,
                    "replayed_event": duplicate_check.replayed_event,
                },
            )

        case.decision = self.decision_agent.decide(payment_event, case.investigation)
        case.status = CaseStatus.ACTION_PENDING
        self.audit_layer.record(
            case,
            "decision",
            "Decision agent selected next action.",
            {
                "action": case.decision.action.value,
                "reason_codes": case.decision.reason_codes,
                "used_llm": case.decision.used_llm,
            },
        )

        case.resolution = self.resolution_agent.resolve(payment_event, case.decision, case.investigation)
        self.audit_layer.record(case, "resolution", "Resolution agent executed decision.", {"status": case.resolution.status})

        case.communication = self.communication_agent.communicate(payment_event, case.decision, case.resolution)
        self.audit_layer.record(case, "communication", "Communication generated.", {"channel": case.communication.channel})

        case.status = CaseStatus.CLOSED
        self.audit_layer.record(case, "closure", "Case closed successfully.")
        if self.repository is not None:
            self.repository.save_case(case, scenario_name=scenario_name)
        return case
