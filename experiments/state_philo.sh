#!/usr/bin/env bash
# State-based campaign on philo10 then philo20 (3M, 4M, 5M; same rules as philo5: state_campaign.sh).
# Usage: state_philo.sh [model split first_cfg]     (resume: skip the splits before, start this one at first_cfg)
#   WAIT_SINCE="YYYY-MM-DD HH:MM:SS": first wait for the train24-rest unit to end, and run only if it really finished
#   ("all remaining reruns done" in its journal since then).
# Stops if the DSS binary changes or if less than 10 GB of disk is left before a split. Start it as a unit:
#   systemd-run --user --unit=state-philo -p MemoryMax=10G -p MemorySwapMax=24G -p OOMPolicy=continue \
#       systemd-inhibit --what=sleep:idle --mode=block --who=state-philo --why="DSS timing campaign running" \
#       .../experiments/state_philo.sh [model split first_cfg]
ROOT=/home/chiheb/workspace/ProjectCPP/DSS-Checker
EXP=$ROOT/experiments; DSS=$ROOT/cmake-build-debug/src/distributedstatespace
say() { echo "[$(date '+%F %T')] $*"; }
sum=$(sha256sum "$DSS") || exit 1
if [[ -n ${WAIT_SINCE:-} ]]; then
  say "waiting for train24-rest to end"
  while systemctl --user is-active --quiet train24-rest; do sleep 30; done
  sleep 5
  journalctl --user -u train24-rest --since "$WAIT_SINCE" --no-pager -o cat | grep -q "all remaining reruns done" ||
    { say "train24-rest stopped early: nothing run"; exit 1; }
fi
skip=${1:+1}
for model in philo10 philo20; do
  for split in 3M 4M 5M; do
    first=1
    if [[ -n $skip ]]; then
      [[ $model == "$1" && $split == "$2" ]] || continue
      skip=; first=${3:-1}
    fi
    [[ $(sha256sum "$DSS") == "$sum" ]] || { say "the DSS binary has changed: stop before $model $split"; exit 1; }
    free=$(df --output=avail -BG "$EXP" | tail -1 | tr -dc 0-9)
    (( free >= 10 )) || { say "only $free GB of disk left: stop before $model $split"; exit 1; }
    say "start $model $split (from cfg$first)"
    "$EXP/state_campaign.sh" $model $split $first
  done
done
say "all done"
