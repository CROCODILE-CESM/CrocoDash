(own-domain)=
(explore)=
(explore-compsets)=
(cli-guide)=
# Set up your own domain

:::{admonition} Before you start
:class: tip

**You'll build:** a regional MOM6 case for your region and dates, from one YAML file.

**You need:** CESM and CrocoDash {ref}`installed <installation>`, a machine CESM runs on, and
ideally the {ref}`demo <walkthrough>` run once.

**Takes:** minutes to create the case; fetching forcing for a large domain can take hours.
:::

## 1. Pick a compset and forcings

Pick your components to get the compset, its `atm_grid_name`, the forcings it needs and a
`forcings:` section for step 3 (YAML tab); tick an optional forcing to add its arguments.

```{include} _compset_picker.md
```

(cli-templates)=
## 2. Get the template

```bash
crocodash template --output case.yaml --machine glade
```

- `--machine glade` fills in dataset paths on NCAR's GLADE, such as `<GEBCO>`; without it the
  placeholders stay. Other machines are for workshops and testing.
- The `--output` suffix picks the format: `.yaml` this file, `.pbs` a batch script (step 5),
  `.ipynb` a [CrocoGallery](https://crocodile-cesm.github.io/CrocoGallery/) notebook, anything
  else that notebook as a script. `--list-notebooks` and `--notebook <ID>` pick the notebook;
  change the project code in it to yours.

:::{dropdown} The template
```{literalinclude} ../../../gallery/crocodash/advanced/starter_case.yaml
:language: yaml
```
:::

(cli-recipe)=
## 3. Edit it

`grid`, `topo` and `vgrid` make the domain; `case` holds the `Case` arguments and `forcings` the
`configure_forcings` arguments. The comments explain each key.

- Fill in `<CESM>`, `<casedir>` and `<inputdir>` (`~` is expanded), `project` and the case
  name.
- Set `compset` and `atm_grid_name` from step 1, replace `forcings` with the picker's section and
  fill in its `<...>` values.
- `function_name: get_glorys_data_from_rda` reads GLORYS on GLADE; elsewhere,
  `get_glorys_data_script_for_cli` writes a download script.

The older `topo.source: {type: flat|dataset|from_file, ...}` form is still read.
The {ref}`recipe builder <yaml-generator>` writes this format for you.

For a domain YAML can't build, make that piece in Python, save it, and point the YAML at the file:

| Section | YAML builds | Anything else |
|---|---|---|
| `grid` | A box from extent and resolution, or a file (`supergrid_path`) | {ref}`Subsets <grids-subset-supergrid>`, {ref}`polar grids <grids-polar>`; save with `grid.write_supergrid(path)` |
| `topo` | `source:` any `Topo.set_<source>` mom6_forge lists: `flat`, `from_dataset` (e.g. GEBCO), `depth_via_topog_file`, `spoon`, `bowl`; the other keys are that method's arguments | {ref}`Hand edits <topo-editor>`, {ref}`idealized shapes <topo-synthetic>`; save with `topo.write_topo(path)` |
| `vgrid` | `type:` `uniform`, `hyperbolic` or `from_vgrid_file`; the other keys are that `VGrid` method's arguments | {ref}`Other vertical grids <grids-vertical>`; save with `vgrid.write(path)` |

## 4. Create it

```bash
crocodash create --config case.yaml
```

- `create` checks the file's sections and keys, makes the grids, the CESM case and its forcing
  configuration, then processes the forcing.
- The caseroot and inputdir must not exist. `--override` deletes both first, with the CESM build
  and run directories and any processed forcing.
- `--configure-only` stops before processing, so step 5 can run as a batch job.
- With a download script, `create` stops after writing it: run the script, then the command it
  prints.

## 5. Process the forcings

If `create` stopped before processing:

```bash
crocodash process --caseroot /path/to/caseroot --all
```

For a long fetch, use a compute node: `crocodash template --output submit_forcings.pbs --machine
glade` writes a PBS script. Fill in `<PROJECT_CODE>` and `<caseroot>`, raise `ncpus` and `mem`
for a large domain, then `qsub` it. A rerun resumes where a failed one stopped. More:
{ref}`processing`.

## 6. Build and run

In the caseroot, run `./case.build`, then `./case.submit`. More: {ref}`build-and-run`.
