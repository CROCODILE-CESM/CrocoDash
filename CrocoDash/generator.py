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

# The same JS/CSS the server (/static) and the docs page use; read at call
# time, so editing them and re-running the cell picks up changes.
_STATIC = Path(__file__).parent / "static"


def generator_html(port: int = 8766) -> str:
    """Return a self-contained HTML string for the YAML recipe builder.

    The JS builds the form inside ``<div id="croc-gen">`` from the server's
    ``/api/data``.

    Parameters
    ----------
    port : int
        Port the CrocoDash server is listening on (default 8766).
    """
    css = (_STATIC / "croc_generator.css").read_text()
    js = (_STATIC / "croc_generator.js").read_text()
    return (
        f"<style>{css}</style>\n"
        f'<div id="croc-gen" data-server="http://localhost:{port}">'
        '<pre id="croc-yaml">Start the server (crocodash explore), '
        "then re-run this cell.</pre></div>\n"
        f"<script>{js}</script>"
    )


def show(port: int = 8766):
    """Display the YAML recipe builder in a Jupyter cell.

    Parameters
    ----------
    port : int
        Port the CrocoDash server is listening on (default 8766).
    """
    from IPython.display import HTML

    return HTML(generator_html(port))
