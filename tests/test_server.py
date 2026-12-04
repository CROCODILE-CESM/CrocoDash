"""The recipe builder server (`crocodash explore`) and the recipe it describes."""

import json

import pytest
import yaml

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient
from mom6_forge.yaml_schema import topo_sources, vgrid_types

from CrocoDash.recipe import (
    build_grid,
    build_topo,
    build_vgrid,
    validate_config_structure,
)
from CrocoDash.server import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def data(client):
    r = client.get("/api/data")
    assert r.status_code == 200
    return r.json()


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_index_and_static(client):
    page = client.get("/")
    assert page.status_code == 200
    assert 'id="croc-gen"' in page.text
    for f in ("croc_generator.js", "croc_generator.css"):
        assert client.get(f"/static/{f}").status_code == 200


def test_topo_vgrid_options_come_from_mom6_forge(data):
    assert [o["value"] for o in data["topo"]] == list(topo_sources())
    assert [o["value"] for o in data["vgrid"]] == list(vgrid_types())
    flat = next(o for o in data["topo"] if o["value"] == "flat")
    assert flat["params"] == [
        {
            "name": "D",
            "label": "Depth (m)",
            "default": None,
            "required": True,
            "kind": "number",
            "placeholder": "1000.0",
        }
    ]
    # No "REQUIRED" sentinel leaks into the form.
    assert "REQUIRED" not in json.dumps(data)


def test_vgrid_depth_optional(data):
    uniform = next(o for o in data["vgrid"] if o["value"] == "uniform")
    depth = next(p for p in uniform["params"] if p["name"] == "depth")
    assert depth["required"] is False


def test_products_and_atm_grid(data):
    assert any(p["value"] == "glorys" for p in data["products"]["mom6"])
    assert data["atm_grid"]["NYF"] == "T62"
    assert set(data["atm_grid"]) == {a["value"] for a in data["atm"]}


# What croc_generator.js writes for its default form (flat topo, uniform vgrid).
BUILDER_RECIPE = """
grid:
  name: my_case
  lenx: 4.0
  leny: 3.0
  resolution: 1.0
  xstart: -60.0
  ystart: 30.0

topo:
  min_depth: 10.0
  source: flat
  D: 1000.0

vgrid:
  type: uniform
  nk: 10

case:
  cesmroot: /path/to/cesm
  caseroot: ~/croc_cases/my_case
  inputdir: ~/croc_input/my_case
  compset: 1850_DATM%NYF_SLND_SICE_MOM6%REGIONAL_SROF_SGLC_SWAV
  atm_grid_name: T62
  machine: derecho

forcings:
  date_range: ["2020-01-01 00:00:00", "2020-01-08 00:00:00"]
  product_name: glorys
  function_name: get_glorys_data_from_rda
"""


def test_builder_recipe_builds_domain():
    config = yaml.safe_load(BUILDER_RECIPE)
    validate_config_structure(config)
    grid = build_grid(config["grid"])
    topo = build_topo(config["topo"], grid)
    vgrid = build_vgrid(config["vgrid"], topo)
    assert (grid.nx, grid.ny) == (4, 3)
    assert float(topo.depth.max()) == pytest.approx(1000.0)
    assert vgrid.nk == 10 and vgrid.depth == pytest.approx(1000.0)


def test_generator_html_uses_shared_static_and_port():
    from CrocoDash.generator import generator_html

    page = generator_html(port=8799)
    assert 'data-server="http://localhost:8799"' in page
    assert "gen.dataset.server" in page  # the shared croc_generator.js
