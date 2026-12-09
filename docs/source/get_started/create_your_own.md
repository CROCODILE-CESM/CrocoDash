---
html_theme.sidebar_secondary.remove: true
---

(recipe-builder)=
# Create your own

A recipe is one YAML file for the whole case: grid, bathymetry, vertical grid, the CESM case and
its forcing. `crocodash create` turns it into a case, with no Python.

## Build the recipe

Go through the steps with **Next**; **Update** refreshes a step after you pick another grid
source or product. The recipe beside the form follows as you go; download it at any point. Required values you leave blank (your CESM checkout, a bathymetry file) are written as
`FILL IN WHEN READY`: replace them in the file before you run it. `crocodash create` stops and
lists any left. Optional values go in the recipe only when you change them.

```{raw} html
<iframe src="https://crocodash.k8s.ucar.edu/" title="CrocoDash recipe builder"
        style="width: 100%; height: 900px; border: 1px solid #ccc; border-radius: 4px;"></iframe>
```

The builder runs on a server at NCAR. If it doesn't load, or to run it on your own machine, use
`crocodash explore`. In Jupyter, start it with `--no-browser`, then
`from CrocoDash.server import show; show()`.

### What is easy to miss

- **Grid:** `subgrid_from_supergrid` cuts your domain out of a bigger grid file, `from_projection`
  makes polar grids and `from_center` a rotated box ({ref}`grids-subset-supergrid`). For a
  hand-made grid, save it in Python and use `from_supergrid_file`. `cyclic_x` makes the grid
  periodic east-west ({ref}`grids-horizontal`).
- **Bathymetry:** `from_dataset` regrids a dataset such as GEBCO onto your grid and fills small
  channels and lakes ({ref}`topo-remap`). Make hand edits (open a strait, deepen a channel) in
  the TopoEditor in Python, save the result and use `depth_via_topog_file` ({ref}`topo-editor`).
  `min_depth` masks every cell shallower than it as land.
- **Vertical grid:** leave `depth` blank to use the deepest point of your topography.
  `hyperbolic` puts thin layers near the surface and thick ones at depth, the usual choice for a
  realistic case ({ref}`grids-vertical`).
- **Case:** the compset decides which forcings the next step asks for: sea ice, waves, runoff and
  BGC each add their own ({ref}`explanation`). `ntasks_ocn`, `job_queue` and
  `job_wallclock_time` set the processor layout and the batch job ({ref}`processor-layout`). MOM6
  parameters are changed after creation, in `user_nl_mom` ({ref}`case-mom6-parameters`).
- **Forcings:** `boundaries` left out are closed walls; list only the sides open to the ocean
  ({ref}`forcings-date-range`). `get_glorys_data_from_rda` reads GLORYS on GLADE; elsewhere
  `get_glorys_data_script_for_cli` writes a download script to run first
  ({ref}`forcings-data-products`). Tides, chlorophyll and river runoff are optional forcings most
  realistic cases want.

## Create the case

```bash
crocodash create --config recipe.yaml
```

- `create` checks the recipe, makes the grids, the CESM case and its forcing configuration, then
  processes the forcing.
- The caseroot and inputdir must not exist. `--override` deletes both first, with the CESM build
  and run directories and any processed forcing.
- `--configure-only` stops before processing, to process in a batch job instead
  ({ref}`processing`).
- With a download script (`get_glorys_data_script_for_cli`), `create` stops after writing it: run
  the script, then the command it prints.

Then {ref}`build and run <build-and-run>` the case.

## Use grids you made in Python

A hand-edited grid, bathymetry or vertical grid is made in Python ({doc}`../how_to/domain`). Save them and
point the recipe at the files:

```yaml
grid:
  source: from_supergrid_file
  file_path: /path/to/ocean_hgrid.nc
topo:
  min_depth: 10.0
  source: depth_via_topog_file
  file_path: /path/to/ocean_topog.nc
vgrid:
  type: from_vgrid_file
  file_path: /path/to/vgrid.nc
```

The full format is in {ref}`cli-recipe`.
