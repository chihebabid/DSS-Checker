#!/usr/bin/env python3
"""Converts a token-ring tringN.pnml (places State_i_j of process i, transitions that change process i while
reading process i-1) into a modular .pn for DSS-Checker.

The processes 0..N are cut into k contiguous blocks; module m owns every State_i_* of the processes of its block.
A transition belongs to every module owning one of its places; those in several modules are synchronised.
Block m holds processes offset+s1+..+s(m-1) .. offset+s1+..+sm-1 (mod N+1). The default sizes are as equal as possible.
With offset 0 one cut falls between process N and 0, which only the MainProcess transitions cross: the
cheapest boundary.

Usage: tring_to_pn.py <tringN.pnml> <k> [--offset o] [--sizes s1,...,sk] [-o out.pn]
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


def process(place):
    return int(place.split('_')[1])


def arc(t, p, w):
    return f'   {t} [ {p} ]' if w == 1 else f'   {t} [ {p} * {w} ]'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('pnml')
    ap.add_argument('k', type=int)
    ap.add_argument('--offset', type=int, default=0)
    ap.add_argument('--sizes')
    ap.add_argument('-o', '--output')
    args = ap.parse_args()
    marking, transitions, pre, post = read_pnml(args.pnml)
    n = 1 + max(process(p) for p in marking)
    if args.sizes:
        sizes = [int(x) for x in args.sizes.split(',')]
        assert len(sizes) == args.k and sum(sizes) == n, 'sizes must be k numbers summing to the number of processes'
    else:
        sizes = [n // args.k + (1 if m < n % args.k else 0) for m in range(args.k)]
    bounds = [sum(sizes[:m + 1]) for m in range(args.k)]
    block_of = lambda r: next(m for m, b in enumerate(bounds) if r < b)
    module_of = {p: block_of((process(p) - args.offset) % n) for p in marking}
    owners = defaultdict(set)
    for t in transitions:
        for p in list(pre[t]) + list(post[t]):
            owners[t].add(module_of[p])
    pkey = lambda p: tuple(int(x) for x in re.findall(r'\d+', p))
    tkey = lambda t: (t.split('_')[0], tuple(int(x) for x in re.findall(r'\d+', t)))
    lines = [f'Module : {args.k}']
    for m in range(args.k):
        places = sorted((p for p in marking if module_of[p] == m), key=pkey)
        trans = sorted((t for t in transitions if m in owners[t]), key=tkey)
        lines.append('Places')
        for value in sorted({marking[p] for p in places}, reverse=True):
            lines.append(f'  Marquage : {value};')
            lines.append('   ' + ','.join(p for p in places if marking[p] == value))
        lines += ['End', 'Transitions', '   ' + ','.join(trans) + ';', 'End', 'Input']
        lines += [arc(t, p, w) for t in trans for p, w in pre[t].items() if module_of[p] == m]
        lines += ['End', 'Output']
        lines += [arc(t, p, w) for t in trans for p, w in post[t].items() if module_of[p] == m]
        lines.append('End')
    sync = sorted((t for t in transitions if len(owners[t]) > 1), key=tkey)
    lines += ['Sync', '   ' + ','.join(sync), 'End']
    text = '\n'.join(lines) + '\n'
    if args.output:
        with open(args.output, 'w') as f:
            f.write(text)
    else:
        print(text, end='')


if __name__ == '__main__':
    main()
