# 2. Case setup

Once your grid, bathymetry and vertical grid are ready ({doc}`1_grids`), you create a
{py:class}`CrocoDash.case.Case`. The `Case` ties your domain to a CESM regional MOM6 case,
and the rest of the workflow runs through it:

1. `Case(...)` creates the CESM case and writes your grid files (this page).
2. {py:meth}`case.configure_forcings(...) <CrocoDash.case.Case.configure_forcings>` declares
   the forcings the case needs ({doc}`3a_configure_forcings`).
3. {py:meth}`case.process_forcings() <CrocoDash.case.Case.process_forcings>` generates the
   forcing files ({doc}`3b_process_forcings`).

The compset you choose decides which forcings step 2 asks for, and the last sections of
this page cover the coupled components: sea ice (CICE), biogeochemistry (MARBL) and waves
(WW3).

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

In a YAML config, the `case` section holds the `Case` arguments. The grid, bathymetry and
vertical grid come from the file's `grid`, `topo` and `vgrid` sections, and
`crocodash create --config case.yaml` runs this step together with both forcing steps (see
{ref}`cli-reference`). Overwriting an existing case is the `--override` flag of
`crocodash create`, not a YAML key. CrocoDash doesn't expand `~` in paths, so write
absolute ones.

`Case(...)`:

- checks the arguments, the compset and the grid name;
- writes the grid files into `<inputdir>/ocn/` (horizontal grid, bathymetry, vertical grid,
  SCRIP grid and ESMF mesh), plus a CICE grid in `<inputdir>/ice/` and the WW3 grid inputs in
  `<inputdir>/wav/` when the compset has those components;
- runs CESM's `create_newcase` and `case.setup` through
  [visualCaseGen](https://github.com/ESMCI/visualCaseGen), so the case directory is ready
  for `configure_forcings`;
- writes the grid settings to `user_nl_mom`, including the time steps `DT` and `DT_THERM`,
  which it picks from the grid spacing (see {doc}`compsets_and_inputs`);
- applies `job_queue`, `job_wallclock_time` and `ntasks_ocn`, if you gave them;
- prints the forcing configurations the compset requires (see
  {ref}`below <case-compset-requires>`).

If `Case(...)` fails, it removes the directories it created, so you can fix the problem and
run it again with the same paths.

On NCAR's GLADE file system, the CESM checkout and case directories usually live under
`/glade/u/home/$USER` or `/glade/work/$USER`, and input directories under
`/glade/work/$USER` or `/glade/derecho/scratch/$USER` (scratch is purged after a period
without use).

### Arguments

| Argument | Default | Meaning |
|---|---|---|
| `cesmroot` | required | Your CESM checkout. It must have the regional compsets: clone the `crocodash` branch of [CROCODILE-CESM/CESM](https://github.com/CROCODILE-CESM/CESM) ({ref}`installation`). |
| `caseroot` | required | The CESM case directory to create. It must not exist yet, unless `override=True`. |
| `inputdir` | required | Where CrocoDash writes grid and forcing files. It must not exist yet, unless `override=True`. It can't be the `caseroot` or inside it: put the two side by side. |
| `compset` | required | A compset alias such as `"CR_JRA"`, or a full long name. See [Choose a compset](#choose-a-compset). |
| `ocn_grid`, `ocn_topo`, `ocn_vgrid` | required | The `Grid`, `Topo` and `VGrid` from {doc}`1_grids`. The grid needs a `name`; CESM registers the grid under it. |
| `machine` | required | A CESM machine name, such as `"derecho"` or `"casper"`. |
| `project` | `None` | The project (account) code. Required on machines that charge jobs to a project, such as Derecho and Casper. |
| `atm_grid_name` | `"TL319"` | The data atmosphere grid. `TL319` fits the JRA compsets; other data atmospheres need their own (for example `"T62"` for `DATM%NYF`). |
| `rof_grid_name` | `None` | The runoff grid. Leave it out unless CrocoDash says the compset allows several; the error lists the valid ones. Only for compsets with a runoff model. |
| `ntasks_ocn` | `None` | MPI tasks for MOM6. Leave it out to let CrocoDash size the layout (next section). |
| `job_queue` | `None` | Batch queue for the run, one of the machine's queues. Ignored, with a warning, on machines without a batch system. |
| `job_wallclock_time` | `None` | Run wallclock limit, `"hh:mm:ss"`. |
| `ninst` | `1` | Number of model instances (ensemble members). |
| `override` | `False` | Delete an existing `caseroot`, `inputdir` and the case's build and run directory before creating the case. |

:::{warning}
`override=True` deletes the whole `inputdir`, including forcing files that
`process_forcings` already generated, which can take hours to make again. Give a
recreated case a fresh `inputdir`, or back up `<inputdir>/extract_forcings/raw_data/`
first. Copying those files into the new case's `extract_forcings/raw_data/` after
`configure_forcings` and before `process_forcings` skips the downloads, as long as the date
range is the same.
:::

### Processor layout

Unless you pass `ntasks_ocn`, CrocoDash sizes the processor (PE) layout from your domain:

1. It counts the ocean points in your bathymetry.
2. It allows about 170 ocean points per core (60 with MARBL, which costs more per point) and
   rounds up to whole nodes, using the machine's cores per node (`MAX_TASKS_PER_NODE`).
3. It asks CESM for the matching layout size: `S` for one node, `M` for two or three, `L`
   for four or more.

The task counts behind each size come from the PE layout file in your CESM checkout
(`components/mom/cime_config/config_pes.xml`). If CESM doesn't know the machine's node
size, the case keeps CESM's default layout.

With `ntasks_ocn`, CrocoDash skips this sizing, sets `NTASKS_OCN` and runs
`./case.setup --reset`; the other components keep CESM's default layout.

To see the layout, run `./pelayout` in the case directory. To change it, use `./xmlchange`
(for example `./xmlchange NTASKS_OCN=256`) and then `./case.setup --reset`, before the first
build: a layout change after building forces a full rebuild. For a small test domain, one
task is enough: `./xmlchange NTASKS=1,ROOTPE=0 && ./case.setup --reset`.

## Choose a compset

The compset sets which models run. Pass a regional alias or a full long name; aliases are
resolved against your CESM checkout. The regional aliases follow a pattern: `CR_` has data
sea ice, `GR_` has CICE, a `W` (`CWR_`, `GWR_`) adds WW3 waves, `1850MARBL` adds MARBL
biogeochemistry, and `_RYF` uses repeat-year (1990–91) JRA forcing. {ref}`explore-compsets`
lists every regional alias with its long name and the forcings it needs.

CrocoDash only supports compsets with MOM6, stub land (`SLND`) and stub land ice (`SGLC`).
Waves can be stub (`SWAV`) or WW3; data waves (`DWAV`) aren't supported.

(case-compset-requires)=
## What your compset requires

After `Case(...)` succeeds, it prints the forcing configurations the compset requires,
each with the arguments you must give `configure_forcings`. For a compset with MARBL and
GLOFAS runoff:

```text
The following additional configuration options are required to run and must be provided with any listed arguments in configure_forcings:
  - StreamYears: no arguments
  - BGC: no arguments
  - BGCIC: marbl_ic_filepath
  - BGCIronForcing: no arguments
  - conditions: boundaries, product_name, function_name, compset
  - Runoff: no arguments
```

Two entries appear for nearly every case:

- `conditions` (any MOM6 compset) makes the initial and boundary conditions. Its listed
  arguments all have defaults on `configure_forcings`, or come from the case, so you only
  owe it `date_range`.
- `StreamYears` (any `DATM%JRA` compset) lines up the data atmosphere's years with your
  `date_range`. It takes no arguments.

Compset components pull in configurators, not data products: any `DROF` compset requires
`Runoff`, with or without `%GLOFAS`. Optional forcings such as tides and chlorophyll are
never listed: they turn on when you pass their arguments (see {doc}`3a_configure_forcings`).

:::{note}
For a WW3 compset the list shows `WW3: boundaries`, but WW3 also needs
`ww3_obc_product_name` and `ww3_obc_function_name` (see {ref}`case-ww3`).
:::

You can run the same check on any compset long name without creating a case:

```python
from CrocoDash.forcing.base import ForcingConfigRegistry

def print_required(compset):
    print(compset)
    for config_class in ForcingConfigRegistry.find_required_configurators(compset):
        user_args = ForcingConfigRegistry.get_user_args(config_class)
        print(f"  Required: {config_class.name}  (needs: {user_args or 'no arguments'})")

print_required("1850_DATM%JRA-1p5-2023_SLND_DICE%SSMI_MOM6%REGIONAL%MARBL-BIO_DROF%GLOFAS_SGLC_SWAV")
```

Swap `DROF%GLOFAS` for the stub `SROF` and `Runoff` drops out of the list.

On a case, `case.compset_lname` holds the resolved long name:
`ForcingConfigRegistry.find_required_configurators(case.compset_lname)`.
`ForcingConfigRegistry.find_valid_configurators(compset)` lists every configurator the
compset allows, required or optional. {ref}`explore-compsets` shows the same information
for every alias, and {ref}`forcing-reference` describes each configurator's arguments.

`Case` also has four properties for scripts that branch on the compset:

| Property | True when the compset long name… |
|---|---|
| `case.cice_in_compset` | contains `CICE` |
| `case.runoff_in_compset` | does not contain `SROF` (data or active runoff) |
| `case.bgc_in_compset` | contains `%MARBL` |
| `case.ww3_in_compset` | contains `WW3` |

(case-cice)=
## Sea ice (CICE)

Use a compset with `CICE` in place of data or stub sea ice, such as `GR_JRA`. Everything
else (grid, bathymetry, vertical grid, ocean forcings) is the same as for an ocean-only case.

```python
case = Case(
    ...,  # the same arguments as above
    compset="GR_JRA",
)
```

`Case(...)` writes a CICE grid file to `<inputdir>/ice/` and sets CICE's dynamics substeps
(`ndtd` in `user_nl_cice`) from your smallest grid cell and the ice time step.
`configure_forcings` then sets up the `CICE` configurator: zero-gradient boundaries, and
CICE's own initial state (`ice_ic = 'default'`, which it builds from latitude and SST).
Restoring the ice at the open boundaries is optional; see {ref}`forcings-cice` and
{ref}`forcing-ref-cice`.

### Optional: Warm start from CICE restart files

After a first run, you can start a new run from that run's CICE restart file instead of
CICE's default initial state, for a more realistic sea ice state at the start. The restart
must come from a case on the same grid.

1. Find the restart file in the earlier case's short-term archive, under
   `rest/<date>/` (run `./xmlquery DOUT_S_ROOT` in that case's directory to get the archive
   path). CICE restart files are named `<case>.cice.r.<date>.nc`.
2. In the new case's `user_nl_cice`, add a line at the end of the file, outside the
   `! >>> CrocoDash configure_forcings` block:

   ```text
   ice_ic = '/path/to/archive/rest/0002-01-01-00000/mycase.cice.r.0002-01-01-00000.nc'
   ```

   CICE reads the last `ice_ic` in the file, and the next `configure_forcings` call keeps
   your line and leaves `ice_ic` out of its own block.

Only restart files (`.r.`) work as initial conditions; history files (`.h.`) don't. If you
turned on boundary restoring, `ice_ic` already names the file CrocoDash generated, which is
also what CICE restores toward, so replacing it changes the restoring target too.

(case-marbl)=
## Biogeochemistry (MARBL)

MARBL (the Marine Biogeochemistry Library) comes with CESM. To run it:

1. Use a compset with `MOM6%REGIONAL%MARBL-BIO`, such as `CR1850MARBL_JRA`.
2. Give `configure_forcings` a MARBL initial condition file as `marbl_ic_filepath`. On
   GLADE, a global January file is at
   `/glade/campaign/cesm/cesmdata/inputdata/ocn/mom/croc/crocogallerydata/bgc/ecosys_jan_IC_omip_latlon_1x1_180W_c231221.nc`.

```python
case = Case(
    ...,  # the same arguments as above
    compset="CR1850MARBL_JRA",
)
```

A MARBL compset requires the `BGC`, `BGCIC` and `BGCIronForcing` configurators; only
`BGCIC` needs an argument (`marbl_ic_filepath`). With a runoff compset (`DROF`) you can
add river nutrients by passing `global_river_nutrients_filepath`. Chlorophyll forcing is
not available with MARBL, which computes its own. MARBL also changes the
[processor layout](#processor-layout): CrocoDash allows fewer ocean points per core. See
{ref}`forcings-bgc` for the arguments and data sources.

(case-ww3)=
## Waves (WW3)

Use a compset with `WW3` in place of the stub `SWAV`: `CWR_JRA` (ocean and waves),
`GWR_JRA` (ocean, CICE and waves), or their MARBL variants. `CW_JRA` and `GW_JRA` are
global MOM6 compsets, not regional ones.

```python
case = Case(
    ...,  # the same arguments as above
    compset="CWR_JRA",
)
print("WW3 in compset:", case.ww3_in_compset)
```

WW3 runs on your ocean grid and land mask, so there is no wave grid to build. `Case(...)`
writes WW3's grid inputs to `<inputdir>/wav/` (`ww3_grid.inp`, plus `<grid name>_x.inp`,
`_y.inp`, `_bottom.inp` and `_mapsta.inp`, all from your `Topo`), which WW3's grid
preprocessor reads before the run. It also sets WW3's time steps (`dtmax`, `dtcfl`,
`dtcfli`, `dtmin` in `user_nl_ww3`) from your smallest grid cell and the wave coupling
interval.

`configure_forcings` needs the source of the wave spectra at the open boundaries:
`ww3_obc_product_name` with `ww3_obc_function_name`, for example `"CESM-WW3-JRA"` with
`"get_cesm_ww3_jra_spectra"` (spectra from a JRA-forced global WW3 run, on GLADE). Pass
`ww3_obc_product_name="none"` to run with calm boundaries. See {ref}`forcings-ww3` and
{ref}`forcing-ref-ww3`.

## Common errors

`Given caseroot ... already exists!`
: Pick a new path, or pass `override=True` (read the warning above first).

`ocn_grid name '...' is already registered in CESM's grid config.`
: A case with this grid name was deleted without `override=True`. Recreate it with
  `override=True`, or give the grid a new name.

`compset must be a valid CESM compset long name or alias.`
: The alias isn't in your CESM checkout. Check `cesmroot` points at the `crocodash` branch
  of CROCODILE-CESM/CESM.

`Based on the compset, the valid atmosphere grid name is ..., but got ...`
: Pass that grid as `atm_grid_name`.

`Runoff grid name (rof_grid_name) must be provided.`
: The compset allows several runoff grids. Pass one of the listed options as
  `rof_grid_name`.

`configure_forcings() was called on ..., but ... was created after it in this session`
: With several cases in one Python session, call `configure_forcings` on each case right
  after creating it.

## Next steps

- {doc}`3a_configure_forcings`: give the arguments your compset requires.
- {doc}`3b_process_forcings`: generate the forcing files.
- {doc}`compsets_and_inputs`: change MOM6 parameters with `user_nl_mom`.
