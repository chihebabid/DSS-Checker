#!/usr/bin/env python3
"""Figures for a cfg_race.py campaign (runs.csv), plus a memory-scaling figure across cfgs.

Usage:
  plot_race.py --runs race/runs.csv --cfg 5 --out cfg5/figures          # one cfg: completion, cumulative time, memory
  plot_race.py --runs race/runs.csv --overview --out race/figures       # all race cfgs: completed formulas per tool
       [--mem-csv 1=cfg1/memory/memoire.csv --mem-csv 2=...]            # + peak memory per cfg (cfg_race cfgs and these)

Each figure is written as .png and .pdf. Tools are colored and also marked (marker / direct label),
so identity never relies on color alone.
"""
import argparse, csv, os
from collections import defaultdict
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

TOOLS = ["DSS-Checker", "LTSmin full", "LTSmin onthefly"]
LABEL = {"DSS-Checker": "DSS-Checker", "LTSmin full": "LTSmin complete (sym + etf2lts-seq)",
         "LTSmin onthefly": "LTSmin on-the-fly (pnml2lts-seq)"}
SHORT = {"DSS-Checker": "DSS-Checker", "LTSmin full": "LTSmin complete", "LTSmin onthefly": "LTSmin on-the-fly"}
COLOR = {"DSS-Checker": "#257de0", "LTSmin full": "#f47230", "LTSmin onthefly": "#00b894"}
MARKER = {"DSS-Checker": "o", "LTSmin full": "s", "LTSmin onthefly": "^"}
DY = {"DSS-Checker": 0, "LTSmin full": 7, "LTSmin onthefly": -7}
TEXT, TEXT2, GRID, UNFIN = "#191919", "#666666", "#e6e6e6", "#c9c9c9"

plt.rcParams.update({"font.size": 10, "axes.edgecolor": TEXT2, "axes.labelcolor": TEXT, "xtick.color": TEXT2,
                     "ytick.color": TEXT2, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
                     "legend.frameon": False, "savefig.dpi": 150})


def save(fig, out, name):
    os.makedirs(out, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(os.path.join(out, f"{name}.{ext}"), bbox_inches="tight")
    plt.close(fig)
    print("  ", os.path.join(out, name + ".{png,pdf}"))


def load(path):
    rows = list(csv.DictReader(open(path)))
    for r in rows:
        r["cfg"] = int(r["cfg"])
        r["t"] = float(r["time_s"]) if r["time_s"] else None
        r["m"] = float(r["mem_mb"]) if r["mem_mb"] else None
    return rows


def fl(x):
    return float(x) if x not in (None, "") else None


def cfg_figures(rows, cfg, out, title):
    R = {t: [r for r in rows if r["cfg"] == cfg and r["tool"] == t] for t in TOOLS}
    total = max(len(v) for v in R.values())
    # mapping formula -> module (from DSS rows), for the x axis of the memory figure
    fid = {}
    for r in R["DSS-Checker"]:
        fid.setdefault(r["formula"], (int(r["module"]), int(r["prop"])))

    # 1. completion ------------------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(8, 3.0))
    for i, t in enumerate(TOOLS):
        y = len(TOOLS) - 1 - i
        hold = sum(r["status"] == "DONE" and r["verdict"].startswith("verifi") for r in R[t])
        fail = sum(r["status"] == "DONE" and r["verdict"].startswith("viol") for r in R[t])
        unf = len(R[t]) - hold - fail
        why = sorted({r["status"].split("(")[0] for r in R[t] if r["status"] != "DONE"})
        left = 0; small = []
        for n, face, hatch, alpha, lab in ((hold, COLOR[t], None, 1.0, f"{hold} true"),
                                           (fail, COLOR[t], None, 0.45, f"{fail} false"),
                                           (unf, UNFIN, "///", 1.0, f"{unf} " + "/".join(w.lower() for w in why))):
            if n:
                ax.barh(y, n - 0.25, left=left + 0.125, height=0.6, color=face, alpha=alpha, hatch=hatch,
                        edgecolor="white" if hatch is None else TEXT2, linewidth=0)
                if n >= 6:
                    ax.text(left + n / 2, y, lab, ha="center", va="center", fontsize=9, color=TEXT)
                else:
                    small.append(lab)
            left += n
        ax.text(total + 1, y, f"{hold + fail}/{len(R[t])}" + (f"\n({', '.join(small)})" if small else ""), va="center", fontsize=10, color=TEXT,
                fontweight="bold" if hold + fail == len(R[t]) else "normal")
    ax.set_yticks(range(len(TOOLS)), [SHORT[t] for t in reversed(TOOLS)])
    ax.set_xlim(0, total + 12)
    ax.set_xlabel("formulas (all modules): dark = true, light = false, hatched = unfinished\n(truncated = LTSmin hit its 2^24-state table cap)")
    ax.grid(axis="y", visible=False)
    ax.set_title(f"{title} cfg{cfg}: formulas each tool answers within the limits", loc="left", color=TEXT)
    save(fig, out, f"cfg{cfg}_completion")

    # 2. cumulative time to answer -----------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(8, 4.2))
    for t in TOOLS:
        done = [r for r in R[t] if r["status"] == "DONE"]
        if not done:
            continue
        start = fl(done[0]["build_s"]) or 0.0
        ts = sorted(r["t"] for r in done)
        xs, ys, acc = [0], [start], start
        for k, v in enumerate(ts, 1):
            acc += v
            xs.append(k); ys.append(acc)
        ax.step(xs, ys, where="post", color=COLOR[t], linewidth=2, label=LABEL[t])
        ax.plot(xs[-1], ys[-1], MARKER[t], color=COLOR[t], markersize=8, markeredgecolor="white")
        note = f"{len(done)}/{len(R[t])}" + (f" (build {start:.0f} s)" if start > 1 else "")
        ax.annotate(note, (xs[-1], ys[-1]), xytext=(6, 0), textcoords="offset points", va="center",
                    fontsize=9, color=TEXT)
    ax.axvline(total, color=TEXT2, linestyle=":", linewidth=1)
    ax.text(total, 0.02, " all formulas", va="bottom", ha="left", fontsize=8, color=TEXT2,
            transform=ax.get_xaxis_transform())
    ax.set_yscale("log")
    ax.set_xlim(0, total + 12)
    ax.set_xlabel("formulas answered (cheapest first)")
    ax.set_ylabel("cumulative time (s, log)")
    ax.legend(loc="lower right")
    ax.set_title(f"{title} cfg{cfg}: cumulative time (state-space build included)", loc="left", color=TEXT)
    save(fig, out, f"cfg{cfg}_cumulative_time")

    # 3. memory per formula ------------------------------------------------------------------------
    order = sorted(fid, key=lambda f: fid[f])
    x = {f: i + 1 for i, f in enumerate(order)}
    fig, ax = plt.subplots(figsize=(9, 4.4))
    for t in TOOLS:
        for st, filled in (("DONE", True), ("TRUNCATED", False)):
            pts = [(x[r["formula"]], r["m"]) for r in R[t] if r["status"].startswith(st) and r["m"]
                   and r["formula"] in x]
            if not pts:
                continue
            lab = LABEL[t] if filled else f"{SHORT[t]}: unfinished (2^24 table cap)"
            if t == "DSS-Checker":   # one process answers every formula: draw it as a level
                m = pts[0][1]
                ax.hlines(m, 1, len(order), color=COLOR[t], linewidth=2, label=f"{LABEL[t]} (one process, all {len(pts)})")
                continue
            ax.scatter([p[0] for p in pts], [p[1] for p in pts], marker=MARKER[t], s=36,
                       facecolors=COLOR[t] if filled else "white", edgecolors=COLOR[t], linewidths=1.4,
                       label=lab, zorder=3)
    full_build = [r for r in rows if r["cfg"] == cfg and r["tool"] == "LTSmin full"]
    per_mod = defaultdict(list)
    for f in order:
        per_mod[fid[f][0]].append(x[f])
    for mod, xs in per_mod.items():
        if mod > 1:
            ax.axvline(min(xs) - 0.5, color=GRID, linewidth=1, zorder=0)
        ax.text((min(xs) + max(xs)) / 2, 1.02, f"module {mod}", transform=ax.get_xaxis_transform(),
                ha="center", fontsize=9, color=TEXT2)
    ax.set_yscale("log")
    ax.grid(axis="x", visible=False)
    ax.set_xlim(0, len(order) + 1)
    ax.set_xlabel("formula (grouped by module; in each module 1–10 are true, 11–20 false on cfg1 or on their own cfg)")
    ax.set_ylabel("peak memory (MB, log)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2, fontsize=8.5)
    ax.set_title(f"{title} cfg{cfg}: peak memory per formula", loc="left", color=TEXT, pad=18)
    save(fig, out, f"cfg{cfg}_memory")


def overview(rows, out, title, memcsv, table_mb=None, limits="9 GB, 1800 s per run"):
    cfgs = sorted({r["cfg"] for r in rows})
    # 1. completed formulas per cfg ------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(8, 4.0))
    for t in TOOLS:
        ys = [sum(r["status"] == "DONE" for r in rows if r["cfg"] == c and r["tool"] == t) for c in cfgs]
        ax.plot(cfgs, ys, marker=MARKER[t], color=COLOR[t], linewidth=2, markersize=8,
                markeredgecolor="white", label=LABEL[t])
        ax.annotate(SHORT[t], (cfgs[-1], ys[-1]), xytext=(8, DY[t]), textcoords="offset points", va="center",
                    fontsize=9, color=TEXT)
    for c in cfgs:
        bad = {r["status"] for r in rows if r["cfg"] == c and r["tool"] == "DSS-Checker" and r["status"] != "DONE"}
        if any(b.startswith(("TIMEOUT", "OOM")) for b in bad):
            ax.annotate("DSS build timeout (1800 s, 4.2 GB)", (c, 0), xytext=(c + 0.3, 25), fontsize=8.5, color=TEXT2,
                        arrowprops=dict(arrowstyle="->", color=TEXT2))
    total = max(sum(1 for r in rows if r["cfg"] == c and r["tool"] == "DSS-Checker") for c in cfgs)
    ax.axhline(total, color=TEXT2, linestyle=":", linewidth=1)
    ax.set_xticks(cfgs, [f"cfg{c}" for c in cfgs])
    ax.set_xlim(cfgs[0] - 0.3, cfgs[-1] + 1.2)
    ax.set_ylim(-3, total + 6)
    ax.set_ylabel(f"formulas answered (of {total})")
    ax.set_xlim(cfgs[0] - 0.3, cfgs[-1] + 1.2) if len(cfgs) > 1 else None
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=3, fontsize=8.5)
    ax.set_title(f"{title}: formulas answered per configuration ({limits})", loc="left", color=TEXT)
    save(fig, out, "race_completion")

    # 2. peak memory per cfg -----------------------------------------------------------------------
    peak = defaultdict(dict)          # tool -> cfg -> (MB, finished?)
    col = {"DSS-Checker": "dss_mem_mo", "LTSmin full": "ltsmin_complet_mem_mo",
           "LTSmin onthefly": "ltsmin_onthefly_mem_mo"}
    for spec in memcsv:
        c, path = spec.split("=", 1)
        mr = list(csv.DictReader(open(path)))
        for t in TOOLS:
            vals = [float(r[col[t]]) for r in mr if r[col[t]]]
            if t == "LTSmin full":
                vals += [float(r["ltsmin_construction_mem_mo"]) for r in mr if r["ltsmin_construction_mem_mo"]]
            peak[t][int(c)] = (max(vals), True)
    for c in cfgs:
        for t in TOOLS:
            rr = [r for r in rows if r["cfg"] == c and r["tool"] == t and r["m"]]
            if rr:
                peak[t][c] = (max(r["m"] for r in rr), all(r["status"] == "DONE" for r in rr))
    fig, ax = plt.subplots(figsize=(8.5, 4.4))
    allc = sorted({c for t in TOOLS for c in peak[t]})
    for t in TOOLS:
        cs = [c for c in allc if c in peak[t]]
        ax.plot(cs, [peak[t][c][0] for c in cs], color=COLOR[t], linewidth=2, label=LABEL[t], zorder=2)
        for c in cs:
            m, ok = peak[t][c]
            ax.plot(c, m, MARKER[t], markersize=8, color=COLOR[t], markerfacecolor=COLOR[t] if ok else "white",
                    markeredgewidth=1.5, zorder=3)
        ax.annotate(SHORT[t], (cs[-1], peak[t][cs[-1]][0]), xytext=(8, DY[t]), textcoords="offset points",
                    va="center", fontsize=9, color=TEXT)
    ax.plot([], [], "o", color=TEXT2, markerfacecolor="white", label="hollow: run did not finish all formulas")
    if table_mb:
        ax.axhline(table_mb, color=TEXT2, linestyle="--", linewidth=1, zorder=1)
        ax.text(0.98, 0.04, f"dashed: LTSmin --state=table ceiling, 2^24 states ≈ {table_mb / 1024:.1f} GB.\n"
                "LTSmin's peak flattens at this size. Hollow points hit the cap\n(truncated), so their real need is higher.",
                transform=ax.transAxes, ha="right", va="bottom", fontsize=8.5, color=TEXT2)
    ax.set_yscale("log")
    ax.set_xticks(allc, [f"cfg{c}" for c in allc])
    ax.set_xlim(allc[0] - 0.3, allc[-1] + 1.4)
    ax.set_ylabel("peak memory of one process (MB, log)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2, fontsize=8.5)
    ax.set_title(f"{title}: peak memory per configuration", loc="left", color=TEXT)
    save(fig, out, "memory_per_cfg")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cfg", type=int)
    ap.add_argument("--overview", action="store_true")
    ap.add_argument("--mem-csv", action="append", default=[], help="cfg=memoire.csv from compare_memory.py")
    ap.add_argument("--table-mb", type=float, help="draw LTSmin's 2^24-state table ceiling at this MB")
    ap.add_argument("--limits", default="9 GB, 1800 s per run", help="limits shown in the completion title")
    ap.add_argument("--title", default="SharedMemory5 4M")
    a = ap.parse_args()
    rows = load(a.runs)
    if a.cfg:
        cfg_figures(rows, a.cfg, a.out, a.title)
    if a.overview:
        overview(rows, a.out, a.title, a.mem_csv, a.table_mb, a.limits)
