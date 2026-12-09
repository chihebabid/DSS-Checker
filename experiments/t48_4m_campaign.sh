#!/usr/bin/env bash
# train48_4M: DSS-Checker vs LTSmin (onthefly + complet), cfg by cfg, stopping after the first cfg on
# which some tool does not verify every property.
# Usage: t48_4m_campaign.sh <first cfg> <last cfg>
# Props: cfg1 uses samples/train/train48/train48_4M/train48_4M_m<j>(.ltl|_props); cfg k>=2 uses
# cfg<k>/train48_4M_m<j>(.ltl|_props) (must exist).
# Limits: DSS ulimit -v 10 GB and 1800 s per run; LTSmin 3600 s per mode and module (the unit caps RAM).
# A tool "fails" a cfg if a run crashes / times out, a verdict is missing, or an LTSmin run reaches the
# 2^24-state table (>= 16,776,000 explored states: the verdict of a true formula is then not a proof).
# Results: results/train/train48_4M/cfg<c>/m<j>/{dss,ltsmin_onthefly,ltsmin_complet}, cfg<c>/status.txt
set -u
ROOT=/home/chiheb/workspace/ProjectCPP/DSS-Checker
EXP=$ROOT/experiments
T=$ROOT/samples/train/train48/train48_4M
RS=$EXP/results/train/train48_4M
export BIN=$ROOT/cmake-build-debug/src/distributedstatespace
export PATH=$ROOT/ltsmin/bin:$PATH
[[ -f $HOME/.local/lib/jemalloc/libjemalloc.so.2 ]] && export LD_LIBRARY_PATH=$HOME/.local/lib/jemalloc${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}
CAP=16776000

ltsmin_ok() {  # resume.txt -> prints "ok" or a reason
  awk -v cap=$CAP '
    /^prop[0-9]+ *\|/ { n++; split($0, f, "|"); st=f[3]+0; res=f[6]
                        if (res !~ /VERIFIED/) bad++; else if (st >= cap) tr++ }
    END { if (n != 20) print "only " n "/20 results"; else if (bad) print bad " without verdict";
          else if (tr) print tr " truncated at 2^24"; else print "ok" }' "$1"
}

for c in $(seq "$1" "$2"); do
  pn=$(ls $T/cfg$c/*.pn); pnml=$(ls $T/cfg$c/*.pnml); Q=$(basename $pnml .pnml)
  if (( c == 1 )); then P=$T; else P=$T/cfg$c; fi
  S=$RS/cfg$c/status.txt; mkdir -p $RS/cfg$c; : > $S
  fail=0; dss_dead=""
  for m in 1 2 3 4; do
    echo "[$(date +%T)] cfg$c m$m"
    ltl=$P/train48_4M_m$m.ltl; props=$P/train48_4M_m${m}_props
    D=$RS/cfg$c/m$m; rm -rf $D; mkdir -p $D/work $D/dss; cd $D/work
    # DSS (the construction is the same for every module: if it fails once, it fails for all)
    if [[ -z $dss_dead ]]; then
      t0=$(date +%s)
      ( ulimit -v 10485760; timeout 1800 /usr/bin/time -f "%M KB %e s" -o $D/dss/time.txt \
          "$BIN" --file "$pn" --mc "$ltl" > $D/dss/mc.log 2>&1 ); rc=$?
      n=$(grep -c 'Result  ' $D/dss/mc.log)
      if (( rc != 0 || n != 20 )); then
        why="exit $rc after $(( $(date +%s) - t0 )) s, $n/20 verdicts"
        grep -q bad_alloc $D/dss/mc.log && why="$why (bad_alloc)"; (( rc == 124 )) && why="$why (timeout 1800 s)"
        dss_dead="$why"
      fi
    fi
    if [[ -n $dss_dead ]]; then echo "m$m DSS FAIL: $dss_dead" >> $S; fail=1; else echo "m$m DSS ok" >> $S; fi
    for mode in onthefly complet; do
      timeout 3600 $EXP/verif_all.sh $pnml $props $mode > /dev/null 2>&1; rc=$?
      mv resultats/${Q}_train48_4M_m${m}_props_$mode $D/ltsmin_$mode 2>/dev/null
      r=$( [[ -f $D/ltsmin_$mode/resume.txt ]] && ltsmin_ok $D/ltsmin_$mode/resume.txt || echo "no resume.txt" )
      (( rc == 124 )) && r="timeout 3600 s; $r"
      [[ $r == ok ]] || fail=1
      echo "m$m LTSmin $mode: $r" >> $S
    done
    cd $EXP; rm -rf $D/work
  done
  echo "[$(date +%T)] cfg$c done"; cat $S
  if (( fail )); then echo "cfg$c: a tool did not verify every property -> stop"; break; fi
done
echo "[$(date +%T)] all done"
