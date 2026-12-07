#!/usr/bin/env python3
"""Converts SharedMemoryN.pnml into a modular .pn for DSS-Checker, grouping the places by processor.

Processor i owns Active_i, Memory_i, OwnMemAcc_i and Queue_i, so Begin_Own_Acc_i, End_Own_Acc_i_i and
Req_Ext_Acc_i are local to the module of processor i: every module holding a processor has local transitions.
Ext_Bus goes to module --bus. Ext_Mem_Acc_i_j goes, according to --ext, to the module of the bus ("bus"),
of the requesting processor i ("src") or of the accessed memory j ("dst").
A transition belongs to every module owning one of its places; those in several modules are synchronised.

Usage: sm_to_pn.py <SharedMemoryN.pnml> --groups 1,2|3|4|5 [--bus m] [--ext bus|src|dst] [-o out.pn]
  --groups : processors of each module, modules separated by "|" (every processor exactly once)
  --bus    : 1-based module of Ext_Bus (default: the last module)
"""
import argparse
import re
import xml.etree.ElementTree as ET
from collections import defaultdict


def read_pnml(path):
    root = ET.parse(path).getroot()
    ns = root.tag.split('}')[0] + '}'
    marking = {}
    for p in root.iter(ns + 'place'):
        m = p.find(ns + 'initialMarking/' + ns + 'text')
        marking[p.get('id')] = int(m.text) if m is not None else 0
    transitions = [t.get('id') for t in root.iter(ns + 'transition')]
    pre, post = defaultdict(dict), defaultdict(dict)
    for a in root.iter(ns + 'arc'):
        w = a.find(ns + 'inscription/' + ns + 'text')
        w = int(w.text) if w is not None else 1
        src, dst = a.get('source'), a.get('target')
        if src in marking:
            pre[dst][src] = w
        else:
            post[src][dst] = w
    return marking, transitions, pre, post


def arc(t, p, w):
    return f'   {t} [ {p} ]' if w == 1 else f'   {t} [ {p} * {w} ]'


def partition(marking, groups, bus, ext):
    proc_mod = {i: m for m, g in enumerate(groups) for i in g}
    module_of = {}
    for p in marking:
        nums = [int(x) for x in re.findall(r'\d+', p)]
        if p == 'Ext_Bus':
            module_of[p] = bus
        elif p.startswith('Ext_Mem_Acc_'):
            i, j = nums
            module_of[p] = {'bus': bus, 'src': proc_mod[i], 'dst': proc_mod[j]}[ext]
        else:
            module_of[p] = proc_mod[nums[0]]
    return module_of


def build(marking, transitions, pre, post, module_of, k):
    owners = defaultdict(set)
    for t in transitions:
        for p in list(pre[t]) + list(post[t]):
            owners[t].add(module_of[p])
    lines = [f'Module : {k}']
    for m in range(k):
        places = sorted(p for p in marking if module_of[p] == m)
        trans = sorted(t for t in transitions if m in owners[t])
        lines.append('Places')
        for value in sorted({marking[p] for p in places}, reverse=True):
            lines.append(f'  Marquage : {value};')
            lines.append('   ' + ','.join(p for p in places if marking[p] == value))
        lines += ['End', 'Transitions', '   ' + ','.join(trans) + ';', 'End', 'Input']
        lines += [arc(t, p, w) for t in trans for p, w in pre[t].items() if module_of[p] == m]
        lines += ['End', 'Output']
        lines += [arc(t, p, w) for t in trans for p, w in post[t].items() if module_of[p] == m]
        lines.append('End')
    sync = sorted(t for t in transitions if len(owners[t]) > 1)
    lines += ['Sync', '   ' + ','.join(sync), 'End']
    local = [sum(1 for t in transitions if owners[t] == {m}) for m in range(k)]
    return '\n'.join(lines) + '\n', sync, local


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('pnml')
    ap.add_argument('--groups', required=True)
    ap.add_argument('--bus', type=int)
    ap.add_argument('--ext', default='bus', choices=['bus', 'src', 'dst'])
    ap.add_argument('-o', '--output')
    args = ap.parse_args()
    marking, transitions, pre, post = read_pnml(args.pnml)
    groups = [[int(x) for x in g.split(',')] for g in args.groups.split('|')]
    k = len(groups)
    n = len([p for p in marking if p.startswith('Active_')])
    assert sorted(i for g in groups for i in g) == list(range(1, n + 1)), 'every processor exactly once'
    bus = (args.bus or k) - 1
    module_of = partition(marking, groups, bus, args.ext)
    text, sync, local = build(marking, transitions, pre, post, module_of, k)
    import sys
    print(f'{k} modules, {len(sync)} sync transitions, local transitions per module: {local}', file=sys.stderr)
    if args.output:
        with open(args.output, 'w') as f:
            f.write(text)
    else:
        print(text, end='')


if __name__ == '__main__':
    main()
