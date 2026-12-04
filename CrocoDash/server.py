"""FastAPI server for the CrocoDash YAML recipe builder.

``GET /`` serves the builder page, ``GET /api/data`` everything the page needs
to build its form, and ``/static`` the page's JS and CSS (the same files the
docs page loads). All state lives in the browser; the server is stateless.

Run with ``crocodash explore``; in Jupyter, ``show()`` embeds the page.
Requires fastapi and uvicorn:
  pip install fastapi "uvicorn[standard]"
"""

import os
import xml.etree.ElementTree as ET
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from mom6_forge.yaml_schema import REQUIRED, topo_sources, vgrid_types

PORT = 8766
STATIC_DIR = Path(__file__).parent / "static"

_OCEAN = {"MOM6%REGIONAL": "MOM6", "MOM6%REGIONAL%MARBL-BIO": "MOM6 + MARBL"}
_SEA_ICE = {"SICE": "None", "DICE%SSMI": "Data ice", "CICE": "CICE"}
_WAVES = {"SWAV": "None", "WW3": "WW3"}
_RUNOFF = {"SROF": "None", "DROF%GLOFAS": "GLOFAS"}

# Atmosphere grid for each DATM forcing; anything not listed uses TL319 (JRA).
_ATM_GRID = {"NYF": "T62", "CORE2_NYF": "T62", "CORE2_IAF": "T62"}
_DEFAULT_ATM_GRID = "TL319"

_LAND_FORCING = {
    "QIA",
    "WISOQIA",
    "CRUJRA2024",
    "CRUJRA2024b",
    "CRUv7",
    "GSWP3v1",
    "NLDAS2",
    "1PT",
    "MOSARTTEST",
}

# Friendlier labels for the mom6_forge sources/types and their parameters.
# Anything missing falls back to the raw name, so new mom6_forge options
# show up without touching this file.
_TOPO_LABELS = {
    "flat": "Flat bottom",
    "from_dataset": "From dataset (e.g. GEBCO)",
    "depth_via_topog_file": "From MOM6 topog file",
    "spoon": "Spoon (synthetic)",
    "bowl": "Bowl (synthetic)",
}
_VGRID_LABELS = {
    "uniform": "Uniform layers",
    "hyperbolic": "Hyperbolic (surface-intensified)",
    "from_vgrid_file": "From vgrid file",
}
_PARAM_LABELS = {
    "D": "Depth (m)",
    "max_depth": "Max depth (m)",
    "dedge": "Edge depth (m)",
    "bathymetry_path": "Dataset path",
    "longitude_coordinate_name": "Longitude var",
    "latitude_coordinate_name": "Latitude var",
    "vertical_coordinate_name": "Depth var",
    "file_path": "File path",
    "varname": "Variable name",
    "nk": "Number of layers",
    "depth": "Total depth (m)",
    "ratio": "Bottom/top thickness ratio",
}
# Required parameters (no default to infer from) that take numbers.
_NUMERIC_PARAMS = {"D", "max_depth", "dedge", "nk", "depth", "ratio"}
# Example values for required parameters, shown as input placeholders.
_PARAM_PLACEHOLDERS = {
    "D": "1000.0",
    "max_depth": "1000.0",
    "dedge": "10.0",
    "nk": "30",
    "ratio": "10",
    "longitude_coordinate_name": "lon",
    "latitude_coordinate_name": "lat",
    "vertical_coordinate_name": "elevation",
}


def _param(name, default):
    """One form field from a mom6_forge schema entry."""
    required = default == REQUIRED
    if isinstance(default, bool):
        kind = "bool"
    elif isinstance(default, (int, float)) or name in _NUMERIC_PARAMS:
        kind = "number"
    else:
        kind = "text"
    return {
        "name": name,
        "label": _PARAM_LABELS.get(name, name),
        "default": None if required else default,
        "required": required,
        "kind": kind,
        "placeholder": _PARAM_PLACEHOLDERS.get(name, ""),
    }


def _options(schema, labels):
    return [
        {
            "value": name,
            "label": labels.get(name, name),
            "params": [_param(p, d) for p, d in params.items()],
        }
        for name, params in schema.items()
    ]


def _vgrid_options():
    opts = _options(vgrid_types(), _VGRID_LABELS)
    # CrocoDash fills a missing vgrid depth with the topography's max depth.
    for opt in opts:
        for p in opt["params"]:
            if opt["value"] in ("uniform", "hyperbolic") and p["name"] == "depth":
                p.update(
                    required=False,
                    default=None,
                    label="Total depth (m), blank = topo max",
                )
    return opts


def _cesm_atm():
    """ATM options and time prefixes from CESM, or hardcoded defaults."""
    root = os.environ.get("CESMROOT")
    if not root:
        return (
            [
                {"value": "NYF", "label": "NYF: Normal-year forcing"},
                {"value": "JRA", "label": "JRA: JRA55-do reanalysis"},
            ],
            {"NYF": "1850", "JRA": "2000"},
        )
    xml = Path(root) / "components/cdeps/datm/cime_config/config_component.xml"
    datm = {}
    if xml.exists():
        for d in ET.parse(xml).getroot().find("description").iter("desc"):
            opt = d.get("option")
            if opt and opt not in _LAND_FORCING:
                datm[opt] = " ".join((d.text or "").split())

    regional, other = {}, {}
    for cx in Path(root).glob("components/*/cime_config/config_compsets.xml"):
        for node in ET.parse(cx).getroot().iter("compset"):
            lname = (node.findtext("lname") or "").strip()
            parts = lname.split("_")
            d = next((p[5:] for p in parts if p.startswith("DATM%")), None)
            if d and any(p.startswith(("MOM6", "POP2", "BLOM")) for p in parts):
                (regional if "REGIONAL" in lname else other).setdefault(d, parts[0])
    prefixes = other | regional

    return [{"value": k, "label": f"{k}: {v}"} for k, v in datm.items()], prefixes


def _products():
    """Products from the registry, grouped by forcing type."""
    import CrocoDash.forcing  # noqa: F401 — registers all configurators

    from CrocoDash.raw_data_access.base import (
        CICEForcingProduct,
        MOM6ForcingProduct,
        WW3ForcingProduct,
    )
    from CrocoDash.raw_data_access.registry import ProductRegistry

    ProductRegistry.load()

    def fns(cls):
        return [
            {"name": name, "label": getattr(m.__func__, "_description", None) or name}
            for name, m in sorted(cls._access_methods.items())
        ]

    def group(base):
        return [
            {
                "value": cls.product_name,
                "label": cls.product_name,
                "description": getattr(cls, "description", ""),
                "functions": fns(cls),
            }
            for cls in ProductRegistry.products.values()
            if issubclass(cls, base) and hasattr(cls, "product_name")
        ]

    return {
        "mom6": group(MOM6ForcingProduct),
        "cice": group(CICEForcingProduct),
        "ww3": group(WW3ForcingProduct),
    }


def build_data():
    """The ``/api/data`` payload."""
    atm, prefixes = _cesm_atm()
    return {
        "atm": atm,
        "prefixes": prefixes,
        "atm_grid": {
            a["value"]: _ATM_GRID.get(a["value"], _DEFAULT_ATM_GRID) for a in atm
        },
        "cesmroot": os.environ.get("CESMROOT", ""),
        "ocn": [{"value": k, "label": v} for k, v in _OCEAN.items()],
        "ice": [{"value": k, "label": v} for k, v in _SEA_ICE.items()],
        "wav": [{"value": k, "label": v} for k, v in _WAVES.items()],
        "rof": [{"value": k, "label": v} for k, v in _RUNOFF.items()],
        "products": _products(),
        "topo": _options(topo_sources(), _TOPO_LABELS),
        "vgrid": _vgrid_options(),
    }


_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>CrocoDash recipe builder</title>
<link rel="stylesheet" href="/static/croc_generator.css">
<style>body { font-family: system-ui, sans-serif; margin: 1.5em auto; max-width: 70em; }</style>
</head>
<body>
<h1>CrocoDash recipe builder</h1>
<p>Fill in the form, copy the YAML, then run
<code>crocodash create --config recipe.yaml</code>.</p>
<div id="croc-gen" data-server=""></div>
<script src="/static/croc_generator.js"></script>
</body>
</html>
"""

_cache: dict = {}


@asynccontextmanager
async def lifespan(app):
    _cache["data"] = build_data()
    yield


app = FastAPI(title="CrocoDash generator", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)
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
