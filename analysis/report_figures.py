"""Figures for the report, generated from the experiment and run outputs (no hand-entered numbers).

    python -m analysis.report_figures      -> docs/figures/*.png

Needs matplotlib (documentation only, not a runtime dependency): pip install matplotlib==3.9.2
"""
from __future__ import annotations

import json
import statistics as st
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import config  # noqa: E402

OUT = config.ROOT / "docs" / "figures"
RES = config.ROOT / "evaluation" / "results"
# Reference palette, light mode (validated: scripts/validate_palette.js, 3 slots, all checks pass)
SURFACE, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
S1, S2, S3 = "#2a78d6", "#eb6834", "#1baf7a"

plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "text.color": INK, "font.size": 9, "axes.titlesize": 10, "axes.titleweight": "bold",
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.6, "axes.axisbelow": True, "legend.frameon": False,
})


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(OUT / name, dpi=200)
    plt.close(fig)
    print("wrote", OUT / name)


def bars(ax, labels, series, colors, fmt="{:.1f}%", inside=False):
    """Grouped bars with a 2px surface gap and a direct value label on each bar (above, or inside the top)."""
    n = len(series)
    width = 0.8 / n
    for i, ((name, vals), c) in enumerate(zip(series.items(), colors)):
        xs = [x + (i - (n - 1) / 2) * width for x in range(len(labels))]
        b = ax.bar(xs, vals, width * 0.94, color=c, label=name, edgecolor=SURFACE, linewidth=1.5)
        for rect, v in zip(b, vals):
            top = (rect.get_x() + rect.get_width() / 2, rect.get_height())
            if inside:
                ax.annotate(fmt.format(v), top, xytext=(0, -4), textcoords="offset points", ha="center",
                            va="top", fontsize=8.5, color=SURFACE, fontweight="bold")
            else:
                ax.annotate(fmt.format(v), top, xytext=(0, 2), textcoords="offset points", ha="center",
                            va="bottom", fontsize=8, color=INK)
    ax.set_xticks(range(len(labels)), labels)
    ax.grid(axis="x", visible=False)


def fig_escalation_cost(dev):
    groups = {"Escalated": [t for t in dev if t["history"]["escalated"]],
              "Resolved without\nescalation": [t for t in dev if not t["history"]["escalated"]]}
    hours = [st.mean(t["history"]["resolution_time_minutes"] for t in g) / 60 for g in groups.values()]
    csat = [st.mean(t["history"]["csat_rating"] for t in g) for g in groups.values()]
    fig, (a, b) = plt.subplots(1, 2, figsize=(7, 2.8))
    bars(a, list(groups), {"Mean resolution time": hours}, [S1], "{:.1f} h")
    a.set_title("Mean resolution time (hours)")
    bars(b, list(groups), {"Mean CSAT": csat}, [S2], "{:.2f}")
    b.set_title("Mean satisfaction (1-5)")
    b.set_ylim(0, 5)
    save(fig, "fig_escalation_cost.png")


def fig_urgency(dev):
    levels = ["high", "medium", "low"]
    med = [st.median(t["history"]["resolution_time_minutes"] for t in dev if t["labels"]["urgency"] == u) / 60
           for u in levels]
    fig, ax = plt.subplots(figsize=(4.5, 2.6))
    bars(ax, ["High", "Medium", "Low"], {"Median resolution": med}, [S1], "{:.1f} h")
    ax.set_title("Median resolution time by urgency (hours)")
    save(fig, "fig_urgency.png")


def fig_threshold(exp):
    rows = exp["threshold_sweep"]
    th = [r["answer_threshold"] for r in rows]
    fig, ax = plt.subplots(figsize=(6, 3))
    ax.plot(th, [100 * r["auto_rate"] for r in rows], color=S1, lw=2, marker="o", ms=4, label="Answered automatically")
    ax.plot(th, [100 * r["wrong_auto_share_of_auto"] for r in rows], color=S2, lw=2, marker="o", ms=4,
            label="Wrong among automatic answers")
    ax.axvline(0.55, color=INK2, lw=1, ls="--")
    ax.annotate("chosen 0.55", (0.555, 92), fontsize=8, color=INK2)
    ax.set_xlabel("Answerability threshold")
    ax.set_ylabel("% of development tickets")
    ax.set_ylim(0, 100)
    ax.set_title("Answerability threshold trade-off (development set, 5-fold CV)")
    ax.legend(loc="center left")
    save(fig, "fig_threshold.png")


def fig_calibration(exp):
    rows = exp["classifier"]["answerability_calibration"]
    fig, ax = plt.subplots(figsize=(4.2, 3.4))
    stated = [100 * r["stated"] for r in rows]
    observed = [100 * r["observed"] for r in rows]
    ax.plot([0, 100], [0, 100], color=GRID, lw=1.5, label="Perfect calibration")
    ax.plot(stated, observed, color=S1, lw=2, marker="o", ms=6, label="Answerability model")
    for s, o, r in zip(stated, observed, rows):
        ax.annotate(f"n={r['n']}", (s, o), xytext=(6, 4 if o < 10 else -11), textcoords="offset points",
                    fontsize=7, color=INK2)
    ax.set_xlabel("Stated probability (%)")
    ax.set_ylabel("Observed share correct (%)")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.set_title("Calibration of the answerability model\n(development set, 5-fold CV)")
    ax.legend(loc="upper left", fontsize=8)
    save(fig, "fig_calibration.png")


def fig_outcomes(val):
    b = val["business"]
    hb = b["historical_baseline"]
    fig, ax = plt.subplots(figsize=(5.2, 2.9))
    bars(ax, ["First contact resolution", "Escalation rate"],
         {"Historical baseline": [hb["first_contact_resolution_pct"], hb["escalation_rate_pct"]],
          "This system": [b["first_contact_resolution_pct"], b["escalation_rate_pct"]]}, [INK2, S1], inside=True)
    ax.set_xlim(-0.6, 1.95)
    ax.hlines(60, -0.42, 0.42, color=S2, lw=1.5, ls="--")
    ax.hlines(30, 0.58, 1.42, color=S2, lw=1.5, ls="--")
    ax.annotate("target >= 60%", (0.45, 60), va="center", fontsize=7.5, color=INK2)
    ax.annotate("target <= 30%", (1.45, 30), va="center", fontsize=7.5, color=INK2)
    ax.set_ylim(0, 100)
    ax.set_ylabel("% of tickets")
    ax.set_title("Validation set (80 tickets): outcomes against baseline")
    ax.legend(loc="upper right", fontsize=8)
    save(fig, "fig_outcomes.png")


def fig_fairness(before, after):
    def seg(m):
        f = {r["segment"]: r for r in m["governance"]["fairness"]["language_fluency"]}
        return f["fluent"]["retrieval_hit_rate"], f["non_fluent"]["retrieval_hit_rate"]
    b, a = seg(before), seg(after)
    fig, ax = plt.subplots(figsize=(5.2, 2.9))
    bars(ax, ["Fluent English", "Non-fluent English"], {"v1.0 (text query)": list(b), "v1.1 (intent + text)": list(a)},
         [INK2, S1], inside=True)
    ax.set_ylim(0, 100)  # bars start at zero; the labels carry the exact values
    ax.set_ylabel("Retrieval hit rate (%)")
    ax.set_title("Retrieval by language fluency (development set, 500)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2, fontsize=8)
    save(fig, "fig_fairness.png")


def main():
    dev = json.loads(config.DEV_TICKETS_PATH.read_text(encoding="utf-8"))
    exp = json.loads((config.ROOT / "docs" / "experiments.json").read_text(encoding="utf-8"))
    load = lambda name: json.loads((RES / name / "metrics.json").read_text(encoding="utf-8"))  # noqa: E731
    fig_escalation_cost(dev)
    fig_urgency(dev)
    fig_threshold(exp)
    fig_calibration(exp)
    fig_outcomes(load("validation_run3_coldcache"))
    fig_fairness(load("dev500"), load("dev500_v110"))


if __name__ == "__main__":
    main()
