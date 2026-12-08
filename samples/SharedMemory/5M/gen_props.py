#!/usr/bin/env python3
"""Property sets for the SharedMemory5 5M split (module j = processor j, Ext_Bus in module 1).

For every cfg k (k tokens in each Active_i) and module j, writes cfg<k>/sharedmemory5_5M_m<j>.ltl
(10 formulas true on cfg k, then 10 false) and cfg<k>/sharedmemory5_5M_m<j>_props/prop<n>.ltl.
The templates are the 4M_local ones: the cfg1 set for k = 1, the set parameterized by k for k >= 2.
Module 1 swaps one true and one false formula for formulas over Ext_Bus.

Usage: gen_props.py [k ...]   (default: 1 2 3 4 5)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
N = 5


def templates(k):
    if k == 1:
        true = ['[](A <= 1)', '[]!((A >= 1) && (O >= 1))', '[]!((Q >= 1) && (A >= 1))',
                '[]((O >= 1) -> (Q == 0))', '[]((E1 >= 1) -> (A == 0))', '[]((EL >= 1) -> (O == 0))',
                '(O == 0) W (A == 0)', '(E1 == 0) W (Q >= 1)', '[]((O >= 1) -> ((O >= 1) W (A >= 1)))', 'ANY']
        false = ['[](A >= 1)', '[](M >= 1)', '[](Q == 0)', '[]<>(O >= 1)', '<>[](A >= 1)', '<>(E1 >= 1)',
                 '[]((Q >= 1) -> <>(E1 >= 1))', '[]((A >= 1) -> (M >= 1))', '(Q == 0) U (O >= 1)',
                 '[]((O >= 1) -> (M == 0))']
        bus_true = 5          # [](EL -> O == 0)  ->  bus formula
    else:
        true = [f'[](A <= {k})', f'[]((A >= {k}) -> (O == 0))', f'[]((E1 >= 1) -> (A <= {k-1}))',
                f'(O == 0) W (A <= {k-1})', f'[]((Q >= {k}) -> (A == 0))', '(E1 == 0) W (Q >= 1)',
                '[]((O >= 1) -> ((O >= 1) W (A >= 1)))', '[]((E1 >= 1) -> (EL == 0))', f'[](O <= {k})', 'ANY']
        false = ['[](A >= 1)', '[]<>(O >= 1)', '<>(E1 >= 1)', '[]((Q >= 1) -> <>(E1 >= 1))', '(Q == 0) U (O >= 1)',
                 f'[](A <= {k-1})', '[]!((A >= 1) && (O >= 1))', '[](M >= 1)', '[]((A >= 1) -> <>(O >= 1))',
                 '<>[](A >= 1)']
        bus_true = 7          # [](E1 -> EL == 0)  ->  bus formula
    return true, false, bus_true


def instantiate(f, p):
    others = [q for q in range(1, N + 1) if q != p]
    if f == 'ANY':
        atoms = [f'Active_{p}', f'OwnMemAcc_{p}', f'Queue_{p}'] + [f'Ext_Mem_Acc_{p}_{q}' for q in others]
        return '[](' + ' || '.join(f'({a} >= 1)' for a in atoms) + ')'
    rep = [('E1', f'Ext_Mem_Acc_{p}_{others[0]}'), ('EL', f'Ext_Mem_Acc_{p}_{others[-1]}'),
           ('A ', f'Active_{p} '), ('O ', f'OwnMemAcc_{p} '), ('Q ', f'Queue_{p} '), ('M ', f'Memory_{p} ')]
    for a, b in rep:
        f = f.replace(a, b)
    return f


def module_set(k, j):
    true, false, bus_true = templates(k)
    true = [instantiate(f, j) for f in true]
    false = [instantiate(f, j) for f in false]
    if j == 1:
        true[bus_true] = f'[]((Ext_Mem_Acc_1_2 >= 1) -> (Ext_Bus == 0))'
        false[false.index('[](Memory_1 >= 1)')] = '[](Ext_Bus >= 1)'
    return true + false


def main():
    for k in [int(x) for x in sys.argv[1:]] or range(1, 6):
        d = os.path.join(HERE, f'cfg{k}')
        for j in range(1, N + 1):
            forms = module_set(k, j)
            base = os.path.join(d, f'sharedmemory5_5M_m{j}')
            with open(base + '.ltl', 'w') as f:
                f.write('\n'.join(forms) + '\n')
            os.makedirs(base + '_props', exist_ok=True)
            for n, form in enumerate(forms, 1):
                with open(os.path.join(base + '_props', f'prop{n}.ltl'), 'w') as f:
                    f.write(form + '\n')


if __name__ == '__main__':
    main()
