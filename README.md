# DSS-Checker

Distributed State Space Builder is a distributed verification implementation based on modular Petri nets. It allows to build a distributed state space instead of the flat state space. Such a graph
consists of set of graphs where each one models the behaviours of one module with some global information. A property that concerns one module can be checked by only exploring the graph that is
associated with the module.

## Building

- `git clone --recursive https://github.com/chihebabid/DSS-Checker.git`

- `cd DSS-Checker ; mkdir build ; cd build`    

- `cmake ..`

  The build links jemalloc when it is installed (faster state space construction, slightly higher memory peak). Use `cmake -DUSE_JEMALLOC=OFF ..` to keep glibc's malloc.

- `cmake --build .`
 
## Usage

```
./distributedstatespace [OPTIONS]

Options:
`-h,--help                   Print this help message and exit`
--file Path:FILE REQUIRED   Petri net model file
--mc Path:FILE              LTL property file


Algorithm:
--algorithm TEXT            DSS building algorithm (default: DSS)
--reduction,--no-reduction  Reduce the metastates by bisimulation (default: enabled)
--fairness,--no-fairness    Model checking under fairness (default: disabled)


Print:
--dot-output                Save the output graph in a dot file
--svg-output                Render the output graph in an SVG file (requires Graphviz)
--txt-output                Save the DSS statistics in a text file (model.pn.txt)
--verbose                   List every place, transition and arc of the model while loading it
```

### Output

Once the DSS is built, and before any property is checked, its size is printed, per module and in total:

```
DSS statistics
  Module | Meta-states |       SCCs |  Sync arcs | Local arcs | Total states | Stored states | Local graphs
  -------+-------------+------------+------------+------------+--------------+---------------+-------------
       0 |          66 |         66 |        220 |        440 |          286 |           286 |           66
  ...
   Total |         637 |       2562 |       6379 |      20614 |         9580 |          1353 |          143
```

- *Total states*: markings summed over the meta-states (a marking in k meta-states counts k times).
- *Stored states*: markings actually kept in memory (once per distinct local graph).

Each property is then reported with its module, the size of the Büchi automaton of its negation, its result
(`VERIFIED`, `VIOLATED` or `SKIPPED`) and its verification time, followed by a summary.
### Reduction

By default, the metastates of each module are reduced by bisimulation: metastates with the
same markings whose synchronisation arcs (same fusion) lead to equivalent metastates are merged.

- During the construction, as soon as the metastates reachable from a metastate have been built (post-order of the
  depth-first search), it is merged with a metastate having the same markings and the same arcs (same fusions, same
  destinations): the merged metastate frees its arcs right away.
- Once the DSS is built, the coarsest equivalence is computed by partition refinement. It finds the merges that
  cannot be decided during the construction, in particular inside cycles of metastates.

Use `--no-reduction` to keep all the metastates.

### Fairness

The LTL\X properties are checked on the executions of the module of the formula (the transitions of the other
modules are not seen). By default (`--no-fairness`), every execution is considered: a module may wait forever
while the other modules loop, or synchronise forever without it. With `--fairness`, a module only stops forever
in a sync-closed SCC.

### Rendering the graph

`--dot-output` writes a dot file that can be rendered with Graphviz (`dot -Tsvg model.pn.dot -o model.svg`).
Graphviz cannot draw an arc from a metastate to itself, so a reflexive synchronisation arc is then
shown through a small label node next to the metastate.

`--svg-output` renders the graph directly in `model.pn.svg`, with these arcs drawn as loops from the
bottom-left to the bottom-right corner of the metastate. It needs Graphviz (`dot` and `neato`) in the `PATH`.

## Sample

In order to check the LTL property contained in file `Formulas/ERK1.ltl` on the Petri net model of file `Models/ERK1/ERK1.pn`, one should copy these files in the same localisation of the executable and execute the following command:

`./distributedstatespace --file ERK1.pn --mc ERK1.LTL`