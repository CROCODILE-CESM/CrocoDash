# Architecture

This page explains how CrocoDash is wired together so you can understand,
modify, or extend it. For the day-to-day user workflow see the
[Advanced](../for_users/index.md) pages.

## The four-step workflow maps onto four modules

| Workflow step | CrocoDash module(s) | Primary external dependency |
|---|---|---|
| 1. Grids (hgrid / topo / vgrid) | `grid`, `topo`, `vgrid`, `topo_editor` | [mom6_forge](https://github.com/NCAR/mom6_forge) |
| 2. Case setup | `case` | [VisualCaseGen](https://github.com/ESMCI/VisualCaseGen) + CESM CIME |
| 3a. Configure forcings | `forcing` (configurator classes) | (internal) |
| 3b. Process forcings | `forcing` (`driver.py` + `process_*` methods) | [regional-mom6](https://github.com/CROCODILE-CESM/regional-mom6), `mom6_forge` |

Supporting modules you'll touch when extending CrocoDash:

- **`raw_data_access`** — unified registry-based interface to data sources
  (GLORYS, TPXO, GEBCO, GLOFAS, …).
- **`logging`** — consistent logging setup used across the package.

## Key design patterns

### Two registries

Two pieces of CrocoDash are **registry-based** so users and contributors can
extend them without touching core code:

- **`ForcingConfigRegistry`** (`forcing.base`) — each forcing
  configuration (Tides, BGC, Rivers, …) is a `BaseConfigurator` subclass that
  auto-registers via the `@register` decorator. The registry knows which
  configurators are required, valid, or forbidden for a given compset.
- **`ProductRegistry`** (`raw_data_access`) — each data source is a
  `ForcingProduct` subclass whose `@accessmethod` functions are discovered and
  validated at import time.

See the "Add a new …" guides for the mechanics:

- [Adding a forcing configuration](adding_forcing_configurations.md)
- [Adding a data source](adding_data_access.md)

### Configure vs. process: why they're separate

Step 3a (`case.configure_forcings`) and 3b (`case.process_forcings`) are
decoupled on purpose. Configuration is lightweight — it validates arguments,
applies `xmlchange`/`user_nl_*` edits, and writes a JSON manifest. Processing
downloads large datasets, regrids, and writes netCDF. In practice these happen
on different machines (or at least different wall-clock budgets).

The extraction step is also **runnable without Python**: after
`configure_forcings`, the case's `inputdir/extract_forcings/` holds
`config.json` (plus the `raw_data/` and `regridded_data/` caches once you've run
once). The processing *code* stays in the installed CrocoDash package — nothing
is copied per-case — and you drive it with the `crocodash process` CLI entry
point, from a batch script or any shell. This makes HPC submission
straightforward.

### Re-exports from mom6_forge

CrocoDash deliberately re-exports mom6_forge's `Grid`, `Topo`, `VGrid`,
`GridCreator`, `TopoEditor`, `VGridCreator` with no modification:

```python
# CrocoDash/grid.py
from mom6_forge.grid import *
```

The only "wrapper" work happens when CrocoDash needs a mom6_forge object in a
CESM context (grid file naming, case registration). Everything else routes
straight through.

### Validation lives in `configure_forcings`

Forcing compatibility rules live with the configurators, not scattered through
the workflow. Examples enforced there:

- Chlorophyll is forbidden when BGC is in the compset — MARBL computes its own
  (`ChlConfigurator.forbidden_compsets = ["MARBL"]`)
- River nutrients require both runoff and BGC in the compset
- BGC configurators require `MARBL` in the compset longname

When you add a new configurator, declare its compatibility via
`required_for_compsets`, `allowed_compsets`, and `forbidden_compsets` — don't
write ad-hoc `if/else` in `case.py`.

## Data flow

```text
Case(grid, topo, vgrid, compset, ...)
          │
          ▼
  _configure_case (VisualCaseGen / CIME)
          │
          ▼
  _create_grid_input_files    ──►  inputdir/ocn grid files
          │                   ──►  inputdir/ice CICE grid        (CICE compsets)
          │                   ──►  inputdir/wav WW3 grid inputs  (WW3 compsets)
          ▼
  _create_newcase             ──►  caseroot/ CESM case
          │                   ──►  user_nl_cice ndtd, user_nl_ww3 time steps
          ▼
  _write_state                ──►  caseroot/_crocodash_state.json
          │
          ▼
  configure_forcings(...)
          │
          ▼
  ForcingConfigRegistry        ──►  xmlchange + user_nl_* edits
                               ──►  inputdir/extract_forcings/config.json
          │
          ▼
  process_forcings(...)
          │
          ▼
  forcing/driver.py::run_workflow
     │  (dispatches via each configurator's process_components)
     ├─► GET     obc.py / ic.py          (raw_data_access)
     ├─► REGRID  mom6.py                 (regional-mom6 Segment)
     ├─► MERGE   obc.py
     ├─► tides.py / bgc.py / runoff.py / chl.py
     ├─► cice.py                 (CICE restoring file)
     ├─► ww3.py                  (GET / REGRID / MERGE via obc.py)
          │
          ▼
                               ──►  inputdir/ocn, ice, wav, mapping
```

The processing half is described in {ref}`architecture-process-pipeline` below.

(architecture-process-pipeline)=
## Forcing processing pipeline

`case.process_forcings()` and `crocodash process` both end in
`forcing/driver.py::run_workflow(config_path, preview=False, **flags)`:

1. `_load` reads `config.json` (through `read_config`) and, from the `caseroot` it records,
   the case state file, for the `inputdir` and the grid, bathymetry and vertical grid paths.
   `_build_context` puts those into a `WorkflowContext`, together with the cache directories
   (`extract_forcings/raw_data`, `extract_forcings/regridded_data`) and the output directory
   (`<inputdir>/ocn`).
2. `ForcingConfigRegistry.resolve_process_targets(config)` deserializes every configurator
   in `config.json` and maps each flag in its `process_components` to
   `(configurator, method name)`.
3. A configurator that needs another's output declares it in `depends_on_outputs`
   (`BGCRiverNutrients` needs `Runoff`'s mapping file). Requesting a flag also requests the
   flags it depends on, transitively, and `graphlib.TopologicalSorter` orders the requested
   flags; a cycle raises `RuntimeError`.
4. Each method runs with the `WorkflowContext`. A `DownloadScriptWritten` from one
   component is collected and the others still run, so a single script fetches everything;
   the driver raises it at the end. It also prints the time each component took.

The flags come from the configurators, so there is no hand-kept list:

| Flag | Configurator | Method | Module |
|---|---|---|---|
| `ic` | `ConditionsConfigurator` | `process_ic` | `forcing/mom6.py` (engine in `forcing/ic.py`) |
| `bc` | `ConditionsConfigurator` | `process_bc` | `forcing/mom6.py` (engine in `forcing/obc.py`) |
| `tides` | `TidesConfigurator` | `process` | `forcing/tides.py` |
| `chl` | `ChlConfigurator` | `process` | `forcing/chl.py` |
| `runoff` | `RunoffConfigurator` | `process` | `forcing/runoff.py` |
| `bgcic` | `BGCICConfigurator` | `process` | `forcing/bgc.py` |
| `bgcironforcing` | `BGCIronForcingConfigurator` | `process` | `forcing/bgc.py` |
| `bgcrivernutrients` | `BGCRiverNutrientsConfigurator` | `process` | `forcing/bgc.py` |
| `cice` | `CICEConfigurator` | `process` | `forcing/cice.py` |
| `ww3` | `WW3Configurator` | `process` | `forcing/ww3.py` (engine in `forcing/obc.py`) |

`cli.py` adds one `--<flag>` per entry of `ForcingConfigRegistry.all_process_flags()`, and
`driver.py::resolve_components` combines `--all`, the flags and `--skip` with
`ForcingConfigRegistry.available_process_flags(config)`. `Case.process_forcings(**kwargs)`
turns `process_<flag>=False` into the same flags and rejects names the case's
configurators don't declare. The CLI takes `preview` from `config.json`'s
`conditions.outputs.preview`; only `process_ic` and `process_bc` act on it.

### GET, REGRID, MERGE

The boundary conditions go through `forcing/obc.py`, a model-agnostic engine that the
callers give a `regrid_chunk_fn`:

```text
config.json + _crocodash_state.json
    ↓
ForcingConfigRegistry.resolve_process_targets()
    ↓  {flag: (configurator, method)}
GET     download raw data in get_step_days chunks       → extract_forcings/raw_data/
    ↓
REGRID  regrid in regrid_step_days chunks               → extract_forcings/regridded_data/
    ↓       (mom6.py: regional-mom6 Segment; ww3.py: its own spectra regrid)
MERGE   concatenate the chunks per boundary             → <inputdir>/ocn/forcing_obc_segment_NNN.nc
```

- `bc` uses it with `mom6.py::_regrid_obc_chunk`, then splits MARBL tracers into per-tracer
  files. `get_step_days` (7) and `regrid_step_days` (30) are written to `config.json` by
  `ConditionsConfigurator.configure`.
- `ww3` uses it with its own staging directories under `extract_forcings/ww3/`, then writes
  one spectrum file per boundary station, `spec.list` and `ww3_bounc.nml` into
  `<inputdir>/wav`.
- `ic` uses `forcing/ic.py`: one GET for the start date, then regrid and land fill.
- `cice` doesn't use the engine: it regrids one static snapshot onto the domain plus a
  one-cell halo, into `<inputdir>/ice/cice_forcing.nc`.
- The other components each make their files in one call.

Every GET, REGRID and MERGE step skips outputs that already exist, so a failed run resumes.
Nothing in the file names ties them to a configuration, so on a new `configure_forcings`
call each configurator's `stale_outputs` returns the files made for a different
configuration, and `Case.configure_forcings` deletes them.

GET and REGRID run chunks in a `ProcessPoolExecutor` when there are several.
`obc.py::available_cpus` picks the worker count: `CROCODASH_MAX_WORKERS` if set; otherwise
the CPU affinity count inside a PBS job (`PBS_JOBID` set), and at most
`LOGIN_NODE_MAX_WORKERS` (4) outside one.

### Calling the driver directly

```python
from CrocoDash.forcing.driver import run_workflow

run_workflow(
    config_path="/path/to/croc_input/mycase/extract_forcings/config.json",
    ic=True,
    bc=True,
    tides=True,
)
```

Flags for components that aren't in `config.json` are ignored.

### What the work is delegated to

| Task | Tool | Module |
|---|---|---|
| OBC chunking and merge | CrocoDash | `forcing/obc.py` |
| IC chunking | CrocoDash | `forcing/ic.py` |
| OBC and IC regridding | [regional-mom6](https://github.com/CROCODILE-CESM/regional-mom6) | `forcing/mom6.py` |
| IC land fill | [mom6_forge](https://github.com/NCAR/mom6_forge) | `forcing/mom6.py` |
| Tides | [regional-mom6](https://github.com/CROCODILE-CESM/regional-mom6) | `forcing/tides.py` |
| Chlorophyll | [regional-mom6](https://github.com/CROCODILE-CESM/regional-mom6) | `forcing/chl.py` |
| Runoff mapping | [mom6_forge](https://github.com/NCAR/mom6_forge) | `forcing/runoff.py` |
| CICE restoring regrid | [mom6_forge](https://github.com/NCAR/mom6_forge) (xESMF) | `forcing/cice.py` |
| WW3 grid inputs | [mom6_forge](https://github.com/NCAR/mom6_forge) (`Topo.write_ww3_input`) | `case.py` |
| Data formatting | `netCDF4`, `xarray` | throughout |

(architecture-case-state)=
## Case state and config files

A case carries two JSON files that let CrocoDash work on it again later, from another
process or another machine.

`Case.__init__` writes `_crocodash_state.json` into the caseroot (`case_state.py`): the
resolved paths and names it can't get back from CIME cheaply, plus the scalar constructor
arguments.

```json
{
  "schema_version": "1.1.0",
  "inputdir": "/path/to/croc_input/mycase",
  "cesmroot": "/path/to/CESM",
  "supergrid_path": "/path/to/croc_input/mycase/ocn/ocean_hgrid_mygrid_abc123.nc",
  "topo_path": "/path/to/croc_input/mycase/ocn/ocean_topog_mygrid_abc123.nc",
  "vgrid_path": "/path/to/croc_input/mycase/ocn/ocean_vgrid_mygrid_abc123.nc",
  "grid_name": "mygrid",
  "session_id": "abc123",
  "compset_lname": "1850_DATM%JRA-1p5-2023_SLND_DICE%SSMI_MOM6%REGIONAL_SROF_SGLC_SWAV",
  "machine": "derecho",
  "atm_grid_name": "TL319",
  "rof_grid_name": null,
  "ninst": 1,
  "project": "ABCD0001",
  "ntasks_ocn": null,
  "job_queue": null,
  "job_wallclock_time": null
}
```

`case_state.INIT_ARGS_EXCLUDE` lists the constructor arguments left out of the snapshot,
and `case_state.DERIVED_KEYS` the keys that can't go straight back into `Case(...)`. A new
scalar `Case.__init__` argument is stored, and returned by `crocodash dump`, without
touching either.

`Case.configure_forcings` writes `<inputdir>/extract_forcings/config.json`: one entry per
active configurator, with its inputs and outputs, plus `schema_version` and `caseroot`.

| Reader | Reads |
|---|---|
| `forcing/driver.py::run_workflow` (`process_forcings`, `crocodash process`) | `config.json`, then the state file for the grid paths |
| `crocodash process --caseroot` | the state file, to find `config.json` |
| `crocodash dump` (`recipe.case_to_yaml`) | both, to rebuild a YAML config |
| `crocodash bundle`, `fork`, `duplicate` (`shareable.py`) | both, instead of parsing CIME |

Each file has its own `schema_version`, and only MAJOR.MINOR must match what the installed
CrocoDash supports. A file from a newer CrocoDash asks for an upgrade. An older state file
means recreating the case; an older `config.json` means running `configure_forcings` again.
A state file without a version is accepted with a warning, and a `config.json` without one
is read as `1.0.0`. See {doc}`config_compatibility` for how to change a configurator
without breaking existing `config.json` files.

## Where to add what

| You want to… | Edit… |
|---|---|
| Add a new CESM-compatible forcing (e.g. salt restoring) | new file in `forcing/`, inherits `BaseConfigurator`, decorated with `@register` |
| Add a new raw data source | new file in `raw_data_access/datasets/`, inherits `MOM6ForcingProduct` (or `BaseProduct`), with an `@accessmethod` function |
| Change the regridding of OBCs | `forcing/mom6.py::_regrid_obc_chunk` (it's where we call `Segment.regrid_velocity_tracers`) |
| Change bathymetry fill behaviour | `forcing/mom6.py::final_cleanliness_fill` (and look at `m6b.utils.fill_missing_data`) |
| Add a new `xmlchange` or `user_nl_*` edit | the relevant configurator's `output_params` + `configure` method |
| Give a new configurator a `crocodash process` flag | its `process_components = {"<flag>": "<method>"}` — `cli.py` builds the flag list from `ForcingConfigRegistry.all_process_flags()` |
| Change how `--all`/`--skip` resolve | `forcing/driver.py::resolve_components` |

## What CrocoDash does NOT do itself

CrocoDash is an **orchestrator**, not a reimplementation. The heavy lifting
lives in three submodules:

| Task | Tool |
|---|---|
| Regridding + OBC extraction | [regional-mom6](https://github.com/CROCODILE-CESM/regional-mom6) |
| Grid / bathymetry / vgrid generation, `TopoEditor` | [mom6_forge](https://github.com/NCAR/mom6_forge) |
| CESM case creation + GUI | [VisualCaseGen](https://github.com/ESMCI/VisualCaseGen) |

For the exact function-by-function call list, see
[Submodule API Usage](submodule_api_usage.md).

## Testing

CrocoDash uses `pytest`. Run from the repo root:

```bash
# Full suite (mocked / fast)
pytest --ignore=CrocoDash/visualCaseGen -m "not workflow"

# Workflow tests (slower, may hit real data)
pytest -m "workflow"

# With coverage report
pytest --ignore=CrocoDash/visualCaseGen -m "not workflow" \
  --cov=CrocoDash --cov-report=xml --cov-branch
```

Other useful flags:

| Flag | Purpose |
|---|---|
| `-v` | verbose per-test names |
| `-x` | stop on first failure |
| `-s` | don't swallow `print()` |
| `-k EXPR` | only run tests whose name matches `EXPR` |

When developing the `forcing` package:

- Use small date ranges and small domains
- Set `preview: true` under `conditions.outputs` in `config.json` to dry-run
- Use the `--skip` flag on `crocodash process` to iterate on one component

When developing `raw_data_access`:

- New dataset classes must inherit from the right base (`MOM6ForcingProduct`
  for OBC/IC products, `BaseProduct` or `DatedBaseProduct` otherwise) and
  declare all `required_metadata` / `required_args`, including a `Calendar`.
- Validation runs at import time — if metadata is missing, your tests will
  fail on import, which is the intended behaviour.

## Common workflows

### Adding a new feature

1. `git checkout -b feature/my-feature`
2. Make your code changes with proper docstrings and type hints
3. Add tests
4. Run `pytest` locally
5. `cd docs && make html` to confirm docs build
6. Open a PR

### Fixing a bug

1. Find or file the issue
2. `git checkout -b fix/issue-description`
3. Write a test that reproduces the bug
4. Fix until the test passes
5. Open a PR referencing the issue

## See also

- [Adding a forcing configuration](adding_forcing_configurations.md)
- [Adding a data source](adding_data_access.md)
- [Submodule API usage](submodule_api_usage.md) — one-stop reference for every
  upstream function CrocoDash calls.
