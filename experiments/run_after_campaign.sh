#!/usr/bin/env bash
# Waits for the state-campaign unit to end, then runs state_campaign.sh with the given arguments, but only if the
# campaign really finished ("all done" in its journal since <since>); if it was stopped early, nothing is run.
# Usage: run_after_campaign.sh "<since, e.g. 2026-12-17 08:58>" <state_campaign.sh args...>
# Start it as a memory-capped user unit, like the campaign:
#   systemd-run --user --unit=sm3m-rerun -p MemoryMax=10G -p MemorySwapMax=24G -p OOMPolicy=continue \
#       .../experiments/run_after_campaign.sh "2026-12-17 08:58" sharedmemory5 3M
EXP=/home/chiheb/workspace/ProjectCPP/DSS-Checker/experiments
since=$1; shift
echo "[$(date '+%F %T')] waiting for state-campaign to end, then: state_campaign.sh $*"
while systemctl --user is-active --quiet state-campaign; do sleep 300; done
if journalctl --user -u state-campaign --since "$since" --no-pager | grep -q "all done"; then
  echo "[$(date '+%F %T')] state-campaign finished, start state_campaign.sh $*"
  exec "$EXP/state_campaign.sh" "$@"
fi
echo "[$(date '+%F %T')] state-campaign ended without \"all done\" (stopped early?): state_campaign.sh $* not started"
exit 1
