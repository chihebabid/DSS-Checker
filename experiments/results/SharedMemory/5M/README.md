# SharedMemory5, 5 modules (one processor per module): DSS-Checker vs LTSmin

Mirrors `samples/SharedMemory/5M/`. The split comes from `sm_to_pn.py --groups "1|2|3|4|5" --bus 1 --ext src`:
module j holds processor j's places (Active_j, Memory_j, OwnMemAcc_j, Queue_j, Ext_Mem_Acc_j_*), and module 1
also holds Ext_Bus. This gives 40 sync transitions (all Begin/End_Ext_Acc_i_j), which is the minimum for 5 modules,
and 3 local transitions per module (Begin_Own_Acc_j, End_Own_Acc_j_j, Req_Ext_Acc_j).

Every `cfg<k>/` (k tokens in every `Active_i`) has its own state-based formulas: `sharedmemory5_5M_m<j>.ltl` +
`_props/`, 20 per module, where 1–10 are true and 11–20 are false **on that cfg**. They are written by
`samples/SharedMemory/5M/gen_props.py` from the 4M_local templates: the formulas of modules 2–5 match 4M_local for
processors 3–5, and module 1 swaps one true and one false formula for formulas over Ext_Bus.

```
cfg1..cfg5/                       full pipeline (experiments/sm5l_cfg_campaign.sh <cfgs>)
  m<j>/dss/                         run_mc.sh log + memory/ (mem_mc.sh; cfg5: DSS_MEM_SHARED=1)
  m<j>/ltsmin_onthefly/             verif_all.sh onthefly
  m<j>/ltsmin_complet/              verif_all.sh complet
  m<j>/curves/                      compare_times.py: resultats.csv, state_space.csv, time plots
  figures/                          plot_results.py
  memory/                           compare_memory.py: memoire.csv, memory-plots/, summary.txt
cfg5/figures/proved/              plot_race.py: completion, cumulative time, memory per formula
summary/runs_cfg1-5.csv           every run (campaign_to_runs.py), TRUNCATED marked
summary/figures/                  formulas proved per cfg, peak memory per cfg
campaign.log
```

## Results (100 formulas per cfg = 5 modules × 20)

| cfg | states | DSS build | DSS 100 checks | LTSmin otf / complete, total | proved by LTSmin | mean MB per formula, DSS / otf / complete |
|---|---|---|---|---|---|---|
| 1 | 1,863 | 0.008 s | 0.004 s | 3.6 s / 5.3 s | 100/100 | 20 / 81 / 123 |
| 2 | 85,536 | 0.31 s | 0.011 s | 19 s / 32 s | 100/100 | 50 / 247 / 289 |
| 3 | 1.3M | 5.0 s | 0.027 s | 183 s / 345 s | 100/100 | 277 / 1193 / 1235 |
| 4 | 10.9M | 63 s | 0.30 s | 1390 s / 2828 s | 100/100 | 1417 / 1552 / 1594 |
| 5 | 62.4M | 598 s | 0.62 s | 1515 s / 3636 s | **55/100** | 5958 / 1573 / 1615 |

- DSS gives the expected verdict on all 500 formulas. DSS and LTSmin agree on every verdict, in both modes.
- On cfg1–4 every LTSmin run is complete; the largest product on cfg4 has 16.28M states, below 2^24.
- On cfg5, LTSmin finds all 50 counterexamples, but in both modes 45 of the 50 true formulas stop when the
  2^24-state table is full. They still print "VERIFIED", yet they cover only 16.8M of the 62.4M states, so they
  are not proofs. The 5 true formulas LTSmin does prove are `(OwnMemAcc_p == 0) W (Active_p <= 4)`, settled after
  7.25M product states.

### Compared with 4M_local (groups 1,2+bus | 3 | 4 | 5, 36 syncs)

| cfg | DSS build 4M_local → 5M | DSS memory 4M_local → 5M |
|---|---|---|
| 3 | 5.0 s → 5.0 s | 101 → 277 MB |
| 4 | 57 s → 63 s | 382 → 1417 MB |
| 5 | 491 s → 598 s | 1490 → 5958 MB |

Splitting processors 1 and 2 into separate modules turns their mutual Ext accesses into synchronizations
(36 → 40 sync transitions). After reduction the 5M DSS is smaller: on cfg5 it has 646 meta-states and 4,892 sync
arcs, against 1,501 and 24,204 for 4M_local. Before the bisimulation merge, however, construction builds 1.4× more
meta-states (cfg5: 2.31M vs 1.63M), and the peak memory comes from that phase. It is about 4× higher (5.96 vs
1.49 GB on cfg5), so on cfg5 DSS uses more memory than LTSmin's truncated runs (~3 GB). This fits the earlier
finding that sync arcs created during construction dominate the peak; no massif profile was taken for 5M.
DSS still answers all 100 formulas, while LTSmin answers 55.
