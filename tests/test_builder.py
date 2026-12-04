"""The recipe builder's data (CrocoDash.builder) and its server (crocodash explore)."""

import json
from types import SimpleNamespace

import pytest
import yaml
from mom6_forge.yaml_schema import topo_sources, vgrid_types

from CrocoDash import builder
from CrocoDash.builder import builder_data, compset_data, configurators
from CrocoDash.recipe import (
    build_grid,
    build_topo,
    build_vgrid,
    validate_config_structure,
)


@pytest.fixture(scope="module")
def data():
    return builder_data()


def test_steps_follow_the_recipe_sections(data):
    assert [s["key"] for s in data["steps"]] == [
        "grid",
        "topo",
        "vgrid",
        "case",
        "forcings",
    ]
    json.dumps(data)  # the docs write it as JSON


def test_topo_and_vgrid_come_from_mom6_forge(data):
    steps = {s["key"]: s for s in data["steps"]}
    assert [o["value"] for o in steps["topo"]["variant"]["options"]] == list(
        topo_sources()
    )
    assert [o["value"] for o in steps["vgrid"]["variant"]["options"]] == list(
        vgrid_types()
    )
    flat = steps["topo"]["variant"]["options"][0]
    assert flat["fields"][0]["name"] == "D" and flat["fields"][0]["required"]
    uniform = steps["vgrid"]["variant"]["options"][0]
    depth = next(f for f in uniform["fields"] if f["name"] == "depth")
    assert depth["required"] is False  # blank means the topography's max depth


def test_every_configurator_and_its_required_args(data):
    assert set(data["configurators"]) == {c.name for c in configurators()}
    tides = {f["name"]: f for f in data["configurators"]["tides"]["fields"]}
    assert tides["tpxo_elevation_filepath"]["required"]


def test_case_fields_cover_case_arguments(data):
    case = next(s for s in data["steps"] if s["key"] == "case")
    names = {f["name"] for f in case["fields"]}
    assert {"cesmroot", "caseroot", "inputdir", "machine", "ntasks_ocn"} <= names
    assert "ocn_grid" not in names and "compset" not in names


def test_grid_sources_and_fill_in(data):
    grid, case = data["steps"][0], data["steps"][3]
    sources = {o["value"]: o["fields"] for o in grid["variant"]["options"]}
    assert {"box", "from_supergrid_file", "subgrid_from_supergrid"} <= set(sources)
    file_path = sources["from_supergrid_file"][0]
    assert file_path["default"] == data["fill_in"]
    cesmroot = next(f for f in case["fields"] if f["name"] == "cesmroot")
    assert cesmroot["default"] == data["fill_in"]


def test_access_function_defaults(data):
    forcings = data["steps"][4]
    product = next(f for f in forcings["fields"] if f["name"] == "product_name")
    glorys = next(o for o in product["options"] if o["value"] == "glorys")
    rda = next(
        m for m in glorys["functions"] if m["value"] == "get_glorys_data_from_rda"
    )
    assert "buf" in {d["name"] for d in rda["defaults"]}
    assert any(f["kind"] == "overrides" for f in forcings["fields"])


def test_compsets_without_cesm(data, monkeypatch):
    monkeypatch.delenv("CESMROOT", raising=False)
    assert builder_data()["compsets"]["combos"] == []


def test_compsets_with_unreadable_cesm(tmp_path):
    with pytest.warns(UserWarning, match="No compsets"):
        assert compset_data(tmp_path)["combos"] == []


def test_compsets_from_visualcasegen(monkeypatch):
    """Combos come from visualCaseGen's DATM options and compsets, minus land forcing."""
    lname = "1850_DATM%NYF_SLND_SICE_MOM6%REGIONAL_SROF_SGLC_SWAV"
    fake = SimpleNamespace(
        comp_options={"DATM": ["NYF", "JRA", "GSWP3v1"]},
        comp_options_desc={"DATM": ["Normal year", "JRA55  forcing", "Land only"]},
        compsets={"CR_NYF": SimpleNamespace(lname=lname)},
    )
    monkeypatch.setattr(builder, "cime", lambda cesmroot=None: fake)
    cs = compset_data()
    atm = cs["dimensions"][0]["options"]
    assert atm == [
        {"value": "NYF", "label": "NYF: Normal year"},
        {"value": "JRA", "label": "JRA: JRA55 forcing"},
    ]
    combos = {c["lname"]: c for c in cs["combos"]}
    assert len(combos) == 2 * 2 * 3 * 2 * 2
    nyf = combos[lname]
    assert nyf["alias"] == "CR_NYF" and nyf["atm_grid_name"] == "T62"
    assert "conditions" in nyf["required"]
    # JRA has no ocean compset to copy a time prefix from.
    assert "2000_DATM%JRA_SLND_SICE_MOM6%REGIONAL_SROF_SGLC_SWAV" in combos


# What the builder writes for its defaults, with a CESM path filled in.
BUILDER_RECIPE = """
grid:
  name: my_case
  source: box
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
  nk: 30

case:
  compset: 2000_DATM%JRA_SLND_SICE_MOM6%REGIONAL_SROF_SGLC_SWAV
  atm_grid_name: TL319
  cesmroot: /path/to/cesm
  caseroot: ~/croc_cases/my_case
  inputdir: ~/croc_input/my_case
  machine: derecho

forcings:
  date_range: ["2020-01-01 00:00:00", "2020-01-31 00:00:00"]
  boundaries: ["south", "north", "west", "east"]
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
    assert vgrid.nk == 30 and vgrid.depth == pytest.approx(1000.0)


def test_server_routes():
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from CrocoDash.server import app

    with TestClient(app) as client:
        assert client.get("/api/health").json() == {"status": "ok"}
        assert 'data-src="/api/data"' in client.get("/").text
        assert client.get("/api/data").json()["steps"][0]["key"] == "grid"
        assert client.get("/static/croc_generator.js").status_code == 200


def test_show_embeds_server_page():
    pytest.importorskip("fastapi")
    pytest.importorskip("IPython")
    from CrocoDash.server import show

    assert show(port=8799).src == "http://localhost:8799/"
