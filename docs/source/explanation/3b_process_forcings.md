# 3b. Process Forcings (`case.process_forcings`)

The final part of the CrocoDash workflow is extracting and processing all the forcing data your simulation needs. This includes initial conditions, boundary conditions, tidal forcings, biogeochemistry data, and more. You process all of this data through the `case.process_forcings` call. `case.process_forcings` wraps the `CrocoDash.forcing` package, which holds one configurator per forcing type (initial/boundary conditions, tides, BGC, runoff, chlorophyll) plus the driver that dispatches to them. You trigger this from Python via `case.process_forcings()`, or from the shell via `crocodash process`.

## Workflow Overview

1. `case.configure_forcings(...)` — writes `inputdir/extract_forcings/config.json` with your case-specific forcing setup (the directory keeps its historical name; the code lives in the installed `CrocoDash.forcing` package, not in that folder)
2. `case.process_forcings(...)` — reads that config and runs the extraction pipeline
3. Outputs land in `inputdir/ocn/`

The key insight: **you don't have to run this from a Jupyter notebook**. After `configure_forcings` completes you can submit the extraction as a batch job using the CLI:

```bash
crocodash process --caseroot ~/croc_cases/mycase --all
```

## Directory Structure

```
inputdir/
├── extract_forcings/
│   └── config.json        # Written by case.configure_forcings
└── ocn/                   # Output goes here
    ├── init_eta_filled.nc
    ├── init_vel_filled.nc
    ├── init_tracers_filled.nc
    ├── forcing_obc_segment_001.nc
    └── ...
```

`inputdir/extract_forcings/` only holds data and config *for this case*, the actual
processing code (`driver.py` and the modules it calls) lives in the installed
CrocoDash package and is never copied per-case:

- **config.json** – written by `configure_forcings()`; the region-specific
  requirements and run parameters `crocodash process`/`run_workflow()` read back.
- **raw_data/** – downloaded-but-unprocessed chunks, created during `process_forcings()`
  for both the initial condition (`--ic`) and boundary conditions (`--bc`).
- **regridded_data/** – regridded OBC chunks, created during `process_forcings()` for
  boundary conditions (`--bc`) only.

Both cache directories let a re-run skip work that already succeeded instead of
starting over from scratch.

## Command-Line Interface

See [CLI reference](../reference/cli.md#crocodash-process) for full flag documentation.

This flexibility lets you:
- Test individual components without running everything
- Re-run one forcing type if your source data changed
- Submit to a batch queue and re-run from the CLI after a failure
- Resume a partially-completed run

## Large datasets

Large regional domains require large datasets. CrocoDash automatically switches to parallel downloading and regridding of Glorys data if multiple CPUs are available and a regridding step is provided in `config.json` ([see example here](../how_to/process_forcings.ipynb)). External infrastructure may set limits: for example, if using `get_glorys_data_from_cds_api`, Copernicus Marine Services may throw a "Too many requests" error if too many CPUs are used and they all contact the server at once. `get_glorys_data_from_rda` does not have this limitation but implies permission to access to NCAR's RDA repository. Regridding has no limitations per se.

`get_glorys_data_from_rda` reads GDEX's copy of GLORYS by default. To read another copy laid out the same way (one folder per year of daily files), give its folder in `configure_forcings`:

```python
case.configure_forcings(
    date_range=["2000-01-02 00:00:00", "2000-12-30 00:00:00"],
    function_overrides={"data_path": "/path/to/glorys"},
)
```

## The Processing Pipeline

```
config.json + _crocodash_state.json
    ↓
ForcingConfigRegistry.resolve_process_targets()
    ↓  {flag: (configurator, method)}
GET     — download raw OBC/IC data in time-stepped chunks   (forcing/obc.py, forcing/ic.py)
    ↓
REGRID  — regrid to the model grid, fill missing data       (forcing/mom6.py)
    ↓
MERGE   — concatenate chunks into final OBC files           (forcing/obc.py)
    ↓
[tides / bgc / runoff / chl configurators run independently]
    ↓
inputdir/ocn/
```

`forcing/driver.py`'s `run_workflow()` (what `crocodash process` calls under the
hood) resolves the configurators present in `config.json` and dispatches to one
method per component you request:

Each flag maps onto a configurator method through that class's
`process_components` declaration, so adding a forcing type surfaces its flag
automatically:

| CLI flag | Configurator (module) | Method | Chunked? |
|---|---|---|---|
| `--bc` | `ConditionsConfigurator` (`forcing/mom6.py`) | `process_bc` | Yes, in `get_step_days`/`regrid_step_days` windows, cached in `raw_data/`/`regridded_data/` |
| `--ic` | `ConditionsConfigurator` (`forcing/mom6.py`) | `process_ic` | No (but still caches raw downloads in `raw_data/`) |
| `--tides` | `TidesConfigurator` (`forcing/tides.py`) | `process` | No |
| `--chl` | `ChlConfigurator` (`forcing/chl.py`) | `process` | No |
| `--runoff` | `RunoffConfigurator` (`forcing/runoff.py`) | `process` | No |
| `--bgcic` / `--bgcironforcing` / `--bgcrivernutrients` | `BGCIC` / `BGCIronForcing` / `BGCRiverNutrients` (`forcing/bgc.py`) | `process` | No |
| `--cice` | `CICEConfigurator` (`forcing/cice.py`) | `process` | No (one static snapshot) |
| `--ww3` | `WW3Configurator` (`forcing/ww3.py`) | `process` | Yes, in its own `get_step_days`/`regrid_step_days` windows |

`--all` runs every component the case has configured.

Adding a `process_components` entry to a new configurator surfaces its CLI flag
automatically — there is no hand-maintained flag list.

## Design Philosophy

CrocoDash delegates heavy lifting to specialist packages:

| Task | Tool | Module |
|------|------|--------|
| OBC chunking / merge | CrocoDash | `forcing/obc.py` |
| IC chunking | CrocoDash | `forcing/ic.py` |
| OBC + IC regridding | [regional-mom6](https://github.com/CROCODILE-CESM/regional-mom6) | `forcing/mom6.py` |
| IC land-fill | [mom6_forge](https://github.com/NCAR/mom6_forge) | `forcing/mom6.py` |
| Chlorophyll | [regional-mom6](https://github.com/CROCODILE-CESM/regional-mom6) | `forcing/chl.py` |
| Runoff mapping | [mom6_forge](https://github.com/NCAR/mom6_forge) | `forcing/runoff.py` |
| Data formatting | `netCDF4`, `xarray` | Throughout |

For more detail on OBC regridding, see the
[regional-mom6 documentation](https://regional-mom6.readthedocs.io/en/latest/index.html).

## See also

- [3a. Configure Forcings](3a_configure_forcings.md) — the step that writes the `config.json` this driver consumes
- [Datasets](../reference/datasets.md) — the raw data sources the driver downloads from
- [Architecture](../for_developers/architecture.md) — where `CrocoDash.forcing` lives in the code and how to extend it
- [Submodule API Usage](../for_developers/submodule_api_usage.md) — exact `regional-mom6` / `mom6_forge` functions called during processing
