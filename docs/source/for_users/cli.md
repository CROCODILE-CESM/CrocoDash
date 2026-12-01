(cli-guide)=

# Command line

The `crocodash` command sets up a case from a YAML file instead of a Python script. It is
installed with CrocoDash. This page shows how the commands fit together; every option of
every subcommand is in the {ref}`cli-reference`, and `crocodash <command> --help` prints
the same list.

## The usual flow

```bash
crocodash template --output my_case.yaml --machine glade   # 1. write a starter recipe
vim my_case.yaml                                            # 2. set the domain, paths and compset
crocodash create --config my_case.yaml                      # 3. create the case and its forcing
```

Off NCAR systems, leave out `--machine glade`. `create` builds the grids, creates the CESM
case, configures the forcings and processes them, the same steps as the Python workflow. The case is then set up and ready to build
and run: `./case.build` and `./case.submit` in its caseroot.

Forcing processing can take hours for a large domain or a long date range. To run it in a
batch job instead, create the case with `--configure-only` and then run
[`crocodash process`](#crocodash-process) in the job.

## `crocodash template`

`template` writes a starter file to edit: a YAML recipe, a notebook, a Python script, or a
PBS script that runs `crocodash process`. The output's suffix picks the format, and
`--machine glade` fills in dataset paths on NCAR's GLADE file system. See
[Templates](template.md).

```bash
crocodash template --output my_case.yaml --machine glade
crocodash template --output submit_forcings.pbs
```

(cli-recipe)=

## The YAML recipe

A recipe has five sections. `grid`, `topo` and `vgrid` describe the domain, `case` the CESM
case, and `forcings` the initial and boundary conditions. This one makes a 3° × 3° domain
off Panama at 0.1° with flat bathymetry, forced by GLORYS for January 2020:

```yaml
# Create the case with:  crocodash create --config my_case.yaml

grid:
  lenx: 3.0            # width, degrees longitude
  leny: 3.0            # height, degrees latitude
  xstart: 278.0        # western edge, degrees east
  ystart: 7.0          # southern edge, degrees north
  resolution: 0.1      # degrees (or give nx and ny)
  name: panama

  # Or load an existing supergrid instead:
  # supergrid_path: /path/to/ocean_hgrid.nc
  # name: panama

topo:
  min_depth: 9.5       # meters; shallower cells become land
  source:
    type: flat         # flat | dataset | from_file
    depth: 5000.0

    # type: dataset    # interpolate a bathymetry dataset such as GEBCO
    # bathymetry_path: /path/to/GEBCO_2026.nc
    # longitude_coordinate_name: lon
    # latitude_coordinate_name: lat
    # vertical_coordinate_name: elevation

    # type: from_file  # use an existing MOM6 topography file
    # topo_file_path: /path/to/ocean_topog.nc

vgrid:
  type: uniform        # uniform | hyperbolic | from_file
  nk: 75
  # depth: 5000.0      # omit to use the deepest point of the bathymetry

  # type: hyperbolic   # thinner layers near the surface
  # nk: 75
  # ratio: 10.0        # thickest layer / thinnest layer

  # type: from_file
  # filename: /path/to/vgrid.nc

case:
  cesmroot: /path/to/CESM
  caseroot: /path/to/cases/panama
  inputdir: /path/to/croc_input/panama
  compset: "1850_DATM%JRA_SLND_SICE_MOM6%REGIONAL_SROF_SGLC_SWAV"
  machine: derecho
  project: <PROJECT>   # your allocation
  atm_grid_name: TL319

  # Optional:
  # ntasks_ocn: 128
  # job_queue: main
  # job_wallclock_time: "01:00:00"

forcings:
  date_range: ["2020-01-01 00:00:00", "2020-02-01 00:00:00"]
  boundaries: [north, south, east, west]
  product_name: GLORYS
  function_name: get_glorys_data_from_rda   # reads GLORYS on GLADE

  # Tides (optional; all three keys together):
  # tidal_constituents: [M2, S2, K1, O1]
  # tpxo_elevation_filepath: /path/to/h_tpxo9.v1.nc
  # tpxo_velocity_filepath: /path/to/u_tpxo9.v1.nc
```

Each section maps onto one Python call, so the keys are that call's arguments.

`grid`
: Arguments of `Grid`: `lenx` and `leny` (degrees), `resolution` or `nx` and `ny`,
  `xstart` (default 0), `ystart` (default: centers the domain on the equator), `name`, and
  `cyclic_x: true` for a periodic domain (with `lenx: 360`). To load an existing MOM6
  supergrid instead, give only `supergrid_path` and `name`.

`topo`
: `min_depth` (required): cells shallower than this, in meters, are masked as land.
  `source.type` picks where the depths come from:
  - `flat`: `depth`, one depth everywhere.
  - `dataset`: `bathymetry_path` and the names of its coordinates,
    `longitude_coordinate_name`, `latitude_coordinate_name` and `vertical_coordinate_name`
    (all required). Other arguments of `Topo.set_from_dataset`, such as `fill_channels` or
    `is_input_positive_below_msl`, can be added.
  - `from_file`: `topo_file_path`, an existing MOM6 topography file on this grid.

`vgrid`
: `type` is `uniform` (the default), `hyperbolic` or `from_file`. `uniform` and
  `hyperbolic` take `nk` (number of layers), an optional `depth` (default: the deepest point
  of the bathymetry) and an optional `name`; `hyperbolic` also needs `ratio`. `from_file`
  takes `filename`, and optionally `variable_name` and `variable_type`.

`case`
: Arguments of `Case`. `cesmroot`, `caseroot`, `inputdir`, `compset` (an alias or a long
  name) and `machine` are required. `project` is required on machines that charge an
  allocation, such as Derecho. The rest are optional: `atm_grid_name` (default `TL319`),
  `rof_grid_name`, `ninst`, `ntasks_ocn`, `job_queue` and `job_wallclock_time`.

`forcings`
: Arguments of `Case.configure_forcings`. `date_range` (required) is a start and an end
  date. `boundaries` lists the open boundaries (default: all four). `product_name` and
  `function_name` pick the data and how to get it; `function_overrides` changes that
  function's optional arguments. Every other key goes to the forcing types the compset
  turns on, such as the tidal keys above; {ref}`explore-compsets` lists which ones a
  compset needs.

`crocodash create` checks that every section, the required `case` keys and `date_range`
are there before it builds anything.

## `crocodash create`

```bash
crocodash create --config my_case.yaml
crocodash create --config my_case.yaml --configure-only   # stop before processing forcings
```

The caseroot and inputdir must not exist yet. `--override` deletes them first, along with
any processed forcing in the inputdir, so use a new case name rather than `--override`
when you want to keep the old case.

If `function_name` is one that writes a download script instead of fetching the data (the
default, `get_glorys_data_script_for_cli`, does this), `create` stops after writing it
and prints the script's path and the `crocodash process` command to run once the script
has finished.

(cli-process)=

## `crocodash process`

`process` runs the forcing processing for a case that already has its forcings configured.
Use it after `create --configure-only`, after running a download script, or to redo one
part of the forcing.

```bash
# Every forcing component the case configured
crocodash process --caseroot /path/to/cases/panama --all

# Only the initial and boundary conditions
crocodash process --caseroot /path/to/cases/panama --ic --bc

# Everything except tides
crocodash process --caseroot /path/to/cases/panama --all --skip tides
```

`process` reads the forcing configuration from `<inputdir>/extract_forcings/config.json`.
Instead of `--caseroot` you can pass that file with `--config`, or run `crocodash process`
from inside the `extract_forcings` directory. A component flag the case didn't configure is
skipped with a message.

### Run it as a batch job

On Derecho, run long forcing jobs on a compute node rather than a login node.
`crocodash template --output submit_forcings.pbs` writes this script:

```bash
#!/bin/bash -e
#PBS -A <PROJECT_CODE>
#PBS -N crocodash_forcings
#PBS -j oe
#PBS -S /bin/bash
#PBS -q main
#PBS -l walltime=06:00:00
#PBS -l select=1:ncpus=1:mpiprocs=1:ompthreads=1:mem=50GB

cd "$PBS_O_WORKDIR"

# Activate the CrocoDash conda environment
source ~/.bash_profile
module load conda
conda activate CrocoDash

crocodash process --caseroot <caseroot> --all
```

Fill in your project code and caseroot, and change the `crocodash process` line to run a
subset of components if you need to. Then:

```bash
crocodash create --config my_case.yaml --configure-only
qsub submit_forcings.pbs
```

## `crocodash dump`

`dump` prints an existing case as a recipe, so you can make a variant of a case without
starting over:

```bash
crocodash dump --caseroot /path/to/cases/panama > panama2.yaml
# edit caseroot and inputdir to new paths, and change what you need
crocodash create --config panama2.yaml
```

The dumped recipe points `grid`, `topo` and `vgrid` at the case's own grid files
(`supergrid_path` and `from_file`), so the new case gets the same domain. Its `forcings`
section holds the arguments the case was configured with.

## Copy and share cases

Three commands copy a case, including changes made to it after it was created
(`xmlchange` calls, `user_nl_*` parameters, SourceMods and extra XML files):

```bash
# Copy a case to a new location on the same machine
crocodash duplicate --source /path/to/cases/panama \
    --case /path/to/cases/panama_copy --inputdir /path/to/croc_input/panama_copy

# Package a case into a folder to send to someone else
crocodash bundle --caseroot /path/to/cases/panama --output-dir /path/to/bundles \
    --cesmroot /path/to/CESM --machine derecho --project <PROJECT>

# Create a case from a bundle
crocodash fork --bundle /path/to/bundles/panama_case_bundle \
    --caseroot /path/to/cases/panama_fork --inputdir /path/to/croc_input/panama_fork \
    --cesmroot /path/to/CESM --machine derecho --project <PROJECT>
```

`bundle` writes the folder `<output-dir>/<case name>_case_bundle`. To find what to put in
it, it builds a temporary reference case with the `--cesmroot`, `--machine` and
`--project` you give it, and records how your case differs from it. `fork` walks you
through the bundled recipe so you can change paths, the compset or the forcing dates before
it creates the case; `--plan` answers its questions about which changes to copy in advance.
See [Sharing cases](shareable.md) for what a bundle contains and the Python equivalents.
