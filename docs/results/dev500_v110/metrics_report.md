# Metrics report: RUN-20261029-140656

- Input: `data\development_tickets.json` (sha256 5a0d8912238e), 500 tickets
- Started 2026-10-29T08:36:56+00:00, finished 2026-10-29T08:37:56+00:00 (59s)
- System 1.1.0, model `meta-llama/llama-3.1-8b-instruct`, thresholds: intent 0.55, answerability 0.55, retrieval floor 0.35
- Runs recorded against this input file: 6

## Volume
| Measure | Value |
|---|---|
| tickets processed | 500 |
| answered automatically | 340 |
| escalated | 148 |
| blocked by guardrails | 12 |
| tickets with errors | 0 |
| by channel | chat: 155, docs_comment: 78, email: 212, forum: 55 |

## Business outcomes
| Measure | Achieved | Baseline | Target |
|---|---|---|---|
| First contact resolution | 68% | 43.8% | >= 60% |
| ... of which correctly automated (expected auto) | 55.2% | | |
| Escalation rate | 32% | 56.2% | <= 30% |
| Time to first reply (automatic), mean / median / p95 | 0.099s / 0.072s / 0.15s | 8-12 hours | < 5 min |
| Time to triaged escalation, mean / median | 0.105s / 0.063s | | |
| Repeat contacts after an automatic reply (7 days) | 1 | not measured | halved |

_Automatic replies are sent when processing ends, so their time to first reply is the processing time. Escalated tickets reach an agent with a summary in that time; the agent's own reply time is outside the system and is not measured._

## Technical performance
| Measure | Value | Target |
|---|---|---|
| Intent accuracy | 100% | |
| Intent macro precision / recall | 100% / 100% | >= 85% precision |
| Urgency accuracy | 62% | |
| Routing accuracy | 80.2% | |
| Expected escalate but answered automatically | 64 | |
| Expected automatic but escalated | 35 | |
| Retrieval hit rate (answerable tickets) | 97.2% | |
| Retrieval returns nothing for unanswerable tickets | 11.2% | |
| Citation accuracy (280 sent answers to tickets with a documented answer) | 95% | >= 95% |
| Sent answers where the labels expected no documented answer | 60 | |
| Must-mention coverage vs. reference answers (n=52) | 61.5% | |
| Citations resolving to retrieved passages | 100% | 100% |
| Latency median / p95 / max | 0.07s / 0.143s / 3.155s | p95 < 3s |

## Governance
| Condition | Value | Requirement |
|---|---|---|
| Final decisions logged vs tickets processed | 500 / 500 (reconciles) | equal |
| Decisions logged by stage | classification: 500, final: 500, generation: 374, routing: 500, validation: 352 | |
| Guardrail activations | grounding: 12 | |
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
| business | 164 | 67.1% | 81.7% | 96.7% | 93.6% | 0 pts |
| enterprise | 83 | 66.3% | 80.7% | 98.3% | 93.6% | 1 pts |
| standard | 253 | 69.2% | 79.1% | 97.1% | 96.4% | 2.6 pts |

**customer region**

| Segment | Tickets | Auto-resolved | Routing accuracy | Retrieval hit | Citation accuracy | Gap from best |
|---|---|---|---|---|---|---|
| asia_pacific | 119 | 62.2% | 73.1% | 94.7% | 96.4% | 11.7 pts |
| europe | 151 | 70.2% | 84.8% | 98.3% | 95.7% | 0 pts |
| latin_america | 60 | 75% | 83.3% | 100% | 94.6% | 1.5 pts |
| north_america | 170 | 67.6% | 80% | 96.7% | 93.6% | 4.8 pts |

**language fluency**

| Segment | Tickets | Auto-resolved | Routing accuracy | Retrieval hit | Citation accuracy | Gap from best |
|---|---|---|---|---|---|---|
| fluent | 380 | 66.8% | 79.2% | 97.8% | 95.6% | 4.1 pts |
| non_fluent | 120 | 71.7% | 83.3% | 95.4% | 93.2% | 0 pts |

**ticket length**

| Segment | Tickets | Auto-resolved | Routing accuracy | Retrieval hit | Citation accuracy | Gap from best |
|---|---|---|---|---|---|---|
| longer (>25 words) | 229 | 77.3% | 78.6% | 98.8% | 96.4% | 2.9 pts |
| shorter (<=25 words) | 271 | 60.1% | 81.5% | 95.8% | 93.6% | 0 pts |

**channel**

| Segment | Tickets | Auto-resolved | Routing accuracy | Retrieval hit | Citation accuracy | Gap from best |
|---|---|---|---|---|---|---|
| chat | 155 | 74.2% | 84.5% | 95.8% | 94% | 0 pts |
| docs_comment | 78 | 62.8% | 74.4% | 95.8% | 94.3% | 10.1 pts |
| email | 212 | 64.2% | 78.8% | 98.7% | 95.6% | 5.7 pts |
| forum | 55 | 72.7% | 81.8% | 97.3% | 96.8% | 2.7 pts |

