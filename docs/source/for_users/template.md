# Templates

`crocodash template` writes a starter file to edit instead of starting from a blank page.
The templates come from the [CrocoGallery](https://crocodile-cesm.github.io/CrocoGallery/),
which is installed with CrocoDash. Every option is listed in the {ref}`cli-reference`.

## Pick the format

The suffix of `--output` decides what you get:

| `--output` | You get |
|---|---|
| `my_case.yaml` or `.yml` | A starter YAML recipe for `crocodash create` (see {ref}`cli-recipe`) |
| `my_case.ipynb` | A notebook, copied from a gallery notebook |
| `my_case.py`, or any other suffix | The same notebook as a Python script, with `# %%` cell markers |
| `submit_forcings.pbs` | A PBS script that runs `crocodash process` as a batch job |

```bash
crocodash template --output my_case.yaml --machine glade
crocodash template --output my_case.ipynb --machine glade
crocodash template --output submit_forcings.pbs
```

`--kind pbs` writes the PBS script to an output path with any other suffix.

## Fill in dataset paths: `--machine`

Templates mark the paths you need to fill in with placeholders such as `<GEBCO>`,
`<TPXO_H>` or `<CESM>`. `--machine glade` replaces the dataset placeholders with their
locations on NCAR's GLADE file system (Derecho and Casper). Without `--machine`, every
placeholder is left for you to fill in.

It leaves a few placeholders for you, because only you know them: `<CESM>` (your CESM
checkout), `<casedir>` and `<inputdir>` (where your cases and their input files go). In
notebook and script templates it also fills in the CROCODILE team's project code and
queue: change the project to your own allocation. The PBS script's `<PROJECT_CODE>` and
`<caseroot>` are always yours to fill in.

The paths for each machine are in `crocogallery/known_paths.json` in the CrocoGallery
repository. `glade` is the one for general use; the other entries are for CROCODILE
workshops and testing. An unknown name prints the ones that exist.

## Start from another notebook: `--notebook`

Notebook and script templates are copied from the gallery's basic tutorial
(`crocodash.tutorial-ocn`) unless you name another notebook:

```bash
crocodash template --list-notebooks
crocodash template --output my_marbl_case.ipynb --machine glade --notebook crocodash.projects.marbl
```

A notebook's ID is its path in the CrocoGallery repository with `/` replaced by `.` and no
extension: `crocodash/projects/marbl.ipynb` is `crocodash.projects.marbl`. The YAML and
PBS templates are single files, so `--notebook` doesn't apply to them; `template` says so
if you pass it.
