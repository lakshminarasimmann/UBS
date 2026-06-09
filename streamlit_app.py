from __future__ import annotations

import json
import os

import streamlit as st

from src.prototype.cli import SAMPLE_CASES
from src.prototype.presentation_data import (
    JUDGE_TALK_TRACK,
    POINT_12_BEHAVIORS,
    PROTOTYPE_CONSTRAINTS,
    REQUIREMENT_COVERAGE,
)
from src.prototype.repository import CaseRepository
from src.prototype.workflow import CaseManagerOrchestrator


st.set_page_config(page_title="Payment Exception Prototype", page_icon=":bank:", layout="wide")
REPOSITORY = CaseRepository(db_path="prototype_cases.db")


def render_header() -> None:
    st.title("Payment Exception Resolution Prototype")
    st.caption("Case: Incorrect beneficiary details | Python + Ollama + LangChain + Mocked services")
    st.markdown(
        """
This demo shows a working multi-agent prototype for resolving payment exceptions caused by incorrect beneficiary details.
It supports both canned judge scenarios and live custom submissions, saves case history, and shows exactly which constraints are still mocked.
"""
    )


def render_sidebar() -> tuple[str, str, bool]:
    st.sidebar.header("Demo Controls")
    scenario = st.sidebar.selectbox("Scenario", list(SAMPLE_CASES.keys()), index=0)
    model = st.sidebar.text_input("Ollama model", value=os.getenv("OLLAMA_MODEL", "gemma4:latest"))
    enable_llm = st.sidebar.toggle("Use Ollama decision agent", value=True)
    st.sidebar.markdown("Run command for local CLI:")
    st.sidebar.code(f"python -m src.prototype.cli --scenario {scenario}", language="bash")
    return scenario, model, enable_llm


def configure_env(model: str, enable_llm: bool) -> None:
    os.environ["OLLAMA_MODEL"] = model
    os.environ["OLLAMA_ENABLED"] = "true" if enable_llm else "false"
    os.environ["OLLAMA_USE_LANGCHAIN"] = "true"
    os.environ["OLLAMA_BASE_URL"] = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    os.environ["OLLAMA_TIMEOUT_SECONDS"] = os.getenv("OLLAMA_TIMEOUT_SECONDS", "120")


def render_case_inputs(scenario: str) -> None:
    st.subheader("Mock Input")
    st.json(SAMPLE_CASES[scenario], expanded=False)


def render_run_result(case) -> None:

    col1, col2 = st.columns([1.15, 1])
    with col1:
        st.subheader("Agent Outputs")
        st.markdown("**Beneficiary Validation Agent**")
        st.json(case.investigation.validation.__dict__)
        st.markdown("**Transaction State Agent**")
        st.json(case.investigation.transaction_state.__dict__)
        st.markdown("**Duplicate Detection Agent**")
        st.json(case.investigation.duplicate_check.__dict__)

    with col2:
        st.subheader("Decision and Resolution")
        st.success(f"Decision: {case.decision.action}")
        st.write(case.decision.rationale)
        st.markdown(f"**LLM used:** `{case.decision.used_llm}`")
        st.markdown("**Reason codes:**")
        st.code(", ".join(case.decision.reason_codes) or "None")
        st.markdown("**Resolution status:**")
        st.code(case.resolution.status)
        st.markdown("**Communication:**")
        st.info(case.communication.message)

    st.subheader("Audit Trail")
    audit_rows = [
        {
            "stage": event.stage,
            "message": event.message,
            "timestamp": event.timestamp,
            "payload": json.dumps(event.payload),
        }
        for event in case.audit_log
    ]
    st.dataframe(audit_rows, use_container_width=True)

    with st.expander("Full Case JSON", expanded=False):
        st.json(case.to_dict(), expanded=False)


def build_custom_event() -> dict:
    with st.form("custom_case_form"):
        st.subheader("Live Custom Submission")
        col1, col2, col3 = st.columns(3)
        with col1:
            payment_id = st.text_input("Payment ID", value="P-LIVE-1001")
            client_id = st.text_input("Client ID", value="client-live-001")
            account_id = st.text_input("Account ID", value="account-live-001")
            payment_rail = st.selectbox("Payment Rail", ["IMPS", "NEFT", "RTGS", "UPI"], index=0)
            payment_type = st.selectbox("Payment Type", ["BANK_TRANSFER", "UPI_TRANSFER"], index=0)
        with col2:
            amount = st.number_input("Amount", min_value=1.0, value=25000.0, step=1000.0)
            currency = st.text_input("Currency", value="INR")
            current_status = st.selectbox(
                "Current Transaction Status",
                ["VALIDATION_FAILED", "FAILED", "ON_HOLD", "PENDING_REPAIR", "DEBITED", "SUCCESS"],
                index=0,
            )
            exception_code = st.text_input("Exception Code", value="INVALID_IFSC")
            compliance_hold_status = st.selectbox("Compliance Hold Status", ["NONE", "ACTIVE"], index=0)
        with col3:
            beneficiary_name = st.text_input("Beneficiary Name", value="Live Demo Vendor")
            account_number = st.text_input("Account Number", value="123456789012")
            ifsc = st.text_input("IFSC", value="HDFC00012X4")
            upi_id = st.text_input("UPI ID", value="")
            bank_name = st.text_input("Bank Name", value="HDFC Bank")

        network_status = st.selectbox(
            "Network Status",
            ["NONE", "PENDING", "SETTLED", "FAILED", "OUTAGE", "TIMEOUT", "UNAVAILABLE"],
            index=0,
        )
        replayed_event = st.checkbox("Simulate prior retry / replayed event", value=False)
        prior_contact = st.checkbox("Simulate prior customer contact", value=False)
        submit = st.form_submit_button("Run Live Submission", type="primary")

    if not submit:
        return {}

    event = {
        "payment_id": payment_id,
        "client_id": client_id,
        "account_id": account_id,
        "payment_rail": payment_rail,
        "payment_type": payment_type,
        "amount": amount,
        "currency": currency,
        "beneficiary_details": {
            "beneficiary_name": beneficiary_name,
            "account_number": account_number,
            "ifsc": ifsc,
            "upi_id": upi_id or None,
            "bank_name": bank_name,
        },
        "submitted_timestamp": "2026-06-09T12:00:00Z",
        "exception_event_type": "INCORRECT_BENEFICIARY_DETAILS",
        "exception_code": exception_code,
        "current_transaction_status": current_status,
        "prior_retry_events": [{"attempt": 1, "status": "UNKNOWN"}] if replayed_event else [],
        "compliance_hold_status": compliance_hold_status,
        "network_acknowledgements": [] if network_status == "NONE" else [{"network_status": network_status}],
        "client_contact_history": [{"channel": "email", "status": "SENT"}] if prior_contact else [],
    }
    return event


def render_constraints() -> None:
    st.subheader("Constraints and Requirement Coverage")
    st.markdown("**Prototype constraints**")
    for item in PROTOTYPE_CONSTRAINTS:
        st.write(f"- {item}")

    st.markdown("**Coverage against the listed requirements**")
    st.dataframe(REQUIREMENT_COVERAGE, use_container_width=True)
    st.markdown("**Point 12 functional behavior mapping**")
    st.dataframe(
        [{"behavior": behavior, "demo_scenario": scenario} for behavior, scenario in POINT_12_BEHAVIORS],
        use_container_width=True,
    )


def render_case_history() -> None:
    st.subheader("Saved Case History")
    cases = REPOSITORY.list_cases()
    if not cases:
        st.info("No saved cases yet. Run a scenario or submit a live case to populate history.")
        return

    st.dataframe(cases, use_container_width=True)
    selected_case_id = st.selectbox("Inspect saved case", [row["case_id"] for row in cases], index=0)
    payload = REPOSITORY.get_case_payload(selected_case_id)
    if payload:
        with st.expander("Saved Case Payload", expanded=False):
            st.json(payload, expanded=False)


def render_talk_track() -> None:
    st.subheader("Suggested Judge Walkthrough")
    for idx, item in enumerate(JUDGE_TALK_TRACK, start=1):
        st.write(f"{idx}. {item}")


def main() -> None:
    render_header()
    scenario, model, enable_llm = render_sidebar()
    configure_env(model, enable_llm)
    orchestrator = CaseManagerOrchestrator(repository=REPOSITORY)

    tab1, tab2, tab3 = st.tabs(["Judge Scenarios", "Live Functional Prototype", "Constraints & History"])

    with tab1:
        render_case_inputs(scenario)
        if st.button("Run Judge Scenario", type="primary", use_container_width=True):
            case = orchestrator.run_case(SAMPLE_CASES[scenario], scenario_name=scenario)
            render_run_result(case)
        else:
            st.info("Choose a scenario and click `Run Judge Scenario`.")

    with tab2:
        event = build_custom_event()
        if event:
            case = orchestrator.run_case(event, scenario_name="live_submission")
            render_run_result(case)
            st.download_button(
                "Download Case JSON",
                data=json.dumps(case.to_dict(), indent=2),
                file_name=f"{case.case_id}.json",
                mime="application/json",
            )

    with tab3:
        render_constraints()
        render_case_history()
        render_talk_track()


if __name__ == "__main__":
    main()
