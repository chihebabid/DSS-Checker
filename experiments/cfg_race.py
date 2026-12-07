#!/usr/bin/env python3
"""
Runs DSS-Checker, LTSmin full (pnml2lts-sym + etf2lts-seq) and LTSmin onthefly (pnml2lts-seq)
on several configurations of a split model, under the same per-process limits, to see which tool
stops completing first.

Usage:
  ./cfg_race.py --root samples/tring/tring10 --name tring10 --splits 3,4,5 --cfgs 2-10 \
                --out results/tring/cfgs_tring10 [--mem 5G] [--timeout 1800]

Layout expected (as made by tring_to_pn.py; other layouts via --split-dir / --ltl templates):
  <root>/<name>_<k>M/cfg<c>/*.pn, *.pnml   (same pnml for every split)
  <root>/<name>_<k>M/<name>_<k>M_m<j>.ltl            (DSS formulas)
  <root>/<name>_<k>M/<name>_<k>M_m<j>_props/prop<i>.ltl  (same formulas for LTSmin)

Every process runs in a `systemd-run --user --scope` with MemoryMax=<mem>, MemorySwapMax=0, and
under `timeout <timeout>`. The peak RSS is measured with /usr/bin/time %M.
  - DSS-Checker: one process per split and cfg, all the formulas of that split
    (construction + checking); the module of each formula is chosen by DSS-Checker.
  - LTSmin full: one pnml2lts-sym per cfg (the ETF), then one etf2lts-seq per unique formula.
  - LTSmin onthefly: one pnml2lts-seq per unique formula (the pnml is the same for all splits).
LTSmin uses the flags of verif_all.sh (--strategy=scc --state=table). The table stops at about
2^24 states and still reports "Empty product": a VERIFIED run within 1024 states of 2^24 is
classified TRUNCATED (not completed).

Pruning: once a tool fails (TIMEOUT / OOM / TRUNCATED / ERROR) on a unit (DSS: split; LTSmin full:
build; onthefly: formula) at cfg c, that unit is not run on larger cfgs and is recorded as
SKIPPED (failed at cfg c): the state space grows with the cfg.

Output: <out>/runs.csv (one row per formula x tool x cfg), <out>/logs/, <out>/summary.txt.
The script can be restarted: rows already in runs.csv are kept and not rerun.
"""
import argparse
import csv
import os
import re
import subprocess
import time
from pathlib import Path

CAP = 2 ** 24
FIELDS = ["cfg", "tool", "split", "module", "prop", "formula", "status", "verdict",
          "time_s", "mem_mb", "states", "build_s", "note"]
LTSMIN_BIN = Path(__file__).resolve().parent.parent / "ltsmin" / "bin"
DSS_BIN = Path(__file__).resolve().parent.parent / "cmake-build-debug" / "src" / "distributedstatespace"


def parse_range(s):
    out = []
    for part in s.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def run_capped(cmd, log, memf, mem, timeout, cwd=None):
    """Runs cmd capped; returns (status, wall_s, mem_mb). status: OK, TIMEOUT, OOM, RC<n>."""
    full = ["/usr/bin/time", "-f", "%M", "-o", str(memf),
            "systemd-run", "--user", "--scope", "-q", "-p", f"MemoryMax={mem}", "-p", "MemorySwapMax=0",
            "timeout", str(timeout)] + [str(c) for c in cmd]
    env = dict(os.environ, PATH=f"{LTSMIN_BIN}:{os.environ.get('PATH', '')}")
    t0 = time.time()
    with open(log, "w") as f:
        rc = subprocess.call(full, stdout=f, stderr=subprocess.STDOUT, cwd=cwd, env=env)
    wall = time.time() - t0
    try:
        m = int(Path(memf).read_text().split()[-1]) / 1024
    except (OSError, ValueError, IndexError):
        m = None
    if rc == 124:
        st = "TIMEOUT"
    elif rc in (137, -9):
        st = "OOM"
    else:
        st = "OK" if rc in (0, 1) else f"RC{rc}"
    return st, wall, m, rc


def ltsmin_states(text):
    l = [x for x in text.splitlines() if re.search(r"state space .* states .* transitions", x)]
    if not l:
        l = [x for x in text.splitlines() if re.search(r"explored \d+ states, \d+ transitions", x)]
    if not l:
        return None
    m = re.search(r"(\d+) states", l[-1])
    return int(m.group(1)) if m else None


def ltsmin_verdict(st, rc, text):
    """-> (status, verdict, states)"""
    states = ltsmin_states(text)
    if st != "OK":
        return st, "", states
    if "Accepting cycle FOUND" in text:
        return "DONE", "violee", states
    if "Empty product" in text or re.search(r"property is TRUE", text, re.I):
        if states is not None and states >= CAP - 1024:
            return "TRUNCATED", "verifiee?", states
        return "DONE", "verifiee", states
    if re.search(r"out of memory|std::bad_alloc|Cannot allocate", text, re.I):
        return "OOM", "", states
    return f"ERROR(rc{rc})", "", states


SPLIT_DIR = "{root}/{name}_{k}M"
LTL_NAME = "{name}_{k}M_m{j}"


def load_formulas(root, name, splits):
    """{split: [(module, idx, formula, ltsmin_prop_file)]}"""
    out = {}
    for k in splits:
        d = Path(SPLIT_DIR.format(root=root, name=name, k=k))
        lst = []
        for j in range(1, k + 1):
            base = LTL_NAME.format(name=name, k=k, j=j)
            ltl = d / f"{base}.ltl"
            lines = [x.rstrip("\r\n") for x in ltl.read_text().splitlines() if x.strip()]
            for i, f in enumerate(lines, 1):
                lst.append((j, i, f, d / f"{base}_props" / f"prop{i}.ltl"))
        out[k] = lst
    return out


def cfg_files(root, name, k, c):
    d = Path(SPLIT_DIR.format(root=root, name=name, k=k)) / f"cfg{c}"
    return next(d.glob("*.pn")), next(d.glob("*.pnml"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--splits", default="3,4,5")
    ap.add_argument("--cfgs", default="2-10")
    ap.add_argument("--out", required=True)
    ap.add_argument("--mem", default="5G")
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--tools", default="dss,full,onthefly")
    ap.add_argument("--split-dir", default=SPLIT_DIR, help="folder of a split (default: %(default)s)")
    ap.add_argument("--ltl", default=LTL_NAME, help="formula file name of module j, no .ltl (default: %(default)s)")
    a = ap.parse_args()
    globals().update(SPLIT_DIR=a.split_dir, LTL_NAME=a.ltl)

    splits = parse_range(a.splits)
    cfgs = parse_range(a.cfgs)
    tools = a.tools.split(",")
    out = Path(a.out).resolve()
    (out / "logs").mkdir(parents=True, exist_ok=True)
    csvp = out / "runs.csv"
    done = set()
    if csvp.exists():
        for r in csv.DictReader(open(csvp)):
            done.add((r["cfg"], r["tool"], r["split"], r["module"], r["prop"]))
    else:
        with open(csvp, "w", newline="") as f:
            csv.DictWriter(f, FIELDS).writeheader()

    def emit(row):
        with open(csvp, "a", newline="") as f:
            csv.DictWriter(f, FIELDS).writerow(row)
        done.add((str(row["cfg"]), row["tool"], str(row["split"]), str(row["module"]), str(row["prop"])))

    def is_done(c, tool, split, module, prop):
        return (str(c), tool, str(split), str(module), str(prop)) in done

    def log(msg):
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        print(line, flush=True)
        with open(out / "progress.log", "a") as f:
            f.write(line + "\n")

    formulas = load_formulas(a.root, a.name, splits)
    # unique LTSmin formulas: text -> prop file (first occurrence)
    uniq = {}
    for k in splits:
        for (j, i, f, pf) in formulas[k]:
            uniq.setdefault(f, pf)
    uniq_list = list(uniq.items())

    failed_dss = {}      # split -> cfg
    failed_full = None   # cfg
    failed_otf = {}      # formula -> cfg
    # rebuild pruning state from an earlier partial run
    if csvp.exists():
        for r in csv.DictReader(open(csvp)):
            if r["status"] in ("DONE",) or r["status"].startswith("SKIPPED"):
                continue
            c = int(r["cfg"])
            if r["tool"] == "DSS-Checker":
                failed_dss.setdefault(int(r["split"]), c)
            elif r["tool"] == "LTSmin full" and r["note"] == "build":
                failed_full = failed_full or c
            elif r["tool"] == "LTSmin onthefly":
                failed_otf.setdefault(r["formula"], c)

    for c in cfgs:
        # ---- DSS-Checker, one process per split
        if "dss" in tools:
            for k in splits:
                if all(is_done(c, "DSS-Checker", k, j, i) for (j, i, _, _) in formulas[k]):
                    continue
                if k in failed_dss:
                    for (j, i, f, _) in formulas[k]:
                        emit(dict(cfg=c, tool="DSS-Checker", split=k, module=j, prop=i, formula=f,
                                  status=f"SKIPPED(failed cfg{failed_dss[k]})", verdict="", time_s="",
                                  mem_mb="", states="", build_s="", note=""))
                    continue
                pn, _ = cfg_files(a.root, a.name, k, c)
                allf = out / "logs" / f"dss_{k}M_all.ltl"
                allf.write_text("\n".join(f for (_, _, f, _) in formulas[k]) + "\n")
                lg = out / "logs" / f"dss_cfg{c}_{k}M.log"
                log(f"cfg{c} DSS {k}M ...")
                st, wall, m, rc = run_capped([DSS_BIN, "--file", pn, "--mc", allf], lg,
                                             out / "logs" / f"dss_cfg{c}_{k}M.mem", a.mem, a.timeout)
                text = lg.read_text(errors="replace")
                bm = re.search(r"DSS built in *(\d+) ms", text)
                build = int(bm.group(1)) / 1000 if bm else None
                res = re.findall(r"Property #(\d+).*?Result *: *(VERIFIED|VIOLATED)\s*\n *Verification time *: *([0-9.eE+-]+)",
                                 text, re.S)
                got = {int(p): (v, float(t)) for p, v, t in res}
                proc_status = st if st != "OK" else ("DONE" if rc == 0 else f"ERROR(rc{rc})")
                if st == "OK" and re.search(r"bad_alloc|out of memory", text, re.I):
                    proc_status = "OOM"
                for n, (j, i, f, _) in enumerate(formulas[k]):
                    if n in got:
                        v, t = got[n]
                        emit(dict(cfg=c, tool="DSS-Checker", split=k, module=j, prop=i, formula=f,
                                  status="DONE", verdict="verifiee" if v == "VERIFIED" else "violee",
                                  time_s=f"{t:.6g}", mem_mb=f"{m:.1f}" if m else "", states="",
                                  build_s=f"{build:.3f}" if build is not None else "", note=""))
                    else:
                        s = proc_status if proc_status != "DONE" else "ERROR(no result)"
                        emit(dict(cfg=c, tool="DSS-Checker", split=k, module=j, prop=i, formula=f,
                                  status=s, verdict="", time_s=f"{wall:.1f}", mem_mb=f"{m:.1f}" if m else "",
                                  states="", build_s=f"{build:.3f}" if build is not None else "",
                                  note="built" if build is not None else "not built"))
                if len(got) < len(formulas[k]):
                    failed_dss[k] = c
                log(f"cfg{c} DSS {k}M: {proc_status}, {len(got)}/{len(formulas[k])} formulas, "
                    f"build={build}, wall={wall:.0f}s, mem={m and round(m)}MB")

        # ---- LTSmin full: one ETF per cfg, then each unique formula
        if "full" in tools:
            todo = [(f, pf) for (f, pf) in uniq_list if not is_done(c, "LTSmin full", "-", "-", uniq_list.index((f, pf)) + 1)]
            if todo:
                _, pnml = cfg_files(a.root, a.name, splits[0], c)
                etf = out / f"cfg{c}.etf"
                if failed_full is not None:
                    st_b, wall_b, m_b = f"SKIPPED(failed cfg{failed_full})", None, None
                else:
                    log(f"cfg{c} LTSmin full: pnml2lts-sym ...")
                    lg = out / "logs" / f"full_cfg{c}_build.log"
                    st, wall_b, m_b, rc = run_capped(["pnml2lts-sym", pnml, etf], lg,
                                                     out / "logs" / f"full_cfg{c}_build.mem", a.mem, a.timeout)
                    st_b = "DONE" if (st == "OK" and rc == 0 and etf.exists() and etf.stat().st_size > 0) else \
                        (st if st != "OK" else f"ERROR(rc{rc})")
                    log(f"cfg{c} LTSmin full build: {st_b}, wall={wall_b:.0f}s, mem={m_b and round(m_b)}MB")
                    if st_b != "DONE":
                        failed_full = c
                    else:
                        # as verif_all.sh: comparisons become boolean state labels of the ETF
                        pdir = out / "logs" / f"full_cfg{c}_props"
                        ldir = out / "logs" / f"full_cfg{c}_props_labels"
                        pdir.mkdir(exist_ok=True)
                        for n, (f, pf) in enumerate(uniq_list, 1):
                            (pdir / f"prop{n}.ltl").write_text(Path(pf).read_text())
                        lab = out / f"cfg{c}_labels.etf"
                        st, wl, ml, rc = run_capped(["python3", Path(__file__).resolve().parent / "etf_state_labels.py",
                                                     etf, lab, pdir, ldir],
                                                    out / "logs" / f"full_cfg{c}_labels.log",
                                                    out / "logs" / f"full_cfg{c}_labels.mem", a.mem, a.timeout)
                        if st == "OK" and rc == 0:
                            etf_check, prop_of = lab, (lambda n: ldir / f"prop{n}.ltl")
                        elif st == "OK" and rc == 2:
                            etf_check, prop_of = etf, (lambda n: pdir / f"prop{n}.ltl")
                        else:
                            st_b = st if st != "OK" else f"ERROR(labels rc{rc})"
                            failed_full = c
                        wall_b += wl
                        log(f"cfg{c} LTSmin full labels: {st}, {wl:.0f}s")
                for n, (f, pf) in enumerate(uniq_list, 1):
                    if is_done(c, "LTSmin full", "-", "-", n):
                        continue
                    if st_b != "DONE":
                        emit(dict(cfg=c, tool="LTSmin full", split="-", module="-", prop=n, formula=f,
                                  status=st_b, verdict="", time_s=f"{wall_b:.1f}" if wall_b else "",
                                  mem_mb=f"{m_b:.1f}" if m_b else "", states="", build_s="", note="build"))
                        continue
                    lg = out / "logs" / f"full_cfg{c}_f{n}.log"
                    st, wall, m, rc = run_capped(["etf2lts-seq", "-v", f"--ltl={prop_of(n)}", "--strategy=scc",
                                                  "--state=table", etf_check], lg,
                                                 out / "logs" / f"full_cfg{c}_f{n}.mem", a.mem, a.timeout)
                    s, v, sts = ltsmin_verdict(st, rc, lg.read_text(errors="replace"))
                    emit(dict(cfg=c, tool="LTSmin full", split="-", module="-", prop=n, formula=f,
                              status=s, verdict=v, time_s=f"{wall:.3f}", mem_mb=f"{m:.1f}" if m else "",
                              states=sts or "", build_s=f"{wall_b:.1f}", note=""))
                for x in (etf, out / f"cfg{c}_labels.etf"):
                    if x.exists():
                        x.unlink()

        # ---- LTSmin onthefly, one process per unique formula
        if "onthefly" in tools:
            _, pnml = cfg_files(a.root, a.name, splits[0], c)
            n_done = 0
            for n, (f, pf) in enumerate(uniq_list, 1):
                if is_done(c, "LTSmin onthefly", "-", "-", n):
                    continue
                if f in failed_otf:
                    emit(dict(cfg=c, tool="LTSmin onthefly", split="-", module="-", prop=n, formula=f,
                              status=f"SKIPPED(failed cfg{failed_otf[f]})", verdict="", time_s="", mem_mb="",
                              states="", build_s="", note=""))
                    continue
                lg = out / "logs" / f"otf_cfg{c}_f{n}.log"
                st, wall, m, rc = run_capped(["pnml2lts-seq", "-v", f"--ltl={pf}", "--strategy=scc",
                                              "--state=table", pnml], lg,
                                             out / "logs" / f"otf_cfg{c}_f{n}.mem", a.mem, a.timeout)
                s, v, sts = ltsmin_verdict(st, rc, lg.read_text(errors="replace"))
                if s != "DONE":
                    failed_otf[f] = c
                else:
                    n_done += 1
                emit(dict(cfg=c, tool="LTSmin onthefly", split="-", module="-", prop=n, formula=f,
                          status=s, verdict=v, time_s=f"{wall:.3f}", mem_mb=f"{m:.1f}" if m else "",
                          states=sts or "", build_s="", note=""))
            log(f"cfg{c} LTSmin onthefly: {n_done} formulas completed this cfg")

    # ---- summary
    rows = list(csv.DictReader(open(csvp)))
    lines = ["cfg | tool | completed / total | statuses"]
    for c in cfgs:
        for tool in ("DSS-Checker", "LTSmin full", "LTSmin onthefly"):
            rs = [r for r in rows if r["cfg"] == str(c) and r["tool"] == tool]
            if not rs:
                continue
            cnt = {}
            for r in rs:
                key = re.sub(r"\(.*", "", r["status"])
                cnt[key] = cnt.get(key, 0) + 1
            ok = cnt.get("DONE", 0)
            lines.append(f"cfg{c} | {tool} | {ok}/{len(rs)} | " +
                         ", ".join(f"{k}={v}" for k, v in sorted(cnt.items())))
    (out / "summary.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
