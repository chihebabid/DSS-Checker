#!/usr/bin/env bash
# Runs action_campaign.sh on every split, one after the other (smallest models first).
# Usage: action_all.sh [model split first_cfg]   (resume: skip the splits before <model split>, start it at first_cfg)
# Start it as a memory-capped user unit; OOMPolicy=continue keeps the unit alive when the cgroup kills a tool
# (that tool's run then counts as a failure for its cfg):
#   systemd-run --user --unit=action-campaign -p MemoryMax=5G -p MemorySwapMax=0 -p OOMPolicy=continue \
#       /home/chiheb/workspace/ProjectCPP/DSS-Checker/experiments/action_all.sh
EXP=/home/chiheb/workspace/ProjectCPP/DSS-Checker/experiments
skip=${1:+1}
for model in philo5 simpleloadbal2 tring5 sharedmemory5 tring10 train24 robot5; do
  for split in 3M 4M 5M; do
    first=1
    if [[ -n $skip ]]; then
      [[ $model == "$1" && $split == "$2" ]] || continue
      skip=; first=${3:-1}
    fi
    echo "[$(date '+%F %T')] start $model $split (from cfg$first)"
    "$EXP/action_campaign.sh" $model $split $first
  done
done
echo "[$(date '+%F %T')] all done"
