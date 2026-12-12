#!/usr/bin/env bash
# Runs action_campaign.sh on every split, one after the other (smallest models first).
# Start it as a memory-capped user unit, e.g.
#   systemd-run --user --unit=action-campaign -p MemoryMax=5G -p MemorySwapMax=0 \
#       /home/chiheb/workspace/ProjectCPP/DSS-Checker/experiments/action_all.sh
# A tool that runs out of memory is killed by the cgroup and counts as a failure for that cfg.
EXP=/home/chiheb/workspace/ProjectCPP/DSS-Checker/experiments
for model in philo5 simpleloadbal2 tring5 sharedmemory5 tring10 train24 robot5; do
  for split in 3M 4M 5M; do
    echo "[$(date '+%F %T')] start $model $split"
    "$EXP/action_campaign.sh" $model $split
  done
done
echo "[$(date '+%F %T')] all done"
