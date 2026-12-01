# Case setup

A {py:class}`CrocoDash.case.Case` turns your domain ({doc}`1_grids`) into a CESM regional
MOM6 case. Its forcings come next, in {doc}`3a_configure_forcings`.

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

- In YAML, the domain comes from the `grid`, `topo` and `vgrid` sections, and
  `crocodash create --config case.yaml` runs every step ({ref}`cli-reference`). Overwriting
  is the `--override` flag, not a YAML key.
- Write absolute paths: CrocoDash doesn't expand `~`.
- On GLADE, keep cases under `/glade/u/home/$USER` or `/glade/work/$USER`, and input
  directories under `/glade/work/$USER` or scratch (purged when unused).

`Case(...)` writes the grid files to `<inputdir>/ocn/` (plus `ice/` and `wav/`), creates the
CESM case through [visualCaseGen](https://github.com/ESMCI/visualCaseGen), writes grid
settings and time steps to `user_nl_mom` ({ref}`case-mom6-parameters`), and prints the
forcings the compset requires ({ref}`case-compset-requires`). If it fails, it removes what it
created, so you can rerun with the same paths.

### Arguments

| Argument | Default | Meaning |
|---|---|---|
| `cesmroot` | required | Your CESM checkout: the `crocodash` branch of [CROCODILE-CESM/CESM](https://github.com/CROCODILE-CESM/CESM) ({ref}`installation`). |
| `caseroot` | required | Case directory. Must not exist, unless `override=True`. |
| `inputdir` | required | Where grid and forcing files go. Must not exist, unless `override=True`. Not inside `caseroot`. |
| `compset` | required | An alias such as `"CR_JRA"`, or a long name ([Choose a compset](#choose-a-compset)). |
| `ocn_grid`, `ocn_topo`, `ocn_vgrid` | required | From {doc}`1_grids`. The grid's `name` is registered in CESM. |
| `machine` | required | A CESM machine, such as `"derecho"` or `"casper"`. |
| `project` | `None` | Project code. Required where jobs are charged, such as Derecho and Casper. |
| `atm_grid_name` | `"TL319"` | Data atmosphere grid. `TL319` fits JRA; `DATM%NYF` needs `"T62"`. |
| `rof_grid_name` | `None` | Runoff grid. Only when the error asks for one; it lists the options. |
| `ntasks_ocn` | `None` | MOM6 MPI tasks. Leave out to let CrocoDash size the layout. |
| `job_queue` | `None` | Batch queue. Ignored, with a warning, without a batch system. |
| `job_wallclock_time` | `None` | Wallclock limit, `"hh:mm:ss"`. |
| `ninst` | `1` | Number of model instances (ensemble members). |
| `override` | `False` | Delete an existing `caseroot`, `inputdir` and build/run directory first. |

:::{warning}
`override=True` deletes the whole `inputdir`, including forcing files that can take hours to
remake. Use a fresh `inputdir`, or back up `<inputdir>/extract_forcings/raw_data/` and copy it
into the new case before `process_forcings` (same date range) to skip the downloads.
:::

### Processor layout

Without `ntasks_ocn`, CrocoDash sizes the layout from your domain: about 170 ocean points per
core (60 with MARBL), rounded up to whole nodes, then CESM's `S` (1 node), `M` (2–3) or `L`
(4+) layout. With `ntasks_ocn`, it sets only `NTASKS_OCN`.

- See it: `./pelayout` in the case directory.
- Change it before the first build (after, it forces a full rebuild):
  `./xmlchange NTASKS_OCN=256 && ./case.setup --reset`.
- Small test domain: `./xmlchange NTASKS=1,ROOTPE=0 && ./case.setup --reset`.

## Choose a compset

Pass a regional alias or a full long name; {ref}`explore-compsets` lists every alias and the
forcings it needs. The aliases follow a pattern:

| Part | Adds |
|---|---|
| `CR_` / `GR_` | data sea ice / CICE |
| `W` (`CWR_`, `GWR_`) | WW3 waves |
| `1850MARBL` | MARBL biogeochemistry |
| `_GLOFAS` | GLOFAS data runoff (plain `_JRA` has none) |
| `_RYF` | repeat-year (1990–91) JRA |

CrocoDash supports compsets with MOM6, stub land (`SLND`) and stub land ice (`SGLC`); waves
must be `SWAV` or WW3, not `DWAV`.

(case-compset-requires)=
## What your compset requires

`Case(...)` prints the required forcings and the arguments each needs. For
`CR1850MARBL_JRA_GLOFAS`:

```text
The following additional configuration options are required to run and must be provided with any listed arguments in configure_forcings:
  - StreamYears: no arguments
  - BGC: no arguments
  - BGCIC: marbl_ic_filepath
  - BGCIronForcing: no arguments
  - conditions: boundaries, product_name, function_name, compset
  - Runoff: no arguments
```

- `conditions` (every case): its arguments have defaults, so you only owe it `date_range`.
- Optional forcings such as tides are never listed; they turn on when you pass their arguments.
- WW3 lists only `boundaries`, but also needs `ww3_obc_product_name` ({ref}`case-ww3`).

(case-cice)=
## Sea ice (CICE)

Use a compset with `CICE`, such as `GR_JRA`.

```python
case = Case(..., compset="GR_JRA")  # other arguments as above
```

`Case(...)` writes a CICE grid to `<inputdir>/ice/` and sets the substeps `ndtd` in
`user_nl_cice`. CICE starts from its default state; boundary restoring is optional
({ref}`forcings-cice`).

### Optional: Warm start from CICE restart files

Start from an earlier run's CICE restart file (same grid) instead of the default state:

1. Find `<case>.cice.r.<date>.nc` under `rest/<date>/` in that case's archive
   (`./xmlquery DOUT_S_ROOT`).
2. Add a line at the end of the new case's `user_nl_cice`, outside the
   `! >>> CrocoDash configure_forcings` block:

   ```text
   ice_ic = '/path/to/archive/rest/0002-01-01-00000/mycase.cice.r.0002-01-01-00000.nc'
   ```

   CICE reads the last `ice_ic`, and `configure_forcings` keeps your line.

- Only restart files (`.r.`) work, not history files (`.h.`).
- With boundary restoring on, `ice_ic` is also the restoring target; replacing it changes both.

(case-marbl)=
## Biogeochemistry (MARBL)

Use a compset with `MOM6%REGIONAL%MARBL-BIO`, such as `CR1850MARBL_JRA`.

```python
case = Case(..., compset="CR1850MARBL_JRA")  # other arguments as above
```

- `configure_forcings` then needs `marbl_ic_filepath` and an ocean product with MARBL
  tracers ({ref}`forcings-bgc`).
- MARBL lowers the points per core in the [processor layout](#processor-layout).

(case-ww3)=
## Waves (WW3)

Use a compset with `WW3`, such as `CWR_JRA` or `GWR_JRA` (with CICE). `CW_JRA` and `GW_JRA`
are global, not regional.

```python
case = Case(..., compset="CWR_JRA")  # other arguments as above
```

WW3 runs on your ocean grid and land mask: `Case(...)` writes its grid inputs to
`<inputdir>/wav/` and its time steps to `user_nl_ww3`. `configure_forcings` needs
`ww3_obc_product_name`, or `"none"` for calm boundaries ({ref}`forcings-ww3`).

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

## Common errors

`Given caseroot ... already exists!`
: Pick a new path, or pass `override=True` (read the warning above first).

`ocn_grid name '...' is already registered in CESM's grid config.`
: A case with this grid name was deleted without `override=True`. Recreate it with
  `override=True`, or rename the grid.

`compset must be a valid CESM compset long name or alias.`
: Point `cesmroot` at the `crocodash` branch of CROCODILE-CESM/CESM.

`Based on the compset, the valid atmosphere grid name is ..., but got ...`
: Pass that grid as `atm_grid_name`.

`Runoff grid name (rof_grid_name) must be provided.`
: Pass one of the listed grids as `rof_grid_name`.

`configure_forcings() was called on ..., but ... was created after it in this session`
: With several cases in one session, call `configure_forcings` on each right after creating it.

More, including errors from running the model: the
[common regional MOM6 errors](https://bb.cgd.ucar.edu/cesm/threads/common-regional-mom6-errors.12345/) thread,
or ask in the [CESM Regional Configurations forum](https://bb.cgd.ucar.edu/cesm/forums/cesm-regional-configurations.170/).
