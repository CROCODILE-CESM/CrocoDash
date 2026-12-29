# How-To Guides

```{toctree}
:caption: Domain
:maxdepth: 1

grids
bathymetry
```

```{toctree}
:caption: Case
:maxdepth: 1

case_setup
Ocean + Waves <tutorial-ocn-wav>
Ocean + Waves + Sea Ice <tutorial-ocn-wav-ice>
```

```{toctree}
:caption: Forcings
:maxdepth: 1

configure_forcings
process_forcings
```

```{toctree}
:caption: Run and share
:maxdepth: 1

cli_workflow
template
shareable
container
```

```{toctree}
:caption: Advanced
:maxdepth: 1

nesting_demo
interior_obc_segments
```

## Frequently needed info

### "How do I set up a regional MOM6 case?"
Follow the four workflow pages in order, or see the [Tutorials & Gallery](https://crocodile-cesm.github.io/CrocoGallery/) for worked examples.

### "What compset should I use?"
See [Compsets & Inputs](../reference/compsets_and_inputs.md) for the aliases CrocoDash ships with.

### "What forcing options does my compset require?"
After you instantiate your `Case`, CrocoDash prints the required configurators.
You can also query the registry directly — see [Configure Forcings](../explanation/3a_configure_forcings.md).

### "What raw datasets are available?"
See [Datasets](../reference/datasets.md).

### "How do I change a MOM6 input parameter?"
See the `user_nl_mom` section of [Compsets & Inputs](../reference/compsets_and_inputs.md).

### "Where are the working examples?"
[CrocoGallery](https://crocodile-cesm.github.io/CrocoGallery/) — notebooks and
end-to-end demos.
