#!/usr/bin/env python3
"""Memory usage vs number of modules (split) and configuration, from the state campaign results.

Read-only on results/<Model>/<split>/cfg<k>/:
  DSS     m<j>/dss/memory/mem.csv          (row 0 = construction, others = peak RSS per formula)
  LTSmin  m<j>/ltsmin_{onthefly,complet}/resume.txt  (Mem. column; complet: "Full construction ... MB")
For each cfg and split the value is the max over modules (and formulas).
A cfg whose DSS run did not settle (timeout / out of memory, no mem.csv) is drawn as an x at the panel top.

Usage: plot_memory_scaling.py [model ...]  (default: philo5 simpleloadbal2 tring5)
Output: results/memory_scaling/<model>/{<model>_mem_vs_cfg,<model>_mem_vs_modules}.{png,pdf} + <model>_memory.csv
"""
import csv, glob, math, os, re, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

RES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
OUT = os.path.join(RES, "memory_scaling")
CAP = 16776000  # LTSmin 2^24 state table

MODELS = {  # model -> (title, {n_modules: result dir})
    "philo5": ("Philo5", {3: "Philo/philo5_3M", 4: "Philo/philo5_4M", 5: "Philo/philo5_5M"}),
    "simpleloadbal2": ("SimpleLoadBal2", {3: "SimpleLoadBalancer/3M", 4: "SimpleLoadBalancer/4M", 5: "SimpleLoadBalancer/5M"}),
    "tring5": ("tring5", {3: "tring/tring5_3M", 4: "tring/tring5_4M", 5: "tring/tring5_5M"}),
    "sharedmemory5": ("SharedMemory5", {3: "SharedMemory/3M", 4: "SharedMemory/4M_local", 5: "SharedMemory/5M"}),
    "tring10": ("tring10", {3: "tring/tring10_3M", 4: "tring/tring10_4M", 5: "tring/tring10_5M"}),
    "train24": ("train24", {3: "train/train24_3M", 4: "train/train24_4M", 5: "train/train24_5M"}),
}

# validated categorical slots 1-3 (one per split) and a one-hue sequential ramp (one step per cfg)
SPLIT_COL = {3: "#257de0", 4: "#f47230", 5: "#00b894"}
RAMP = ["#84b9f3", "#6aabf1", "#519ced", "#338ced", "#257de0", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e"]
LTS_COL = "#666666"  # LTSmin checks the unsplit net: one neutral line, the same for every split
TXT, TXT2, GRID = "#191919", "#666666", "#e6e6e6"


def cfg_num(p):
    return int(re.search(r"cfg(\d+)$", p).group(1))


def ltsmin(resume):
    """(construction MB or None, max per-formula MB, truncated?)"""
    cons, mx, trunc = None, None, False
    for line in open(resume):
        m = re.search(r"Full construction: .*, ([\d.]+) MB", line)
        if m:
            cons = float(m.group(1))
        if re.match(r"^prop\d+ ", line):
            f = [x.strip() for x in line.split("|")]
            if f[5].startswith("ERROR"):
                continue  # rejected formula / failed run: its memory is not a measurement
            if f[2].isdigit() and int(f[2]) >= CAP:
                trunc = True
            try:
                mx = max(mx or 0, float(f[4]))
            except ValueError:
                pass
    return cons, mx, trunc


def collect(splits):
    rows = []
    for nmod, d in splits.items():
        for c in sorted(glob.glob(os.path.join(RES, d, "cfg*")), key=cfg_num):
            if not os.path.isfile(os.path.join(c, "status.txt")):
                continue  # cfg still running
            r = dict(modules=nmod, cfg=cfg_num(c), dss_construction=None, dss_check=None, dss_settled=True,
                     ltsmin_complet_construction=None, ltsmin_complet=None, ltsmin_onthefly=None, ltsmin_truncated=False)
            status = open(os.path.join(c, "status.txt")).read()
            if re.search(r"FAILED:.*DSS", status):
                r["dss_settled"] = False
            for m in sorted(glob.glob(os.path.join(c, "m*"))):
                mem = os.path.join(m, "dss", "memory", "mem.csv")
                if os.path.isfile(mem):
                    for row in csv.DictReader(open(mem)):
                        v = float(row["dss_mem_mo"])
                        k = "dss_construction" if row["propriete"] == "0" else "dss_check"
                        r[k] = max(r[k] or 0, v)
                for mode in ("complet", "onthefly"):
                    rs = os.path.join(m, "ltsmin_" + mode, "resume.txt")
                    if os.path.isfile(rs):
                        cons, mx, tr = ltsmin(rs)
                        if cons is not None:
                            r["ltsmin_complet_construction"] = max(r["ltsmin_complet_construction"] or 0, cons)
                        if mx is not None:
                            r["ltsmin_" + mode] = max(r["ltsmin_" + mode] or 0, mx)
                        r["ltsmin_truncated"] |= tr
            if r["dss_construction"] is None:
                r["dss_settled"] = False
            rows.append(r)
    return rows


def style(ax, title, xlabel):
    ax.set_title(title, fontsize=10, color=TXT, loc="left")
    ax.set_xlabel(xlabel, fontsize=9, color=TXT2)
    ax.set_yscale("log")
    ax.grid(True, which="major", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#bbbbbb")
    ax.tick_params(colors=TXT2, labelsize=8)


def fail_marks(ax, xs, color):
    """x at the panel top for cfgs/splits whose DSS run did not settle"""
    if xs:
        ax.plot(xs, [0.93] * len(xs), "x", color=color, ms=9, mew=2, transform=ax.get_xaxis_transform(), clip_on=False)


def save(fig, base):
    for ext in ("png", "pdf"):
        fig.savefig(f"{base}.{ext}", dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_vs_cfg(title, rows, base):
    panels = [("dss_construction", "DSS-Checker: state-space construction"),
              ("dss_check", "DSS-Checker: peak per formula (construction + check)"),
              ("ltsmin_complet_construction", "LTSmin complet: full construction (pnml2lts-sym)"),
              ("ltsmin_onthefly", "LTSmin onthefly: peak per formula")]
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.5), sharey=True)
    cfgs = sorted({r["cfg"] for r in rows})
    for ax, (key, t) in zip(axes.flat, panels):
        if key.startswith("ltsmin"):
            # same pnml for every split: take, per cfg, the max over the splits
            pts = {}
            for r in rows:
                if r[key] is not None:
                    pts[r["cfg"]] = max(pts.get(r["cfg"], 0), r[key])
            if pts:
                ax.plot(*zip(*sorted(pts.items())), "-o", color=LTS_COL, lw=2, ms=6, mec="white", mew=1.5,
                        label="LTSmin (unsplit net)")
            tr = sorted({(r["cfg"], pts[r["cfg"]]) for r in rows if r["ltsmin_truncated"] and r["cfg"] in pts})
            if key == "ltsmin_onthefly" and tr:
                ax.plot(*zip(*tr), "o", mfc="white", mec=LTS_COL, mew=2, ms=8)
            style(ax, t + " (same for every split)", "configuration (cfg k)")
            ax.set_xticks(cfgs)
            continue
        for n in sorted({r["modules"] for r in rows}):
            dx = (n - 4) * 0.08  # dodge: equal values of the 3 splits stay visible side by side
            pts = sorted((r["cfg"] + dx, r[key]) for r in rows if r["modules"] == n and r[key] is not None)
            if pts:
                ax.plot(*zip(*pts), "-o", color=SPLIT_COL[n], lw=2, ms=6, mec="white", mew=1.5, label=f"{n} modules")
            fail_marks(ax, [r["cfg"] + dx for r in rows if r["modules"] == n and not r["dss_settled"]], SPLIT_COL[n])
        style(ax, t, "configuration (cfg k)")
        ax.set_xticks(cfgs)
    for ax in axes[:, 0]:
        ax.set_ylabel("peak RSS (MB, log)", fontsize=9, color=TXT2)
    h, l = axes.flat[0].get_legend_handles_labels()
    notes = ["x = DSS did not settle this cfg (timeout 1800 s or out of memory)"]
    if any(r["ltsmin_truncated"] for r in rows):
        notes.append("hollow = LTSmin search hit the 2^24-state table (lower bound)")
    fig.legend(h, l, loc="upper right", ncol=3, frameon=False, fontsize=9)
    fig.suptitle(f"{title}: memory vs configuration, per split", x=0.01, ha="left", fontsize=12, color=TXT)
    fig.text(0.01, -0.01, "; ".join(notes) + ". Max over modules and formulas.", fontsize=8, color=TXT2)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    save(fig, base)


def plot_vs_modules(title, rows, base):
    panels = [("dss_construction", "DSS-Checker: state-space construction"),
              ("dss_check", "DSS-Checker: peak per formula (construction + check)")]
    cfgs = sorted({r["cfg"] for r in rows})
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), sharey=True)
    for ax, (key, t) in zip(axes, panels):
        placed = []  # log10 y of the end labels already drawn
        for c in sorted(cfgs, key=lambda c: (c != cfgs[0], c != cfgs[-1], c)):  # first and last cfg labelled first
            pts = sorted((r["modules"], r[key]) for r in rows if r["cfg"] == c and r[key] is not None)
            if pts:
                y = math.log10(pts[-1][1])
                if all(abs(y - q) > 0.07 for q in placed):
                    placed.append(y)
                    ax.annotate(f"cfg{c}", pts[-1], xytext=(6, 0), textcoords="offset points", va="center",
                                fontsize=7, color=TXT2)
        for c in cfgs:
            col = RAMP[min(c, len(RAMP)) - 1]
            pts = sorted((r["modules"], r[key]) for r in rows if r["cfg"] == c and r[key] is not None)
            if pts:
                ax.plot(*zip(*pts), "-o", color=col, lw=2, ms=6, mec="white", mew=1.5, label=f"cfg{c}")
            fx = [r["modules"] for r in rows if r["cfg"] == c and not r["dss_settled"]]
            fail_marks(ax, fx, col)
            for x in fx:
                ax.annotate(f"cfg{c}", (x, 0.93), xycoords=ax.get_xaxis_transform(), xytext=(8, 0),
                            textcoords="offset points", va="center", fontsize=7, color=TXT2)
        style(ax, t, "number of modules (split)")
        ax.set_xticks([3, 4, 5])
        ax.set_xlim(2.8, 5.4)
        ax.set_ylabel("peak RSS (MB, log)", fontsize=9, color=TXT2)
    fig.suptitle(f"{title}: DSS-Checker memory vs number of modules, per configuration", x=0.01, ha="left",
                 fontsize=12, color=TXT)
    fig.text(0.01, -0.02, "x = DSS did not settle (timeout 1800 s or out of memory). Lighter to darker = cfg1 to cfg10 "
             "(overlapping lines are labelled once). "
             "Max over modules and formulas.", fontsize=8, color=TXT2)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    save(fig, base)


def main():
    for model in sys.argv[1:] or ["philo5", "simpleloadbal2", "tring5"]:
        title, splits = MODELS[model]
        rows = collect(splits)
        if not rows:
            print(f"{model}: no finished cfg"); continue
        od = os.path.join(OUT, model); os.makedirs(od, exist_ok=True)
        with open(os.path.join(od, f"{model}_memory.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
        plot_vs_cfg(title, rows, os.path.join(od, f"{model}_mem_vs_cfg"))
        plot_vs_modules(title, rows, os.path.join(od, f"{model}_mem_vs_modules"))
        print(f"{model}: {len(rows)} (split, cfg) points -> {od}")


if __name__ == "__main__":
    main()
