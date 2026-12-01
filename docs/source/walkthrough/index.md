(walkthrough)=
# Walkthrough

This walkthrough builds a small regional MOM6 case from scratch: a grid, a bathymetry, a
vertical grid, a CESM case, and its initial and boundary conditions. It uses synthetic data,
so it runs anywhere CrocoDash and CESM are installed, in a few minutes.

It runs every time these docs are built. The plots and file listings on the page are what
the code produced, and if a CrocoDash change breaks a step, the docs build fails.

::::{grid} 1 1 2 2
:gutter: 3

:::{grid-item-card} Your first regional case
:link: first_case
:link-type: doc

Grid → topography → vertical grid → case → forcings, then the YAML recipe that recreates
the same case.
:::

:::{grid-item-card} A real case on NCAR machines
:link: https://crocodile-cesm.github.io/CrocoGallery/latest/crocodash/tutorial-ocn/

The CROCODILE tutorial in the Gallery: real bathymetry and GLORYS forcing, then build and
run on Derecho.
:::
::::

Each step links to the {ref}`user guide <user-guide>` page that covers it in depth. To see
every option a step offers, use {ref}`explore`.

```{toctree}
:hidden:

first_case
```
