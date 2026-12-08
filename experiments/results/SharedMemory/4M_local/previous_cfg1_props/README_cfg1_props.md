# SharedMemory5, 4 modules with local transitions: DSS-Checker vs LTSmin

Mirrors `samples/SharedMemory/4M_local/` (nets in `cfg<k>/`, formulas in `sharedmemory5_4ML_m<j>.ltl`).
The formulas are state-based. Each module has 20: 1–10 are true and 11–20 are false on cfg1.
cfg k = k tokens in every `Active_i`.

```
cfg1..cfg4/                       full pipeline (sm4l_campaign.sh)
  m<j>/dss/                         run_mc.sh log + memory/ (mem_mc.sh, per-formula peaks)
  m<j>/ltsmin_onthefly/             verif_all.sh onthefly (resume.txt, logs, counterexamples)
  m<j>/ltsmin_complet/              verif_all.sh complet
  m<j>/curves/                      compare_times.py: resultats.csv, state_space.csv, time plots
  figures/                          plot_results.py: time-plots, explored-states, compare_tools
  memory/                           compare_memory.py: memoire.csv, memory-plots/, summary.txt
cfg5..cfg10/                      cfg_race.py (9 GB, 1800 s per process)
  runs.csv, summary.txt, race_logs/
cfg5/figures/                     cfg5_completion, cfg5_cumulative_time, cfg5_memory (.png/.pdf)
race/                             full runs.csv, summary.txt, progress.log
race/figures/                     race_completion (cfg5–10), memory_per_cfg (cfg1–10)
action_based_partial/             first, interrupted run with action-based formulas (superseded)
```

Figures in `cfg5/` and `race/` come from `experiments/plot_race.py`:
```
python3 ../../../plot_race.py --runs race/runs.csv --cfg 5 --out cfg5/figures
python3 ../../../plot_race.py --runs race/runs.csv --overview --out race/figures --table-mb 2950 \
        --mem-csv 1=cfg1/memory/memoire.csv ... --mem-csv 4=cfg4/memory/memoire.csv
```

## Results

| cfg | true/80 | DSS build | DSS 80 checks | LTSmin otf / complete | peak MB DSS / otf / complete |
|---|---|---|---|---|---|
| 1 | 40 | 0.009 s | 0.01 s | 3 s / 4.6 s | 19 / 94 / 341 |
| 2 | 13 | 0.26 s | 0.07 s | 8.8 s / 14.7 s | 34 / 611 / 653 |
| 3 | 13 | 4.9 s | 0.37 s | 93 s / 145 s | 102 / 2692 / 2734 |
| 4 | 13 | 58 s | 1.7 s | 590 s / 998 s | 388 / 2984 / 3026 |
| 5 | 13 | 497 s | <1 s | 67/80 answered in each mode | 1490 / ~3000 / ~3000 |
| 6–10 | – | timeout (1800 s, 4.2 GB at cfg6) | – | 65–66/80 answered | – / ~3000 / ~3000 |

On cfg1–4, all 640 verdicts agree. From cfg5 on, LTSmin cannot prove any true formula: in both
modes, each one hits the 2^24-state table cap (TRUNCATED). On cfg5, DSS-Checker is the only tool
that answers all 80. Where both tools answer, the verdicts always agree.

### About LTSmin's ~3 GB plateau (cfg3–10)
That memory figure is not LTSmin's real requirement. `--state=table` uses one hash table of 2^24
states. Each state has 42 places (about 176 B), so the table is about 2.9 GB. When a run explores a
few hundred thousand states, it already touches most of the table's pages, so its RSS levels off
near that size. The 13–15 true formulas fill the table and stop TRUNCATED at 16,777,2xx states,
but the reachable spaces are much bigger: 6.2e7 at cfg5 and 2.2e10 at cfg10 (pnml2lts-sym). The
symbolic build in complete mode needs only 0.47–2.3 GB across cfg5–10. The explicit etf2lts-seq
check after it is what hits the cap.
