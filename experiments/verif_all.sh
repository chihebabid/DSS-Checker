#!/bin/bash
# Verifies all LTL properties in a directory against a Petri net model.
# Usage: ./verif_all.sh [model.pnml] [props_dir] [mode]
#   mode = onthefly (default) : pnml2lts-seq, on-the-fly verification on the model
#                               ("volee" is accepted as an alias)
#   mode = complet           : 1) full state space construction
#                                 (pnml2lts-sym -> ETF file)
#                              2) verification of each property on the
#                                 constructed state space (etf2lts-seq; an action that never
#                                 fires is not an ETF edge: --allow-undefined-edges reads it as
#                                 never taken)
# For each property: time, explored states and transitions (product with
# the Büchi automaton), and peak memory usage (RSS) of the process.
# Results are saved in resultats/<model>_<props_dir>_<mode>/
MODEL="${1:-ERK1.pnml}"
DIR="${2:-erk_props}"
MODE="${3:-onthefly}"
[ "$MODE" = "volee" ] && MODE=onthefly   # former name

if [ ! -f "$MODEL" ]; then echo "Model not found: $MODEL" >&2; exit 1; fi
if ! ls "$DIR"/prop*.ltl >/dev/null 2>&1; then echo "No prop*.ltl in $DIR" >&2; exit 1; fi
if [ "$MODE" != "onthefly" ] && [ "$MODE" != "complet" ]; then
    echo "Unknown mode: $MODE (onthefly or complet)" >&2; exit 1
fi
if [ ! -x /usr/bin/time ]; then echo "/usr/bin/time not found (package 'time')" >&2; exit 1; fi

OUT="resultats/$(basename "$MODEL" .pnml)_$(basename "${DIR%/}")_$MODE"
rm -rf "$OUT"
mkdir -p "$OUT/logs"
SUMMARY="$OUT/resume.txt"

out() { printf "$@" | tee -a "$SUMMARY"; }
now() { date +%s.%N; }
elapsed() { awk -v a="$1" -v b="$2" 'BEGIN{printf "%.3f", b-a}'; }
# runs a command while measuring peak memory (KB) into file $1
# Optional environment variable VERIF_TIMEOUT (seconds): each LTSmin process is killed after it
# (the property is then reported as ERROR, like a crash).
run_mem() { local memf="$1"; shift; /usr/bin/time -f "%M" -o "$memf" ${VERIF_TIMEOUT:+timeout "$VERIF_TIMEOUT"} "$@"; }
mo() { awk -v k="$(tail -1 "$1" 2>/dev/null)" 'BEGIN{ if (k=="") print "?"; else printf "%.1f", k/1024 }'; }
# number of explored states / transitions, parsed from a verbose (-v) LTSmin log
stats() {
    local l
    l=$(grep -E 'state space .* states .* transitions' "$1" | tail -1)
    [ -z "$l" ] && l=$(grep -E 'explored [0-9]+ states, [0-9]+ transitions' "$1" | tail -1)
    if [ -z "$l" ] && grep -qiE "property is (TRUE|FALSE)" "$1"; then echo "0 0"; return; fi
    local s t
    s=$(echo "$l" | grep -oE '[0-9]+ states' | grep -oE '[0-9]+')
    t=$(echo "$l" | grep -oE '[0-9]+ transitions' | grep -oE '[0-9]+')
    echo "${s:-?} ${t:-?}"
}

t_total0=$(now)
out "Model: %s | Properties: %s | Mode: %s | %s\n\n" "$MODEL" "$DIR" "$MODE" "$(date '+%F %T')"

if [ "$MODE" = "complet" ]; then
    ETF="$OUT/$(basename "$MODEL" .pnml).etf"
    t0=$(now)
    run_mem "$OUT/logs/construction.mem" pnml2lts-sym "$MODEL" "$ETF" > "$OUT/logs/construction.log" 2>&1
    t1=$(now)
    if [ ! -s "$ETF" ]; then
        out "ERROR: state space construction failed (see %s)\n" "$OUT/logs/construction.log"
        exit 1
    fi
    # count states and transitions of the full state space (by traversing the ETF file)
    etf2lts-seq --state=table "$ETF" > "$OUT/logs/comptage.log" 2>&1
    read -r ns na <<< "$(stats "$OUT/logs/comptage.log")"
    # the count above stops when etf2lts-seq fills its 2^24-state table; the ETF itself is complete, and
    # pnml2lts-sym gives its exact state count: use it, and mark the arc count as a lower bound
    nsym=$(grep -oE 'state space has [0-9]+ states' "$OUT/logs/construction.log" | tail -1 | grep -oE '[0-9]+')
    if [[ $ns =~ ^[0-9]+$ ]] && (( ns >= 16776000 )); then
        out "WARNING: state count stopped at the 2^24-state table of etf2lts-seq (the ETF is complete)\n"
        na=">=$na"; ns=${nsym:-">=$ns"}
    elif [ -n "$nsym" ]; then ns=$nsym
    fi
    out "Full construction: %s states, %s arcs, %s s, %s MB\n\n" \
        "$ns" "$na" "$(elapsed $t0 $t1)" "$(mo "$OUT/logs/construction.mem")"
    # State-based formulas ("place op number"): the places of the ETF are enums without values, so each
    # comparison becomes a boolean state label added to the ETF (see etf_state_labels.py)
    python3 "$(dirname "$0")/etf_state_labels.py" "$ETF" "$OUT/labels.etf" "$DIR" "$OUT/props_labels" \
        > "$OUT/logs/labels.log" 2>&1
    case $? in
        0) ETF="$OUT/labels.etf"; LTL_DIR="$OUT/props_labels"
           out "State-based formulas: %s\n\n" "$(cat "$OUT/logs/labels.log")" ;;
        2) ;;
        *) out "ERROR: adding state labels to the ETF failed (see %s)\n" "$OUT/logs/labels.log"; exit 1 ;;
    esac
    out "(States / arcs below: part of the product explored during verification)\n\n"
fi

hdr="%-12s | %9s | %11s | %11s | %9s | %s\n"
out "%-12s | %9s | %11s | %11s | %9s | %s\n" "Property" "Time (s)" "States" "Arcs" "Mem. (MB)" "Result"
out -- "-------------+-----------+-------------+-------------+-----------+------------------------------\n"

ok=0; ko=0; err=0
for f in $(ls "$DIR"/prop*.ltl | sort -V); do
    name=$(basename "$f" .ltl)
    log="$OUT/logs/$name.log"
    memf="$OUT/logs/$name.mem"
    t0=$(now)
    if [ "$MODE" = "complet" ]; then
        run_mem "$memf" etf2lts-seq -v --allow-undefined-edges --ltl="${LTL_DIR:-$DIR}/$name.ltl" --strategy=scc --state=table "$ETF" > "$log" 2>&1
    else
        run_mem "$memf" pnml2lts-seq -v --ltl="$f" --strategy=scc --state=table "$MODEL" > "$log" 2>&1
    fi
    t1=$(now)
    if grep -qi "accepting cycle found" "$log"; then
        res="NOT VERIFIED"; ko=$((ko+1))
    elif grep -qiE "empty product|no accepting cycle" "$log"; then
        res="VERIFIED"; ok=$((ok+1))
    elif grep -qi "property is TRUE" "$log"; then
        # empty Büchi automaton for the negation: formula is always true,
        # LTSmin concludes without exploring the model
        res="VERIFIED (tautology, no exploration)"; ok=$((ok+1))
    elif grep -qi "property is FALSE" "$log"; then
        res="NOT VERIFIED (unsatisfiable formula, no exploration)"; ko=$((ko+1))
    else
        res="ERROR (see $log)"; err=$((err+1))
    fi
    read -r ns na <<< "$(stats "$log")"
    out "$hdr" "$name" "$(elapsed $t0 $t1)" "$ns" "$na" "$(mo "$memf")" "$res"
done

out "\nSummary: %d verified, %d not verified, %d error(s).\n" $ok $ko $err
out "Total time: %s s\n" "$(elapsed $t_total0 $(now))"
echo "Results in $OUT/"
