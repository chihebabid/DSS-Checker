#!/usr/bin/env python3
"""Turn full-pipeline results (cfg<c>/m<j>/curves/resultats.csv + cfg<c>/memory/memoire.csv) into
the runs.csv format of cfg_race.py, so plot_race.py can draw them.
An LTSmin run whose explored states reach the 2^24 table (>= 16,776,000) is TRUNCATED: its verdict is
not a proof (for a true formula the table filled up before the state space was covered).
Usage: campaign_to_runs.py <results root> <cfg>... > runs.csv"""
import csv, glob, os, sys
CAP = 16776000
root, cfgs = sys.argv[1], [int(c) for c in sys.argv[2:]]
w = csv.writer(sys.stdout)
w.writerow("cfg,tool,split,module,prop,formula,status,verdict,time_s,mem_mb,states,build_s,note".split(","))
for c in cfgs:
    mem = {}
    for r in csv.DictReader(open(f"{root}/cfg{c}/memory/memoire.csv")):
        if r["cas"].endswith("-all"): continue
        mem[(int(r["cas"].rsplit("-m", 1)[1]), int(r["propriete"]))] = r
    mods = sorted(int(os.path.basename(d)[1:]) for d in glob.glob(f"{root}/cfg{c}/m[0-9]*"))
    for m in mods:
        dss_done = set()
        for r in csv.DictReader(open(f"{root}/cfg{c}/m{m}/curves/resultats.csv")):
            p = int(r["propriete"]); mr = mem.get((m, p), {})
            if p not in dss_done:
                dss_done.add(p)
                w.writerow([c, "DSS-Checker", len(mods), m, p, r["formule"], "DONE", r["dss_verdict"], r["dss_temps_s"],
                            mr.get("dss_mem_mo", ""), r["dss_total_states"], r["dss_construction_s"], ""])
            onthefly = "onthefly" in r["cas"]
            tool = "LTSmin onthefly" if onthefly else "LTSmin full"
            st = r["ltsmin_etats"]
            trunc = st.isdigit() and int(st) >= CAP
            w.writerow([c, tool, "-", m, p, r["formule"], "TRUNCATED" if trunc else "DONE",
                        r["ltsmin_verdict"] + ("?" if trunc else ""), r["ltsmin_temps_s"],
                        mr.get("ltsmin_onthefly_mem_mo" if onthefly else "ltsmin_complet_mem_mo", ""), st,
                        "" if onthefly else r["ltsmin_construction_s"], ""])
