# CrocoDash

CrocoDash sets up regional [MOM6](https://github.com/mom-ocean/MOM6) ocean configurations
inside [CESM](https://www.cesm.ucar.edu/): you describe a domain and a compset in Python or
YAML, and CrocoDash builds the grids, creates the CESM case and prepares its forcing. It is
part of the [CROCODILE project](https://github.com/CROCODILE-CESM).

```{mermaid}
flowchart LR
    G["Grid"] --> T["Topography"] --> V["Vertical grid"] --> C["Case<br/>(compset)"] --> F["configure_forcings"] --> P["process_forcings"] --> R["Build and run<br/>in CESM"]
```

::::{grid} 1 2 3 3
:gutter: 3

:::{grid-item-card} Walkthrough
:link: walkthrough
:link-type: ref

Build a small regional case from start to finish with synthetic data. Every step runs
when these docs are built, so the outputs you see are real.
:::

:::{grid-item-card} Explore options
:link: explore
:link-type: ref

Pick how to build your grid and bathymetry, and pick a compset to see which forcings it
needs, with a `configure_forcings` call ready to paste.
:::

:::{grid-item-card} User guide
:link: user-guide
:link-type: ref

How to do each step: grids, bathymetry, case setup, configuring and processing forcings,
the command line, sharing cases.
:::

:::{grid-item-card} Install
:link: installation
:link-type: doc

Install CrocoDash and the CESM version it builds against, on NCAR machines, a laptop, or
in a container.
:::

:::{grid-item-card} Reference
:link: reference
:link-type: ref

The Python API, the `crocodash` command, every forcing configurator's arguments, and the
data products CrocoDash can read.
:::

:::{grid-item-card} Gallery
:link: https://crocodile-cesm.github.io/CrocoGallery/

Full examples and science use cases: the CROCODILE tutorial, Bering Sea and Antarctic
setups, nesting, data assimilation and model–observation comparison.
:::
::::

## Get help

- Something not working? Search the
  [common errors thread](https://github.com/CROCODILE-CESM/CrocoDash/discussions/84) and
  [Discussions](https://github.com/CROCODILE-CESM/CrocoDash/discussions), or open an
  [issue](https://github.com/CROCODILE-CESM/CrocoDash/issues).
- Using CrocoDash in your work? Tell us in this
  [2-minute form](https://forms.gle/UsgxpqCTyHGn4sLJ9), and cite it with the repository's
  `CITATION.cff` ("Cite this repository" on [GitHub](https://github.com/CROCODILE-CESM/CrocoDash)).

CrocoDash is released under the
[Apache 2.0 License](https://github.com/CROCODILE-CESM/CrocoDash/blob/main/LICENSE.md).

```{toctree}
:hidden:
:maxdepth: 2

Install <installation>
Walkthrough <walkthrough/index>
Explore options <explore/index>
User guide <for_users/index>
Reference <reference/index>
Developers <for_developers/index>
```
