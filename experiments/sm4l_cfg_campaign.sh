#!/usr/bin/env bash
# SharedMemory5 4M_local, one property set per configuration (samples/SharedMemory/4M_local/cfg<c>/
# sharedmemory5_4ML_m<j>.ltl + _props: 10 true then 10 false on that cfg).
# Usage: sm4l_cfg_campaign.sh <cfg>...     e.g. sm4l_cfg_campaign.sh 2 3 4 5
# For each cfg and module: run_mc.sh, verif_all.sh onthefly + complet, mem_mc.sh, compare_times.py;
# then plot_results.py and compare_memory.py. Results land in the samples-like tree
# results/SharedMemory/4M_local/cfg<c>/{m<j>/{dss,ltsmin_onthefly,ltsmin_complet,curves},figures,memory}.
set -u
EXP=/home/chiheb/workspace/ProjectCPP/DSS-Checker/experiments
SM=/home/chiheb/workspace/ProjectCPP/DSS-Checker/samples/SharedMemory/4M_local
RS=$EXP/results/SharedMemory/4M_local
export BIN=/home/chiheb/workspace/ProjectCPP/DSS-Checker/cmake-build-debug/src/distributedstatespace
export PATH=/home/chiheb/workspace/ProjectCPP/DSS-Checker/ltsmin/bin:$PATH
# libjemalloc2 was autoremoved on 2026-12-07; a copy of the same package lives here until it is reinstalled
[[ -f $HOME/.local/lib/jemalloc/libjemalloc.so.2 ]] && export LD_LIBRARY_PATH=$HOME/.local/lib/jemalloc${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}
for c in "$@"; do
  pn=$(ls $SM/cfg$c/*.pn); pnml=$(ls $SM/cfg$c/*.pnml)
  P=$(basename $pn .pn); Q=$(basename $pnml .pnml)
  memargs=()
  for m in 1 2 3 4; do
    echo "[$(date +%T)] cfg$c m$m"
    L=SM5-4ML-A$c-m$m; ltl=$SM/cfg$c/sharedmemory5_4ML_m$m.ltl; props=$SM/cfg$c/sharedmemory5_4ML_m${m}_props
    D=$RS/cfg$c/m$m; rm -rf $D; mkdir -p $D/work $D/dss; cd $D/work
    $EXP/run_mc.sh $pn $ltl > /dev/null 2>&1
    $EXP/verif_all.sh $pnml $props onthefly > /dev/null 2>&1
    $EXP/verif_all.sh $pnml $props complet > /dev/null 2>&1
    # cfg>=5: one DSS construction takes ~500 s, so one shared run per module (see mem_mc.sh)
    if (( c >= 5 )); then DSS_MEM_SHARED=1 $EXP/mem_mc.sh $pn $ltl > /dev/null 2>&1; else $EXP/mem_mc.sh $pn $ltl > /dev/null 2>&1; fi
    mv mc_*.log $D/dss/; mv mem_* $D/dss/memory
    mv resultats/${Q}_sharedmemory5_4ML_m${m}_props_onthefly $D/ltsmin_onthefly
    mv resultats/${Q}_sharedmemory5_4ML_m${m}_props_complet $D/ltsmin_complet
    cd $EXP; rm -rf $D/work
    python3 compare_times.py --case "$L (LTSmin onthefly)" $D/dss/mc_*.log $D/ltsmin_onthefly \
        --case "$L (LTSmin complet)" $D/dss/mc_*.log $D/ltsmin_complet -o $D/curves > /dev/null
    memargs+=(--case $L $D/dss/memory $D/ltsmin_onthefly $D/ltsmin_complet)
  done
  cd $EXP
  python3 plot_results.py $RS/cfg$c/m*/curves/resultats.csv -o $RS/cfg$c/figures > /dev/null
  mkdir -p $RS/cfg$c/memory
  python3 compare_memory.py "${memargs[@]}" -o $RS/cfg$c/memory > $RS/cfg$c/memory/summary.txt 2>&1 || \
    python3 compare_memory.py "${memargs[@]}" -o $RS/cfg$c/memory
  echo "[$(date +%T)] cfg$c done"
done
echo "[$(date +%T)] all done"
