# Architecture

## The problem it is built for
CloudServe asked for a chatbot. The discovery work points somewhere else:

- **Most tickets are already answered in the documentation.** 71% of development tickets are answerable from the 29 existing articles.
- **Today they still wait 8–12 hours** for a person to type that answer.
- **Escalated tickets arrive raw,** so a tier-two engineer starts from scratch.

So the system's job is to:

1. **deliver existing answers immediately** where it is safe;
2. **escalate everything else with the context already attached;**
3. **be auditable**: every decision is logged, and anything that could harm a customer is blocked.

## Flow (one ticket)

```mermaid
flowchart LR
    A[Ticket: email / chat /<br>docs comment / forum] --> B[Ingest<br>normalise, keep original]
    B --> C[Classify<br>intent + urgency + answerability<br>calibrated confidence]
    C --> D[Retrieve<br>Chroma, section chunks<br>relevance floor]
    D --> E{Route<br>deterministic rules}
    E -- answer --> F[Generate<br>LLM, PR-01, JSON,<br>cited passages only]
    F --> G{Validate<br>5 guardrails}
    G -- all pass --> H[Send answer<br>with citations]
    G -- any fail --> I[Block + escalate]
    E -- escalate --> J[Escalate<br>summary + sources + reason]
    F -- provider down / unknown --> J
    subgraph Cross-cutting
      K[(Decision log<br>SQLite)]
      L[Prometheus metrics]
      M[Kill switch]
    end
```

The six components run as nodes of a LangGraph `StateGraph` (`src/pipeline.py`). Every node writes to the decision log. A final row is written for every ticket, even one that failed halfway through. That is what makes the log reconcile exactly with the tickets processed.

## Components

| Component | File | What it does | Main design choice |
|---|---|---|---|
| Ingest | `src/ingest.py` | Maps all four channels (and aliases) onto one `Ticket`. Strips HTML, quoted email replies and control characters. Never raises. | Channel quirks are handled here only, so nothing downstream branches on channel. |
| Classify | `src/classify.py` | Intent (22 classes), urgency, and *answerability* = P(answering automatically is right). | Local calibrated model: free, deterministic, calibrated (D-01, D-03, D-04). |
| Retrieve | `src/retrieve.py` | all-MiniLM-L6-v2 embeddings in Chroma over 116 section chunks. Returns ranked passages with scores, or nothing below the floor. | Section chunking beat whole-article chunking on dev (D-06). |
| Route | `src/route.py` | A pure function. Rules are applied in order, and each produces a sentence a support manager can read. | Two thresholds chosen from data (D-04). |
| Generate | `src/generate.py`, `prompts/build/PR-01` | Strict-JSON answer citing passage IDs, or `unknown`. Ticket text is fenced as untrusted data. | Temperature 0, response cache, one JSON repair attempt. |
| Validate | `src/guardrails.py` | Private data, grounding, instruction integrity, tone and scope, confidence floor. | Block and escalate; never redact and send (D-08). |

## Layers

| Layer | Contents | Swappable because… |
|---|---|---|
| Interface | `src/api.py` (FastAPI), `evaluation/harness.py` (CLI), `scripts/demo.py` | All three call the same `SupportPipeline.process()`. |
| Processing | ingest, classify, retrieve, route, generate, guardrails, pipeline | Each takes and returns the pydantic models in `src/models.py`. |
| Persistence and providers | `src/logging_store.py` (SQLite decision log), `src/llm.py` (any OpenAI-compatible endpoint, plus cache), Chroma, `models/` | The provider is a base URL and key; the vector store sits behind `Retriever.search()`. |

## Failure handling (A11)

| Condition | What happens |
|---|---|
| No retrieval hit | The route rule `no_documentation` escalates. Retrieval returns nothing rather than something irrelevant. |
| Provider timeout, 5xx, 429 | Retried with exponential backoff, honouring `Retry-After`. After the retries, the ticket escalates with "provider unavailable". |
| Provider down for good | After 3 consecutive failures a circuit breaker stops calling it for 60 s, so the run continues at full speed, escalating with context. |
| No API key | Every would-be answer escalates. The run still completes. |
| Malformed model output | One repair request; after that, escalate. |
| Malformed or empty ticket, unknown channel, non-object record | Ingest normalises it with warnings, classify falls back to `unclear_request` at confidence 0, and the ticket escalates. |
| Any unexpected exception in a stage | Caught per stage and per ticket. The ticket escalates with the error recorded, and the run continues. |

## Decision log
The log follows the Governance Framework's minimum record. Each row holds:

- decision_id, run_id, timestamp, ticket_id, stage;
- input summary, model name and version;
- prediction, confidence and alternatives;
- sources used and the threshold applied;
- the action and a human-readable reason;
- guardrail results, prompt version and requirement IDs.

There is one row per stage (classification, routing, generation, validation) plus one `final` row per ticket. The harness exports a run's rows to `decision_log.csv`, and the metrics report checks that `final` rows equal tickets processed.

## Kill switch
- **Triggers:** `POST /kill-switch {"enabled": false}`, or creating the file `storage/KILL_SWITCH`.
- **When it takes effect:** checked on every ticket, so it applies from the next ticket, with no deployment.
- **Who can operate it:** anyone with access to the API or the server's file system.
- **Tickets in flight:** they finish their current stage. Anything not yet routed is escalated.
- **Testing:** `tests/test_pipeline.py::test_kill_switch_file_takes_effect_immediately`.
