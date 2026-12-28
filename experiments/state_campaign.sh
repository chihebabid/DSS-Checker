#!/usr/bin/env bash
# State-based LTL\X campaign, DSS-Checker vs LTSmin (onthefly + complet), one split per call.
# Usage: state_campaign.sh <model> <split> [first_cfg] [last_cfg]
#   model: train24 | tring5 | tring10 | philo5 | philo10 | philo20 | robot5 | simpleloadbal2 | sharedmemory5;  split: 3M | 4M | 5M
# The formulas are the split's state-based set (atoms `place op number`, no X): <prefix>_m<j>.ltl + _props/, lines
# 1-10 VERIFIED and 11-20 VIOLATED on cfg1 (philo5 3M/5M, simpleloadbal2 5M and robot5: gen_state_props.py). The same
# set is checked on every cfg, except SharedMemory 4M_local/5M, which have one set per cfg (cfg<k>/...; a cfg without
# its set ends the split).
# cfg1, cfg2, ... are run in order, and the campaign stops after the first cfg where a tool does not settle every
# formula: DSS out of memory / timeout, LTSmin error / timeout / out of memory, or an LTSmin search that fills the
# 2^24-state table (TRUNCATED, its verdict is not a proof). That cfg is still run in full and kept.
# Per cfg and module: run_mc.sh, verif_all.sh onthefly + complet, mem_mc.sh, compare_times.py; then plot_results.py
# and compare_memory.py. Results: results/<Model>/<split dir>/cfg<k>/{m<j>/{dss,ltsmin_onthefly,ltsmin_complet,
# curves},figures,memory,status.txt} and campaign.log. Run it inside a memory-capped unit (see README).
set -u
ROOT=/home/chiheb/workspace/ProjectCPP/DSS-Checker
EXP=$ROOT/experiments; S=$ROOT/samples
model=$1; split=$2; first=${3:-1}; last=${4:-10}
export PATH=$ROOT/ltsmin/bin:$PATH
[[ -f $HOME/.local/lib/jemalloc/libjemalloc.so.2 ]] && export LD_LIBRARY_PATH=$HOME/.local/lib/jemalloc${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}
DSS_TIMEOUT=${DSS_TIMEOUT:-1800}
export VERIF_TIMEOUT=${VERIF_TIMEOUT:-600}
CAP=16776000                      # LTSmin table: 2^24 states (minus a small margin)

# AD: formula directory ("cfg" = the cfg's own directory), P: formula file prefix
AD=; P=${model}_$split
case $model in
  train24)  SD=$S/train/train24/train24_$split; RS=$EXP/results/train/train24_$split; LBL=TRAIN24-$split ;;
  tring5|tring10) SD=$S/tring/$model/${model}_$split; RS=$EXP/results/tring/${model}_$split; LBL=${model^^}-$split ;;
  philo5|philo10|philo20) SD=$S/Philo/$model/$split; RS=$EXP/results/Philo/${model}_$split; LBL=${model^^}-$split ;;
  robot5)   SD=$S/Robot/Robot5; RS=$EXP/results/Robot/Robot5_$split; LBL=ROBOT5-$split; AD=$SD/state_$split ;;
  simpleloadbal2) SD=$S/SimpleLoadBalancer/$split; RS=$EXP/results/SimpleLoadBalancer/$split; LBL=SLB2-$split ;;
  sharedmemory5) d=$split; [[ $split == 4M ]] && d=4M_local
            SD=$S/SharedMemory/$d; RS=$EXP/results/SharedMemory/$d; LBL=SM5-$split
            case $split in 4M) AD=cfg; P=sharedmemory5_4ML ;; 5M) AD=cfg ;; esac ;;
  *) echo "unknown model $model" >&2; exit 1 ;;
esac
AD=${AD:-$SD}
mkdir -p $RS
log() { echo "[$(date '+%F %T')] $*" | tee -a $RS/campaign.log; }

# DSS behind a timeout, for run_mc.sh and mem_mc.sh (they run $BIN)
WRAP=$(mktemp /tmp/dss_to.XXXXXX); trap 'rm -f $WRAP' EXIT
printf '#!/bin/sh\nexec timeout %s %s "$@"\n' "$DSS_TIMEOUT" "$ROOT/cmake-build-debug/src/distributedstatespace" > $WRAP
chmod +x $WRAP; export BIN=$WRAP

# status of one verif_all.sh output dir: "<settled> <errors> <truncated> <verified>"
lts_status() {
  local r=$1/resume.txt
  [[ -f $r ]] || { echo "0 1 0 0"; return; }
  grep -q "construction failed" $r && { echo "0 1 0 0"; return; }
  awk -F'|' -v cap=$CAP '/^prop[0-9]+ /{ n++; st=$3; gsub(/ /,"",st); res=$6
        if (res ~ /ERROR/) e++; else { s++; if (st ~ /^[0-9]+$/ && st+0 >= cap) t++; if (res ~ /^ *VERIFIED/) v++ } }
       END { printf "%d %d %d %d\n", s, e, t, v }' $r
}

log "== $LBL (state-based LTL\\X): cfg$first..cfg$last, formulas $AD/${P}_m*"
for c in $(seq $first $last); do
  FD=$AD; [[ $AD == cfg ]] && FD=$SD/cfg$c
  mods=$(ls -d $FD/${P}_m*_props 2>/dev/null | sed 's/.*_m\([0-9]*\)_props$/\1/' | sort -n | tr '\n' ' ')
  [[ -n $mods ]] || { log "no property set in $FD for cfg$c, end"; break; }
  if [[ $model == robot5 ]]; then
    (( c == 1 )) || { log "Robot: cfg1 only (Robot5 is the largest instance tested)"; break; }
    pn=$SD/Robot5_$split.pn; pnml=$SD/Robot5_3M.pnml
  else
    [[ -d $SD/cfg$c ]] || { log "no cfg$c, end"; break; }
    pn=$(ls $SD/cfg$c/*.pn | head -1); pnml=$(ls $SD/cfg$c/*.pnml | grep -v _idle | head -1)
    # state-based formulas: LTSmin adds the deadlock self-loop itself, so the net is used as is (no _idle variant)
  fi
  Q=$(basename $pnml .pnml)
  C=$RS/cfg$c; rm -rf $C; mkdir -p $C
  log "cfg$c: $pn, formulas $FD/${P}_m*"
  fail=(); memargs=(); dss_dead=0; status=()
  for m in $mods; do
    L=$LBL-A$c-m$m; ltl=$FD/${P}_m$m.ltl; props=$FD/${P}_m${m}_props
    n=$(grep -c . $ltl)
    D=$C/m$m; mkdir -p $D/work $D/dss; cd $D/work
    # --- DSS
    if (( dss_dead )); then
      dss="DSS not run (construction failed on the first module)"
    else
      t0=$(date +%s.%N); $EXP/run_mc.sh $pn $ltl > $D/dss/summary.txt 2>&1; rc=$?
      mv mc_*.log $D/dss/ 2>/dev/null
      t1=$(date +%s.%N)
      ok=$(grep -cE "^  Result *: *(VERIFIED|VIOLATED)" $D/dss/mc_*.log 2>/dev/null)
      build=$(grep -oE '^DSS built in *[0-9]+' $D/dss/mc_*.log 2>/dev/null | grep -oE '[0-9]+$')
      if [[ -z $build ]]; then dss_dead=1; fi
      dss="DSS $ok/$n (exit $rc, build ${build:-n/a} ms, $(awk -v a=$t0 -v b=$t1 'BEGIN{printf "%.1f", b-a}') s)"
      (( ok == n && rc == 0 )) || fail+=("DSS m$m")
    fi
    # --- LTSmin
    $EXP/verif_all.sh $pnml $props onthefly > /dev/null 2>&1
    $EXP/verif_all.sh $pnml $props complet > /dev/null 2>&1
    mv resultats/${Q}_${P}_m${m}_props_onthefly $D/ltsmin_onthefly
    mv resultats/${Q}_${P}_m${m}_props_complet $D/ltsmin_complet
    rm -f $D/ltsmin_complet/*.etf                       # the ETF files are large and can be rebuilt
    lts=""
    for mode in onthefly complet; do
      read -r s e t v <<< "$(lts_status $D/ltsmin_$mode)"
      lts+=" | $mode $((s - t))/$n proved (errors $e, truncated $t)"
      (( s - t == n )) || fail+=("LTSmin $mode m$m")
    done
    # --- DSS memory per formula (one shared run when a construction takes more than 5 s)
    if [[ -n ${build:-} ]] && (( ! dss_dead )); then
      if (( build > 5000 )); then DSS_MEM_SHARED=1 $EXP/mem_mc.sh $pn $ltl > /dev/null 2>&1; else $EXP/mem_mc.sh $pn $ltl > /dev/null 2>&1; fi
      mv mem_* $D/dss/memory
      memargs+=(--case $L $D/dss/memory $D/ltsmin_onthefly $D/ltsmin_complet)
    fi
    cd $EXP; rm -rf $D/work
    if ls $D/dss/mc_*.log > /dev/null 2>&1; then
      python3 compare_times.py --case "$L (LTSmin onthefly)" $D/dss/mc_*.log $D/ltsmin_onthefly \
          --case "$L (LTSmin complet)" $D/dss/mc_*.log $D/ltsmin_complet -o $D/curves > /dev/null 2>&1
    fi
    if [[ -f $D/curves/resultats.csv ]]; then    # formulas settled by both tools with different verdicts
      lts+=" | disagreements $(python3 -c "import csv,sys; print(sum(1 for r in csv.DictReader(open(sys.argv[1])) if r['dss_verdict'] in ('verifiee','violee') and r['ltsmin_verdict'] in ('verifiee','violee') and r['dss_verdict'] != r['ltsmin_verdict']))" $D/curves/resultats.csv)"
    fi
    status+=("m$m: $dss$lts")
    log "  m$m: $dss$lts"
  done
  cd $EXP
  ls $C/m*/curves/resultats.csv > /dev/null 2>&1 && python3 plot_results.py $C/m*/curves/resultats.csv -o $C/figures > /dev/null 2>&1
  if (( ${#memargs[@]} )); then
    mkdir -p $C/memory
    python3 compare_memory.py "${memargs[@]}" -o $C/memory > $C/memory/summary.txt 2>&1
  fi
  { printf '%s\n' "${status[@]}"; echo; if (( ${#fail[@]} )); then echo "FAILED: ${fail[*]}"; else echo "ALL SETTLED"; fi; } > $C/status.txt
  if (( ${#fail[@]} )); then log "cfg$c: stop, not settled by ${fail[*]}"; break; fi
  log "cfg$c: every formula settled by every tool"
done
log "== $LBL done"
