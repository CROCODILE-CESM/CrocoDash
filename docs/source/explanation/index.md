(explanation)=
# How CrocoDash works

Why the steps are split as they are, where things end up, and how a compset decides what you
need. For tasks, see the {ref}`how-to guides <how-to>`.

## The pipeline

A regional ocean case in CESM needs a domain (horizontal grid, bathymetry, vertical grid), a CESM
case that says which models run, and forcing: the ocean state at the start and along the open
edges, plus what the other components read. CrocoDash makes them in that order. `Grid`, `Topo`
and `VGrid` describe the domain; `Case` writes its files and creates the CESM case;
`configure_forcings` and `process_forcings` make the forcing. Then CESM builds and runs the model.
The YAML recipe and the `crocodash` command run the same steps, one YAML section per call.

(explanation-configure-process)=
## Configure, then process

Forcing takes two calls because they cost very different amounts. `configure_forcings` is quick:
it checks your arguments against the compset, writes the CESM settings (`user_nl_*` entries, and
XML such as the start date and run length) and saves the plan as
`<inputdir>/extract_forcings/config.json`. `process_forcings` is slow: it downloads data, regrids
it onto your grid and writes netCDF files, which for a large domain takes hours on a compute
node.

Because the plan is a file, processing doesn't need the Python session that made it:
`crocodash process` runs the same code from a shell or a batch job. Boundary data is fetched and
regridded in chunks of days that stay on disk, so a rerun after a failure picks up where the last
one stopped.

Each forcing type (initial and boundary conditions, tides, runoff, sea ice, …) is a
**configurator**. The compset decides which are required, and `configure_forcings` hands each
keyword argument to every configurator that takes it. A required configurator missing an argument
stops the call with an error. An optional one, such as tides, turns on only when you pass all its
arguments. An argument nothing takes is ignored, so a typo quietly leaves a forcing off; the log
shows `[REQUIRED] Activating …`, `[OPTIONAL] Activating …` or `[SKIP] …` for each.

Calling `configure_forcings` again replaces the plan. It rewrites only its own
`! >>> CrocoDash configure_forcings` blocks in `user_nl_*`; a value you set outside them takes
precedence. Forcing files made for the old plan are removed.

(explanation-files)=
## What CrocoDash writes

The **caseroot** is an ordinary CESM case directory: XML settings, `user_nl_*` files,
`case.build` and `case.submit`, plus `_crocodash_state.json`, the record of how the case was made
that `crocodash process`, `dump` and `bundle` read. The **inputdir** holds the input files the
namelists point at, and can't sit inside the caseroot. CESM's build and run directories are
wherever your machine puts them.

```text
<inputdir>/
├── ocn/                  MOM6 grid files (from Case), ic, bc, tides, chl, MARBL files
├── ice/                  CICE grid (from Case), cice_forcing.nc
├── wav/                  WW3 grid inputs (from Case), boundary spectra
├── mapping/              runoff-to-ocean map
└── extract_forcings/
    ├── config.json       the plan, written by configure_forcings
    ├── raw_data/         downloaded chunks (ic, bc)
    ├── regridded_data/   regridded chunks (bc)
    └── cice/, ww3/       CICE and WW3 working files
```

The inputdir is the expensive half: its downloads can take hours to remake, and recreating a case
with `override` deletes all of it. Copying the old `extract_forcings/raw_data/` into a new case
before processing (same dates) skips the downloads.

(explanation-compsets)=
(choose-a-compset)=
(case-compset-requires)=
## Compsets

A compset names the model behind each CESM component. Its **long name** lists them in a fixed
order after a time period:

```text
1850_DATM%JRA-1p5-2023_SLND_DICE%SSMI_MOM6%REGIONAL_SROF_SGLC_SWAV
```

Here: a data atmosphere reading JRA forcing, stub land, data sea ice, regional MOM6, and stubs for
runoff, land ice and waves. A `D` model reads files instead of computing; an `S` stub isn't run.
Parts after `%` are options. CrocoDash supports compsets with MOM6, `SLND` and `SGLC`; waves must
be `SWAV` or WW3, not `DWAV`.

An **alias** is a short name CESM defines for a long name. The regional aliases are built from
parts:

| Part | Adds |
|---|---|
| `CR_` / `GR_` | data sea ice / CICE |
| `W` (`CWR_`, `GWR_`) | WW3 waves |
| `1850MARBL` | MARBL biogeochemistry |
| `_GLOFAS` | GLOFAS data runoff (plain `_JRA` has none) |
| `_RYF` | repeat-year (1990–91) JRA |

Any other combination works as a long name; the picker on {ref}`own-domain` composes one. Your
CESM's aliases are listed in {ref}`compset-reference`.

The data atmosphere's forcing comes on its own grid, `atm_grid_name`, and only matching pairs are
allowed: JRA forcing (any `DATM%JRA…`) needs `TL319`, the default; the CORE2 forcings `NYF` and
`IAF` need `T62`.

The compset also decides which forcing CrocoDash must make, by checking the long name:

| Long name contains | CrocoDash must make |
|---|---|
| `MOM6` (every case) | Initial and boundary conditions |
| `DATM%JRA` | Stream years matched to your dates (below) |
| `DROF` | A runoff-to-ocean map |
| `MARBL` | MARBL initial conditions and iron forcing |
| `CICE` | CICE settings, and a restoring file if you ask for one |
| `WW3` | Wave spectra at the open boundaries |

`Case(...)` prints this list for your compset, with the arguments each needs. Optional forcings
are never listed and turn on when you pass their arguments: tides, chlorophyll (not with MARBL,
which computes its own) and, with MARBL and runoff, river nutrients.

(forcings-stream-years)=
## Atmosphere and runoff stream years

CESM maps model years to JRA data years in a fixed way, so a case left alone can read a different
year from the one you meant, and `xmlchange` can't fix it. With a JRA atmosphere (`DATM%JRA`),
CrocoDash writes `user_nl_datm_streams` and `user_nl_drof_streams` so each model year reads the
same data year, and lists only the files the run needs. It follows `date_range`; there is nothing to pass
({ref}`reference <forcing-ref-streamyears>`). Single-year forcing (NYF, RYF) and runs outside the
data's years keep CESM's defaults, with a warning.

## What CrocoDash leaves to other tools

CrocoDash puts existing tools together rather than reimplementing them: grids, bathymetry and
vertical grids come from [mom6_forge](https://github.com/NCAR/mom6_forge), regridding and boundary
extraction from [regional-mom6](https://github.com/CROCODILE-CESM/regional-mom6), case creation
from [visualCaseGen](https://github.com/ESMCI/visualCaseGen) and CESM. Beyond the grid settings
and time steps CrocoDash writes to `user_nl_mom`, MOM6's parameters are yours to set
({doc}`/how_to/create_case`).

For the internals, see {doc}`/for_developers/architecture`.
