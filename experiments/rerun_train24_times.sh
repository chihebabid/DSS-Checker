#!/usr/bin/env bash
# Reruns the train24 cfgs whose DSS times were disturbed (4M cfg2-7, 5M cfg4), once state-campaign AND sm3m-rerun
# have really finished; if either was stopped early, nothing is run. The current results of each cfg are moved to
# <split dir>/before_rerun/cfg<k> just before its rerun (state_campaign.sh would delete them).
# Usage: rerun_train24_times.sh "<since: start of state-campaign, YYYY-MM-DD HH:MM:SS>"
#   systemd-run --user --unit=train24-rerun -p MemoryMax=10G -p MemorySwapMax=24G -p OOMPolicy=continue \
#       .../experiments/rerun_train24_times.sh "2026-12-26 02:11:57"
# DRY_RUN=1: only check the conditions, without waiting, and print what would be run.
EXP=/home/chiheb/workspace/ProjectCPP/DSS-Checker/experiments
since=${1:?since}
RUNS=("4M 2" "4M 3" "4M 4" "4M 5" "4M 6" "4M 7" "5M 4")
say() { echo "[$(date '+%F %T')] $*"; }
campaign_done() { journalctl --user -u state-campaign --since "$since" --no-pager | grep -q "all done"; }
# the campaign.log line is used here: the journal loses some of the lines written through tee
sm3m_done() { awk -v s="[$since]" 'substr($0,1,21) >= s && /== SM5-3M done/ {f=1} END{exit !f}' "$EXP/results/SharedMemory/3M/campaign.log"; }
if [[ -n ${DRY_RUN:-} ]]; then
  campaign_done && say "state-campaign: done" || say "state-campaign: not done"
  sm3m_done && say "sm3m-rerun: done" || say "sm3m-rerun: not done"
else
  say "waiting for state-campaign and sm3m-rerun to end"
  while systemctl --user is-active --quiet state-campaign || systemctl --user is-active --quiet sm3m-rerun; do sleep 300; done
  campaign_done || { say "state-campaign stopped early: nothing rerun"; exit 1; }
  sm3m_done || { say "sm3m-rerun stopped early: nothing rerun"; exit 1; }
fi
for r in "${RUNS[@]}"; do
  read -r split c <<< "$r"
  RS=$EXP/results/train/train24_$split; old=$RS/before_rerun/cfg$c
  if [[ -n ${DRY_RUN:-} ]]; then
    say "would move $RS/cfg$c ($([[ -d $RS/cfg$c ]] && echo present || echo missing)) to $old, then: state_campaign.sh train24 $split $c $c"; continue
  fi
  [[ -e $old ]] && { say "$old already exists: stop"; exit 1; }
  mkdir -p "$RS/before_rerun" && { [[ ! -d $RS/cfg$c ]] || mv "$RS/cfg$c" "$old"; } || { say "cannot set aside $RS/cfg$c: stop"; exit 1; }
  say "rerun train24 $split cfg$c (load: $(cut -d' ' -f1-3 /proc/loadavg))"
  "$EXP/state_campaign.sh" train24 "$split" "$c" "$c"
done
say "all reruns done"
