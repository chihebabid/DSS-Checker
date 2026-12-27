#!/usr/bin/env bash
# Reruns the given train24 cfgs one after the other (disturbed DSS times), by default those left on 2026-12-27.
# The original results of a cfg are moved once to <split dir>/before_rerun/cfg<k>; if they are already there, they are
# kept and <split dir>/cfg<k> (an interrupted rerun) is replaced. Stops if the DSS binary changes between two cfgs.
# Usage: rerun_train24_rest.sh ["4M 7" "5M 4" "5M 7" "5M 5"]      (to resume: give the cfgs that are left)
#   systemd-run --user --unit=train24-rest -p MemoryMax=10G -p MemorySwapMax=24G -p OOMPolicy=continue \
#       .../experiments/rerun_train24_rest.sh
# DRY_RUN=1: only print what would be run.
ROOT=/home/chiheb/workspace/ProjectCPP/DSS-Checker
EXP=$ROOT/experiments; DSS=$ROOT/cmake-build-debug/src/distributedstatespace
(( $# )) || set -- "4M 7" "5M 4" "5M 7" "5M 5"
say() { echo "[$(date '+%F %T')] $*"; }
sum=$(sha256sum "$DSS") || exit 1
for r in "$@"; do
  read -r split c <<< "$r"
  RS=$EXP/results/train/train24_$split; old=$RS/before_rerun/cfg$c
  [[ -d $old || -d $RS/cfg$c ]] || { say "no results for $split cfg$c: stop"; exit 1; }
  if [[ -n ${DRY_RUN:-} ]]; then
    say "$split cfg$c: $([[ -d $old ]] && echo "original already set aside" || echo "would move to $old"), then state_campaign.sh train24 $split $c $c"; continue
  fi
  [[ $(sha256sum "$DSS") == "$sum" ]] || { say "the DSS binary has changed: stop before $split cfg$c"; exit 1; }
  if [[ ! -d $old ]]; then
    mkdir -p "$RS/before_rerun" && mv "$RS/cfg$c" "$old" || { say "cannot set aside $RS/cfg$c: stop"; exit 1; }
  fi
  say "rerun train24 $split cfg$c (load: $(cut -d' ' -f1-3 /proc/loadavg))"
  "$EXP/state_campaign.sh" train24 "$split" "$c" "$c"
done
say "all remaining reruns done"
