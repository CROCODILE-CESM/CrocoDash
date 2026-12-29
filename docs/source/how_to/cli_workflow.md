# Running CrocoDash from the CLI

CrocoDash cases can be set up entirely from the command line using a YAML config file, no Python scripting required.

The workflow is three steps:

```bash
# 1. Get a starter config
crocodash template --output my_case.yaml

# 2. Edit it (fill in paths, domain, compset, etc.)
vim my_case.yaml

# 3. Create the case
crocodash create --config my_case.yaml
```

Add `--machine glade` to `template` to pre-fill known dataset paths for GLADE (Derecho/Casper):

```bash
crocodash template --output my_case.yaml --machine glade
```

This is the starter file `crocodash template` writes, so you can also copy it from here:

```{literalinclude} ../reference/starter_case.yaml
:language: yaml
```

---

## Round-tripping an existing case

If you already have a CrocoDash case and want to reproduce or modify it, `dump` reconstructs the YAML from the case's state files:

```bash
crocodash dump --caseroot /path/to/my_case > my_case.yaml
```

Edit the output and re-run with `crocodash create --config my_case.yaml --override`.

:::{warning}
`--override` deletes the existing `caseroot` and `inputdir` first, generated forcings
included. To keep the original case, change `caseroot` and `inputdir` in the YAML
before re-running.
:::

---

## Case templates (`--kind case`)

```bash
# Jupyter notebook with <KEY> placeholders for manual editing
crocodash template --output my_case.ipynb

# Jupyter notebook with GLADE (Derecho/Casper) paths pre-filled
crocodash template --output my_case.ipynb --machine glade

# Python script with GLADE paths pre-filled
crocodash template --output my_case.py --machine glade

# YAML config with GLADE paths pre-filled
crocodash template --output my_case.yaml --machine glade

# Start from a different gallery notebook instead of the default
crocodash template --output my_marbl_case.ipynb --machine glade \
  --notebook crocodash.projects.marbl

# See every notebook you can start from
crocodash template --list-notebooks
```

---

## Submitting forcing extraction to a PBS queue

Forcing extraction (`crocodash process`) can be slow enough that it shouldn't run
on a login node. Get a starter PBS submission script with `--kind pbs`:

```bash
crocodash template --output submit_forcings.pbs
```

Fill in your project code and caseroot, then `qsub submit_forcings.pbs`.
