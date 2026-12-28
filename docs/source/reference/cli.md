(cli-reference)=

# Command-line reference

Every `crocodash` subcommand and option, generated from the command's own argument parser. For
how the commands fit together, see {ref}`recipe-builder`.

(cli-recipe)=
## Recipe file

`crocodash create --config` reads a YAML recipe; `crocodash dump` writes one. The
{ref}`recipe builder <recipe-builder>` writes it for you.

| Section | Keys |
|---|---|
| `grid` | `name`, and `source`: `box` ({py:class}`~CrocoDash.grid.Grid` arguments: `lenx`, `leny`, `resolution`, `xstart`, `ystart`, ...) or a `Grid` class method (`from_center`, `from_projection`, `from_supergrid_file`, `subgrid_from_supergrid`, `from_esmf_mesh_file`). The other keys are its arguments |
| `topo` | `min_depth`, and `source`: a `Topo.set_<source>` method (`flat`, `from_dataset`, `depth_via_topog_file`, `spoon`, `bowl`). The other keys are that method's arguments |
| `vgrid` | `type`: a {py:class}`~CrocoDash.vgrid.VGrid` method (`uniform`, `hyperbolic`, `from_vgrid_file`). The other keys are its arguments; a missing `depth` is the topography's deepest point |
| `case` | {py:class}`~CrocoDash.case.Case` arguments. `cesmroot`, `caseroot`, `inputdir`, `compset` and `machine` are required; `~` is expanded |
| `forcings` | {py:meth}`~CrocoDash.case.Case.configure_forcings` arguments ({ref}`forcing-reference`). `date_range` is required |

The `grid` and `topo` sources and `vgrid` types are mom6_forge's
(`mom6_forge.yaml_schema.grid_sources()`, `topo_sources()` and `vgrid_types()`). A value starting
`FILL IN WHEN READY` is one the {ref}`recipe builder <recipe-builder>` left for you to replace;
`crocodash create` refuses the recipe until you do.

## Commands

```{eval-rst}
.. argparse::
   :module: CrocoDash.cli
   :func: build_parser
   :prog: crocodash
   :nodefaultconst:
```
