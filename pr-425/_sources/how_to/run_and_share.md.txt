# Build, run and share a case

Once {doc}`forcings` are processed, the case is ready to build and run. You can also save it
as a YAML recipe, or copy it to new paths or to someone else.

(build-and-run)=
## Build and run

`Case(...)` already ran `./case.setup`. From the caseroot:

```bash
cd /path/to/croc_cases/panama
./case.build
./case.submit
```

- After changing the processor layout ({ref}`processor-layout`), run `./case.setup --reset`
  before building.
- `configure_forcings` sets the start date (`RUN_STARTDATE`), the run length (`STOP_N` days)
  and `CALENDAR` from `date_range`, so one `./case.submit` runs the whole range. The forcing
  files cover only that range.
- To run the range in several jobs, shorten each job and resubmit:
  `./xmlchange STOP_N=90,RESUBMIT=3` runs 360 days as four 90-day jobs. CESM sets
  `CONTINUE_RUN=TRUE` on each resubmission, so each job starts from the last restart. Keep
  `STOP_N` × (`RESUBMIT` + 1) within the range. To continue by hand,
  `./xmlchange CONTINUE_RUN=TRUE` and `./case.submit` again.
- To run past the range, the case needs forcing for a longer `date_range`: save it as YAML
  ({ref}`case-dump`), set a later end date and new paths, and create a new case from it.

Everything else about building and running is in the
[CESM documentation](https://escomp.github.io/CESM/).

(case-dump)=
## Save a case as YAML

`crocodash dump` prints a case as a recipe ({ref}`cli-recipe`). Its `grid`, `topo` and
`vgrid` point at the case's own files, so the domain stays the same. Use it to make a variant:

```bash
crocodash dump --caseroot /path/to/cases/panama > panama2.yaml
# set new caseroot and inputdir paths, change what you need
crocodash create --config panama2.yaml
```

(cli-sharing)=
## Share and copy cases

A copied case keeps the changes made after creating it: `xmlchange` calls, `user_nl_*`
parameters, SourceMods and extra XML files. The new caseroot and inputdir are deleted and
recreated if they already exist.

| To | Python (`CrocoDash.shareable`) | Command |
|---|---|---|
| Package a case for someone else | `CaseBundle(...).bundle` | `crocodash bundle` |
| Create a case from a bundle | `ForkBundle(...).fork` | `crocodash fork` |
| Copy a case on the same machine | `duplicate_case` | `crocodash duplicate` |

### Package a case for someone else

`bundle` writes `<output_dir>/<case name>_case_bundle` with the recipe, ocean input files and
your CESM changes, found by diffing against a temporary reference case.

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

### Create a case from a bundle

`fork` recreates the case on the recipient's machine. Grid, bathymetry, forcing files and
CESM changes come from the bundle.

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

### Copy a case on the same machine

`duplicate` copies a case to new paths, with its CESM root, machine and project.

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

Reference: {ref}`Python API <api-reference>` · {ref}`crocodash command <cli-reference>` · Background: {ref}`how CrocoDash works <explanation>`
