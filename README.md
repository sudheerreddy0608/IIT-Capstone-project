# CloudServe Customer Support System

An AI-assisted support system for CloudServe Solutions. It reads tickets from the four support channels (email, live chat, documentation comments, community forum) and handles each one in one of two ways:

- **Answers automatically** when the answer is in CloudServe's own documentation and it is safe to do so. The answer is grounded in that documentation and every claim is cited.
- **Escalates to an agent** in every other case, with a summary, the likely intent and urgency, the reason for escalating and the relevant documents already attached.

Every decision is written to an auditable log. Guardrails check every draft and can block it. A kill switch stops all automatic answers immediately.

> **Why this and not a chatbot.** Most incoming tickets are already answered somewhere in CloudServe's documentation; the problem is delivering those answers, not a shortage of them. See `docs/architecture.md` and `docs/decisions.md`.

---

## 1. Requirements
- **Python 3.11.** The project is tested on 3.11; it needs 3.10 or later.
- **Git**
- **About 3 GB of free disk space**, for the CPU-only PyTorch and the embedding model.
- **Internet access on first setup**, to download packages and the ~90 MB embedding model.
- **Optional:** a free [OpenRouter](https://openrouter.ai) API key. Without a key, the system still runs end to end and escalates every ticket that would otherwise have been answered automatically. That is the designed degraded mode.

## 2. Install

All commands run from the project root (the folder containing this README).

**Windows (PowerShell)**

> **Windows path length:** PyTorch's package contains very deep file paths. Clone into a short path such as `C:\work\cloudserve-customer-support`. Otherwise `pip install` can fail with `OSError: [Errno 2] No such file or directory ... enable-long-paths`. As an alternative, enable long paths once, in an administrator PowerShell: `New-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" -Name LongPathsEnabled -Value 1 -PropertyType DWORD -Force`

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
copy .env.example .env
```
If PowerShell refuses to run `Activate.ps1`, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or use `.venv\Scripts\activate.bat` from cmd.

**macOS / Linux**
```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env
```

**GitHub Codespaces (no local install)**

On the repository page choose **Code → Codespaces → Create codespace on main**. The container in `.devcontainer/` installs the requirements, creates `.env` and runs the setup step automatically, which takes about 5–10 minutes the first time. Before you create it, add your key as a Codespaces secret named `OPENROUTER_API_KEY` (GitHub → Settings → Codespaces → Secrets). Then continue from step 5. Port 8000 is forwarded, so `/docs` opens in your browser.

## 3. Configure
Open `.env` and replace `your_key_here` with your OpenRouter key. `.env` is in `.gitignore`; never commit it. To use Groq instead, set the three lines shown in the comments in `.env.example`.

Every other setting has a working default.

## 4. Set up (once)
```bash
python -m scripts.setup
```
This step:
- trains the intent, urgency and answerability classifier on `data/development_tickets.json`;
- embeds the 29 documentation articles into a local Chroma store;
- creates the decision-log database.

Everything it creates goes in `storage/` and `models/`. It takes about 1–3 minutes, and re-running it is safe.

## 5. Run

**The full evaluation, unattended (one command):**
```bash
python -m evaluation.harness --input data/validation_tickets.json --output evaluation/results/validation
```
- `--input` is any ticket file with the pack's schema: a JSON list, `{"tickets": [...]}`, or JSON Lines.
- Every ticket ends as an automatic answer, an escalation or a block. None are dropped.
- The run never stops for a bad ticket.

When it finishes, the output folder contains:

| File | Contents |
|---|---|
| `metrics_report.md` | The metrics report: volume, business, technical and governance figures, with calibration and fairness tables |
| `metrics.json` | The same figures, machine-readable |
| `results.jsonl` | One line per ticket: action, reason, answer, citations, guardrail results, latency |
| `decision_log.csv` | Every decision-log row for this run. It reconciles with `results.jsonl`. |

Each run is also recorded in `evaluation/run_registry.jsonl` with its date and input-file hash, so the number of runs against any file is known.

Optional flags:
- `--limit 20` for a quick check;
- `--metrics-port 8001` to expose live Prometheus metrics during the run.

**The API:**
```bash
python -m src.api
```
Interactive docs open at http://127.0.0.1:8000/docs. To submit a ticket:
```bash
curl -X POST http://127.0.0.1:8000/tickets -H "Content-Type: application/json" -d "{\"ticket_id\":\"T-1\",\"channel\":\"chat\",\"subject\":\"\",\"body\":\"The console says invalid credentials but my password is correct\"}"
```
PowerShell alternative:
```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/tickets -ContentType 'application/json' -Body '{"ticket_id":"T-1","channel":"chat","body":"The console says invalid credentials but my password is correct"}'
```
Other endpoints: `GET /health`, `GET /metrics` (Prometheus), `GET`/`POST /kill-switch`.

**The demonstration tickets.** `data/demo_tickets.json` holds one ticket per channel, an escalation and a guardrail trigger:
```bash
python -m scripts.demo
```

## 6. Test
```bash
python -m pytest tests/ -v
```
The tests use a simulated model provider, so they need no key and no network after setup. They cover each acceptance criterion:
- ingestion from all four channels and malformed input;
- confidence scores;
- retrieval that resolves to the corpus, and empty retrieval;
- deterministic routing;
- citations;
- every guardrail blocking;
- decision-log reconciliation;
- provider outage, rate limiting and broken model output;
- the harness on an unseen file;
- the API.

## 7. Kill switch (stop all automatic answers)
Any one of these takes effect on the next ticket, with no restart or redeploy:
- `POST /kill-switch` with `{"enabled": false}`. Re-enable with `{"enabled": true}`.
- Create the file `storage/KILL_SWITCH`. Delete it to re-enable.
- Set `AUTO_RESPOND_ENABLED=false` in `.env`. This one takes effect when the process restarts.

While the switch is on, every ticket is escalated with its summary and the reason "kill switch".

## 8. Monitoring (optional, needs Docker)
```bash
cd monitoring
docker compose up -d
```
- Prometheus: http://localhost:9090
- Grafana: http://localhost:3000 (dashboard "CloudServe Customer Support")

The dashboard shows:
- tickets per hour by channel and outcome;
- automatic answers vs escalations;
- median and p95 latency;
- guardrail activations;
- the confidence distribution.

Start the API, or run the harness with `--metrics-port 8001`, so there is something to scrape.

## 9. Project layout
```
src/            ingest, classify, retrieve, route, generate, guardrails, logging_store, pipeline (LangGraph), api
prompts/        versioned prompt library and register (prompts/README.md)
evaluation/     harness, metrics, hallucination review, run registry
tests/          pytest suite (one or more tests per acceptance criterion)
analysis/       design experiments on the development set (python -m analysis.experiments)
scripts/        setup, demo
docs/           architecture, design decisions with evidence, experiment results
data/           the pack's datasets (small; needed to train and to run)
monitoring/     Prometheus and Grafana configuration
```

## 10. Troubleshooting

| Symptom | Fix |
|---|---|
| `ModuleNotFoundError` | The virtual environment is not active. Activate it (step 2) and run commands from the project root. |
| `pip install` fails on Windows with `OSError ... enable-long-paths` | The folder path is too long for PyTorch's files. Move the project to a short path (for example `C:\work\`) or enable long paths (see step 2), then reinstall. |
| Every ticket escalates with "no API key configured" | Put your key in `.env` (step 3). This is the intended fallback, not a crash. |
| HTTP 401 from the provider | The key is wrong or has a stray space or newline. |
| HTTP 429 (rate limited) | Handled automatically with backoff. If it persists, set `LLM_MIN_INTERVAL_SECONDS=3` in `.env`. |
| First run is slow | The embedding model is downloading. It is cached afterwards. |
| `storage/` was deleted | Run `python -m scripts.setup` again. The system also rebuilds missing pieces automatically. |

## 11. Attribution
- **Libraries:** LangGraph, Chroma, sentence-transformers (`all-MiniLM-L6-v2`), scikit-learn, FastAPI, Prometheus client. Each is used under its own licence.
- **Datasets and documents:** from the FDE Capstone pack.
- **AI assistance:** code in this repository was written with the help of an AI coding assistant (Claude Code). Every component was reviewed, tested and is explained in `docs/`. The report's AI-use declaration gives the detail.
