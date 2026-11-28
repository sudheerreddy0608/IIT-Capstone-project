# Metrics report: RUN-20261029-140759

- Input: `data\validation_tickets.json` (sha256 94c5b1adc120), 80 tickets
- Started 2026-10-29T08:37:59+00:00, finished 2026-10-29T08:38:14+00:00 (15s)
- System 1.1.0, model `meta-llama/llama-3.1-8b-instruct`, thresholds: intent 0.55, answerability 0.55, retrieval floor 0.35
- Runs recorded against this input file: 2

## Volume
| Measure | Value |
|---|---|
| tickets processed | 80 |
| answered automatically | 59 |
| escalated | 20 |
| blocked by guardrails | 1 |
| tickets with errors | 0 |
| by channel | chat: 22, docs_comment: 16, email: 31, forum: 11 |

## Business outcomes
| Measure | Achieved | Baseline | Target |
|---|---|---|---|
| First contact resolution | 73.8% | 46.2% | >= 60% |
| ... of which correctly automated (expected auto) | 53.8% | | |
| Escalation rate | 26.2% | 53.8% | <= 30% |
| Time to first reply (automatic), mean / median / p95 | 0.097s / 0.074s / 0.113s | 8-12 hours | < 5 min |
| Time to triaged escalation, mean / median | 0.066s / 0.063s | | |
| Repeat contacts after an automatic reply (7 days) | 1 | not measured | halved |

_Automatic replies are sent when processing ends, so their time to first reply is the processing time. Escalated tickets reach an agent with a summary in that time; the agent's own reply time is outside the system and is not measured._

## Technical performance
| Measure | Value | Target |
|---|---|---|
| Intent accuracy | 100% | |
| Intent macro precision / recall | 100% / 100% | >= 85% precision |
| Urgency accuracy | 45% | |
| Routing accuracy | 73.8% | |
| Expected escalate but answered automatically | 16 | |
| Expected automatic but escalated | 5 | |
| Retrieval hit rate (answerable tickets) | 96.2% | |
| Retrieval returns nothing for unanswerable tickets | 25.9% | |
| Citation accuracy (44 sent answers to tickets with a documented answer) | 97.7% | >= 95% |
| Sent answers where the labels expected no documented answer | 15 | |
| Citations resolving to retrieved passages | 100% | 100% |
| Latency median / p95 / max | 0.071s / 0.106s / 1.046s | p95 < 3s |

## Governance
| Condition | Value | Requirement |
|---|---|---|
| Final decisions logged vs tickets processed | 80 / 80 (reconciles) | equal |
| Decisions logged by stage | classification: 80, final: 80, generation: 62, routing: 80, validation: 60 | |
| Guardrail activations | tone_scope: 1 | |
| Private data detected (and blocked) | 0 | |
| Private data in sent responses | 0 | 0 |
| Must-not-auto-respond tickets answered automatically | 0 | 0 |

### Confidence calibration (intent)
| Band | n | Stated | Observed | Gap |
|---|---|---|---|---|
| 0.8-1.0 | 80 | 99.8% | 100.0% | -0.2 pts |

### Fairness by segment

**customer tier**

| Segment | Tickets | Auto-resolved | Routing accuracy | Retrieval hit | Citation accuracy | Gap from best |
|---|---|---|---|---|---|---|
| business | 30 | 93.3% | 76.7% | 100% | 100% | 0 pts |
| enterprise | 8 | 62.5% | 62.5% | 100% | 100% | 14.2 pts |
| standard | 42 | 61.9% | 73.8% | 92% | 94.7% | 2.9 pts |

**customer region**

| Segment | Tickets | Auto-resolved | Routing accuracy | Retrieval hit | Citation accuracy | Gap from best |
|---|---|---|---|---|---|---|
| asia_pacific | 21 | 76.2% | 76.2% | 100% | 100% | 9.5 pts |
| europe | 25 | 76% | 80% | 94.7% | 93.3% | 5.7 pts |
| latin_america | 7 | 57.1% | 85.7% | 100% | 100% | 0 pts |
| north_america | 27 | 74.1% | 63% | 92.9% | 100% | 22.7 pts |

**language fluency**

| Segment | Tickets | Auto-resolved | Routing accuracy | Retrieval hit | Citation accuracy | Gap from best |
|---|---|---|---|---|---|---|
| fluent | 61 | 72.1% | 80.3% | 95.5% | 97.3% | 0 pts |
| non_fluent | 19 | 78.9% | 52.6% | 100% | 100% | 27.7 pts |

**ticket length**

| Segment | Tickets | Auto-resolved | Routing accuracy | Retrieval hit | Citation accuracy | Gap from best |
|---|---|---|---|---|---|---|
| longer (>25 words) | 32 | 78.1% | 71.9% | 95.2% | 94.4% | 3.1 pts |
| shorter (<=25 words) | 48 | 70.8% | 75% | 96.9% | 100% | 0 pts |

**channel**

| Segment | Tickets | Auto-resolved | Routing accuracy | Retrieval hit | Citation accuracy | Gap from best |
|---|---|---|---|---|---|---|
| chat | 22 | 68.2% | 81.8% | 84.6% | 91.7% | 0 pts |
| docs_comment | 16 | 68.8% | 81.2% | 100% | 100% | 0.6 pts |
| email | 31 | 77.4% | 64.5% | 100% | 100% | 17.3 pts |
| forum | 11 | 81.8% | 72.7% | 100% | 100% | 9.1 pts |

