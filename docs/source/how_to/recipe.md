---
html_theme.sidebar_secondary.remove: true
---

(recipe-builder)=
# Create a case from a recipe

A recipe is one YAML file for the whole case: grid, bathymetry, vertical grid, the CESM case and
its forcing. `crocodash create` turns it into a case, with no Python.

## Build the recipe

Go through the steps. The recipe on the right grows as you go, and each step lists what is easy to
miss, with links to the details. Copy or download it at the end.

```{raw} html
<div id="croc-gen" data-src="../_static/croc_builder_data.json" data-docs="../">
  <noscript>The recipe builder needs JavaScript; the format is in the CLI reference.</noscript>
</div>
```

The compsets here are from CROCODILE's CESM. To use your own checkout's, run the builder locally:
`CESMROOT=/path/to/cesm crocodash explore`. In Jupyter, start it with `--no-browser`, then
`from CrocoDash.server import show; show()`.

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

## Use a domain the builder can't make

Subset and polar grids and hand-edited bathymetry are made in Python ({doc}`domain`). Save them and
point the recipe at the files:

```yaml
grid:
  supergrid_path: /path/to/ocean_hgrid.nc
topo:
  min_depth: 10.0
  source: depth_via_topog_file
  file_path: /path/to/ocean_topog.nc
vgrid:
  type: from_vgrid_file
  file_path: /path/to/vgrid.nc
```

The full format is in {ref}`cli-recipe`.
