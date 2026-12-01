(cli-guide)=

# Command line and sharing

The `crocodash` command runs the Python workflow from a YAML recipe and copies cases to new
paths or people. Every option: {ref}`cli-reference` (or `crocodash <command> --help`).

```bash
crocodash template --output my_case.yaml --machine glade   # write a starter recipe
vim my_case.yaml                                            # set the domain, paths and compset
crocodash create --config my_case.yaml                      # create the case and its forcing
```

(cli-recipe)=

## The YAML recipe and `crocodash create`

One section per Python call, with that call's arguments as keys: `grid`, `topo` and `vgrid`
({doc}`1_grids`), `case` (`Case`), `forcings` (`configure_forcings`). This one makes a
3° × 3° domain off Panama, forced by GLORYS for January 2020:

```yaml
grid:
  lenx: 3.0            # width, degrees longitude
  leny: 3.0            # height, degrees latitude
  xstart: 278.0        # western edge, degrees east
  ystart: 7.0          # southern edge, degrees north
  resolution: 0.1      # degrees (or give nx and ny)
  name: panama
  # cyclic_x: true     # periodic domain, with lenx: 360

topo:
  min_depth: 9.5       # required; meters; shallower cells become land
  source:
    type: flat         # flat | dataset | from_file
    depth: 5000.0

vgrid:
  type: uniform        # uniform | hyperbolic | from_file
  nk: 75
  # depth: 5000.0      # omit to use the deepest point of the bathymetry

case:
  cesmroot: /path/to/CESM
  caseroot: /path/to/cases/panama
  inputdir: /path/to/croc_input/panama
  compset: "1850_DATM%JRA_SLND_SICE_MOM6%REGIONAL_SROF_SGLC_SWAV"   # alias or long name
  machine: derecho
  project: <PROJECT>   # your allocation, on machines that charge one
  atm_grid_name: TL319
  # Optional: rof_grid_name, ninst, and
  # ntasks_ocn: 128
  # job_queue: main
  # job_wallclock_time: "01:00:00"

forcings:
  date_range: ["2020-01-01 00:00:00", "2020-02-01 00:00:00"]
  boundaries: [north, south, east, west]
  product_name: GLORYS
  function_name: get_glorys_data_from_rda   # reads GLORYS on GLADE
  # Tides (all three keys together):
  # tidal_constituents: [M2, S2, K1, O1]
  # tpxo_elevation_filepath: /path/to/h_tpxo9.v1.nc
  # tpxo_velocity_filepath: /path/to/u_tpxo9.v1.nc
```

- Other `grid`, `topo` and `vgrid` forms are in the YAML tabs of {doc}`1_grids`.
- `forcings` takes the keys of the forcing types the compset turns on
  ({ref}`explore-compsets`); `function_overrides` changes the fetch function's optional
  arguments.

```bash
crocodash create --config my_case.yaml
```

- `create` checks the recipe, then makes the grids, the CESM case and the forcing. Then run
  `./case.build` and `./case.submit` in the caseroot.
- The caseroot and inputdir must not exist yet. `--override` deletes both first, processed
  forcing included.
- Forcing can take hours: `--configure-only` stops before processing it, so you can run
  `crocodash process` in a batch job.
- With a download-script `function_name` (the default), `create` stops after writing the
  script and prints the `crocodash process` command to run once it has finished.

To make a variant of an existing case, print it as a recipe with `crocodash dump`. Its
`grid`, `topo` and `vgrid` point at the case's own files, so the domain stays the same:

```bash
crocodash dump --caseroot /path/to/cases/panama > panama2.yaml
# set new caseroot and inputdir paths, change what you need
crocodash create --config panama2.yaml
```

(cli-process)=

## `crocodash process`

Processes the forcing of a configured case: after `create --configure-only`, after a
download script, or to redo one part. Pick parts with flags such as `--ic --bc`
({ref}`all flags <cli-reference>`); what each part does and what a rerun skips:
{ref}`process-components`.

```bash
crocodash process --caseroot /path/to/cases/panama --all
```

For a long fetch, run it as a batch job on a compute node. `crocodash template` writes a PBS
script that does; set your case directory and project in it, raise `ncpus` and `mem` for a
large domain, then submit it:

```bash
crocodash template -o submit_forcings.pbs --machine glade
qsub submit_forcings.pbs
```

(cli-templates)=

## Templates

`crocodash template` writes a starter file to edit, from the
[CrocoGallery](https://crocodile-cesm.github.io/CrocoGallery/). The suffix of `--output`
picks the format:

| `--output` | You get |
|---|---|
| `my_case.yaml` | A YAML recipe for `crocodash create` |
| `my_case.ipynb` | A notebook, copied from a gallery notebook |
| `my_case.py` (any other suffix) | The same notebook as a Python script |
| `submit_forcings.pbs` | A PBS script that runs `crocodash process` |

```bash
crocodash template --output my_case.yaml --machine glade
crocodash template --list-notebooks
crocodash template --output my_marbl_case.ipynb --machine glade --notebook crocodash.projects.marbl
```

- `--machine glade` fills dataset paths such as `<GEBCO>` for NCAR's GLADE. Without it,
  placeholders stay. Other `--machine` values are for workshops and testing.
- Always fill in `<CESM>`, `<casedir>`, `<inputdir>`, and the PBS script's
  `<PROJECT_CODE>` and `<caseroot>`. Notebooks and scripts get the CROCODILE team's project
  code: change it to yours.
- Notebooks and scripts copy the basic tutorial unless `--notebook` names another; its ID
  is the gallery path with `/` as `.` and no extension.

(cli-sharing)=

## Sharing a case

A copied case keeps the changes made after creating it: `xmlchange` calls, `user_nl_*`
parameters, SourceMods and extra XML files. The new caseroot and inputdir are deleted and
recreated if they already exist.

| To | Python (`CrocoDash.shareable`) | Command |
|---|---|---|
| Package a case for someone else | `CaseBundle(...).bundle` | `crocodash bundle` |
| Create a case from a bundle | `ForkBundle(...).fork` | `crocodash fork` |
| Copy a case on the same machine | `duplicate_case` | `crocodash duplicate` |

### Bundle

Writes `<output_dir>/<case name>_case_bundle` with the recipe, ocean input files and your
CESM changes, found by diffing against a temporary reference case.

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python

```python
from CrocoDash.shareable import CaseBundle

bundle_path = CaseBundle("/path/to/caseroot").bundle("/path/to/output_dir")
```
:::

:::{tab-item} Command line
:sync: cli

```bash
crocodash bundle --caseroot /path/to/case --output-dir /path/to/bundle_dir \
    --cesmroot /path/to/cesm --machine derecho --project PROJ123
```
:::
::::

In Python the reference case uses your case's own CESM root, machine and project;
`identify_non_standard_case_info(cesmroot, machine, project_number)` shows the diff first.

### Fork

Recreates the case from a bundle on the recipient's machine. Grid, bathymetry and CESM
changes come from the bundle; the compset and forcing can change.

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python

```python
from CrocoDash.shareable import ForkBundle

case = ForkBundle("/path/to/bundle").fork(
    cesmroot="/path/to/cesm",
    machine="derecho",
    project_number="PROJ123",
    new_caseroot="/path/to/new_case",
    new_inputdir="/path/to/new_inputdir",
    plan={"xml_files": True, "user_nl": True, "source_mods": False, "xmlchanges": True},
)
```
:::

:::{tab-item} Command line
:sync: cli

```bash
crocodash fork --bundle /path/to/bundle \
    --caseroot /path/to/new_case --inputdir /path/to/new_inputdir \
    --cesmroot /path/to/cesm --machine derecho --project PROJ123 \
    --plan '{"xml_files": true, "user_nl": true, "source_mods": false, "xmlchanges": true}'
```
:::
::::

`fork` is interactive: it asks for paths, machine, compset and forcing dates (Enter keeps
the bundle's value), offers the YAML in `$EDITOR`, asks you to confirm, then asks which CESM
changes to copy. The optional plan answers only that last question. Each copy step is also a
function in `CrocoDash.shareable`: `copy_xml_files_from_case`,
`copy_user_nl_params_from_case`, `copy_source_mods_from_case`, `apply_xmlchanges_to_case`.

### Duplicate

Copies a case on the same machine to new paths, with its CESM root, machine and project.

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python

```python
from CrocoDash.shareable import duplicate_case

new_case = duplicate_case(
    caseroot="/path/to/existing_case",
    new_caseroot="/path/to/new_case",
    new_inputdir="/path/to/new_inputdir",
)
```
:::

:::{tab-item} Command line
:sync: cli

```bash
crocodash duplicate --source /path/to/existing_case \
    --case /path/to/new_case --inputdir /path/to/new_inputdir
```
:::
::::

Add `bundle_dir=` (`--bundle-dir`) to also keep a bundle.
