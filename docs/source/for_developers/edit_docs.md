# Writing documentation

The CrocoDash docs are built with [Sphinx](https://www.sphinx-doc.org/) and written in
[MyST Markdown](https://myst-parser.readthedocs.io/) (Markdown with Sphinx directives). Full
examples and science use cases live in a separate site,
[CrocoGallery](https://crocodile-cesm.github.io/CrocoGallery/) (a Jupyter Book); anything that
answers "how do I use CrocoDash, or a part of it?" belongs here instead.

## What goes where

| Folder | What it holds | Written by |
|---|---|---|
| `index.md` | Landing page and the top navigation bar (its toctree) | hand |
| `explore/index.md` | The compset picker: its data is **generated**, `_static/compset_picker.js` shows it | hand page + generated data |
| `walkthrough.ipynb` | The walkthrough, run on every build | hand (notebook without outputs) |
| `for_users/` | Advanced: one page per step (domain, case, forcings, command line), plus the reference tables | hand |
| `reference/api.md` | The curated list of public objects | hand; pages under `reference/generated/` are **generated** |
| `reference/cli.md` | The `crocodash` command | **generated** from `cli.build_parser()` |
| `reference/forcing_configurators.md` | Every configurator's arguments | **generated** |
| `for_users/datasets.md` | Data products and access methods | hand intro + **generated** tables |
| `for_developers/` | Architecture and extension guides | hand |
| `_generate/explorer.py` | Writes the generated pages above from the forcing and product registries | hand |

Generated files are gitignored and rewritten before each build, so a new configurator, argument,
data product, access method or compset appears in the docs without editing a page.

The compset picker is the only JavaScript on the site, about 170 lines that only display the data
`explorer.py` writes; all logic stays in Python. CI checks it with
`docs/check_compset_picker.py`, which clicks through every compset and optional forcing in a
headless browser and fails on any JavaScript error. Run it locally with
`python docs/check_compset_picker.py _build` (needs playwright). To change what
they say, change the code: a configurator's `input_params` comments, an `@accessmethod`'s
`description` and `how_to_use`, a product's `description`. Compsets come from CESM's MOM_interface
(`$CESMROOT/components/mom/cime_config/config_compsets.xml`).

## Building the docs

Use the CrocoDash conda environment, from the repository root.

Quick build, without running the walkthrough:

```bash
sphinx-build -D nb_execution_mode=off docs/source _build
```

Full build, as CI does it. The walkthrough creates a real case, so it needs a CESM checkout and
your machine name (and a project code on NCAR machines):

```bash
export CESMROOT=/path/to/CESM CIME_MACHINE=derecho PROJECT=<project code>
sphinx-build docs/source _build
```

Without `CESMROOT`, the compset pages are replaced by a note. Open `_build/index.html` to look at
the result.

## Writing pages

- Use MyST: `{ref}` for labels, `{doc}` for pages, `{py:class}`, `{py:meth}` and `{py:func}` for
  the API. Give sections that other pages or sites link to an explicit label, e.g.
  `(forcings-tides)=` above the heading, and never rename one (CrocoGallery links to them).
- Show both interfaces with synced tabs so a reader picks Python or YAML once per page:

  ````md
  ::::{tab-set}
  :sync-group: interface

  :::{tab-item} Python
  :sync: python
  ```python
  case.configure_forcings(date_range=[...])
  ```
  :::

  :::{tab-item} YAML
  :sync: yaml
  ```yaml
  forcings:
    date_range: [...]
  ```
  :::
  ::::
  ````

- Cards, grids and dropdowns come from [sphinx-design](https://sphinx-design.readthedocs.io/).
- Code in `.md` pages is not run. Check it against the code when you change an API.

## Notebooks

Notebooks are committed **without outputs** and run by [myst-nb](https://myst-nb.readthedocs.io/)
on every build. A failing cell fails the build, which is the point: the walkthrough on the site is
always one that ran. Cell tags control what readers see: `hide-input` (plots), `hide-output` (long
logs), `remove-cell`. Clear outputs before committing (`jupyter nbconvert --clear-output --inplace`).

If a notebook can't run in CI for a reason outside CrocoDash (a CESM or network outage), set the
repository variable `DOCS_NB_EXECUTION` to `off`, which builds the docs without running notebooks,
and open an issue.

## Docstrings

The API reference is built from docstrings with [numpydoc](https://numpydoc.readthedocs.io/).
Keep docstrings short: one line when the name and signature already say what it does (e.g.
`ProductRegistry.list_products`). Add numpy sections (`Parameters`, `Returns`, `Raises`) only for
what the signature doesn't show: units, allowed values, side effects, errors a caller should handle.
To add an object to the reference, list it in `reference/api.md`. The build warns about listed
objects with no docstring and about documented parameters that don't exist.

Forcing configurators are described by their `input_params` comments, which the forcing reference
and the compset pages show. Keep those comments precise.

## Diagrams

Diagrams are inline ```` ```{mermaid} ```` blocks, rendered by `sphinxcontrib.mermaid`.

## Raw data checks

A nightly workflow (`raw_data_access_testing.yml`) checks that every data source is reachable and
publishes https://crocodile-cesm.github.io/CrocoDash/reports/raw_data_status.html. Its code is
`docs/source/raw_data_access/check_raw_data.py` (with `generate_info.py`); that folder isn't part of
the docs build.

## Publishing

`.github/workflows/deploy_sphinx_docs.yml` builds the docs on every pull request and push to main,
and pushes the HTML to a folder on the `gh-pages` branch: `/latest/` for main, `/pr-<number>/` for
a pull request (linked in a comment on the PR). GitHub Pages serves everything on `gh-pages`, so a
hand-made folder such as `/workshop/` is served too. The site root redirects to `/latest/`.
