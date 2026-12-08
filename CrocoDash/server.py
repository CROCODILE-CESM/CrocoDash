"""The recipe builder's backend: ``crocodash explore`` runs it locally, and
``deploy/`` hosts it for the docs page.

- ``GET /api/schema``: the grid, topo, vgrid and case sections
  (`CrocoDash.recipe.recipe_schema`).
- ``POST /api/forcings``: the forcings section's arguments for a compset
  (`CrocoDash.recipe.forcing_specs`).
- ``POST /api/recipe``: the form as recipe YAML, with the keys still to fill
  in and the first problem `CrocoDash.recipe.validate_config_structure` finds.
- ``GET /`` and ``/static``: the builder page, with the JS and CSS the docs load.

Form values arrive as text: JSON (numbers, true/false, lists) or a YAML flow
list, or else the text itself. Requires fastapi and uvicorn
(``pip install fastapi "uvicorn[standard]"``).
"""

import dataclasses
import json
import os
from functools import cache
from pathlib import Path

import yaml
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from CrocoDash.recipe import (
    FILL_IN,
    forcing_specs,
    recipe_schema,
    unfilled,
    validate_config_structure,
)

PORT = 8766
STATIC_DIR = Path(__file__).parent / "static"
DOCS_URL = "https://crocodile-cesm.github.io/CrocoDash/latest/"
# Sites whose pages may call this server: the docs and their PR previews.
CORS_ORIGINS = os.environ.get(
    "CROCODASH_CORS_ORIGINS", "https://crocodile-cesm.github.io"
).split(",")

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
<div id="croc-gen" data-api="" data-docs="{DOCS_URL}"></div>
<script src="/static/croc_generator.js"></script>
</body>
</html>
"""

app = FastAPI(title="CrocoDash recipe builder")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class ForcingsRequest(BaseModel):
    compset: str
    values: dict[str, str] = {}


class RecipeRequest(BaseModel):
    sections: dict[str, dict[str, str]]


def _parse(text):
    """A form value as the recipe holds it."""
    text = text.strip()
    try:
        return json.loads(text)
    except ValueError:
        return yaml.safe_load(text) if text[:1] in "[{" else text


@app.get("/", response_class=HTMLResponse)
def index():
    return _PAGE


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/schema")
@cache
def schema():
    return recipe_schema()


@app.post("/api/forcings")
def forcings(req: ForcingsRequest):
    values = {k: _parse(v) for k, v in req.values.items() if v.strip()}
    return [dataclasses.asdict(s) for s in forcing_specs(req.compset, values)]


@app.post("/api/recipe")
def recipe(req: RecipeRequest):
    config = {
        section: {k: _parse(v) if v.strip() else FILL_IN for k, v in fields.items()}
        for section, fields in req.sections.items()
    }
    try:
        validate_config_structure(config)
        error = None
    except ValueError as e:
        error = str(e)
    return {
        "yaml": yaml.safe_dump(config, sort_keys=False),
        "fill_in": unfilled(config),
        "error": error,
    }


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
