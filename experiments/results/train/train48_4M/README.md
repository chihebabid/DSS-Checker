# train48_4M: DSS-Checker vs LTSmin (stop at the first cfg where a tool cannot verify every property)

Net: `samples/train/train48/train48_4M/cfg1` (train48, 23,973,456,915 states, no deadlocks), split
`train_to_pn.py --offset 1` -> {2-13}, {14-25}, {26-37}, {38-48,1}, 8 sync transitions.
Props: `train48_4M_m<j>.ltl`, 10 true + 10 false per module (verdicts known from symbolic LTSmin CTL /
seq counterexamples, see `samples/train/train48/train48_4M/ltsmin_check.txt`).
Script: `experiments/t48_4m_campaign.sh 1 10` (systemd user unit, MemoryMax=10G; DSS ulimit -v 10 GB / 1800 s;
LTSmin 3600 s per mode and module).

## Result: stopped at cfg1 — no tool verifies all properties

| module | DSS-Checker | LTSmin on-the-fly (pnml2lts-seq) | LTSmin complete (pnml2lts-sym -> ETF) |
|---|---|---|---|
| m1 | bad_alloc after 174 s, 8.2 GB, 0/20 | 10 false found (<0.1 s); 10 true truncated at 2^24 (40-58 s, 6.3-6.6 GB) | construction fails: MDD unique table full (10.5 GB), 0/20 |
| m2 | same build, 0/20 | 10 false; 10 true truncated | construction fails, 0/20 |
| m3 | same build, 0/20 | 10 false; 10 true truncated | stopped (same construction, machine out of RAM) |
| m4 | not run | not run | not run |

- DSS: the construction runs out of memory (std::bad_alloc at the 10 GB address-space limit, 8.2 GB RSS) before
  any formula is checked. It is identical for every module, so m2/m3 reuse the m1 outcome.
- LTSmin on-the-fly: all 30 false formulas get a counterexample within 79k states. Every true formula stops when the
  2^24-state table is full: it still prints "VERIFIED", but covers 16.8M of 2.4e10 states (7e-4), so it is not a proof.
- LTSmin complete: the symbolic construction exhausts its 2^28-node unique table (10.5 GB) for m1 and m2; m3 was
  stopped while repeating the same construction, because the box (15 GB) had no free memory left.
- The campaign was stopped by hand on 2026-12-09 after m3 on-the-fly: the stop criterion was already met, and m4 would
  only repeat the same three failures. cfg2-10 were not run.

Note: the true verdicts are known only from symbolic CTL with saturation
(`pnml2lts-sym -rgs --saturation=sat-like --order=chain-prev`, <1 s), which is not one of the two compared pipelines.
