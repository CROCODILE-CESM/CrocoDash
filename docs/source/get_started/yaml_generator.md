(yaml-generator)=
# YAML recipe builder

Fill in the form to build a `recipe.yaml` for `crocodash create --config recipe.yaml`.

:::{note}
The builder reads live data (topo sources, products, compset options) from a local server.
Start it first:

```bash
crocodash explore        # starts server + opens browser
```

If you already have the server running, just refresh this page.
:::

```{raw} html
<div id="croc-gen">

  <div id="croc-left">

    <fieldset>
      <legend>Case</legend>
      <div class="g-row">
        <label for="croc-name">Name</label>
        <input id="croc-name" value="my_case">
        <label for="croc-machine">Machine</label>
        <input id="croc-machine" value="derecho">
        <label for="croc-project">Project</label>
        <input id="croc-project" value="ncgd0011">
      </div>
    </fieldset>

    <fieldset>
      <legend>Compset</legend>
      <div id="croc-compset-fields" class="g-row"></div>
    </fieldset>

    <fieldset>
      <legend>Grid</legend>
      <div class="g-row">
        <label for="croc-lenx">East-west (°)</label>
        <input id="croc-lenx" type="number" value="10.0">
        <label for="croc-leny">North-south (°)</label>
        <input id="croc-leny" type="number" value="10.0">
        <label for="croc-resolution">Resolution (°)</label>
        <input id="croc-resolution" type="number" value="1.0" step="0.1">
        <label for="croc-xstart">West longitude (°)</label>
        <input id="croc-xstart" type="number" value="-60.0">
        <label for="croc-ystart">South latitude (°)</label>
        <input id="croc-ystart" type="number" value="30.0">
      </div>
    </fieldset>

    <fieldset>
      <legend>Topo</legend>
      <div class="g-row">
        <label>Source</label><div id="croc-topo-sel"></div>
        <label for="croc-min-depth">Min depth (m)</label>
        <input id="croc-min-depth" type="number" value="10.0">
      </div>
      <div id="croc-topo-section"></div>
    </fieldset>

    <fieldset>
      <legend>Vertical grid</legend>
      <div class="g-row">
        <label>Type</label><div id="croc-vgrid-sel"></div>
      </div>
      <div id="croc-vgrid-section"></div>
    </fieldset>

    <fieldset>
      <legend>Forcings</legend>
      <div class="g-row">
        <label for="croc-start">Start date</label>
        <input id="croc-start" type="date" value="2020-01-01">
        <label for="croc-end">End date</label>
        <input id="croc-end" type="date" value="2020-01-08">
      </div>
      <div id="croc-product-fields" class="g-row"></div>
    </fieldset>

  </div><!-- croc-left -->

  <div id="croc-right">
    <strong>recipe.yaml</strong>
    <pre id="croc-yaml">Start the server (crocodash explore) then refresh.</pre>
    <button id="croc-copy">Copy</button>
  </div>

</div><!-- croc-gen -->
```
