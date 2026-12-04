(reference)=
# Reference

Generated from the code, so it matches this version of CrocoDash. For how the pieces fit together,
see {ref}`explanation`.

- {ref}`Python API <api-reference>`: every public class and function
- {ref}`The crocodash command <cli-reference>`: every subcommand and option
- {ref}`Compsets and forcing arguments <forcing-reference>`: the regional compsets and what each
  forcing configurator takes
- {doc}`Data products <datasets>`: the datasets CrocoDash reads and the functions that fetch them
- {doc}`Talks and videos <additional_resources>`
- {ref}`Glossary <glossary>` and {ref}`changelog <changelog>`, below

```{toctree}
:hidden:

api
cli
forcing_configurators
Data products <datasets>
Talks and videos <additional_resources>
```

(glossary)=
## Glossary

```{glossary}
access method
  A function that fetches a {term}`data product`, chosen with `function_name`, e.g.
  `get_glorys_data_from_rda`.

bathymetry
topography
  The ocean depth on the grid (`Topo`). Cells shallower than `min_depth` become land.

caseroot
  The CESM case directory: XML settings, `user_nl_*` files, build and submit scripts, and
  CrocoDash's `_crocodash_state.json`.

compset
  The models a CESM case runs, one per component, plus a time period. Given as a {term}`long name`
  or a {term}`compset alias`.

compset alias
  A short name CESM defines for a {term}`long name`, e.g. `CR_JRA`. See {ref}`compset-reference`.

configurator
  The class behind one forcing type: which compsets need it and which `configure_forcings`
  arguments it takes. See {ref}`forcing-reference`.

data product
  A dataset CrocoDash can read, such as GLORYS or GEBCO, chosen with `product_name`. See
  {doc}`datasets`.

DATM
  CESM's data atmosphere: it reads atmospheric forcing, such as JRA, from files instead of running
  an atmosphere model.

DROF
  CESM's data runoff: it reads river runoff, such as GLOFAS, from files and passes it to the ocean.

IC
initial conditions
  The ocean state a run starts from (`ic` in `crocodash process`).

inputdir
  Where CrocoDash writes the model's input files: grids, bathymetry and forcing. It sits outside
  the {term}`caseroot`.

long name
  A {term}`compset` written out in full, e.g.
  `1850_DATM%JRA-1p5-2023_SLND_DICE%SSMI_MOM6%REGIONAL_SROF_SGLC_SWAV`.

OBC
open boundary conditions
  The ocean state imposed along the domain's open edges through the run (`bc` in
  `crocodash process`).

PE layout
  How CESM spreads its components over processors (MPI tasks); `./pelayout` in the caseroot shows
  it. CrocoDash picks one from the number of ocean points unless you pass `ntasks_ocn`.

supergrid
  MOM6's horizontal grid file, at twice the model's resolution so it holds cell centres, corners
  and edges.

vertical grid
  The layer thicknesses from the surface to the bottom (`VGrid`).
```

(changelog)=
## Changelog

The [semi-official changelog](https://github.com/CROCODILE-CESM/CrocoDash/discussions/138) is a
GitHub discussion.
