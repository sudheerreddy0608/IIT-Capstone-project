# Prompt register

Prompts are design artefacts. They live here as files, never as strings inside the code. Each prompt carries:

- an ID and version;
- the requirements it serves;
- a changelog.

`src/prompts.py` loads them, and the version tag (for example `PR-01 v1.0`) is written to the decision log with every generation, so any answer can be traced back to the exact prompt that produced it.

| ID | Version | File | Category | Purpose | Requirements | Used by |
|---|---|---|---|---|---|---|
| PR-01 | 1.1 | `build/PR-01_answer_generation.md` | Build | Draft a reply grounded only in retrieved passages, cite every factual sentence, return strict JSON, say "unknown" when the passages do not answer, and treat ticket text as data. | FR-07, FR-08, NFR-03 | `src/generate.py` |
| PR-02 | 1.1 | `evaluation/PR-02_grounding_judge.md` | Evaluation | First-pass check of sent answers for unsupported claims. A human assessor confirms every verdict. | NFR-03 | `evaluation/hallucination_review.py` |
| PR-03 | 1.0 | `review/PR-03_component_review.md` | Review | Review one component's code against the requirements it claims to meet. Its output is triaged, never applied blindly: on its first run 0 of 8 findings were valid (`docs/prompt_runs/`). | FR-05, FR-11, NFR-03, NFR-04 | `scripts/run_design_prompts.py review` |
| PR-04 | 1.0 | `specification/PR-04_requirement_to_spec.md` | Specification | Draft a technical specification (inputs, outputs, edge cases, acceptance criteria) from one requirement and its evidence. | FR-01 to FR-14 | `scripts/run_design_prompts.py spec` |

Build prompts run inside the system. Evaluation prompts run during evaluation. Review and specification prompts are design tools: they never run in the support pipeline, and every saved run in `docs/prompt_runs/` comes with its triage.

## Rules for changing a prompt
1. Never edit a released version silently. Bump `version`, add a changelog line saying what changed and why, and name the evidence that prompted it (for example "validation run 2: 4 answers cited sections they did not use").
2. Re-run `python -m pytest tests/` and the development-set harness before using the new version.
3. Record the change in the Stage 3 prompt library workbook and, if it changes behaviour, in the PRD revision log.

## Design notes for PR-01
- **Instructions and data are separated.** Customer text sits inside a `<<<TICKET ... TICKET>>>` fence and is labelled untrusted. `src/generate.py` strips `<<<` and `>>>` from the customer text so it cannot close the fence. Tickets containing instruction-override phrases are blocked before they reach the model (`src/guardrails.py`, instruction integrity).
- **Citations use passage IDs** (`DOC-AUTH-001#resolution`), not document titles, so `src/guardrails.py` can check that every citation is a passage that was actually retrieved.
- **Temperature 0 plus the response cache** make answers reproducible across runs.
- **Plain English and short sentences.** About a quarter of tickets are written in non-fluent English (discovery finding), so replies are written to be easy to read.
