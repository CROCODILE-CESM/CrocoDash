(explore)=
# Explore options

Not sure what's possible? These pages lay out every choice you make when you set up a case
and give you the code for the one you pick. They are built from CrocoDash's own code, so a
new compset, forcing type or argument appears here as soon as it exists.

::::{grid} 1 1 2 2
:gutter: 3

:::{grid-item-card} Build a domain
:link: explore-domain
:link-type: ref

Horizontal grid → topography → vertical grid. Every way to make each one, with a snippet
and its full list of arguments.
:::

:::{grid-item-card} Compsets and forcings
:link: explore-compsets
:link-type: ref

Every regional compset, which forcings it requires or allows, and a `configure_forcings`
call to start from, in Python and YAML.
:::
::::

When you know what you want, the {ref}`user guide <user-guide>` explains each step in depth,
and the {ref}`walkthrough <walkthrough>` shows a whole case being built.

```{toctree}
:hidden:

domain
compsets/index
```
