# Command Line Interface

CrocoDash ships a `crocodash` command (installed automatically with `pip install -e .`) that lets you run the full case setup workflow from a YAML config file and inspect or share existing cases — no Python scripting required.

## Quick reference

```
crocodash template          --output my_case.{yaml,ipynb,py,pbs} [--machine glade] [--notebook ID]
crocodash create            --config mycase.yaml [--override]
crocodash dump              --caseroot /path/to/case
crocodash process  [--caseroot /path/to/case] [--all | --ic --bc ...]  [--skip ...]
crocodash bundle            --caseroot /path/to/case --output-dir /path/to/bundle_dir ...
crocodash fork              --bundle /path/to/bundle --caseroot ... --inputdir ... --cesmroot ... --machine ... --project ...
crocodash duplicate         --source /path/to/case --case /path/to/new_case --inputdir /path/to/new_inputdir
```

| Command | Purpose |
|---|---|
| `crocodash template` | Write a starter case file (`--kind case`, default: `.yaml` config, `.ipynb` notebook, or `.py` script) or a PBS submission script (`--kind pbs`) |
| `crocodash create` | Create a case from a YAML config |
| `crocodash dump` | Reconstruct YAML from an existing case |
| `crocodash process` | Run the forcing extraction for an existing case (`--all`, or per-component flags) |
| `crocodash bundle` | Package a case for sharing |
| `crocodash fork` | Create a new case from a bundle with guided editing |
| `crocodash duplicate` | Copy an existing case to a new location |

---

## `crocodash create`

Creates a new CrocoDash case end-to-end from a YAML config file. Equivalent to calling `recipe.create_case_from_yaml()`.

```bash
crocodash create --config mycase.yaml
crocodash create --config mycase.yaml --override   # overwrite existing caseroot/inputdir
```

### Starter Yaml

The template gives you a fully annotated YAML with all available options:

```{literalinclude} starter_case.yaml
:language: yaml
```

After `create` completes the caseroot contains a `_crocodash_state.json` recording all construction parameters, and `inputdir/extract_forcings/config.json` recording the forcing setup. These files are the source of truth for `dump`, `bundle`, and `fork`.

---

## `crocodash dump`

Prints a YAML representation of an existing case to stdout. The output can be saved, edited, and passed back to `create` — making `dump` the exact inverse of `create`.

```bash
# View the config for an existing case
crocodash dump --caseroot ~/croc_cases/mycase
```

The dumped YAML uses `supergrid_path`/`from_file` references pointing at the existing grid/topo/vgrid files. To create a fully independent copy, either update those paths or re-generate the grid from parameters.

---

## `crocodash template`

Writes a ready-to-use starter file — a YAML config, a notebook, a Python script,
or a PBS submission script.

```bash
crocodash template --output my_case.yaml --machine glade   # starter config
crocodash template --output my_case.ipynb --machine glade  # starter notebook
crocodash template --output submit_forcings.pbs            # PBS batch script
crocodash template --list-notebooks                        # available sources
```

| Flag | Description |
|------|-------------|
| `--output PATH` | Output path; its suffix picks the format. Required unless `--list-notebooks`. |
| `--kind {case,pbs}` | `case` (default) or `pbs`. A `.pbs` suffix selects `pbs` on its own. |
| `--machine NAME` | Pre-fill dataset paths for this machine (`glade`). Omit to leave `<KEY>` placeholders. |
| `--notebook ID` | Gallery notebook to render from (default `crocodash.projects.ocean_only`). |
| `--list-notebooks` | Print every available notebook ID and exit. |

For `--kind case`, the output *format* is picked by `--output`'s suffix: `.yaml`/`.yml` for a config, `.ipynb` for a notebook, anything else for a `.py` script.

The `.py` output extracts code cells directly from the gallery tutorial notebook — no separate template file to maintain. Cell boundaries are marked with `# %%`, making the file compatible with Jupytext and VS Code interactive Python.

### `--machine`

The `--machine` flag replaces `<KEY>` placeholders (e.g. `<GEBCO>`, `<TPXO_H>`) with real dataset paths for the given machine. The only registry shipped today is `glade`, which covers both Derecho and Casper. Omit the flag to leave placeholders and fill them in manually. It only applies to `--kind case` — the pbs template's placeholders (`<PROJECT_CODE>`, `caseroot`) aren't dataset paths, so `--machine` has no effect on `--kind pbs` output.

A few `known_paths.json` keys (`CESM`, `inputdir`, `casedir`) are also placeholder tokens rather than real paths, so they're always left as `<KEY>` for manual editing regardless of `--machine`.

### `--notebook` and `--list-notebooks`

`--kind case` templates are rendered from a **gallery notebook**, so you can
start from any of them rather than just the default tutorial
(`crocodash.projects.ocean_only`):

```bash
crocodash template --list-notebooks          # print every available ID
crocodash template --output my_case.ipynb --notebook crocodash.projects.ww3
```

IDs are the notebook's path in the CrocoGallery repo with `/` replaced by `.`
and the extension dropped — `crocodash/projects/marbl.ipynb` is
`crocodash.projects.marbl`.

`--notebook` only affects `--kind case` output formats that are rendered from a
notebook (`.ipynb` and `.py`). For `.yaml` and for `--kind pbs`, the template is
a standalone file and `--notebook` is ignored, with a message saying so.

`--output` is required unless you pass `--list-notebooks`.

### Available machines

Machine path registries are defined in `crocogallery/known_paths.json` inside the CrocoGallery repo. Today there is one: `glade`. To add a new environment (e.g. `"local"`, `"perlmutter"`), add a new top-level key with the relevant path mappings — no Python changes needed.

Passing an unknown machine name prints the available options:

```
KeyError: Unknown machine 'bogus'. Available: glade
```

### What gets filled in

| Placeholder | Description |
|---|---|
| `<GEBCO>` | GEBCO bathymetry file |
| `<TPXO_H>`, `<TPXO_U>` | TPXO tidal constituent files |
| `<CHL>` | Chlorophyll data file |
| `<MARBL_IC>` | MARBL BGC initial condition |
| ... | Other dataset paths in known_paths.json |

`<CESM>`, `<inputdir>`, and `<casedir>` are never filled in — always edit those manually.

---

## `crocodash process`

Runs the forcing extraction workflow for an existing CrocoDash case. This is equivalent to calling `case.process_forcings()` from Python, but can be invoked from any shell — including inside an HPC batch script.

```bash
# Run all configured forcing components
crocodash process --caseroot ~/croc_cases/mycase --all

# Run only specific components
crocodash process --caseroot ~/croc_cases/mycase --ic --bc

# Skip components even when running --all
crocodash process --caseroot ~/croc_cases/mycase --all --skip tides runoff

# Run from inside the extract_forcings/ directory — no --caseroot needed
cd ~/scratch/croc_input/mycase/extract_forcings
crocodash process --all
```

### Flags

| Flag | Description |
|------|-------------|
| `--config PATH` | Direct path to `config.json`. Takes precedence over `--caseroot`. |
| `--caseroot PATH` | Path to the CESM caseroot. Defaults to cwd if omitted. |
| `--all` | Enable all components that are present in `config.json`. |
| `--ic` | Initial conditions. |
| `--bc` | Boundary conditions. |
| `--bgcic` | BGC initial conditions (requires BGC forcing configured). |
| `--bgcironforcing` | BGC iron forcing. |
| `--bgcrivernutrients` | BGC river nutrients. |
| `--runoff` | Runoff-to-ocean mapping. |
| `--tides` | Tidal forcing. |
| `--chl` | Chlorophyll processing. |
| `--skip NAME...` | Skip one or more components by name (case-insensitive). |

:::{note}
`--skip` matches **component flag names** (`ic`, `bc`, `tides`, `chl`, `runoff`,
`bgcic`, `bgcironforcing`, `bgcrivernutrients`), not configurator names. Passing a
configurator name such as `--skip conditions` is silently ignored — the flags it
answers to are `ic` and `bc`. There is also no bare `--bgc` flag: BGC is three
separate components.
:::

### Auto-detection

If you `cd` into `inputdir/extract_forcings/` (the directory that contains `config.json`), you can run `crocodash process` without specifying `--caseroot` — it finds `config.json` in the current directory automatically.

---

## `crocodash bundle`, `fork`, `duplicate`

For sharing cases with others, see [Shareable Configuration](../how_to/shareable.md).

### Bundle

```bash
crocodash bundle \
  --caseroot /path/to/case \
  --output-dir /path/to/bundle_dir \
  --cesmroot /path/to/cesm \
  --machine derecho \
  --project PROJ123
```

`bundle()` calls `identify_non_standard_case_info()` automatically if you haven't
already. The bundle folder contains:

- `crocodash_case.yaml` — the full recipe (grid, topo, vgrid, case, forcings)
- `non_standard_case_info.json` — the diff
- `ocn/` — all ocean input files and grid files
- `user_nl_*`, `replay.sh`
- `xml_files/` and `SourceMods/` — any non-standard modifications

### Fork

```bash
# Interactive (guided YAML review + plan prompts)
crocodash fork \
  --bundle /path/to/bundle \
  --caseroot /path/to/new_case \
  --inputdir /path/to/new_inputdir \
  --cesmroot /path/to/cesm \
  --machine derecho \
  --project PROJ123

# Non-interactive plan (YAML review still runs)
crocodash fork \
  --bundle /path/to/bundle \
  --caseroot /path/to/new_case \
  --inputdir /path/to/new_inputdir \
  --cesmroot /path/to/cesm \
  --machine derecho \
  --project PROJ123 \
  --plan '{"xml_files": true, "user_nl": true, "source_mods": false, "xmlchanges": true}'
```

### Duplicate

```bash
crocodash duplicate \
  --source /path/to/existing_case \
  --case /path/to/new_case \
  --inputdir /path/to/new_inputdir
```
