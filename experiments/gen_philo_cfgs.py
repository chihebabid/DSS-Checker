#!/usr/bin/env python3
"""Splits and configurations of the philosopher rings, made like those of philo5: cfg<k> = k tokens in every Think_i.

cfg<k>/Philo<N>[_A<k>]_<split>.pn, cfg<k>/Philo<N>[_A<k>].pnml (net + complement places NFork/NEat and the `idle`
self-loop of the deadlock, as in philo5) and, for 3M/5M, the formula sets: the 20 formulas of philo5 4M m1 renamed to the
first philosopher of each module (the ring is rotation-symmetric, so their verdicts do not depend on the philosopher).
The 4M splits and their formulas already exist (Philo<N>_4M.pn): only their cfg<k> are written.

Usage: gen_philo_cfgs.py <N> <split> [outdir]     outdir: default samples/Philo/philo<N>/<split>
       gen_philo_cfgs.py --check                  compare with the existing philo5 files, write nothing
"""
import os, re, sys, xml.etree.ElementTree as ET
P = '/home/chiheb/workspace/ProjectCPP/DSS-Checker/samples/Philo'
# (philosophers, forks) of each module
r = lambda a, b: list(range(a, b + 1))
SPLITS = {(5, '3M'): [([1], [1]), ([2, 3], [2]), ([4, 5], [3, 4, 5])],
          (5, '5M'): [([i], [i]) for i in r(1, 5)],
          (10, '3M'): [(r(1, 3), r(1, 3)), (r(4, 6), r(4, 6)), (r(7, 10), r(7, 10))],
          (10, '5M'): [(r(i, i + 1), r(i, i + 1)) for i in r(1, 10)[::2]],
          (20, '3M'): [(r(1, 7), r(1, 7)), (r(8, 14), r(8, 14)), (r(15, 20), r(15, 20))],
          (20, '5M'): [(r(i, i + 3), r(i, i + 3)) for i in r(1, 20)[::4]]}


def parse_pn(path):
    """[(places [(name, m0)], transitions, inputs [(t, p)], outputs [(t, p)])], sync"""
    txt = open(path).read()
    mods = []
    for b in re.split(r'^Places\s*$', txt, flags=re.M)[1:]:
        pl = [(p, int(k)) for k, ps in re.findall(r'Marquage : (\d+);\n\s*(.*)', b) for p in ps.strip().split(',')]
        tr = re.search(r'^Transitions\n\s*(.*);', b, re.M).group(1).split(',')
        io = [re.findall(r'(\w+) \[ (\w+) \]', re.search(rf'^{s}\n(.*?)^End', b, re.M | re.S).group(1))
              for s in ('Input', 'Output')]
        mods.append((pl, tr, *io))
    return mods, re.search(r'^Sync\n\s*(.*)', txt, re.M).group(1).split(',')


def net4m(N):
    """places, transitions, pre and post arcs of the whole ring, in the order of the 4M split"""
    mods, _ = parse_pn(f'{P}/philo{N}/4M/Philo{N}_4M.pn')
    pl = [p for m in mods for p, _ in m[0]]
    tr = list(dict.fromkeys(t for m in mods for t in m[1]))
    pre = {t: [p for m in mods for x, p in m[2] if x == t] for t in tr}
    post = {t: [p for m in mods for x, p in m[3] if x == t] for t in tr}
    return pl, tr, pre, post


def modules(N, split):
    if split == '4M':
        return [[p for p, _ in m[0]] for m in parse_pn(f'{P}/philo{N}/4M/Philo{N}_4M.pn')[0]]
    out = []
    for ph, fk in SPLITS[N, split]:
        ids = sorted(set(ph) | set(fk))
        out.append([p for i in ids for p in ([f'Think_{i}'] if i in ph else []) + ([f'Fork_{i}'] if i in fk else [])]
                   + [f'{x}_{i}' for i in ph for x in ('Catch1', 'Catch2', 'Eat')])
    return out


def m0(p, k):
    return k if p.startswith('Think_') else int(p.startswith('Fork_'))


def make_pn(N, split, k):
    pl, tr, pre, post = net4m(N)
    mods = modules(N, split)
    assert sorted(p for m in mods for p in m) == sorted(pl), 'places not partitioned'
    s, owners = f'Module : {len(mods)}\n', {t: 0 for t in tr}
    for m in mods:
        s += 'Places\n'
        for v in sorted({m0(p, k) for p in m}, reverse=True):
            s += f'  Marquage : {v};\n   ' + ','.join(p for p in m if m0(p, k) == v) + '\n'
        T = [t for t in tr if set(pre[t] + post[t]) & set(m)]
        for t in T:
            owners[t] += 1
        s += 'End\nTransitions\n   ' + ','.join(T) + ';\nEnd\nInput\n'
        s += ''.join(f'   {t} [ {p} ]\n' for t in T for p in pre[t] if p in m) + 'End\nOutput\n'
        s += ''.join(f'   {t} [ {p} ]\n' for t in T for p in post[t] if p in m) + 'End\n'
    return s + 'Sync\n   ' + ','.join(t for t in tr if owners[t] > 1) + '\nEnd\n'


def make_pnml(N, k):
    pl, tr, pre, post = net4m(N)
    comp = lambda p: 'N' + p if p.startswith(('Fork_', 'Eat_')) else None
    cp = [f'N{x}_{i}' for x in ('Fork', 'Eat') for i in r(1, N)]
    name = f'Philo{N}' + (f'_A{k}' if k > 1 else '')
    s = ('<?xml version="1.0" encoding="UTF-8"?>\n<pnml xmlns="http://www.pnml.org/version-2009/grammar/pnml">\n'
         f'<net id="{name}" type="http://www.pnml.org/version-2009/grammar/ptnet"><page id="page">\n')
    for p in pl + cp:
        v = int(p.startswith('NEat_')) if p in cp else m0(p, k)
        s += f'<place id="{p}"><name><text>{p}</text></name>' + \
             (f'<initialMarking><text>{v}</text></initialMarking>' if v else '') + '</place>\n'
    for t in tr + ['idle']:
        s += f'<transition id="{t}"><name><text>{t}</text></name></transition>\n'
    arcs = []
    for t in tr:
        arcs += [(p, t) for p in pre[t]] + [(comp(p), t) for p in post[t] if comp(p)]
        arcs += [(t, p) for p in post[t]] + [(t, comp(p)) for p in pre[t] if comp(p)]
    arcs += [(p, 'idle') for p in cp] + [('idle', p) for p in cp]
    for n, (a, b) in enumerate(arcs, 1):
        s += f'<arc id="a{n}" source="{a}" target="{b}"><inscription><text>1</text></inscription></arc>\n'
    return s + '</page></net></pnml>\n'


def canon_pn(path_or_txt):
    if '\n' in path_or_txt:
        tmp = f'/tmp/gen_philo_{os.getpid()}.pn'; open(tmp, 'w').write(path_or_txt)
        try: return canon_pn(tmp)
        finally: os.remove(tmp)
    mods, sync = parse_pn(path_or_txt)
    return [tuple(tuple(sorted(x)) for x in m) for m in mods], sorted(sync)


def canon_pnml(txt):
    e = ET.fromstring(txt); n = lambda x: x.tag.split('}')[1]
    return (sorted((x.get('id'), ''.join(''.join(c.itertext()) for c in x if n(c) == 'initialMarking')) for x in e.iter() if n(x) == 'place'),
            sorted(x.get('id') for x in e.iter() if n(x) == 'transition'),
            sorted((x.get('source'), x.get('target'), ''.join(x.itertext()).strip()) for x in e.iter() if n(x) == 'arc'))


def formulas(N, split):
    base = [f for f in open(f'{P}/philo5/4M/philo5_4M_m1.ltl').read().split('\n') if f.strip()]
    for j, m in enumerate(modules(N, split), 1):
        i = next(p for p in m if p.startswith('Think_')).split('_')[1]
        yield j, [re.sub(r'\b(Think|Catch1|Catch2|Eat)_1\b', rf'\1_{i}', f) for f in base]


def main():
    if sys.argv[1] == '--check':
        bad = same = 0
        for split in ('3M', '4M', '5M'):
            for k in r(1, 10):
                d = f'{P}/philo5/{split}/cfg{k}'; a = f'_A{k}' if k > 1 else ''
                old = open(f'{d}/Philo5{a}.pnml').read(); new = make_pnml(5, k)
                ok = canon_pn(f'{d}/Philo5{a}_{split}.pn') == canon_pn(make_pn(5, split, k)) and canon_pnml(old) == canon_pnml(new)
                same += old == new; bad += not ok
                if not ok: print('DIFFERENT', d)
        print(f'philo5: {30 - bad}/30 cfgs equivalent, {same}/30 pnml byte-identical'); sys.exit(bad > 0)
    N, split = int(sys.argv[1]), sys.argv[2]
    D = sys.argv[3] if len(sys.argv) > 3 else f'{P}/philo{N}/{split}'
    for k in r(1, 10):
        d = f'{D}/cfg{k}'; a = f'_A{k}' if k > 1 else ''
        if os.path.exists(d): sys.exit(f'{d} already exists')
        os.makedirs(d)
        open(f'{d}/Philo{N}{a}_{split}.pn', 'w').write(make_pn(N, split, k))
        open(f'{d}/Philo{N}{a}.pnml', 'w').write(make_pnml(N, k))
    if split != '4M':
        for j, fs in formulas(N, split):
            b = f'{D}/philo{N}_{split}_m{j}'
            open(b + '.ltl', 'w').write('\n'.join(fs) + '\n'); os.makedirs(b + '_props')
            for n, f in enumerate(fs, 1): open(f'{b}_props/prop{n}.ltl', 'w').write(f + '\n')


if __name__ == '__main__':
    main()
