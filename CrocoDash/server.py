"""FastAPI data server for the CrocoDash YAML recipe builder.

GET /api/data returns everything the browser needs to build the form.
All state lives in the browser; the server is stateless.

Run with ``crocodash explore``.  Requires fastapi and uvicorn:
  pip install fastapi "uvicorn[standard]"
"""

import os
import xml.etree.ElementTree as ET
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

PORT = 8766

_OCEAN = {"MOM6%REGIONAL": "MOM6", "MOM6%REGIONAL%MARBL-BIO": "MOM6 + MARBL"}
_SEA_ICE = {"DICE%SSMI": "Data ice", "CICE": "CICE", "SICE": "None"}
_WAVES = {"SWAV": "None", "WW3": "WW3"}
_RUNOFF = {"SROF": "None", "DROF%GLOFAS": "GLOFAS"}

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

# TODO: replace with mom6_forge.yaml_schema.topo_sources() after mom6_forge#178 merges.
_TOPO = [
    {
        "value": "flat",
        "label": "Flat bottom",
        "params": [{"name": "depth", "label": "Depth (m)", "default": "1000.0"}],
    },
    {
        "value": "from_dataset",
        "label": "From dataset",
        "params": [
            {"name": "bathymetry_path", "label": "Dataset path", "default": ""},
            {"name": "lon_coord_name", "label": "Longitude var", "default": "lon"},
            {"name": "lat_coord_name", "label": "Latitude var", "default": "lat"},
            {"name": "vert_coord_name", "label": "Depth var", "default": "depth"},
            {"name": "depth_varname", "label": "Depth field", "default": "deptho"},
        ],
    },
    {
        "value": "depth_via_topog_file",
        "label": "From GEBCO/topog file",
        "params": [
            {"name": "file_path", "label": "File path", "default": ""},
            {"name": "varname", "label": "Variable name", "default": "depth"},
        ],
    },
    {
        "value": "spoon",
        "label": "Spoon (synthetic)",
        "params": [
            {"name": "max_depth", "label": "Max depth (m)", "default": "1000.0"},
            {"name": "dedge", "label": "Edge depth (m)", "default": "10.0"},
        ],
    },
    {
        "value": "bowl",
        "label": "Bowl (synthetic)",
        "params": [
            {"name": "max_depth", "label": "Max depth (m)", "default": "1000.0"},
            {"name": "dedge", "label": "Edge depth (m)", "default": "10.0"},
        ],
    },
]

# TODO: replace with mom6_forge.yaml_schema.vgrid_types() after mom6_forge#178 merges.
_VGRID = [
    {
        "value": "uniform",
        "label": "Uniform layers",
        "params": [
            {"name": "nk", "label": "Number of layers", "default": "10"},
            {"name": "depth", "label": "Total depth (m)", "default": "1000.0"},
        ],
    },
    {
        "value": "hyperbolic",
        "label": "Hyperbolic (surface-intensified)",
        "params": [
            {"name": "nk", "label": "Number of layers", "default": "30"},
            {"name": "depth", "label": "Total depth (m)", "default": "1000.0"},
            {"name": "ratio", "label": "Surface/bottom ratio", "default": "10"},
        ],
    },
    {
        "value": "from_file",
        "label": "From file",
        "params": [
            {"name": "filename", "label": "File path", "default": ""},
            {"name": "variable_name", "label": "Variable name", "default": "dz"},
            {"name": "variable_type", "label": "Variable type", "default": "dz"},
        ],
    },
]


def _cesm_atm():
    """ATM options and time prefixes from CESM, or hardcoded defaults."""
    root = os.environ.get("CESMROOT")
    if not root:
        return (
            [
                {"value": "NYF", "label": "NYF: Normal-year forcing"},
                {"value": "JRA55", "label": "JRA55: JRA55 reanalysis"},
            ],
            {"NYF": "1850", "JRA55": "2000"},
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


_cache: dict = {}


@asynccontextmanager
async def lifespan(app):
    atm, prefixes = _cesm_atm()
    _cache["data"] = {
        "atm": atm,
        "prefixes": prefixes,
        "ocn": [{"value": k, "label": v} for k, v in _OCEAN.items()],
        "ice": [{"value": k, "label": v} for k, v in _SEA_ICE.items()],
        "wav": [{"value": k, "label": v} for k, v in _WAVES.items()],
        "rof": [{"value": k, "label": v} for k, v in _RUNOFF.items()],
        "products": _products(),
        "topo": _TOPO,
        "vgrid": _VGRID,
    }
    yield


app = FastAPI(title="CrocoDash generator", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/data")
def data():
    return _cache["data"]
