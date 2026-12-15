#!/usr/bin/env bash
# Runs state_campaign.sh (state-based LTL\X) on every split, one after the other (smallest models first).
# Usage: state_all.sh [model split first_cfg]   (resume: skip the splits before <model split>, start it at first_cfg)
# Start it as a memory-capped user unit (10 GB of RAM, up to 24 GB more in swap); OOMPolicy=continue keeps the unit alive when the cgroup kills a tool
# (that tool's run then counts as a failure for its cfg):
#   systemd-run --user --unit=state-campaign -p MemoryMax=10G -p MemorySwapMax=24G -p OOMPolicy=continue \
#       /home/chiheb/workspace/ProjectCPP/DSS-Checker/experiments/state_all.sh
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
    "$EXP/state_campaign.sh" $model $split $first
  done
done
echo "[$(date '+%F %T')] all done"
