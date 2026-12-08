#!/usr/bin/env bash
# SUPERSEDED (2026-12-08): the formulas now live per cfg (samples/SharedMemory/4M_local/cfg<k>/); use sm4l_cfg_campaign.sh.
# SharedMemory5, 4-module split where every module has local transitions
# (sm_to_pn.py --groups "1,2|3|4|5" --bus 1 --ext src).
# cfg1-4: run_mc.sh + verif_all.sh (onthefly, complet) + mem_mc.sh, then compare_times / plot_results / compare_memory.
# cfg5-10: cfg_race.py (which tool stops completing first, 9 GB / 1800 s per process).
EXP=/home/chiheb/workspace/ProjectCPP/DSS-Checker/experiments
SM=/home/chiheb/workspace/ProjectCPP/DSS-Checker/samples/SharedMemory/4M_local
OUT=$EXP/results/SharedMemory_4ML
export BIN=/home/chiheb/workspace/ProjectCPP/DSS-Checker/cmake-build-debug/src/distributedstatespace
export PATH=/home/chiheb/workspace/ProjectCPP/DSS-Checker/ltsmin/bin:$PATH
mkdir -p $OUT; cd $OUT
for c in 1 2 3 4; do
  pn=$(ls $SM/cfg$c/*.pn); pnml=$(ls $SM/cfg$c/*.pnml)
  for m in 1 2 3 4; do
    echo "[$(date +%T)] cfg$c m$m"
    ltl=$SM/sharedmemory5_4ML_m$m.ltl; props=$SM/sharedmemory5_4ML_m${m}_props
    $EXP/run_mc.sh $pn $ltl > /dev/null 2>&1
    $EXP/verif_all.sh $pnml $props onthefly > /dev/null 2>&1
    $EXP/verif_all.sh $pnml $props complet > /dev/null 2>&1
    $EXP/mem_mc.sh $pn $ltl > /dev/null 2>&1
  done
done
echo "[$(date +%T)] curves"
cd $EXP
for c in 1 2 3 4; do
  pn=$(basename $(ls $SM/cfg$c/*.pn) .pn); pnml=$(basename $(ls $SM/cfg$c/*.pnml) .pnml)
  memargs=()
  for m in 1 2 3 4; do
    L=SM5-4ML-A$c-m$m; log=$(ls -t $OUT/mc_${pn}_sharedmemory5_4ML_m${m}_*.log | head -1); R=$OUT/resultats/${pnml}_sharedmemory5_4ML_m${m}_props
    python3 compare_times.py --case "$L (LTSmin onthefly)" $log ${R}_onthefly --case "$L (LTSmin complet)" $log ${R}_complet -o courbes/SM5-4ML-A${c}_m$m > /dev/null
    memargs+=(--case $L $OUT/mem_${pn}_sharedmemory5_4ML_m$m ${R}_onthefly ${R}_complet)
  done
  python3 plot_results.py courbes/SM5-4ML-A${c}_m*/resultats.csv -o courbes/figures_SM5-4ML-A$c > /dev/null
  python3 compare_memory.py "${memargs[@]}" -o courbes/memoire_SM5-4ML-A$c > courbes/memoire_SM5-4ML-A$c.summary
done
echo "[$(date +%T)] race cfg5-10"
python3 -u cfg_race.py --root ../samples/SharedMemory --name sharedmemory5 --splits 4 --cfgs 5-10 \
   --split-dir "{root}/4M_local" --ltl "sharedmemory5_4ML_m{j}" --out $OUT/cfgs_race --mem 9G --timeout 1800
echo "[$(date +%T)] done"
