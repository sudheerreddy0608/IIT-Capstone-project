# Triage of PR-03 v1.0 review of `src/guardrails.py` (29 Oct 2026)

- Model: `meta-llama/llama-3.1-8b-instruct`
- Requirements reviewed against: FR-11 and NFR-04
- Raw output: `2026-10-29_PR-03_guardrails.md`

| # | Finding (summarised) | Decision | Reason |
|---|---|---|---|
| 1 | `validate` should raise if any check fails | Rejected | By design, `validate` returns every result, and the pipeline blocks and escalates on any failure (`pipeline._validate`, `_finalise`). Raising would lose the record of what each check found, which FR-11 requires. |
| 2 | Customer-ID set difference can raise `TypeError` | Rejected | Subtracting sets cannot raise here. The case is covered by `tests/test_guardrails.py::test_private_data_blocks` (CUST-2002). |
| 3 | Injection search is case-sensitive | Rejected | `INJECTION` is compiled with `re.I`. The case is covered by `test_prompt_injection_in_ticket_blocks`. |
| 4 | Duplicate claims in the tone detail | Rejected (cosmetic) | Only affects the detail text; blocking behaviour is unchanged. |
| 5 | Same as #2 | Rejected | As #2. |
| 6–8 | Add `answer != ""` to the phone, card and secret checks | Rejected | No effect: an empty answer has no matches, and empty answers never reach `validate` (they escalate as "no draft"). |

**Outcome:** 0 of 8 findings accepted.

**What this says about the prompt:**
- An 8B model reviewing code produces confident but incorrect findings.
- PR-03 is kept as a checklist generator. Its findings are never applied without verification against the tests.
- For real review we used the test suite plus a human read-through.
- This is recorded as a known weakness in the Stage 3 register and in the AI-use declaration.
