# Payment Exception Resolution Prototype

This is a Python prototype for resolving the payment exception case:

`Incorrect beneficiary details`

The prototype follows the multi-agent architecture:

- `Exception Event Ingestion Agent`
- `Case Manager / Orchestrator`
- `Beneficiary Validation Agent`
- `Transaction State Agent`
- `Duplicate Detection Agent`
- `Decision Agent`
- `Resolution Agent`
- `Communication Agent`
- `Audit / Replay Layer`

The `Decision Agent` can use:

- a local `Ollama` model via HTTP, or
- a deterministic rule-based fallback if Ollama is unavailable.

## Project Structure

```text
src/prototype/
  agents.py
  cli.py
  models.py
  ollama_client.py
  workflow.py
```

## Run

```bash
python -m src.prototype.cli
```

Run a specific scenario:

```bash
python -m src.prototype.cli --scenario invalid_ifsc
python -m src.prototype.cli --scenario safe_ifsc_normalization
python -m src.prototype.cli --scenario already_executed_conflict
```

## Presentation App

Run the interactive judge-facing demo:

```bash
streamlit run streamlit_app.py
```

This app shows:

- live custom input form
- mock scenario input
- live run output from the prototype
- agent-by-agent investigation
- final decision and communication
- audit trail
- saved case history in SQLite
- constraint and requirement coverage summary

## Run With Ollama

1. Install and start Ollama locally.
2. Pull a model, for example:

```bash
ollama pull llama3.1:8b
```

3. Set environment variables:

```bash
set OLLAMA_ENABLED=true
set OLLAMA_MODEL=llama3.1:8b
set OLLAMA_USE_LANGCHAIN=true
```

4. Run the prototype:

```bash
python -m src.prototype.cli
```

For your current WSL setup with Gemma:

```bash
set OLLAMA_ENABLED=true
set OLLAMA_MODEL=gemma4:latest
set OLLAMA_BASE_URL=http://127.0.0.1:11434
set OLLAMA_TIMEOUT_SECONDS=120
set OLLAMA_USE_LANGCHAIN=true
```

## What the Demo Shows

- ingestion and normalization of a payment exception
- parallel-style investigation across validation, transaction state, and duplicate detection
- LLM-assisted decisioning with safe fallback
- resolution action and communication output
- audit trail for replay and explainability

## Included Scenarios

- `invalid_ifsc`
  Invalid beneficiary IFSC, resulting in `HOLD_AND_REQUEST_CUSTOMER_UPDATE`.
- `safe_ifsc_normalization`
  Safe IFSC cleanup path intended to demonstrate auto-correction behavior.
- `already_executed_conflict`
  Invalid beneficiary details combined with a possibly executed payment, resulting in escalation to operations.

## Notes

- This is a mock prototype, not a production payment system.
- External dependencies such as rail integrations, account verification, and messaging are stubbed.
- The design prioritizes safety, auditability, and determinism over aggressive auto-correction.

## Future Enhancement

See [FUTURE_RAG.md](D:\ubs gd\FUTURE_RAG.md) for the next-phase design covering:

- hybrid retrieval
- reranking
- citation forcing
- RAG decision flow pseudocode
