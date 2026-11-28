# Discovery evidence (development tickets, n = 500)

Computed by `python -m analysis.discovery` from `data/development_tickets.json` and `data/documentation.json`. The validation set was not used. Evidence IDs (E-xx) are referenced from the discovery workbook and the PRD.

## E-01 The current baseline

| Measure | Data | What Marcus said |
|---|---|---|
| First contact resolution | 43.8% | 42% |
| Escalated | 56.2% | (58% implied) |
| Mean / median resolution time | 7.0 h / 3.6 h | 8-12 h to first reply |
| Mean CSAT | 2.97 / 5 (n=500) | 3.2 / 5 |
| Repeat contact | 21.6% | not measured |

Note: the data records resolution time, not time to first reply, so the 8-12 hour first-reply figure cannot be checked directly.

## E-02 Most tickets are already answered in the documentation

- 357 of 500 tickets (71.4%) are answerable from the 29 existing articles. Sofia estimated "seven out of ten": the data confirms her.
- Of the 281 tickets that were escalated historically, 138 (49.1%) were answerable from the documentation. Daniel said "about half of what reaches me" could have been resolved by tier one; the data supports him.
- Even among answerable tickets, only 61.3% were resolved on first contact, and they still took a mean 4.9 h. The answers exist; they are not being delivered.

## E-03 What the tickets are actually about

| Intent | Tickets | Share | Answerable | Must escalate |
|---|---|---|---|---|
| data_export | 29 | 5.8% | 93.1% |  |
| data_residency | 29 | 5.8% | 72.4% |  |
| rollback_request | 28 | 5.6% | 75.0% |  |
| deployment_failure | 27 | 5.4% | 70.4% |  |
| compliance_request | 26 | 5.2% | 65.4% | always |
| sso_configuration | 26 | 5.2% | 84.6% |  |
| security_incident | 26 | 5.2% | 53.8% | always |
| database_issue | 26 | 5.2% | 69.2% |  |
| api_usage_question | 24 | 4.8% | 95.8% |  |
| billing_query | 24 | 4.8% | 87.5% |  |
| performance_degradation | 23 | 4.6% | 73.9% |  |
| quota_or_overage | 23 | 4.6% | 87.0% |  |
| account_access | 22 | 4.4% | 77.3% |  |
| onboarding | 22 | 4.4% | 90.9% |  |
| integration_help | 21 | 4.2% | 76.2% |  |
| webhook_issue | 21 | 4.2% | 76.2% |  |
| feature_request | 20 | 4.0% | 0.0% | always |
| authentication_failure | 20 | 4.0% | 70.0% |  |
| api_key_issue | 18 | 3.6% | 66.7% |  |
| configuration_help | 17 | 3.4% | 58.8% |  |
| unclear_request | 15 | 3.0% | 0.0% | always |
| rate_limit | 13 | 2.6% | 92.3% |  |

Marcus guessed the queue is mostly "authentication, deployment problems, billing questions, API questions". Those four intents are 95 tickets (19.0%). The four largest intents are actually data_export (29), data_residency (29), rollback_request (28), deployment_failure (27). There are 22 intents and none is above 6%: the queue is long-tailed, which favours retrieval over a canned-response library.

## E-04 By channel

| Group | Tickets | Answerable from docs | Hist. FCR | Hist. escalated | Mean resolution | Median resolution | Mean CSAT | Repeat contact |
|---|---|---|---|---|---|---|---|---|
| email | 212 | 72.2% | 44.8% | 55.2% | 6.4 h | 3.2 h | 3.08 | 20.8% |
| chat | 155 | 76.8% | 44.5% | 55.5% | 7.1 h | 3.5 h | 2.72 | 19.4% |
| docs_comment | 78 | 61.5% | 34.6% | 65.4% | 8.6 h | 7.8 h | 3.17 | 33.3% |
| forum | 55 | 67.3% | 50.9% | 49.1% | 7.2 h | 0.9 h | 2.98 | 14.5% |

## E-05 Non-fluent English

| Group | Tickets | Answerable from docs | Hist. FCR | Hist. escalated | Mean resolution | Median resolution | Mean CSAT | Repeat contact |
|---|---|---|---|---|---|---|---|---|
| fluent | 380 | 71.1% | 43.2% | 56.8% | 6.8 h | 3.6 h | 2.95 | 22.4% |
| non_fluent | 120 | 72.5% | 45.8% | 54.2% | 7.8 h | 3.3 h | 3.04 | 19.2% |

Sofia said non-fluent tickets "have our worst satisfaction scores". The data does **not** support that: mean CSAT is 3.04 for non-fluent and 2.95 for fluent. It does support her point that they take longer: mean resolution 7.8 h against 6.8 h. The risk she describes moves into the new system instead: retrieval depends on phrasing, so the fairness audit has to check non-fluent tickets specifically.

## E-06 By customer tier

| Group | Tickets | Answerable from docs | Hist. FCR | Hist. escalated | Mean resolution | Median resolution | Mean CSAT | Repeat contact |
|---|---|---|---|---|---|---|---|---|
| standard | 253 | 69.2% | 43.1% | 56.9% | 7.4 h | 4.4 h | 2.98 | 19.8% |
| business | 164 | 75.0% | 48.2% | 51.8% | 6.0 h | 2.4 h | 2.91 | 23.2% |
| enterprise | 83 | 71.1% | 37.3% | 62.7% | 8.1 h | 6.2 h | 3.05 | 24.1% |

Ravi believed enterprise customers get answers in "about an hour". In this data enterprise tickets are the slowest to resolve (median 6.2 h against 2.4 h for business and 4.4 h for standard) and the most often escalated (63%). Marcus's worry that enterprise customers will notice any drop in service is therefore about a group that is already underserved, not one that is ahead.

## E-07 By urgency

| Group | Tickets | Answerable from docs | Hist. FCR | Hist. escalated | Mean resolution | Median resolution | Mean CSAT | Repeat contact |
|---|---|---|---|---|---|---|---|---|
| medium | 226 | 69.9% | 43.8% | 56.2% | 6.7 h | 3.1 h | 2.99 | 26.1% |
| high | 146 | 72.6% | 39.7% | 60.3% | 8.0 h | 5.7 h | 2.86 | 20.5% |
| low | 128 | 72.7% | 48.4% | 51.6% | 6.5 h | 2.2 h | 3.06 | 14.8% |

Sofia works the queue oldest-first, not by urgency, and Ravi said a failing deployment costs him far more than a pagination question. The data shows high-urgency tickets take the *longest*: median 5.7 h, against 3.1 h for medium and 2.2 h for low. The queue order is costing the customers who can least afford to wait.

## E-08 By region

| Group | Tickets | Answerable from docs | Hist. FCR | Hist. escalated | Mean resolution | Median resolution | Mean CSAT | Repeat contact |
|---|---|---|---|---|---|---|---|---|
| north_america | 170 | 72.4% | 48.8% | 51.2% | 6.8 h | 1.8 h | 3.05 | 20.0% |
| europe | 151 | 76.2% | 43.7% | 56.3% | 7.0 h | 3.3 h | 3.01 | 21.9% |
| asia_pacific | 119 | 63.9% | 39.5% | 60.5% | 7.0 h | 4.9 h | 2.94 | 21.8% |
| latin_america | 60 | 71.7% | 38.3% | 61.7% | 7.6 h | 3.9 h | 2.73 | 25.0% |

## E-09 The documentation

- 29 articles across 10 categories: account (2), api (3), authentication (4), billing (3), data (3), deployment (4), integration (2), onboarding (2), performance (3), security (3).
- Last reviewed: 0 to 0 days ago (median 0). Ines's claim that the knowledge base is accurate within its review cycle is consistent with this.
- Articles that answer the most tickets: DOC-DATA-001 (27), DOC-API-003 (26), DOC-API-001 (24), DOC-API-002 (23), DOC-AUTH-003 (22).
- Articles never the expected answer in the development set: none.
- Intents with no answering article at all: feature_request, unclear_request. Ines: "feature requests, obviously, since there is no answer to retrieve".

- Ines said customers "do not describe problems in the words I used for the title". Only 36.4% of answerable tickets share more than one word with the title of the article that answers them, so a title or keyword search fails most of the time. Semantic retrieval is the direct fix.

## E-10 Tickets that must always reach a person

- 87 tickets (17.4%): compliance_request (26), security_incident (26), feature_request (20), unclear_request (15).
- Matches Sofia ("a security thing, which we are told to escalate every time"), Daniel (security, billing disputes, data location) and Ines (feature requests, roadmap).
- Daniel's concern about data location: data_residency is 29 tickets, not in the must-escalate set, 72.4% answerable. Open question for the client: should it always escalate?

## E-11 The same questions, over and over

- The 500 tickets contain only 188 distinct texts. 401 tickets (80.2%) repeat a question asked by someone else. Sofia: "The same ones over and over."
- 37 of those repeated questions were handled inconsistently: the same text was resolved directly for one customer and escalated for another (213 tickets). Sofia and Daniel both describe escalating out of low confidence rather than difficulty; this is what that looks like in the data.

## E-12 Repeat contacts

- history.repeat_contact is true for 21.6% of tickets.
- Same customer and same intent within 7 days, found directly in the data: 1 pairs.
