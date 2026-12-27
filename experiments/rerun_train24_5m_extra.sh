#!/usr/bin/env bash
# Reruns train24 5M cfg7 and cfg5 (doubtful DSS times on 2026-12-27) once train24-rerun has really finished, i.e. its
# last run (5M cfg4) has logged "== TRAIN24-5M done" after <since>; if it was stopped early, nothing is run. The current
# results are moved to train24_5M/before_rerun/cfg<k> first (state_campaign.sh would delete them).
# Usage: rerun_train24_5m_extra.sh "<since, YYYY-MM-DD HH:MM:SS, while train24-rerun is running>"
#   systemd-run --user --unit=train24-extra -p MemoryMax=10G -p MemorySwapMax=24G -p OOMPolicy=continue \
#       .../experiments/rerun_train24_5m_extra.sh "2026-12-27 10:40:00"
# DRY_RUN=1: only check the conditions, without waiting, and print what would be run.
EXP=/home/chiheb/workspace/ProjectCPP/DSS-Checker/experiments
RS=$EXP/results/train/train24_5M
since=${1:?since}
say() { echo "[$(date '+%F %T')] $*"; }
rerun_done() { awk -v s="[$since]" 'substr($0,1,21) >= s && /== TRAIN24-5M done/ {f=1} END{exit !f}' "$RS/campaign.log"; }
if [[ -n ${DRY_RUN:-} ]]; then
  rerun_done && say "train24-rerun: done" || say "train24-rerun: not done"
else
  say "waiting for train24-rerun to end"
  while systemctl --user is-active --quiet train24-rerun; do sleep 60; done
  rerun_done || { say "train24-rerun stopped early: nothing rerun"; exit 1; }
fi
for c in 7 5; do
  old=$RS/before_rerun/cfg$c
  [[ -d $RS/cfg$c && ! -e $old ]] || { say "$RS/cfg$c missing or $old already exists: stop"; exit 1; }
  if [[ -n ${DRY_RUN:-} ]]; then say "would move $RS/cfg$c to $old, then: state_campaign.sh train24 5M $c $c"; continue; fi
  mkdir -p "$RS/before_rerun" && mv "$RS/cfg$c" "$old" || { say "cannot set aside $RS/cfg$c: stop"; exit 1; }
  say "rerun train24 5M cfg$c (load: $(cut -d' ' -f1-3 /proc/loadavg))"
  "$EXP/state_campaign.sh" train24 5M "$c" "$c"
done
say "all extra reruns done"
