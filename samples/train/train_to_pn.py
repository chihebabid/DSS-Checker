#!/usr/bin/env python3
"""Converts a trainN.pnml ring (Section_i / Fi places, ti_to_j transitions) into a modular .pn for DSS-Checker.

The ring is cut into k contiguous blocks of sections: module m owns Section_i and Fi for the i of its block. A
transition belongs to every module owning one of its places; those in several modules are synchronised.

With --offset o the cut is rotated: block m holds sections o+1+m*B .. o+(m+1)*B (mod N).

With --sizes s1,...,sk the blocks have those numbers of sections (sum = N) instead of ceil(N/k) each.

Usage: train_to_pn.py <trainN.pnml> <k> [--offset o] [--sizes s1,...,sk] [-o out.pn]
"""
import argparse
import re
import xml.etree.ElementTree as ET
from collections import defaultdict

NS = '{http://www.pnml.org/version-2009/grammar/pnml}'


def read_pnml(path):
    root = ET.parse(path).getroot()
    marking = {}
    for p in root.iter(NS + 'place'):
        m = p.find(NS + 'initialMarking/' + NS + 'text')
        marking[p.get('id')] = int(m.text) if m is not None else 0
    transitions = [t.get('id') for t in root.iter(NS + 'transition')]
    pre, post = defaultdict(dict), defaultdict(dict)
    for a in root.iter(NS + 'arc'):
        w = a.find(NS + 'inscription/' + NS + 'text')
        w = int(w.text) if w is not None else 1
        src, dst = a.get('source'), a.get('target')
        if src in marking:
            pre[dst][src] = w
        else:
            post[src][dst] = w
    return marking, transitions, pre, post


def index(place):
    return int(re.search(r'(\d+)$', place).group(1))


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
    n = max(index(p) for p in marking)
    block = -(-n // args.k)  # ceil
    if args.sizes:
        sizes = [int(x) for x in args.sizes.split(',')]
        assert len(sizes) == args.k and sum(sizes) == n, 'sizes must be k numbers summing to N'
        bounds = [sum(sizes[:m + 1]) for m in range(args.k)]
        block_of = lambda r: next(m for m, b in enumerate(bounds) if r < b)
    else:
        block_of = lambda r: r // block
    module_of = {p: block_of((index(p) - 1 - args.offset) % n) for p in marking}
    lines = [f'Module : {args.k}']
    owners = defaultdict(set)
    for t in transitions:
        for p in list(pre[t]) + list(post[t]):
            owners[t].add(module_of[p])
    key = lambda name: (re.sub(r'\d+', '', name), index(name) if re.search(r'\d+$', name) else 0, name)
    for m in range(args.k):
        places = sorted((p for p in marking if module_of[p] == m), key=key)
        trans = sorted((t for t in transitions if m in owners[t]), key=lambda t: int(re.match(r't(\d+)', t).group(1)))
        lines.append('Places')
        for value in sorted({marking[p] for p in places}, reverse=True):
            lines.append(f'  Marquage : {value};')
            lines.append('   ' + ','.join(p for p in places if marking[p] == value))
        lines += ['End', 'Transitions', '   ' + ','.join(trans) + ';', 'End', 'Input']
        lines += [arc(t, p, w) for t in trans for p, w in pre[t].items() if module_of[p] == m]
        lines += ['End', 'Output']
        lines += [arc(t, p, w) for t in trans for p, w in post[t].items() if module_of[p] == m]
        lines.append('End')
    sync = sorted((t for t in transitions if len(owners[t]) > 1), key=lambda t: int(re.match(r't(\d+)', t).group(1)))
    lines += ['Sync', '   ' + ','.join(sync), 'End']
    text = '\n'.join(lines) + '\n'
    if args.output:
        with open(args.output, 'w') as f:
            f.write(text)
    else:
        print(text, end='')


if __name__ == '__main__':
    main()
