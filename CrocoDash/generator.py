"""CrocoDash YAML recipe builder — Jupyter and standalone HTML front-end.

Usage in a notebook::

    from CrocoDash.generator import show
    show()   # requires crocodash explore (or uvicorn CrocoDash.server:app)

The form connects to the local server on port 8766 (same port as the docs
page).  Re-run the cell to refresh after JS or server changes.

``generator_html()`` returns the same content as a plain string, usable
anywhere that accepts HTML (a web page, an email, a saved file).
"""

from pathlib import Path

_HERE = Path(__file__).parent
_STATIC = _HERE.parent / "docs" / "source" / "_static"

_FORM = """\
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

  </div>

  <div id="croc-right">
    <strong>recipe.yaml</strong>
    <pre id="croc-yaml">Start the server (crocodash explore) then re-run this cell.</pre>
    <button id="croc-copy">Copy</button>
  </div>

</div>"""


def generator_html(port: int = 8766) -> str:
    """Return a self-contained HTML string for the YAML recipe builder.

    Parameters
    ----------
    port : int
        Port the CrocoDash server is listening on (default 8766).
    """
    css = (_STATIC / "croc_generator.css").read_text()
    js = (_STATIC / "croc_generator.js").read_text()
    if port != 8766:
        js = js.replace(
            'const SERVER = "http://localhost:8766";',
            f'const SERVER = "http://localhost:{port}";',
            1,
        )
    return f"<style>{css}</style>\n{_FORM}\n<script>{js}</script>"


def show(port: int = 8766):
    """Display the YAML recipe builder in a Jupyter cell.

    Parameters
    ----------
    port : int
        Port the CrocoDash server is listening on (default 8766).
    """
    from IPython.display import HTML

    return HTML(generator_html(port))
