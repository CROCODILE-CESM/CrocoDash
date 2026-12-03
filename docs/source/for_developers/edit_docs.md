# Writing documentation

The CrocoDash docs are built with [Sphinx](https://www.sphinx-doc.org/) and written in
[MyST Markdown](https://myst-parser.readthedocs.io/) (Markdown with Sphinx directives). Full
examples and science use cases live in a separate site,
[CrocoGallery](https://crocodile-cesm.github.io/CrocoGallery/) (a Jupyter Book); anything that
answers "how do I use CrocoDash, or a part of it?" belongs here instead.

## What goes where

| Path | What it holds | Written by |
|---|---|---|
| `index.md` | Landing page and the top navigation bar (its toctree) | hand |
| `get_started/` | Tutorials: install (`index.md`), the demo (`demo.ipynb`, run on every build) and `own_domain.md` | hand; `own_domain.md` includes the compset picker, `_compset_picker.md`, which is **generated** |
| `how_to/` | How-to guides, one task per page | hand |
| `explanation/` | How CrocoDash works, and why | hand |
| `reference/api.md` | The curated list of public objects | hand; pages under `reference/generated/` are **generated** by autosummary |
| `reference/cli.md` | The `crocodash` command | **generated** from `cli.build_parser()` by sphinx-argparse |
| `reference/forcing_configurators.md` | The regional compsets and every configurator's arguments | **generated** |
| `reference/datasets.md` | Data products and access methods | hand intro + **generated** tables (`_datasets_tables.md`) |
| `reference/index.md` | Reference overview, glossary and changelog link | hand |
| `for_developers/` | Architecture and extension guides | hand |
| `_generate/explorer.py` | Writes the generated files from the forcing and product registries and CESM's XML | hand |

`explorer.py` writes `get_started/_compset_picker.md`, `reference/forcing_configurators.md` and
`reference/_datasets_tables.md` before each build. They are gitignored, so a new configurator,
argument, data product, access method or compset appears in the docs without editing a page.
`conf.py` excludes `**/_*.md`: a file whose name starts with `_` is a piece that the page next to
it includes, not a page of its own.

To change what the generated pages say, change the code: a configurator's `input_params`
comments, an `@accessmethod`'s `description` and `how_to_use`, a product's `description`. Compsets
come from CESM's MOM_interface (`$CESMROOT/components/mom/cime_config/config_compsets.xml`).

Apart from a small banner script (`_static/announcement.js`), the compset picker is the only
JavaScript on the site: `_static/compset_picker.js`, about 170 lines that only display the data
`explorer.py` writes; all logic stays in Python. CI checks it with `docs/check_compset_picker.py`,
which clicks through every compset and optional forcing in a headless browser and fails on any
JavaScript error. Run it locally with `python docs/check_compset_picker.py _build` (needs
playwright).

## Which section does my page go in?

The sections follow [Diátaxis](https://diataxis.fr/): each page serves one kind of need.

| The reader is… | Section |
|---|---|
| learning by doing, start to finish | `get_started/` (tutorial) |
| doing a task they already have in mind | `how_to/` (one task per page) |
| trying to understand how or why | `explanation/` |
| looking something up | `reference/` (generate it from the code where you can) |

Pages about CrocoDash's code, for contributors, go in `for_developers/`.

## Building the docs

Use the CrocoDash conda environment, from the repository root.

Quick build, without running the demo:

```bash
sphinx-build -D nb_execution_mode=off docs/source _build
```

Full build, as CI does it. The demo (`get_started/demo.ipynb`) creates a real case, so it needs a
CESM checkout and your machine name (and a project code on NCAR machines):

```bash
export CESMROOT=/path/to/CESM CIME_MACHINE=derecho PROJECT=<project code>
sphinx-build docs/source _build
```

Without `CESMROOT`, the compset picker and the compset table show a note instead. Open
`_build/index.html` to look at the result.

## Writing pages

- Use MyST: `{ref}` for labels, `{doc}` for pages, `{py:class}`, `{py:meth}` and `{py:func}` for
  the API. Give sections that other pages or sites link to an explicit label, e.g.
  `(forcings-tides)=` above the heading, and never rename one (CrocoGallery links to them). When a
  page moves, keep its labels and add the old path to `redirects` in `conf.py`.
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
on every build. A failing cell fails the build, which is the point: the demo on the site is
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
shows. Keep those comments precise.

## Diagrams

`sphinxcontrib.mermaid` renders inline ```` ```{mermaid} ```` blocks, but no page uses one: a table
or a list is usually clearer.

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
