# Design decisions and the evidence behind them

All measurements below come from the **500 development tickets only**, using 5-fold cross-validation
(`python -m analysis.experiments`; raw numbers in `docs/experiments.json`). The validation set was
not used to make any of these choices.

## D-01 Classification is a local model, not an LLM call
- **Choice:** TF-IDF (word 1–2-grams plus character 3–5-grams), logistic regression, isotonic calibration.
- **Evidence:** intent accuracy 99.8%, macro precision 99.8%, recall on must-escalate classes 100% (CV).
- **Why not an LLM:**
  - it would cost one free-tier call per ticket and could be rate limited mid-run (A9, A11);
  - it is non-deterministic (A5);
  - it gives no calibrated probability (governance calibration condition).
- **Trade-off:** the model only knows the 22 intents in the training data. A new kind of ticket lands on a low-confidence or nearest class, which the confidence threshold and the answerability check then escalate.

## D-02 Urgency is reported, never used for routing
- **Evidence:** urgency accuracy is only about 52% in CV. The same ticket text carries different urgency labels in 74 of the 89 texts that appear more than once. For example, an identical SAML error report is labelled *high* for one customer and *low* for another.
- **Consequence:** urgency is attached to each escalation as a prioritisation hint. No automatic decision depends on it.

## D-03 Isotonic rather than sigmoid calibration
- **Evidence (expected calibration error, CV):**

  | Model | Sigmoid | Isotonic |
  |---|---|---|
  | Intent | 19.4% (stated 81%, actual 100%: under-confident) | **1.1%** |
  | Answerability | 8.2% | **2.6%** |

- The governance condition (stated confidence within 5 points of observed accuracy) holds with isotonic and fails with sigmoid.

## D-04 Routing depends on answerability, not intent alone
- **Discovery:**
  - Every ticket expected to be auto-answered is answerable from the docs.
  - 87 of the 102 escalations outside the four always-escalate intents are not answerable.
  - Intent alone therefore cannot route: the same intent appears on both sides.
- **Choice:** a second calibrated model estimates P(answering automatically is correct). Routing then applies these rules in order:
  1. kill switch;
  2. always-escalate intents (security_incident, compliance_request, feature_request, unclear_request);
  3. a close second-choice intent that is always-escalate;
  4. intent confidence < 0.55;
  5. answerability < **0.55**;
  6. no passage above the relevance floor;
  7. otherwise, answer.
- **Threshold evidence** (cost = 3 × wrong automatic answer + 1 × unnecessary escalation):

  | Answerability threshold | Automated | Wrong among automated | Unnecessary escalations | Cost |
  |---|---|---|---|---|
  | 0.00 | 81.8% | 24.7% | 3 | 306 |
  | 0.40 | 77.2% | 22.5% | 12 | 273 |
  | **0.55** | **72.8%** | **22.0%** | **27** | **267** |
  | 0.70 | 60.4% | 21.9% | 75 | 273 |
  | 0.75 | 43.2% | 19.0% | 136 | 259 |
  | 0.90 | 4.8% | 12.5% | 290 | 299 |

- **Why 0.55:**
  - Its cost is within 3% of the minimum (259 at 0.75).
  - At 0.75 the system escalates 57% of tickets, the same as today's 58% baseline, so it would fail the client's main objective.
  - At 0.55 the escalation rate is 27%, against the 30% target.
- **Remaining risk:**
  - About 22% of automated answers go to tickets labelled "escalate".
  - Two later controls reduce this: the model must say `unknown` when the passages do not answer the question, and the grounding guardrail blocks unsupported claims.
  - Must-not-auto-respond violations are 0 at every threshold.

## D-05 The routing labels cannot be fully learned from text (a data limitation)
- **Duplicates:** the 500 development tickets contain only 188 distinct texts.
- **Contradictions:** 37 repeated texts, covering 213 tickets (43%), carry *contradictory* routing labels.
- **Source of the labels:** they follow the historical outcome. Every "escalate" ticket was historically escalated, and 92 historically escalated tickets are labelled "auto_respond".
- **Consequence:** routing accuracy from text has a ceiling of roughly 80%. This explains the flat cost curve in D-04 and is stated as a limitation in the evaluation.

## D-06 Chunking by section, with the title prepended
- **Compared:** whole-article chunks (29) and section chunks (116: Symptoms, Common causes, Resolution, Notes). Resolution steps are never split.

  | Floor 0.35 | Hit@1 | Hit@5 | Empty when answerable | Empty when not answerable |
  |---|---|---|---|---|
  | Whole article | 86.6% | 93.6% | 1.7% | 13.3% |
  | **Section** | **89.6%** | **94.1%** | **0.8%** | 11.2% |

- **Why section:** it ranks the right document first more often, rarely returns nothing for answerable tickets, and gives the generator precise passages to cite.

## D-07 Retrieval relevance floor 0.35
- The cosine-similarity floor is set at 0.35.
- Raising it to 0.45 empties results for 3.4% of answerable tickets while only lifting "empty when not answerable" from 11% to 15%.
- Retrieval similarity alone cannot tell answerable tickets from unanswerable ones. That is why D-04 adds an answerability model rather than relying on the floor.

## D-08 Guardrails block and escalate; they never redact and send
- **Choice:** five checks run on every draft (private data, grounding, instruction integrity, tone and scope, confidence floor). Any failure turns the ticket into a logged escalation.
- **Source:** this follows the Governance Framework §4.

## D-09 Escalation summaries are built without the model
- **Choice:** the summary passed to the agent contains intent, urgency, reason, the opening of the customer text and the candidate documents. It is assembled deterministically.
- **Why:** escalations still carry useful context during a provider outage (A11), and no model call is spent on tickets a human will read anyway.

## D-11 Grounding: framing sentences are not claims; prompt PR-01 v1.1
- **Evidence:** first 60-ticket development run with the real model (29 Oct 2026).
  - 16 of 49 drafts were blocked by the grounding check.
  - Most flagged sentences were framing, not claims: "I'd be happy to help", "If the issue persists we can investigate", "follow these steps: 1."
  - A few were real unsupported additions, for example "This is a normal behavior as per our documentation".
- **Changes:**
  1. PR-01 v1.1 forbids filler and fixes the closing sentence.
  2. The guardrail strips leading framing phrases ("Based on our documentation, …") and skips sentences that are framing only. The remainder is still checked.
  3. Support = cited passages plus the other sections of the same article.
- **Result on the same 60 tickets:** blocks fell from 16 to 2. The invented-claim test (`test_unsupported_claim_blocks`) still blocks.

## D-12 Re-rank by intent, and answer from one article
- **Evidence:** (5-fold CV on the development set)
  - A bonus of 0.3 × P(article | intent) raised top-1 article accuracy from 89.9% to 94.7%; a weight of 0.5 gave 96.1%.
  - Giving the generator the top two articles halved citation precision (top-2 precision 56%).
- **Choice:** weight 0.3, and the generator sees every section of the single best article.
  - We did not take 0.5: the higher the weight, the more retrieval depends on the classifier, which would mislead retrieval on an unusual ticket.
- **Result (development run, 500):** citation accuracy 94.3% on sent answers that have a documented answer.
  - The one sampled "miss" (DEV-0001) is a label error: a dependency-resolution ticket labelled with the health-check article.

## D-13 Prefix the predicted intent to the search query (fairness)
- **Evidence:** the development run showed a retrieval gap.

  | Fluency | Top-1 hit (before) | Top-1 hit (after) |
  |---|---|---|
  | Fluent | 95.6% | 96.3% |
  | Non-fluent | 88.5% | **92.0%** |
  | Gap | 7.0 points | **4.3 points** |

  - The 7.0-point gap breaks the < 5-point fairness condition.
  - This gap was found in development data before any validation result, and the fix was measured on development data only.
- **Choice:** the query becomes "<intent words>: <ticket text>". This brings the gap within the condition.

## D-14 Ask OpenRouter for the lowest-latency host
- **Evidence:** first runs had a median of 6.0 s and p95 of 12.5 s, failing NFR-01 (p95 < 3 s).
- **Changes:** `provider.sort = latency` and `max_tokens` 400.
- **Result:** median 1.8 s, p95 3.85 s on the same 60 tickets. On the 500-ticket run p95 was 1.9 s, because escalations need no model call.

## D-15 Citation accuracy is measured only where a documented answer exists
- A sent answer to a ticket whose labels expect escalation (no expected article) is a routing error, reported in the routing figures.
- Counting it again as a citation error would count one mistake twice and hide which component failed. Both figures are reported.

## D-16 Kill switch is re-checked just before a reply is released
- **Gap found while writing the incident procedure:** a ticket already past routing when the switch flipped could still be sent.
- **Fix:** a second check at release, tested by `test_kill_switch_flipped_mid_ticket_stops_the_send`.

## D-17 Validation tickets overlap the development texts (an evaluation limitation)
- 67 of the 80 validation tickets repeat a development ticket's text (first 90 characters identical).
- So validation intent accuracy (100%) mostly measures recall of known questions, not generalisation to new wording.
- The hidden set comes from the same population, so similar overlap is likely, but this is an assumption.
- The report states this, and gives the cross-validated development figures as the better estimate of behaviour on new wording.

## D-10 Dependencies were re-pinned
- **Problem:** the pack's `requirements.txt` cannot be installed as pinned:
  - langchain 0.1.0, langchain-openai 0.0.7 and openai 1.0.0 conflict;
  - sentence-transformers 2.2.2 breaks with current huggingface_hub;
  - chromadb 0.3.21 predates the APIs used.
- **Fix:** the project pins a tested set for Python 3.11 with CPU-only PyTorch.
