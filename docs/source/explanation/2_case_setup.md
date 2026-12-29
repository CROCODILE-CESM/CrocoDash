# 2. Case Setup (`Case` object)

Once you have your grids ready, the next step is creating a `Case` object. The
`Case` is CrocoDash's main orchestration object: it wraps a CESM regional MOM6
case, ties your grid definition into CESM's machinery, and gives you the three
verbs that drive the rest of the workflow:

1. **Instantiate** `Case(...)` — sets up the case directory and registers your grid with CESM
2. **`case.configure_forcings(...)`** — declares which forcings your case needs (Step 3a)
3. **`case.process_forcings(...)`** — generates the forcing files (Step 3b)

This page covers step 2. Steps 3a and 3b have their own pages.

## Minimal example

```python
import CrocoDash as cd

case = cd.Case(
    cesmroot="/path/to/CESM",
    caseroot="/path/to/your/case",
    inputdir="/path/to/your/inputdata",
    compset="CR_JRA",
    ocn_grid=grid,
    ocn_topo=topo,
    ocn_vgrid=vgrid,
    machine="derecho",
    project="UCSG0000",
)
```

That one call:

- Initialises VisualCaseGen and the CESM CIME interface
- Validates your compset, grid, bathymetry, and vertical grid against the
  regional-MOM6 constraints
- Creates the case directory via `create_newcase`
- Writes your grid/topo/vgrid files to `inputdir`
- Applies queue/wallclock/task-count `xmlchange` settings
- Prints a summary of any **required** forcing configurations you still owe
  (these become your arguments to `configure_forcings` in step 3a)

:::{admonition} Picking a compset
:class: tip
Not sure which `compset=` to pass? See the
**[regional compsets table in Regional Compsets](../reference/compsets.md#available-compset-aliases)**
for the aliases CrocoDash ships with (`CR_JRA`, `CR1850MARBL_JRA_GLOFAS`, `GR_JRA`, …)
and which model components each activates.
:::

For every argument, see [Case Arguments](../reference/case_arguments.md).

## What `Case.__init__` does, in order

```{mermaid}
flowchart TD
    A["Case(...)"] --> B["Initialize VisualCaseGen + CIME"]
    B --> C["Resolve compset alias → longname"]
    C --> D["Validate arguments<br/>(Case.init_args_check)"]
    D --> E["Configure VCG variables<br/>(compset, grid, launch)"]
    E --> F["Write grid input files<br/>(hgrid, topo, vgrid, mesh)"]
    F --> G["create_newcase"]
    G --> H["Apply ntasks / queue / wallclock<br/>via xmlchange"]
    H --> I["Report required<br/>forcing configurators"]
```

You don't need to call any of these individually — instantiating `Case` runs the
whole sequence.

## Reading the "required configurators" message

After `Case(...)` succeeds, you'll see something like this for a compset with
MARBL BGC and GLOFAS runoff (e.g. `CR1850MARBL_JRA_GLOFAS`):

```
The following additional configuration options are required to run and must be
provided with any listed arguments in configure_forcings:
  - DATM: no arguments
  - BGC: no arguments
  - BGCIC: marbl_ic_filepath
  - BGCIronForcing: no arguments
  - conditions: boundaries, product_name, function_name, compset
  - Runoff: no arguments
```

Each line is one configurator class plus the keyword arguments you'll need to
pass to `case.configure_forcings(...)` in the next step. Only arguments with no
default are listed, and arguments starting with `case_` are filled in
automatically and never appear here.

Two configurators show up for essentially every case, so don't be surprised by
them:

- **`conditions`** is required by any compset containing `MOM6` — it drives the
  initial and boundary condition extraction. Its arguments all have sensible
  defaults on `configure_forcings` itself, so in practice you only owe it
  `date_range`.
- **`DATM`** is required by any interannual JRA or CORE2 IAF DATM compset, and
  takes no arguments. It sets `DATM_YR_*` so the run reads its own years of
  forcing; `Runoff` does the same for a JRA or GLOFAS DROF.

Configurators like `tides` aren't tied to any compset component, so they're
never "required" — they're optional and you add them whenever you want tidal
forcing. See [Configure Forcings](3a_configure_forcings.md) for the full story.

You can reproduce this list at any time:

```python
from CrocoDash.forcing.base import ForcingConfigRegistry
required = ForcingConfigRegistry.find_required_configurators(case.compset_lname)
```

## Input Parameters

### Generated Files

When you run case preview (or setup), CESM generates several MOM6 configuration files:

- **`MOM_input`** - Main namelist controlling MOM6 parameters
- **`diag_table`** - Diagnostic output configuration

These files are initially placed in the case's `CaseDocs` directory for reference.

### How Defaults Are Generated

1. **MOM_interface** - CESM's bridge component for MOM6
   - Located in: `components/mom` in CESM sandboxes
   - Generates default files based on grid and component settings
   - Files generated via `preview_namelists()` which calls MOM_interface to validate and generate files

2. **Default Recommendations** - CrocoDash (and the %REGIONAL compset) provides tested defaults
   - Grid-aware settings (domain size, resolution)
   - Physics settings appropriate for regional domains
   - Diagnostic settings for common use cases

## Next steps

- **[3a. Configure Forcings](3a_configure_forcings.md)** — declare the data your case needs
- **[3b. Process Forcings](3b_process_forcings.md)** — generate the forcing files
- **[Regional Compsets](../reference/compsets.md)** — reference for compset aliases
- **[Input Parameters](../how_to/input_parameters.md)** — changing MOM6 parameters

## See also

- [Submodule API Usage](../for_developers/submodule_api_usage.md) — exactly which VisualCaseGen/regional-mom6 entry points `Case` calls
