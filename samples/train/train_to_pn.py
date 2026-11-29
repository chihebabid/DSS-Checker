#!/usr/bin/env python3
"""Converts a trainN.pnml ring (Section_i / Fi places, ti_to_j transitions) into a modular .pn for DSS-Checker.

The ring is cut into k contiguous blocks of sections: module m owns Section_i and Fi for the i of its block. A
transition belongs to every module owning one of its places; those in several modules are synchronised.

Usage: train_to_pn.py <trainN.pnml> <k> [-o out.pn]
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
    ap.add_argument('-o', '--output')
    args = ap.parse_args()
    marking, transitions, pre, post = read_pnml(args.pnml)
    n = max(index(p) for p in marking)
    block = -(-n // args.k)  # ceil
    module_of = {p: (index(p) - 1) // block for p in marking}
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
