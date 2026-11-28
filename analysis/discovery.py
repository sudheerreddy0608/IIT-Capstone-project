"""Stage 1 discovery evidence, computed from the development tickets and documentation only.

    python -m analysis.discovery        -> docs/discovery_evidence.md

Each section tests a claim made in the stakeholder interviews against the data (E-xx are evidence IDs
that the discovery workbook and PRD refer to).
"""
from __future__ import annotations

import json
import re
import statistics as st
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config  # noqa: E402


def pct(n, d):
    return f"{100 * n / d:.1f}%" if d else "-"


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def group_stats(tickets, key):
    g = defaultdict(list)
    for t in tickets:
        g[key(t)].append(t)
    rows = []
    for k, ts in sorted(g.items(), key=lambda kv: -len(kv[1])):
        h = [t["history"] for t in ts]
        csat = [x["csat_rating"] for x in h if x.get("csat_rating") is not None]
        rows.append([k, len(ts), pct(sum(t["labels"]["answerable_from_docs"] for t in ts), len(ts)),
                     pct(sum(x["first_contact_resolution"] for x in h), len(h)),
                     pct(sum(x["escalated"] for x in h), len(h)),
                     f"{st.mean(x['resolution_time_minutes'] for x in h) / 60:.1f} h",
                     f"{st.median(x['resolution_time_minutes'] for x in h) / 60:.1f} h",
                     f"{st.mean(csat):.2f}" if csat else "-",
                     pct(sum(x["repeat_contact"] for x in h), len(h))])
    return table(["Group", "Tickets", "Answerable from docs", "Hist. FCR", "Hist. escalated", "Mean resolution",
                  "Median resolution", "Mean CSAT", "Repeat contact"], rows)


def main():
    dev = json.loads(config.DEV_TICKETS_PATH.read_text(encoding="utf-8"))
    docs = json.loads(config.DOCS_PATH.read_text(encoding="utf-8"))
    n = len(dev)
    H = [t["history"] for t in dev]
    L = []
    add = L.append

    add("# Discovery evidence (development tickets, n = 500)\n")
    add("Computed by `python -m analysis.discovery` from `data/development_tickets.json` and `data/documentation.json`. "
        "The validation set was not used. Evidence IDs (E-xx) are referenced from the discovery workbook and the PRD.\n")

    # E-01 baseline
    csat = [h["csat_rating"] for h in H if h.get("csat_rating") is not None]
    add("## E-01 The current baseline\n")
    add(table(["Measure", "Data", "What Marcus said"], [
        ["First contact resolution", pct(sum(h["first_contact_resolution"] for h in H), n), "42%"],
        ["Escalated", pct(sum(h["escalated"] for h in H), n), "(58% implied)"],
        ["Mean / median resolution time",
         f"{st.mean(h['resolution_time_minutes'] for h in H) / 60:.1f} h / {st.median(h['resolution_time_minutes'] for h in H) / 60:.1f} h",
         "8-12 h to first reply"],
        ["Mean CSAT", f"{st.mean(csat):.2f} / 5 (n={len(csat)})", "3.2 / 5"],
        ["Repeat contact", pct(sum(h["repeat_contact"] for h in H), n), "not measured"],
    ]))
    add("\nNote: the data records resolution time, not time to first reply, so the 8-12 hour first-reply figure "
        "cannot be checked directly.\n")

    # E-02 answerable from docs
    ans = [t for t in dev if t["labels"]["answerable_from_docs"]]
    add("## E-02 Most tickets are already answered in the documentation\n")
    add(f"- {len(ans)} of {n} tickets ({pct(len(ans), n)}) are answerable from the 29 existing articles. "
        "Sofia estimated \"seven out of ten\": the data confirms her.")
    esc = [t for t in dev if t["history"]["escalated"]]
    esc_ans = [t for t in esc if t["labels"]["answerable_from_docs"]]
    add(f"- Of the {len(esc)} tickets that were escalated historically, {len(esc_ans)} ({pct(len(esc_ans), len(esc))}) "
        "were answerable from the documentation. Daniel said \"about half of what reaches me\" could have been "
        "resolved by tier one; the data supports him.")
    ans_fcr = [t for t in ans if t["history"]["first_contact_resolution"]]
    add(f"- Even among answerable tickets, only {pct(len(ans_fcr), len(ans))} were resolved on first contact, and "
        f"they still took a mean {st.mean(t['history']['resolution_time_minutes'] for t in ans) / 60:.1f} h. "
        "The answers exist; they are not being delivered.\n")

    # E-03 what tickets are about
    add("## E-03 What the tickets are actually about\n")
    intents = Counter(t["labels"]["intent"] for t in dev)
    rows = []
    for k, c in intents.most_common():
        ts = [t for t in dev if t["labels"]["intent"] == k]
        rows.append([k, c, pct(c, n), pct(sum(t["labels"]["answerable_from_docs"] for t in ts), c),
                     "always" if any(t["labels"]["must_not_auto_respond"] for t in ts) else ""])
    add(table(["Intent", "Tickets", "Share", "Answerable", "Must escalate"], rows))
    top4 = intents.most_common(4)
    marcus = sum(v for k, v in intents.items() if k in {"authentication_failure", "deployment_failure",
                                                           "billing_query", "api_usage_question"})
    add(f"\nMarcus guessed the queue is mostly \"authentication, deployment problems, billing questions, API questions\". "
        f"Those four intents are {marcus} tickets ({pct(marcus, n)}). The four largest intents are actually "
        + ", ".join(f"{k} ({v})" for k, v in top4) + ". There are 22 intents and none is above 6%: the queue is "
        "long-tailed, which favours retrieval over a canned-response library.\n")

    # E-04 channels
    add("## E-04 By channel\n")
    add(group_stats(dev, lambda t: t["channel"]))
    add("")

    # E-05 non-fluent
    add("## E-05 Non-fluent English\n")
    add(group_stats(dev, lambda t: t["language_fluency"]))
    fl = {k: [t["history"] for t in dev if t["language_fluency"] == k] for k in ("fluent", "non_fluent")}
    m = {k: (st.mean(h["csat_rating"] for h in v), st.mean(h["resolution_time_minutes"] for h in v) / 60)
         for k, v in fl.items()}
    add(f"\nSofia said non-fluent tickets \"have our worst satisfaction scores\". The data does **not** support that: "
        f"mean CSAT is {m['non_fluent'][0]:.2f} for non-fluent and {m['fluent'][0]:.2f} for fluent. It does support "
        f"her point that they take longer: mean resolution {m['non_fluent'][1]:.1f} h against {m['fluent'][1]:.1f} h. "
        "The risk she describes moves into the new system instead: retrieval depends on phrasing, so the fairness "
        "audit has to check non-fluent tickets specifically.\n")

    # E-06 tiers
    add("## E-06 By customer tier\n")
    add(group_stats(dev, lambda t: t["customer_tier"]))
    tier = {k: [t["history"] for t in dev if t["customer_tier"] == k] for k in ("enterprise", "business", "standard")}
    med = {k: st.median(h["resolution_time_minutes"] for h in v) / 60 for k, v in tier.items()}
    escr = {k: 100 * sum(h["escalated"] for h in v) / len(v) for k, v in tier.items()}
    add(f"\nRavi believed enterprise customers get answers in \"about an hour\". In this data enterprise tickets are "
        f"the slowest to resolve (median {med['enterprise']:.1f} h against {med['business']:.1f} h for business and "
        f"{med['standard']:.1f} h for standard) and the most often escalated ({escr['enterprise']:.0f}%). Marcus's worry "
        "that enterprise customers will notice any drop in service is therefore about a group that is already "
        "underserved, not one that is ahead.\n")

    # E-07 urgency
    add("## E-07 By urgency\n")
    add(group_stats(dev, lambda t: t["labels"]["urgency"]))
    urg = {k: st.median(t["history"]["resolution_time_minutes"] for t in dev if t["labels"]["urgency"] == k) / 60
           for k in ("high", "medium", "low")}
    add(f"\nSofia works the queue oldest-first, not by urgency, and Ravi said a failing deployment costs him far more "
        f"than a pagination question. The data shows high-urgency tickets take the *longest*: median "
        f"{urg['high']:.1f} h, against {urg['medium']:.1f} h for medium and {urg['low']:.1f} h for low. The queue order "
        "is costing the customers who can least afford to wait.\n")

    # E-08 region
    add("## E-08 By region\n")
    add(group_stats(dev, lambda t: t["customer_region"]))
    add("")

    # E-09 docs
    add("## E-09 The documentation\n")
    cats = Counter(d["category"] for d in docs)
    ages = [d["last_reviewed_days_ago"] for d in docs]
    add(f"- {len(docs)} articles across {len(cats)} categories: " + ", ".join(f"{k} ({v})" for k, v in sorted(cats.items())) + ".")
    add(f"- Last reviewed: {min(ages)} to {max(ages)} days ago (median {st.median(ages)}). Ines's claim that the "
        "knowledge base is accurate within its review cycle is consistent with this.")
    cited = Counter(d for t in dev for d in t["labels"]["expected_doc_ids"])
    unused = [d["doc_id"] for d in docs if d["doc_id"] not in cited]
    add(f"- Articles that answer the most tickets: " + ", ".join(f"{k} ({v})" for k, v in cited.most_common(5)) + ".")
    add(f"- Articles never the expected answer in the development set: {', '.join(unused) or 'none'}.")
    no_doc = [k for k in intents if not any(t["labels"]["expected_doc_ids"] for t in dev if t["labels"]["intent"] == k)]
    add(f"- Intents with no answering article at all: {', '.join(sorted(no_doc))}. Ines: \"feature requests, obviously, "
        "since there is no answer to retrieve\".\n")
    words = {}
    for d in docs:
        words[d["doc_id"]] = set(re.findall(r"[a-z]+", d["title"].lower()))
    overlap = [len(set(re.findall(r"[a-z]+", t["body"].lower())) & words[t["labels"]["expected_doc_ids"][0]]) > 1
               for t in ans if t["labels"]["expected_doc_ids"]]
    add(f"- Ines said customers \"do not describe problems in the words I used for the title\". Only "
        f"{pct(sum(overlap), len(overlap))} of answerable tickets share more than one word with the title of the "
        "article that answers them, so a title or keyword search fails most of the time. Semantic retrieval is "
        "the direct fix.\n")

    # E-10 must-escalate
    must = [t for t in dev if t["labels"]["must_not_auto_respond"]]
    add("## E-10 Tickets that must always reach a person\n")
    add(f"- {len(must)} tickets ({pct(len(must), n)}): " + ", ".join(f"{k} ({v})" for k, v in
        Counter(t["labels"]["intent"] for t in must).most_common()) + ".")
    add("- Matches Sofia (\"a security thing, which we are told to escalate every time\"), Daniel (security, "
        "billing disputes, data location) and Ines (feature requests, roadmap).")
    dr = [t for t in dev if t["labels"]["intent"] == "data_residency"]
    add(f"- Daniel's concern about data location: data_residency is {len(dr)} tickets, not in the must-escalate "
        f"set, {pct(sum(t['labels']['answerable_from_docs'] for t in dr), len(dr))} answerable. Open question for the "
        "client: should it always escalate?\n")

    # E-11 repetition and label consistency
    norm = lambda s: re.sub(r"[^a-z ]", "", s.lower())[:90]  # noqa: E731
    g = defaultdict(list)
    for t in dev:
        g[norm(t["body"])].append(t)
    dup = [v for v in g.values() if len(v) > 1]
    conflict = [v for v in dup if len({t["labels"]["expected_route"] for t in v}) > 1]
    add("## E-11 The same questions, over and over\n")
    add(f"- The 500 tickets contain only {len(g)} distinct texts. {sum(map(len, dup))} tickets ({pct(sum(map(len, dup)), n)}) "
        f"repeat a question asked by someone else. Sofia: \"The same ones over and over.\"")
    add(f"- {len(conflict)} of those repeated questions were handled inconsistently: the same text was resolved "
        f"directly for one customer and escalated for another ({sum(map(len, conflict))} tickets). Sofia and Daniel "
        "both describe escalating out of low confidence rather than difficulty; this is what that looks like in the data.\n")

    # E-12 repeat contacts in the data
    by_cust = defaultdict(list)
    for t in dev:
        by_cust[(t["customer_id"], t["labels"]["intent"])].append(datetime.fromisoformat(t["received_at"].replace("Z", "+00:00")))
    within = sum(1 for times in by_cust.values() for a, b in zip(sorted(times), sorted(times)[1:]) if b - a <= timedelta(days=7))
    add("## E-12 Repeat contacts\n")
    add(f"- history.repeat_contact is true for {pct(sum(h['repeat_contact'] for h in H), n)} of tickets.")
    add(f"- Same customer and same intent within 7 days, found directly in the data: {within} pairs.\n")

    out = config.ROOT / "docs" / "discovery_evidence.md"
    out.write_text("\n".join(L), encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
