# Create a case

A {py:class}`CrocoDash.case.Case` turns your domain ({doc}`domain`) into a CESM regional
MOM6 case. Its forcings come next, in {doc}`forcings`.

(case-standalone)=
## Create a case

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
from pathlib import Path
from CrocoDash.case import Case

casename = "panama"

case = Case(
    cesmroot="/path/to/CESM",
    caseroot=Path("/path/to/croc_cases") / casename,
    inputdir=Path("/path/to/croc_input") / casename,
    compset="CR_JRA",
    ocn_grid=grid,
    ocn_topo=topo,
    ocn_vgrid=vgrid,
    machine="derecho",
    project="ABCD0001",  # your project code
)
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
# The case section of a `crocodash create` config file
case:
  cesmroot: /path/to/CESM
  caseroot: /path/to/croc_cases/panama
  inputdir: /path/to/croc_input/panama
  compset: CR_JRA
  machine: derecho
  project: ABCD0001   # your project code
```
:::
::::

- Every argument is described on {py:class}`CrocoDash.case.Case`.
- In YAML, the domain comes from the `grid`, `topo` and `vgrid` sections, and
  `crocodash create --config case.yaml` runs every step ({ref}`cli-reference`). Overwriting
  is the `--override` flag, not a YAML key.
- Write absolute paths: CrocoDash doesn't expand `~`.
- On GLADE, keep cases under `/glade/u/home/$USER` or `/glade/work/$USER`, and input
  directories under `/glade/work/$USER` or scratch (purged when unused).

`Case(...)` writes the grid files to `<inputdir>/ocn/` (plus `ice/` and `wav/`), creates and
sets up the CESM case through [visualCaseGen](https://github.com/ESMCI/visualCaseGen), writes
grid settings and time steps to `user_nl_mom`, and prints the forcings the compset requires
({ref}`case-compset-requires`). If it fails, it removes what it created, so you can rerun with
the same paths; common errors are in {ref}`troubleshoot`.

:::{warning}
`override=True` deletes an existing `caseroot` and the whole `inputdir`, generated forcing
included, which can take hours to remake. On such a case, every `configure_forcings` call also
deletes `<inputdir>/extract_forcings`, downloaded data included. Use a fresh `inputdir`, or back
up `<inputdir>/extract_forcings/raw_data/` and copy it into the new case before
`process_forcings` (same date range) to skip the downloads.
:::

(processor-layout)=
### Processor layout

Without `ntasks_ocn`, CrocoDash sizes the layout from your domain: about 170 ocean points per
core (60 with MARBL), rounded up to whole nodes, then CESM's `S` (1 node), `M` (2–3) or `L`
(4+) layout. With `ntasks_ocn`, it sets only `NTASKS_OCN`.

- See it: `./pelayout` in the case directory.
- Change it before the first build (after, it forces a full rebuild):
  `./xmlchange NTASKS_OCN=256 && ./case.setup --reset`.
- Small test domain: `./xmlchange NTASKS=1,ROOTPE=0 && ./case.setup --reset`.

## Pick a compset

Pick a compset with the picker on {ref}`Set up your own domain <own-domain>`. How compset
names work is in {ref}`explanation-compsets`; CESM's named regional compsets are in
{ref}`compset-reference`. Sea ice, waves and biogeochemistry: {doc}`components`.

(case-mom6-parameters)=
## MOM6 parameters

CESM writes MOM6's `MOM_input` and `diag_table` with defaults for your grid and compset.
Change a parameter by adding its line to the case's `user_nl_mom`; no rebuild is needed.

```text
ENERGYSAVEDAYS = 1.0

KPP%
N_SMOOTH = 3
%KPP
```

- A module's parameters go inside its block, like `KPP%` … `%KPP` above.
- List each parameter once: a duplicate stops MOM_interface with an error. To change a value
  CrocoDash wrote, such as `DT`, edit its line.
- Keep your lines outside the `! >>> CrocoDash configure_forcings` blocks, which each
  `configure_forcings` call rewrites. To override a line in a block, move it out; CrocoDash
  then leaves it out.
- Change tide, MARBL or runoff settings through `configure_forcings` arguments instead.
- Check the result with `./preview_namelists`, in `CaseDocs/MOM_input` (whose comments say
  what each parameter does, as does the [MOM6 documentation](https://mom6.readthedocs.io/)).

### Time step

`DT` is the dynamics time step and `DT_THERM` the thermodynamics and tracer time step, in
seconds. `Case(...)` sets `DT` to about 7200 s per degree of grid spacing (600 s at 1/12°)
and `DT_THERM` to a multiple of it, both dividing 1800 s. Edit both lines:

```text
DT = 300.0
DT_THERM = 1200.0
```

`DT_THERM` should be a multiple of `DT` and no longer than the coupling interval. MOM6
shortens `DT` if needed to divide the coupling interval.

### Replace a whole file

To control a whole file, such as `diag_table`, run `./preview_namelists`, copy it from
`CaseDocs/` to `SourceMods/src.mom/` and edit the copy. `user_nl_mom` still applies on top of
a copied `MOM_input`, but a copy misses later changes to the defaults. Don't add a
`MOM_override` there: MOM_interface refuses it alongside `user_nl_mom` changes, and CrocoDash
always writes some.

Reference: {ref}`Python API <api-reference>` · {ref}`crocodash command <cli-reference>` · Background: {ref}`how CrocoDash works <explanation>`
