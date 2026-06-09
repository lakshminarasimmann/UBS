# Future Enhancement: RAG Layer for Evidence-Backed Decisioning

This file describes the next evolution of the payment exception prototype:

- hybrid retrieval
- reranking
- citation forcing
- pseudocode for implementation

The goal is to move from a mostly rule-driven and prompt-assisted prototype to a system where every LLM decision is grounded in retrieved evidence from internal case history, policy documents, payment operations runbooks, and structured transaction logs.

## Why Add RAG

The current prototype already works as a functional exception-resolution system. However, the LLM decision step can be made stronger by forcing it to reason over retrieved evidence instead of relying only on the immediate case payload.

This future RAG layer would help with:

- stronger explainability
- better consistency on edge cases
- evidence-backed escalation
- policy-aware resolution
- reusable knowledge across exception types

Example:

Instead of deciding only from the current payment event, the decision agent could also retrieve:

- prior similar `invalid_ifsc` cases
- operations runbook steps
- client-specific retry policy
- compliance handling rules
- known safe auto-correction policies

## Proposed RAG Data Sources

The retriever should search across both structured and unstructured sources.

### Structured Sources

- prior resolved cases from `prototype_cases.db`
- payment event history
- retry history
- beneficiary correction history
- client contact history
- reason-code frequency tables

### Unstructured Sources

- payment operations runbooks
- compliance escalation SOPs
- beneficiary validation policy notes
- decision threshold documents
- internal FAQ / troubleshooting notes

## Retrieval Design

Use `hybrid retrieval`:

- `BM25 / keyword retrieval`
  Good for exact terms such as `INVALID_IFSC`, `COMPLIANCE_HOLD`, `REPLAYED_EXCEPTION_EVENT`
- `dense vector retrieval`
  Good for semantic similarity across differently worded cases

The system should query both and then merge results.

### Hybrid Retrieval Flow

1. Convert the current exception case into a retrieval query.
2. Run sparse search over indexed documents and prior cases.
3. Run dense vector search over embeddings of the same corpus.
4. Merge the two result sets.
5. Deduplicate overlapping documents.
6. Pass the top merged set to a reranker.

## Reranking

After hybrid retrieval, run a reranker to sort the evidence by actual relevance to the current payment exception.

### Why Reranking Matters

Hybrid retrieval often returns useful but noisy results. Reranking improves precision by scoring each candidate against the full user query or case context.

### Reranking Inputs

- current exception summary
- normalized beneficiary details
- transaction state
- compliance status
- retry history
- retrieved documents and past cases

### Reranking Output

Top `k` evidence items with:

- `source_id`
- `source_type`
- `score`
- `quoted_snippet`
- `metadata`

### Reranking Strategy

Start with a simple cross-encoder or LLM-based reranker:

- top 20 documents from hybrid retrieval
- rerank to top 5 evidence blocks
- pass only top 5 into the final decision prompt

## Citation Forcing

The LLM should not be allowed to answer without citing evidence.

### Goal

Every final decision must reference at least one retrieved source.

### Citation Rules

The final answer should include:

- action
- rationale
- reason codes
- `citations[]`

Each citation should include:

- `source_id`
- `source_type`
- `snippet`

### Forced Output Schema

```json
{
  "action": "HOLD_AND_REQUEST_CUSTOMER_UPDATE",
  "rationale": "The IFSC is invalid and no safe correction exists.",
  "reason_codes": ["INVALID_IFSC", "CUSTOMER_ACTION_REQUIRED"],
  "citations": [
    {
      "source_id": "case-2026-0012",
      "source_type": "prior_case",
      "snippet": "Invalid IFSC cases require customer correction unless an approved normalization exists."
    },
    {
      "source_id": "policy-beneficiary-v3",
      "source_type": "policy_doc",
      "snippet": "Do not auto-correct account identifiers without high-confidence formatting-only evidence."
    }
  ]
}
```

### Citation Validation

Before accepting the LLM response:

1. confirm at least one citation is present
2. confirm every `source_id` exists in retrieved context
3. confirm cited snippet belongs to the referenced source
4. reject or retry if citation validation fails

If validation fails repeatedly:

- fallback to deterministic rules
- mark `citation_validation_failed = true`

## Future Architecture Additions

Add the following components:

- `Knowledge Ingestion Pipeline`
- `Document Chunker`
- `Embedding Generator`
- `Sparse Index`
- `Vector Store`
- `Hybrid Retriever`
- `Reranker`
- `Citation Validator`

## Suggested File-Level Future Structure

```text
src/prototype_rag/
  ingestion.py
  chunking.py
  embeddings.py
  hybrid_retriever.py
  reranker.py
  citation_validator.py
  rag_decision_agent.py
  schemas.py
```

## Query Construction

The retrieval query should not just be raw payment JSON. It should be a normalized summary built from the case context.

Example query:

```text
Exception type: incorrect beneficiary details
Exception code: INVALID_IFSC
Payment rail: IMPS
Transaction state: VALIDATION_FAILED
Compliance hold: NONE
Retry count: 0
Needs decision among: proceed, auto-correct, hold-and-request-update, escalate
```

## Pseudocode

### 1. Build Retrieval Query

```python
def build_retrieval_query(case):
    return {
        "exception_type": case.payment_event.exception_event_type,
        "exception_code": case.payment_event.exception_code,
        "payment_rail": case.payment_event.payment_rail,
        "transaction_state": case.investigation.transaction_state.payment_state,
        "compliance_hold": case.payment_event.compliance_hold_status,
        "retry_count": len(case.payment_event.prior_retry_events),
        "beneficiary_summary": {
            "ifsc": case.payment_event.beneficiary_details.ifsc,
            "upi_id": case.payment_event.beneficiary_details.upi_id,
            "account_number_present": bool(case.payment_event.beneficiary_details.account_number),
        },
    }
```

### 2. Hybrid Retrieval

```python
def hybrid_retrieve(query, sparse_index, vector_store, top_k=20):
    sparse_results = sparse_index.search(query, k=top_k)
    dense_results = vector_store.search(query, k=top_k)
    merged = merge_and_deduplicate(sparse_results, dense_results)
    return merged
```

### 3. Reranking

```python
def rerank_results(query, retrieved_docs, reranker, top_k=5):
    scored = []
    for doc in retrieved_docs:
        score = reranker.score(query, doc)
        scored.append((score, doc))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [doc for score, doc in scored[:top_k]]
```

### 4. Citation-Forced Decision Prompt

```python
def build_decision_prompt(case, top_docs):
    return {
        "case_summary": summarize_case(case),
        "allowed_actions": [
            "PROCEED",
            "AUTO_CORRECT_AND_PROCEED",
            "HOLD_AND_REQUEST_CUSTOMER_UPDATE",
            "HOLD_AND_ESCALATE_TO_OPS",
            "REJECT",
        ],
        "evidence": [
            {
                "source_id": doc.source_id,
                "source_type": doc.source_type,
                "snippet": doc.snippet,
            }
            for doc in top_docs
        ],
        "instructions": [
            "Use only the provided evidence.",
            "You must provide citations.",
            "Do not invent sources.",
            "If evidence is insufficient, escalate.",
        ],
    }
```

### 5. Citation Validation

```python
def validate_citations(llm_output, retrieved_docs):
    valid_ids = {doc.source_id for doc in retrieved_docs}
    if not llm_output["citations"]:
        return False

    for citation in llm_output["citations"]:
        if citation["source_id"] not in valid_ids:
            return False

    return True
```

### 6. Full RAG Decision Flow

```python
def rag_decide(case, sparse_index, vector_store, reranker, llm):
    query = build_retrieval_query(case)
    retrieved = hybrid_retrieve(query, sparse_index, vector_store, top_k=20)
    top_docs = rerank_results(query, retrieved, reranker, top_k=5)
    prompt = build_decision_prompt(case, top_docs)
    llm_output = llm.invoke(prompt)

    if not validate_citations(llm_output, top_docs):
        raise ValueError("Citation validation failed")

    return llm_output
```

## How This Fits the Existing Prototype

Today:

- `DecisionAgent` uses rules plus Ollama/LangChain
- evidence comes mainly from the current case payload

Future RAG version:

- `DecisionAgent` becomes `RAGDecisionAgent`
- evidence comes from:
  - current case payload
  - retrieved prior cases
  - retrieved policy documents
  - reranked support snippets
- decision is accepted only if citations are valid

## Practical Demo Value

This future file is useful in front of judges because it shows:

- the current prototype is functional now
- the next version is technically credible
- explainability and governance are part of the roadmap
- the design can scale beyond one exception type

## Recommended Presentation Line

“Today’s prototype is functional and safe. The next step is a RAG-backed decision layer where the LLM must justify every action using retrieved prior cases and policy citations.”
