# 3b. Process forcings

The last step generates the forcing files that {doc}`3a_configure_forcings` declared: the
initial condition, the open boundary conditions, and, depending on your compset and
options, tides, chlorophyll, the runoff mapping, MARBL inputs, the CICE restoring file and
WW3 boundary spectra. You run it from Python with
{py:meth}`case.process_forcings() <CrocoDash.case.Case.process_forcings>`, or from a shell
or batch job with `crocodash process`.

(process-oneshot)=
## Run it from Python

```python
case.process_forcings()
```

This runs every forcing component the case configured, then prints
`Case is ready to be built: <caseroot>`. Call it on the same `Case` object you called
`configure_forcings` on. For a case created earlier or in another session, use
{ref}`crocodash process <process-offline>` instead.

To leave components out, pass `process_<component>=False`, with the component names from
the {ref}`table below <process-components>`:

```python
case.process_forcings(process_tides=False, process_bgcic=False)
```

A name the case doesn't have raises a `TypeError` that lists the valid ones.

### Download scripts

Some data access methods write a download script instead of downloading. The default
`function_name` of `configure_forcings`, `"get_glorys_data_script_for_cli"`, writes
`<inputdir>/extract_forcings/raw_data/get_glorys_data.sh` with one `copernicusmarine subset`
request per time chunk, then stops with a message naming the script. Run the script (it
needs the Copernicus Marine toolbox and an account), then run `process_forcings` or
`crocodash process` again: it picks up the downloaded files.

On NCAR machines, `function_name="get_glorys_data_from_rda"` reads GLORYS straight from
GLADE, with no download or script. See {ref}`forcings-data-products` for every product and
access method.

(process-offline)=
## Run it from a shell or batch job

`crocodash process` does the same thing as `case.process_forcings()`, without a Python
session or the `Case` object. Use it to run the processing in a batch job, on a different
node from the one that created the case, or again after a failure. It reads what to do from
`<inputdir>/extract_forcings/config.json`, which `configure_forcings` wrote; the processing
code is the installed CrocoDash package, so run it in an environment with CrocoDash.

Point it at the case in one of three ways (`--config` wins over `--caseroot`):

```bash
crocodash process --caseroot /path/to/croc_cases/panama --all
crocodash process --config /path/to/croc_input/panama/extract_forcings/config.json --all
cd /path/to/croc_input/panama/extract_forcings && crocodash process --all
```

Then say what to run: `--all` for every component the case configured, or one flag per
component. `--skip` removes components from the selection:

```bash
crocodash process --caseroot /path/to/croc_cases/panama --all                   # everything
crocodash process --caseroot /path/to/croc_cases/panama --bc                    # boundary conditions only
crocodash process --caseroot /path/to/croc_cases/panama --tides --runoff        # two components
crocodash process --caseroot /path/to/croc_cases/panama --all --skip ic bgcic   # all but two
```

With no component flag, it prints its help. See {ref}`cli-reference` for every option.

(process-components)=
### Components

| Flag | Generates | When it's available |
|---|---|---|
| `--ic` | Initial temperature, salinity, sea surface height and velocities | Always |
| `--bc` | Open boundary conditions, one file per boundary | Always |
| `--tides` | Tidal boundary forcing from TPXO | You passed the tides arguments |
| `--chl` | Chlorophyll for shortwave penetration | You passed `chl_processed_filepath` (not with MARBL) |
| `--runoff` | Runoff-to-ocean mapping | Compsets with a runoff model (`DROF`) |
| `--bgcic` | MARBL initial condition | MARBL compsets |
| `--bgcironforcing` | MARBL iron sources | MARBL compsets |
| `--bgcrivernutrients` | MARBL river nutrient fluxes | MARBL and `DROF`, when you passed `global_river_nutrients_filepath` |
| `--cice` | CICE boundary restoring file | CICE compsets with restoring turned on; otherwise does nothing |
| `--ww3` | WW3 boundary spectra | WW3 compsets, unless `ww3_obc_product_name="none"` |

A flag for a component the case didn't configure is reported and skipped. `--skip` takes
these flag names, not configurator names: `--skip conditions` does nothing, while
`--skip ic bc` skips the initial and boundary conditions. There is no `--bgc` flag: MARBL
inputs are three components. Some components need another's output first;
`--bgcrivernutrients` turns on `--runoff`, and CrocoDash says so when it does.

### Submit it as a batch job

Boundary conditions for a long run or a large domain can take hours, which is too long for
a login node. Get a starter PBS script, fill in your project code and case directory, check
the resources, and submit it:

```bash
crocodash template --kind pbs --output submit_forcings.pbs --machine glade
qsub submit_forcings.pbs
```

The script activates a conda environment named `CrocoDash` and runs
`crocodash process --caseroot <caseroot> --all`; change either line as needed.

### Large datasets and parallel work

CrocoDash fetches boundary data in time chunks of `get_step_days` (7 days by default) and
regrids it in chunks of `regrid_step_days` (30 days), using several worker processes when
there are several chunks. Inside a batch job it uses every core the job was given; on a
login node it uses at most 4. Set the environment variable `CROCODASH_MAX_WORKERS` to choose
the number yourself. The template PBS script asks for one core, so raise `ncpus` (and
`mem`) to get parallel workers.

Data servers can set their own limits. Copernicus Marine (`get_glorys_data_from_cds_api`)
may answer "Too many requests" when many workers ask at once; reading GLORYS from GLADE
(`get_glorys_data_from_rda`) has no such limit.

Both chunk sizes are in the `conditions` → `outputs` block of `config.json`. Smaller
`regrid_step_days` lowers memory use. Change them before the first run: chunks from an
earlier run with other sizes clash with the new ones, so delete
`extract_forcings/raw_data/` and `regridded_data/` if you change them later. Calling
`configure_forcings` again resets both to their defaults.

## Run it again

Running `process_forcings` or `crocodash process` again is safe:

- The initial and boundary conditions skip every file that already exists: downloaded
  chunks in `extract_forcings/raw_data/`, regridded chunks in
  `extract_forcings/regridded_data/`, and the final files in `ocn/`. A run that failed or
  ran out of time picks up where it stopped.
- WW3 works the same way with its own chunks in `extract_forcings/ww3/`, then writes the
  spectra files in `wav/` again.
- The runoff mapping file is reused if it exists.
- Tides, chlorophyll, the MARBL files and the CICE file are made again each time.

To redo a single component, run its flag alone, for example
`crocodash process --caseroot /path/to/croc_cases/panama --tides`.

To make the initial or boundary conditions again with the same configuration, delete their
files in `ocn/` and the two cache directories first. If you call `configure_forcings` again
with different settings (another date range or product, for example), it deletes the
initial and boundary condition files and caches (and WW3's chunks) made for the old
settings, and prints what it removed, so the next run regenerates them.

## Where the files go

Everything lands in the case's `inputdir`. The namelist entries that point MOM6, CICE and
WW3 at these files were already written by `configure_forcings`.

```text
<inputdir>/
├── ocn/                           MOM6 inputs
│   ├── ocean_hgrid_*.nc, ocean_topog_*.nc, ocean_vgrid_*.nc,
│   │   scrip_*.nc, ESMF_mesh_*.nc            grid files, written by Case(...)
│   ├── init_eta_filled.nc, init_vel_filled.nc,
│   │   init_tracers_filled.nc                --ic
│   ├── forcing_obc_segment_001.nc, ...       --bc (one per boundary)
│   ├── <tracer>_obc_segment.nc               --bc, MARBL tracers
│   ├── tu_*.nc, tz_*.nc                      --tides
│   ├── seawifs-clim-1997-2010-<grid>.nc      --chl
│   └── MARBL initial condition, fe_sources_*.nc,
│       river_nutrients_*.nc                  --bgcic, --bgcironforcing, --bgcrivernutrients
├── ice/
│   ├── cice_grid_*.nc                        written by Case(...)
│   └── cice_forcing.nc                       --cice
├── wav/
│   ├── ww3_grid.inp, <grid>_*.inp            written by Case(...)
│   └── ww3.point*_spec.nc, spec.list,
│       ww3_bounc.nml                         --ww3
├── mapping/                                  --runoff
└── extract_forcings/
    ├── config.json                           written by configure_forcings
    ├── raw_data/                             downloaded chunks (--ic, --bc)
    ├── regridded_data/                       regridded chunks (--bc)
    ├── cice/                                 downloaded CICE data (--cice)
    └── ww3/                                  WW3 working files (--ww3)
```

When processing finishes, the case is ready to build and run with CESM's usual
`./case.build` and `./case.submit`.

## See also

- {doc}`3a_configure_forcings`: the step that writes `config.json`.
- {doc}`datasets`: the data sources CrocoDash reads.
- {ref}`architecture-process-pipeline`: how the processing works inside, for developers.
- [regional-mom6 documentation](https://regional-mom6.readthedocs.io/en/latest/): how the
  boundary conditions are regridded.
