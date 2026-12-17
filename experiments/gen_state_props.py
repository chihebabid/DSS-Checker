#!/usr/bin/env python3
"""State-based LTL\\X property sets for the splits that had none: philo5 3M/5M, simpleloadbal2 5M, robot5 3M/4M/5M.

For each module, a pool of candidate formulas (atoms = places of that module only, no X) is checked on cfg1 with
DSS-Checker (run_mc.sh) and LTSmin onthefly (verif_all.sh). The first 10 formulas that both tools VERIFY and the
first 10 that both VIOLATE (in pool order) make the set, as in the other splits:
    <dir>/<prefix>_m<j>.ltl            lines 1-10 VERIFIED, 11-20 VIOLATED on cfg1
    <dir>/<prefix>_m<j>_props/prop<n>.ltl
The pools start with the formulas of the existing sets (philo5 4M, simpleloadbal2 4M) instantiated on the module's
own places, so they come first wherever they apply.

Usage: gen_state_props.py <model> <split> [workdir]     model: philo5 | simpleloadbal2 | robot5 | sharedmemory5
"""
import os
import re
import subprocess
import sys

ROOT = '/home/chiheb/workspace/ProjectCPP/DSS-Checker'
EXP = f'{ROOT}/experiments'
S = f'{ROOT}/samples'
BIN = f'{ROOT}/cmake-build-debug/src/distributedstatespace'


def pn_modules(path):
    """[(places [(name, m0)], ...)] of a .pn file, one entry per module."""
    body = open(path).read().split('\n', 1)[1]
    mods = []
    for blk in re.split(r'\n\s*Places\s*\n', '\n' + body)[1:]:
        places = []
        # each "Marquage : k;" is followed by its places, up to the next "Marquage" (a place name may contain "M")
        for m in re.finditer(r'Marquage\s*:\s*(\d+);\s*(.*?)(?=Marquage|$)', blk.split('\nEnd')[0], re.S):
            places += [(p, int(m.group(1))) for p in re.split(r'[,\s]+', m.group(2).strip()) if p]
        mods.append(places)
    return mods


def q(p):
    """Atoms starting with F, G or X must be quoted."""
    return f'"{p}"' if p[0] in 'FGX' else p


# ---------------------------------------------------------------- pools
def philo_pool(places):
    i = next(p for p, _ in places if p.startswith('Think_')).split('_')[1]
    base = open(f'{S}/Philo/philo5/4M/philo5_4M_m1.ltl').read().split('\n')
    return [re.sub(r'\b(Think|Catch1|Catch2|Eat)_1\b', rf'\1_{i}', f) for f in base if f.strip()]


def slb_pool(places):
    names = [p for p, _ in places]
    if any(n.startswith('client_') for n in names):
        c = names[0].split('_')[-1]
        base = open(f'{S}/SimpleLoadBalancer/4M/simpleloadbal2_4M_m1.ltl').read().split('\n')
        return [re.sub(r'(client_[a-z]+)_1\b', rf'\1_{c}', f) for f in base if f.strip()]
    if any(n.startswith('lb_') for n in names):
        return [f for f in open(f'{S}/SimpleLoadBalancer/4M/simpleloadbal2_4M_m4.ltl').read().split('\n') if f.strip()]
    # one server per module (the 4M split had both servers in one module): the 4M formulas over server_1,
    # renamed to this server, then extra server-local candidates
    s = names[0].split('_')[-1]
    base = [f for f in open(f'{S}/SimpleLoadBalancer/4M/simpleloadbal2_4M_m3.ltl').read().split('\n') if f.strip()]
    base = [f for f in base if '_2' not in f]
    base = [re.sub(r'(server_[a-z_]+?)_1\b', rf'\1_{s}', f) for f in base]
    I, P, W, N, A = (f'server_{x}_{s}' for x in ('idle', 'processed', 'waiting', 'notification', 'notification_ack'))
    extra = [f'({I} == 1) && ({P} == 0)', f'({W} == 0) W ({P} >= 1)', f'[]({P} <= 1)', f'[]({W} <= 1)',
             f'[]!(({P} >= 1) && ({W} >= 1))', f'[]({N} <= 1)', f'[]!(({I} >= 1) && ({N} >= 1))',
             f'({P} == 0) W ({I} == 0)',
             f'<>({P} >= 1)', f'<>[]({I} == 0)', f'[]({P} == 0)', f'[]({W} == 0)', f'[]<>({I} >= 1)',
             f'[]((({I} >= 1)) -> <>({P} >= 1))', f'({I} >= 1) U ({W} >= 1)', f'<>({N} >= 1)']
    return base + extra


def sm_pool(places):
    """SharedMemory: the 5M cfg1 set of every process in the module (5M has one process per module, its formulas
    were checked by both tools), then the generic per-place templates."""
    procs = sorted(int(p.split('_')[1]) for p, _ in places if p.startswith('Active_'))
    base = []
    for i in procs:
        base += [f for f in open(f'{S}/SharedMemory/5M/cfg1/sharedmemory5_5M_m{i}.ltl').read().split('\n') if f.strip()]
    return base + [f for f in robot_pool(places) if f not in base]


def robot_pool(places):
    """Generic templates over the module's places (no sums: only `place op number`)."""
    pool_t, pool_f = [], []          # interleaved: likely-true kinds, then likely-false kinds
    ps = [(q(p), m0) for p, m0 in places]
    for x, m0 in ps:
        pool_t += [f'({x} == {m0})', f'[]({x} <= {max(m0, 1)})', f'[]({x} <= 10)', f'[]({x} <= 11)']
        pool_f += [f'[]({x} == {m0})', f'<>[]({x} == {m0})', f'[]<>({x} >= 1)', f'[]({x} <= {max(m0 - 1, 0)})',
                   f'<>({x} >= {m0 + 1})', f'[]({x} >= 1)', f'<>[]({x} == 0)', f'[]((({x} >= 1)) -> <>({x} == 0))']
        if m0 >= 2:
            pool_t += [f'({x} >= {m0 - 1}) W ({x} <= {m0 - 2})']
            pool_f += [f'<>({x} == 0)', f'[]<>({x} == {m0})', f'({x} == {m0}) U ({x} <= {m0 - 1})']
        else:
            pool_t += [f'({x} == 0) W ({x} >= 1)']
            pool_f += [f'<>({x} >= 1)', f'[]<>({x} == 0)']
    for a, ma in ps:
        for b, mb in ps:
            if a == b:
                continue
            pool_t += [f'[](({a} >= 1) -> ({b} <= 10))', f'({a} == {ma}) W ({b} >= {mb + 1})',
                       f'[]!(({a} >= 11) && ({b} >= 1))', f'[](({a} >= 1) -> (({a} >= 1) W ({b} >= 1)))',
                       f'[](({a} >= 1) || ({b} >= 1))', f'[]!(({a} >= 1) && ({b} >= 1))']
            pool_f += [f'({a} == {ma}) U ({b} >= {mb + 1})', f'[](({a} >= 1) -> <>({b} >= 1))',
                       f'[]<>({a} >= 1) && []<>({b} >= 1)', f'<>(({a} >= 1) && ({b} >= 1))']
    # one-place modules: thresholds
    if len(ps) == 1:
        x, m0 = ps[0]
        for k in (1, 2, 5, 9, 10):
            pool_t += [f'[](({x} >= {k}) -> ({x} <= 11))', f'({x} <= {k}) W ({x} >= {k + 1})']
            pool_f += [f'[]({x} >= {k})', f'<>[]({x} >= {k})', f'[]<>({x} <= {k - 1})', f'<>({x} >= {k}) && []({x} <= {k})']
    out, seen = [], set()
    for i in range(max(len(pool_t), len(pool_f))):     # alternate the two lists so both verdicts come early
        for lst in (pool_t, pool_f):
            if i < len(lst) and lst[i] not in seen:
                seen.add(lst[i]); out.append(lst[i])
    return out[:60]                                   # enough for 10 + 10 agreed formulas


# ---------------------------------------------------------------- screening
def dss_verdicts(pn, ltl, work):
    subprocess.run([f'{EXP}/run_mc.sh', pn, ltl], cwd=work, env=dict(os.environ, BIN=BIN),
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log = max((f for f in os.listdir(work) if f.startswith('mc_')), key=lambda f: os.path.getmtime(f'{work}/{f}'))
    res, cur = {}, None
    for line in open(f'{work}/{log}'):
        m = re.match(r'^Property #(\d+)', line)
        if m:
            cur = int(m.group(1))
        m = re.match(r'^  Result *: *(\S+)', line)
        if m and cur is not None:
            res[cur] = m.group(1)
        m = re.match(r'^  Module *: *(\S+)', line)
        if m and cur is not None:
            res.setdefault(('mod', cur), m.group(1))
    return res


def lts_verdicts(pnml, props, work):
    subprocess.run([f'{EXP}/verif_all.sh', pnml, props, 'onthefly'], cwd=work,
                   env=dict(os.environ, PATH=f'{ROOT}/ltsmin/bin:' + os.environ['PATH'], VERIF_TIMEOUT='300'),
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    r = f'{work}/resultats/{os.path.basename(pnml)[:-5]}_{os.path.basename(props)}_onthefly/resume.txt'
    res = {}
    for line in open(r):
        m = re.match(r'^prop(\d+) ', line)
        if m:
            v = line.split('|')[5].strip()
            res[int(m.group(1))] = 'VIOLATED' if v.startswith('NOT') else ('VERIFIED' if v.startswith('VERIFIED') else 'ERROR')
    return res


def write_set(base, forms):
    with open(base + '.ltl', 'w') as f:
        f.write('\n'.join(forms) + '\n')
    os.makedirs(base + '_props', exist_ok=True)
    for n, form in enumerate(forms, 1):
        with open(f'{base}_props/prop{n}.ltl', 'w') as f:
            f.write(form + '\n')


def main():
    model, split = sys.argv[1], sys.argv[2]
    if model == 'philo5':
        D = f'{S}/Philo/philo5/{split}'; pn = f'{D}/cfg1/Philo5_{split}.pn'; pnml = f'{D}/cfg1/Philo5.pnml'; pool_of = philo_pool
    elif model == 'simpleloadbal2':
        D = f'{S}/SimpleLoadBalancer/{split}'; pn = f'{D}/cfg1/SimpleLoadBal2_{split}.pn'
        pnml = [f'{D}/cfg1/{f}' for f in os.listdir(f'{D}/cfg1') if f.endswith('.pnml') and '_idle' not in f][0]
        pool_of = slb_pool
    elif model == 'sharedmemory5':
        D = f'{S}/SharedMemory/{split}'; pn = f'{D}/cfg1/SharedMemory5_{split}.pn'; pnml = f'{D}/cfg1/SharedMemory5.pnml'
        pool_of = sm_pool
    elif model == 'robot5':
        R = f'{S}/Robot/Robot5'; D = f'{R}/state_{split}'; pn = f'{R}/Robot5_{split}.pn'; pnml = f'{R}/Robot5_3M.pnml'
        pool_of = robot_pool
    else:
        sys.exit(f'unknown model {model}')
    work = sys.argv[3] if len(sys.argv) > 3 else f'/tmp/claude-1000/s/993972733425/scratchpad/gsp_{model}_{split}'
    os.makedirs(work, exist_ok=True); os.makedirs(D, exist_ok=True)
    prefix = f'{model}_{split}'
    for j, places in enumerate(pn_modules(pn), 1):
        own = {p for p, _ in places}
        pool = pool_of(places)
        base = f'{work}/pool_m{j}'
        write_set(base, pool)
        dv = dss_verdicts(pn, base + '.ltl', work)
        lv = lts_verdicts(pnml, base + '_props', work)
        t, f, rejected = [], [], []
        for n, form in enumerate(pool, 1):
            atoms = set(re.findall(r'"?([A-Za-z_][A-Za-z0-9_]*)"?\s*(?:<=|>=|==|<|>)', form))
            d, l = dv.get(n - 1, 'NONE'), lv.get(n, 'NONE')      # DSS numbers properties and modules from 0
            if not atoms <= own or dv.get(('mod', n - 1)) != str(j - 1):
                rejected.append((form, f'foreign atom / DSS module {dv.get(("mod", n - 1))}')); continue
            if d != l or d not in ('VERIFIED', 'VIOLATED'):
                rejected.append((form, f'DSS {d} / LTSmin {l}')); continue
            (t if d == 'VERIFIED' else f).append(form)
        print(f'{prefix} m{j}: pool {len(pool)}, agreed {len(t)} verified + {len(f)} violated, rejected {len(rejected)}')
        for form, why in rejected:
            if not why.startswith(('DSS VERIFIED / LTSmin VERIFIED', 'DSS VIOLATED / LTSmin VIOLATED')):
                print(f'   rejected ({why}): {form}')
        if len(t) < 10 or len(f) < 10:
            print(f'   NOT ENOUGH formulas for m{j}: no set written'); continue
        write_set(f'{D}/{prefix}_m{j}', t[:10] + f[:10])


if __name__ == '__main__':
    main()
