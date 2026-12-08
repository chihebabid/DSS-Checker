# SharedMemory5, 4 modules with local transitions: DSS-Checker vs LTSmin

Mirrors `samples/SharedMemory/4M_local/`. Every `cfg<k>/` holds its net (k tokens in every `Active_i`)
and its own state-based formulas: `sharedmemory5_4ML_m<j>.ltl` + `_props/`, 20 per module, where
1–10 are true and 11–20 are false **on that cfg**. They were chosen with DSS from templates parameterized
by k (generated with scratchpad pool_k.py; for example `[](Active_p <= k)`,
`(OwnMemAcc_p == 0) W (Active_p <= k-1)`).

```
cfg1..cfg5/                       full pipeline (experiments/sm4l_cfg_campaign.sh <cfgs>)
  m<j>/dss/                         run_mc.sh log + memory/ (mem_mc.sh)
  m<j>/ltsmin_onthefly/             verif_all.sh onthefly (resume.txt, logs, counterexamples)
  m<j>/ltsmin_complet/              verif_all.sh complet
  m<j>/curves/                      compare_times.py: resultats.csv, state_space.csv, time plots
  figures/                          plot_results.py: time-plots, explored-states, compare_tools
  memory/                           compare_memory.py: memoire.csv, memory-plots/, summary.txt
cfg5/figures/proved/              plot_race.py: completion, cumulative time, memory per formula
summary/runs_cfg1-5.csv           every run, in cfg_race format (campaign_to_runs.py), TRUNCATED marked
summary/figures/                  formulas proved per cfg, peak memory per cfg (with the 2^24 table line)
previous_cfg1_props/              earlier results that used the cfg1 formulas on every cfg:
                                  cfg2–4 pipeline, cfg5 race figures, README_cfg1_props.md
race/, cfg6..cfg10/               cfg5–10 race (cfg_race.py, 9 GB / 1800 s) with the cfg1 formulas
action_based_partial/             first, interrupted run with action-based formulas
```

Regenerate the summary figures:
```
python3 ../../../campaign_to_runs.py . 1 2 3 4 5 > summary/runs_cfg1-5.csv
python3 ../../../plot_race.py --runs summary/runs_cfg1-5.csv --cfg 5 --out cfg5/figures/proved
python3 ../../../plot_race.py --runs summary/runs_cfg1-5.csv --overview --out summary/figures \
        --table-mb 2950 --limits "per-cfg properties, LTSmin --state=table"
```

## Results (per-cfg formulas, 80 per cfg = 4 modules × 20)

| cfg | states (sym) | DSS build | DSS 80 checks | LTSmin otf / complete, total | proved by LTSmin | mean MB per formula, DSS / otf / complete |
|---|---|---|---|---|---|---|
| 1 | 1,863 | 0.009 s | 0.01 s | 3 s / 4.6 s | 80/80 | 19 / 81 / 122 |
| 2 | 85,536 | 0.28 s | 0.07 s | 16 s / 28 s | 80/80 | 33 / 247 / 289 |
| 3 | 1.3M | 5.0 s | 0.31 s | 153 s / 287 s | 80/80 | 101 / 1211 / 1253 |
| 4 | 10.9M | 57 s | 1.4 s | 1160 s / 2283 s | 80/80 | 382 / 1545 / 1587 |
| 5 | 62.4M | 491 s | 5.4 s | 1269 s / 2975 s | **43/80** | 1490 / 1572 / 1614 |

- On cfg1–4, DSS and LTSmin agree on all 640 verdicts (each formula in both LTSmin modes), and every
  LTSmin run is complete. The largest product explored on cfg4 has 16.28M states, below 2^24.
- On cfg5, DSS answers all 80 (40 true, 40 false). LTSmin finds all 40 counterexamples, but in both
  modes 37 of the 40 true formulas stop when the 2^24-state table is full. LTSmin still prints
  "VERIFIED" for them, yet only 16.8M of the 62.4M states were covered, so those verdicts are not
  proofs. They are drawn hatched in `cfg5/figures/proved/` and as lower bounds in `cfg5/figures/`.
  The 3 true formulas LTSmin does prove are `(OwnMemAcc_p == 0) W (Active_p <= 4)`, which are
  settled after a few steps.
- On cfg5, DSS memory comes from one run per module that checks all 20 formulas
  (`DSS_MEM_SHARED=1` in mem_mc.sh); construction alone is 1490 MB. One run per formula would take
  about 12 h (21 builds of ~500 s per module). On cfg1–4 the gap between construction and the peak
  with a formula is at most 9 MB.

### LTSmin's ~3 GB plateau
`--state=table` uses one hash table of 2^24 states × 42 places, about 2.9 GB. A run that explores a
few hundred thousand states already touches most of it, so from cfg3 on LTSmin's peak flattens there.
From cfg5 on, the true formulas need more states than the table holds. Their real requirement is
higher than the plateau, and `--state=tree` (no cap, slower) would be needed to measure it.
