(yaml-generator)=
# YAML recipe builder

Fill in the form to build a `recipe.yaml` for `crocodash create --config recipe.yaml`.

:::{note}
The builder reads live data (topo sources, products, compset options) from a local server.
Start it first:

```bash
crocodash explore        # starts the server and opens the builder at localhost:8766
```

If you already have the server running, just refresh this page.

In Jupyter, start the server with `crocodash explore --no-browser`, then:

```python
from CrocoDash.server import show
show()
```
:::

```{raw} html
<div id="croc-gen">
  <pre id="croc-yaml">Start the server (crocodash explore), then refresh.</pre>
</div>
```

The topography and vertical-grid choices come from mom6_forge
(`mom6_forge.yaml_schema.topo_sources()` and `vgrid_types()`), so a new
`Topo.set_*` source shows up here without changes to CrocoDash. Fields marked
`*` are required; optional ones are written to the recipe only when you change
them from their default.
