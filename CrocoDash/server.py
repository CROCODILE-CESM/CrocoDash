"""Local server for the recipe builder: ``crocodash explore``.

``GET /`` serves the builder page, ``GET /api/data`` its data
(`CrocoDash.builder.builder_data`, read once at startup, with compsets from
``$CESMROOT``) and ``/static`` its JS and CSS, the same files the docs page
loads. All state lives in the browser. In Jupyter, `show` embeds the page.

Requires fastapi and uvicorn: ``pip install fastapi "uvicorn[standard]"``.
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from CrocoDash.builder import builder_data

PORT = 8766
STATIC_DIR = Path(__file__).parent / "static"
DOCS_URL = "https://crocodile-cesm.github.io/CrocoDash/latest/"

_PAGE = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>CrocoDash recipe builder</title>
<link rel="stylesheet" href="/static/croc_generator.css">
<style>body {{ font-family: system-ui, sans-serif; margin: 1.5em auto; max-width: 80em; padding: 0 1em; }}</style>
</head>
<body>
<h1>CrocoDash recipe builder</h1>
<div id="croc-gen" data-src="/api/data" data-docs="{DOCS_URL}"></div>
<script src="/static/croc_generator.js"></script>
</body>
</html>
"""

_cache: dict = {}


@asynccontextmanager
async def lifespan(app):
    _cache["data"] = builder_data()
    yield


app = FastAPI(title="CrocoDash recipe builder", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", response_class=HTMLResponse)
def index():
    return _PAGE


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/data")
def data():
    return _cache["data"]


def show(port: int = PORT, height: int = 900):
    """Embed the recipe builder in a Jupyter cell.

    The server must be running (``crocodash explore --no-browser``) and
    reachable from the browser at ``localhost:<port>``.

    Examples
    --------
    >>> from CrocoDash.server import show
    >>> show()
    """
    from IPython.display import IFrame

    return IFrame(f"http://localhost:{port}/", width="100%", height=height)
