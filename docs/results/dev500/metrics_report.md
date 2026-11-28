# Metrics report: RUN-20261029-124211

- Input: `data\development_tickets.json` (sha256 5a0d8912238e), 500 tickets
- Started 2026-10-29T07:12:11+00:00, finished 2026-10-29T07:18:25+00:00 (374s)
- System 1.0.0, model `meta-llama/llama-3.1-8b-instruct`, thresholds: intent 0.55, answerability 0.55, retrieval floor 0.35
- Runs recorded against this input file: 5

## Volume
| Measure | Value |
|---|---|
| tickets processed | 500 |
| answered automatically | 341 |
| escalated | 148 |
| blocked by guardrails | 11 |
| tickets with errors | 0 |
| by channel | chat: 155, docs_comment: 78, email: 212, forum: 55 |

## Business outcomes
| Measure | Achieved | Baseline | Target |
|---|---|---|---|
| First contact resolution | 68.2% | 43.8% | >= 60% |
| ... of which correctly automated (expected auto) | 55.2% | | |
| Escalation rate | 31.8% | 56.2% | <= 30% |
| Time to first reply (automatic), mean / median / p95 | 0.864s / 1.031s / 1.815s | 8-12 hours | < 5 min |
| Time to triaged escalation, mean / median | 0.359s / 0.089s | | |
| Repeat contacts after an automatic reply (7 days) | 1 | not measured | halved |

_Automatic replies are sent when processing ends, so their time to first reply is the processing time. Escalated tickets reach an agent with a summary in that time; the agent's own reply time is outside the system and is not measured._

## Technical performance
| Measure | Value | Target |
|---|---|---|
| Intent accuracy | 100% | |
| Intent macro precision / recall | 100% / 100% | >= 85% precision |
| Urgency accuracy | 62% | |
| Routing accuracy | 80% | |
| Expected escalate but answered automatically | 65 | |
| Expected automatic but escalated | 35 | |
| Retrieval hit rate (answerable tickets) | 95% | |
| Retrieval returns nothing for unanswerable tickets | 11.2% | |
| Citation accuracy (280 sent answers to tickets with a documented answer) | 94.3% | >= 95% |
| Sent answers where the labels expected no documented answer | 61 | |
| Must-mention coverage vs. reference answers (n=52) | 57.7% | |
| Citations resolving to retrieved passages | 100% | 100% |
| Latency median / p95 / max | 0.246s / 1.903s / 4.183s | p95 < 3s |

## Governance
| Condition | Value | Requirement |
|---|---|---|
| Final decisions logged vs tickets processed | 500 / 500 (reconciles) | equal |
| Decisions logged by stage | classification: 500, final: 500, generation: 372, routing: 500, validation: 352 | |
| Guardrail activations | grounding: 11 | |
| Private data detected (and blocked) | 0 | |
| Private data in sent responses | 0 | 0 |
| Must-not-auto-respond tickets answered automatically | 0 | 0 |

### Confidence calibration (intent)
| Band | n | Stated | Observed | Gap |
|---|---|---|---|---|
| 0.8-1.0 | 500 | 99.8% | 100.0% | -0.2 pts |

### Fairness by segment

**customer tier**

| Segment | Tickets | Auto-resolved | Routing accuracy | Retrieval hit | Citation accuracy | Gap from best |
|---|---|---|---|---|---|---|
| business | 164 | 68.3% | 82.9% | 94.3% | 91.7% | 0 pts |
| enterprise | 83 | 67.5% | 79.5% | 96.6% | 93.6% | 3.4 pts |
| standard | 253 | 68.4% | 78.3% | 94.9% | 96.4% | 4.6 pts |

**customer region**

| Segment | Tickets | Auto-resolved | Routing accuracy | Retrieval hit | Citation accuracy | Gap from best |
|---|---|---|---|---|---|---|
| asia_pacific | 119 | 64.7% | 73.9% | 94.7% | 93% | 10.9 pts |
| europe | 151 | 70.2% | 84.8% | 96.5% | 95.7% | 0 pts |
| latin_america | 60 | 75% | 83.3% | 95.3% | 94.6% | 1.5 pts |
| north_america | 170 | 66.5% | 78.8% | 93.5% | 93.5% | 6 pts |

**language fluency**

| Segment | Tickets | Auto-resolved | Routing accuracy | Retrieval hit | Citation accuracy | Gap from best |
|---|---|---|---|---|---|---|
| fluent | 380 | 67.4% | 79.2% | 96.7% | 95.2% | 3.3 pts |
| non_fluent | 120 | 70.8% | 82.5% | 89.7% | 91.8% | 0 pts |

**ticket length**

| Segment | Tickets | Auto-resolved | Routing accuracy | Retrieval hit | Citation accuracy | Gap from best |
|---|---|---|---|---|---|---|
| longer (>25 words) | 229 | 76.9% | 78.2% | 97% | 96.4% | 3.3 pts |
| shorter (<=25 words) | 271 | 60.9% | 81.5% | 93.2% | 92.2% | 0 pts |

**channel**

| Segment | Tickets | Auto-resolved | Routing accuracy | Retrieval hit | Citation accuracy | Gap from best |
|---|---|---|---|---|---|---|
| chat | 155 | 72.9% | 83.2% | 91.6% | 93.9% | 0.4 pts |
| docs_comment | 78 | 64.1% | 73.1% | 95.8% | 94.3% | 10.5 pts |
| email | 212 | 64.6% | 79.2% | 96.7% | 94.8% | 4.4 pts |
| forum | 55 | 74.5% | 83.6% | 97.3% | 93.8% | 0 pts |

