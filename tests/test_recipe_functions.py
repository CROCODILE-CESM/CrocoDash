"""
Unit tests for CrocoDash/recipe.py.

Covers:
- validate_config_structure: valid/invalid variants
- load_config: file I/O + validation round-trip
- build_grid / build_topo / build_vgrid: each source type
- case_to_yaml: reads state files written by Case.__init__ + configure_forcings
- Round-trip: case_to_yaml output is a valid input for create_case_from_yaml
"""

import copy

import pytest
import yaml


@pytest.fixture(scope="session")
def sample_forcing_config():
    forcing_config = {
        "caseroot": "/fake/case",
        "conditions": {
            "inputs": {
                "product_name": "GLORYS",
                "function_name": "get_glorys_data_script_for_cli",
                "start_date": "20200101",
                "end_date": "20200109",
            },
            "outputs": {
                "date_format": "%Y%m%d",
                "boundary_number_conversion": {"north": 1},
            },
        },
        "tides": {
            "inputs": {
                "tidal_constituents": ["M2", "K1"],
                "boundaries": ["north"],
                "tpxo_elevation_filepath": "ASd",
                "tpxo_velocity_filepath": "ASd",
                "case_specific_param": "asdsd",
            }
        },
        "bgcic": {
            "inputs": {
                "marbl_ic_filepath": "qwreqwre",
            }
        },
    }
    return forcing_config


from CrocoDash.recipe import (
    build_grid,
    build_topo,
    build_vgrid,
    case_to_yaml,
    FILL_IN,
    forcing_args,
    load_config,
    unfilled,
    validate_config_structure,
    generate_configure_forcing_args,
)
from CrocoDash.case_state import check_version as _check_state_schema_version
from CrocoDash.case_state import SCHEMA_VERSION as STATE_SCHEMA_VERSION
from CrocoDash.grid import Grid
from CrocoDash.topo import Topo
from CrocoDash.vgrid import VGrid

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

MINIMAL_VALID_CONFIG = {
    "grid": {
        "lenx": 4.0,
        "leny": 3.0,
        "resolution": 0.1,
        "xstart": 278.0,
        "ystart": 7.0,
    },
    "topo": {
        "min_depth": 9.5,
        "source": {"type": "flat", "depth": 100.0},
    },
    "vgrid": {"type": "uniform", "nk": 10, "depth": 100.0},
    "case": {
        "cesmroot": "/cesm",
        "caseroot": "/case",
        "inputdir": "/inputdir",
        "compset": "CR_JRA",
        "machine": "derecho",
    },
    "forcings": {
        "date_range": ["2020-01-01 00:00:00", "2020-12-31 00:00:00"],
        "boundaries": ["north", "south", "east", "west"],
        "product_name": "GLORYS",
        "function_name": "get_glorys_data_from_rda",
    },
}


# ---------------------------------------------------------------------------
# validate_config_structure
# ---------------------------------------------------------------------------


def test_validate_valid_config():
    validate_config_structure(MINIMAL_VALID_CONFIG)


def test_validate_missing_top_level_sections():
    bad = {"grid": {}, "topo": {}}  # no vgrid, no case
    with pytest.raises(ValueError, match="missing required top-level"):
        validate_config_structure(bad)


@pytest.mark.parametrize(
    "missing_key", ["cesmroot", "caseroot", "inputdir", "compset", "machine"]
)
def test_validate_missing_case_key(missing_key):
    config = {
        "grid": {},
        "topo": {},
        "vgrid": {"type": "uniform"},
        "case": {
            k: "x"
            for k in ("cesmroot", "caseroot", "inputdir", "compset", "machine")
            if k != missing_key
        },
        "forcings": {
            "date_range": ["2020-01-01", "2020-02-01"],
            "boundaries": ["north"],
            "product_name": "GLORYS",
            "function_name": "get_glorys",
        },
    }
    with pytest.raises(ValueError, match=f"case\\.{missing_key}"):
        validate_config_structure(config)


def test_validate_invalid_topo_type():
    config = {**MINIMAL_VALID_CONFIG, "topo": {"source": {"type": "bogus"}}}
    with pytest.raises(ValueError, match="topo\\.source\\.type"):
        validate_config_structure(config)


def test_validate_invalid_vgrid_type():
    config = {**MINIMAL_VALID_CONFIG, "vgrid": {"type": "bogus"}}
    with pytest.raises(ValueError, match="vgrid\\.type"):
        validate_config_structure(config)


def test_validate_forcings_missing_date_range():
    forcings = {
        "boundaries": ["north"],
        "product_name": "GLORYS",
        "function_name": "get_glorys",
    }
    config = {**MINIMAL_VALID_CONFIG, "forcings": forcings}
    with pytest.raises(ValueError, match="forcings\\.date_range"):
        validate_config_structure(config)


def test_validate_forcings_bad_date_range_not_list():
    config = {
        **MINIMAL_VALID_CONFIG,
        "forcings": {
            "date_range": "2020-01-01",
            "boundaries": ["north"],
            "product_name": "GLORYS",
            "function_name": "get_glorys",
        },
    }
    with pytest.raises(ValueError, match="date_range must be a list"):
        validate_config_structure(config)


def test_validate_forcings_bad_date_range_wrong_length():
    config = {
        **MINIMAL_VALID_CONFIG,
        "forcings": {
            "date_range": ["2020-01-01"],
            "boundaries": ["north"],
            "product_name": "GLORYS",
            "function_name": "get_glorys",
        },
    }
    with pytest.raises(ValueError, match="date_range must be a list"):
        validate_config_structure(config)


def test_validate_forcings_invalid_boundary():
    config = {
        **MINIMAL_VALID_CONFIG,
        "forcings": {
            "date_range": ["2020-01-01", "2020-02-01"],
            "boundaries": ["northwest"],
            "product_name": "GLORYS",
            "function_name": "get_glorys",
        },
    }
    with pytest.raises(ValueError, match="Invalid boundary"):
        validate_config_structure(config)


# ---------------------------------------------------------------------------
# load_config
# ---------------------------------------------------------------------------


def test_load_config_valid_file(tmp_path):
    config_file = tmp_path / "case.yaml"
    config_file.write_text(yaml.dump(MINIMAL_VALID_CONFIG))
    loaded = load_config(config_file)
    assert loaded["vgrid"]["type"] == "uniform"
    assert loaded["case"]["machine"] == "derecho"


def test_load_config_unfilled_paths(tmp_path):
    config = {
        **MINIMAL_VALID_CONFIG,
        "case": {**MINIMAL_VALID_CONFIG["case"], "cesmroot": FILL_IN},
    }
    config_file = tmp_path / "case.yaml"
    config_file.write_text(yaml.dump(config))
    with pytest.raises(ValueError, match="case.cesmroot"):
        load_config(config_file)


def test_forcing_args_follow_the_compset():
    plain = "1850_DATM%JRA_SLND_DICE%SSMI_MOM6%REGIONAL_DROF%GLOFAS_SGLC_SWAV"
    waves = plain.replace("SWAV", "WW3")
    assert forcing_args(plain)["date_range"]["required"]
    assert "ww3_obc_product_name" not in forcing_args(plain)
    assert "ww3_obc_product_name" in forcing_args(waves)
    assert "glorys" in forcing_args(plain)["product_name"]["choices"]


def test_load_config_invalid_file_raises(tmp_path):
    bad = {"grid": {}, "topo": {}}
    config_file = tmp_path / "bad.yaml"
    config_file.write_text(yaml.dump(bad))
    with pytest.raises(ValueError):
        load_config(config_file)


# ---------------------------------------------------------------------------
# build_grid
# ---------------------------------------------------------------------------


def test_build_grid_from_params():
    cfg = {
        "lenx": 4.0,
        "leny": 3.0,
        "resolution": 0.5,
        "xstart": 278.0,
        "ystart": 7.0,
        "name": "testgrid",
    }
    grid = build_grid(cfg)
    assert isinstance(grid, Grid)
    assert grid.name == "testgrid"
    assert grid.lenx == pytest.approx(4.0, rel=0.01)
    assert grid.leny == pytest.approx(3.0, rel=0.01)


def test_build_grid_from_supergrid_file(gen_grid_topo_vgrid, tmp_path):
    orig_grid, _, _ = gen_grid_topo_vgrid
    supergrid_path = tmp_path / "ocean_hgrid.nc"
    orig_grid.write_supergrid(supergrid_path)

    cfg = {"supergrid_path": str(supergrid_path), "name": "reloaded"}
    grid = build_grid(cfg)
    assert isinstance(grid, Grid)
    assert grid.name == "reloaded"
    assert grid.nx == orig_grid.nx
    assert grid.ny == orig_grid.ny


def test_build_grid_from_supergrid_preserves_shape(gen_grid_topo_vgrid, tmp_path):
    orig_grid, _, _ = gen_grid_topo_vgrid
    supergrid_path = tmp_path / "ocean_hgrid.nc"
    orig_grid.write_supergrid(supergrid_path)

    grid = build_grid({"supergrid_path": str(supergrid_path)})
    assert grid.nx == orig_grid.nx
    assert grid.ny == orig_grid.ny


# ---------------------------------------------------------------------------
# build_topo
# ---------------------------------------------------------------------------


def test_build_topo_flat(get_rect_grid):
    cfg = {"min_depth": 9.5, "source": {"type": "flat", "depth": 500.0}}
    topo = build_topo(cfg, get_rect_grid)
    assert isinstance(topo, Topo)
    assert topo.max_depth == pytest.approx(500.0, rel=0.01)
    assert topo.min_depth == pytest.approx(9.5, rel=0.01)


def test_build_topo_from_file(gen_grid_topo_vgrid, tmp_path):
    grid, orig_topo, _ = gen_grid_topo_vgrid
    topo_path = tmp_path / "ocean_topog.nc"
    orig_topo.write_topo(topo_path)

    cfg = {
        "min_depth": orig_topo.min_depth,
        "source": {"type": "from_file", "topo_file_path": str(topo_path)},
    }
    topo = build_topo(cfg, grid)
    assert isinstance(topo, Topo)
    assert topo.max_depth == pytest.approx(orig_topo.max_depth, rel=0.01)


def test_build_topo_unknown_type_raises(get_rect_grid):
    cfg = {"min_depth": 9.5, "source": {"type": "unknown"}}
    with pytest.raises(ValueError, match="Unknown topo\\.source\\.type"):
        build_topo(cfg, get_rect_grid)


# ---------------------------------------------------------------------------
# build_vgrid
# ---------------------------------------------------------------------------


def test_build_vgrid_uniform(get_rect_grid_and_topo):
    _, topo = get_rect_grid_and_topo
    cfg = {"type": "uniform", "nk": 10, "depth": 200.0}
    vgrid = build_vgrid(cfg, topo)
    assert isinstance(vgrid, VGrid)
    assert vgrid.nk == 10
    assert vgrid.depth == pytest.approx(200.0, rel=0.01)


def test_build_vgrid_hyperbolic(get_rect_grid_and_topo):
    _, topo = get_rect_grid_and_topo
    cfg = {"type": "hyperbolic", "nk": 20, "depth": 1000.0, "ratio": 10.0}
    vgrid = build_vgrid(cfg, topo)
    assert isinstance(vgrid, VGrid)
    assert vgrid.nk == 20


def test_build_vgrid_depth_defaults_to_topo_max_depth(get_rect_grid_and_topo):
    _, topo = get_rect_grid_and_topo
    cfg = {"type": "uniform", "nk": 5}  # no depth key
    vgrid = build_vgrid(cfg, topo)
    assert vgrid.depth == pytest.approx(topo.max_depth, rel=0.01)


def test_build_vgrid_from_file(get_vgrid, tmp_path):
    vgrid_path = tmp_path / "vgrid.nc"
    get_vgrid.write(vgrid_path)

    cfg = {"type": "from_file", "filename": str(vgrid_path)}
    vgrid = build_vgrid(cfg, topo=None)
    assert isinstance(vgrid, VGrid)
    assert vgrid.nk == get_vgrid.nk
    assert vgrid.depth == pytest.approx(get_vgrid.depth, rel=0.01)


def test_build_vgrid_unknown_type_raises(get_rect_grid_and_topo):
    _, topo = get_rect_grid_and_topo
    with pytest.raises(ValueError, match="Unknown vgrid\\.type"):
        build_vgrid({"type": "bogus", "nk": 5}, topo)


# ---------------------------------------------------------------------------
# _check_state_schema_version
# ---------------------------------------------------------------------------

FAKE_PATH = "/some/case/_crocodash_state.json"

_major, _minor, _patch = STATE_SCHEMA_VERSION.split(".")


@pytest.mark.parametrize(
    "state, raises, match",
    [
        ({"schema_version": STATE_SCHEMA_VERSION}, None, None),
        ({"schema_version": f"{_major}.{_minor}.99"}, None, None),
        ({}, None, None),
        (
            {"schema_version": f"{_major}.{int(_minor) + 1}.{_patch}"},
            ValueError,
            "schema version",
        ),
        (
            {"schema_version": f"{int(_major) + 1}.{_minor}.{_patch}"},
            ValueError,
            "schema version",
        ),
        ({"schema_version": "not-a-version"}, ValueError, "Invalid schema_version"),
    ],
)
def test_check_state_schema_version(state, raises, match):
    if raises:
        with pytest.raises(raises, match=match):
            _check_state_schema_version(state, FAKE_PATH)
    else:
        _check_state_schema_version(state, FAKE_PATH)


# ---------------------------------------------------------------------------
# case_to_yaml
# ---------------------------------------------------------------------------


def test_case_to_yaml_missing_state_file(tmp_path):
    with pytest.raises(FileNotFoundError, match="crocodash_state\\.json"):
        case_to_yaml(tmp_path / "no_case_here")


def test_case_to_yaml_structure(get_CrocoDash_case):
    case = get_CrocoDash_case
    config = case_to_yaml(case.caseroot)

    assert set(config.keys()) >= {"grid", "topo", "vgrid", "case"}
    assert "file_path" in config["grid"]
    assert "min_depth" in config["topo"]
    assert config["topo"]["source"] == "depth_via_topog_file"
    assert config["vgrid"]["type"] == "from_vgrid_file"
    assert "cesmroot" in config["case"]
    assert "caseroot" in config["case"]
    assert "inputdir" in config["case"]
    assert "compset" in config["case"]
    assert "machine" in config["case"]


def test_case_to_yaml_values_match_case(get_CrocoDash_case):
    case = get_CrocoDash_case
    config = case_to_yaml(case.caseroot)

    assert config["case"]["compset"] == case.compset_lname
    assert config["case"]["machine"] == case.machine
    assert config["case"]["caseroot"] == str(case.caseroot)
    assert config["case"]["inputdir"] == str(case.inputdir)
    assert config["grid"]["file_path"] == case.supergrid_path


def test_case_to_yaml_with_forcings(get_case_with_cf):
    case = get_case_with_cf
    config = case_to_yaml(case.caseroot)

    assert "forcings" in config
    assert "date_range" in config["forcings"]
    assert "boundaries" in config["forcings"]
    assert "product_name" in config["forcings"]
    assert "function_name" in config["forcings"]
    assert isinstance(config["forcings"]["date_range"], list)
    assert len(config["forcings"]["date_range"]) == 2


# ---------------------------------------------------------------------------
# Round-trip: case_to_yaml output is valid input for create_case_from_yaml
# ---------------------------------------------------------------------------


def test_case_to_yaml_round_trip_is_valid_config(get_case_with_cf):
    """case_to_yaml output must pass validate_config_structure without error."""
    case = get_case_with_cf
    config = case_to_yaml(case.caseroot)
    validate_config_structure(config)


def test_case_to_yaml_round_trip(get_case_with_cf, tmp_path):
    """case_to_yaml output can be written to YAML and reloaded identically, including forcings."""
    case = get_case_with_cf
    config = case_to_yaml(case.caseroot)

    yaml_path = tmp_path / "round_trip.yaml"
    yaml_path.write_text(yaml.dump(config, default_flow_style=False, sort_keys=False))
    reloaded = yaml.safe_load(yaml_path.read_text())

    assert reloaded["case"]["compset"] == config["case"]["compset"]
    assert reloaded["case"]["machine"] == config["case"]["machine"]
    for section in ("grid", "topo", "vgrid"):
        assert reloaded[section]["file_path"] == config[section]["file_path"]
    assert reloaded["forcings"]["date_range"] == config["forcings"]["date_range"]
    assert reloaded["forcings"]["boundaries"] == config["forcings"]["boundaries"]
    assert reloaded["forcings"]["product_name"] == config["forcings"]["product_name"]


def test_build_general_configure_forcing_args(sample_forcing_config):
    """Test generate_configure_forcing_args creates correct argument dict."""
    forcing_config = sample_forcing_config

    remove_configs = set()

    args = generate_configure_forcing_args(forcing_config, remove_configs)

    assert args["date_range"] == ["2020-01-01 00:00:00", "2020-01-09 00:00:00"]
    assert args["boundaries"] == ["north"]
    assert args["product_name"] == "GLORYS"
    assert args["function_name"] == "get_glorys_data_script_for_cli"
    assert args["tidal_constituents"] == ["M2", "K1"]
    assert "case_specific_param" not in args

    remove_configs = {"tides"}

    args = generate_configure_forcing_args(forcing_config, remove_configs)

    assert "tidal_constituents" not in args
    assert "marbl_ic_filepath" in args


def test_configure_forcing_args_round_trip_optional_args(sample_forcing_config):
    """Configurators whose constructor args all carry defaults must still be
    round-tripped. CICE is the case in point: every one of its args is
    optional, so a required-args-only walk returned nothing and a forked case
    came back with no CICE forcing configured at all."""
    forcing_config = copy.deepcopy(sample_forcing_config)
    forcing_config["cice"] = {
        "inputs": {
            "cice_product_name": "cice_restart",
            "cice_function_name": "get_cice_restart_subset",
            "cice_function_args": {
                "restart_path": "/fake/restart.nc",
                "grid_path": "/fake/grid.nc",
            },
            # non-default value: silently reverting to the default of True
            # would turn restoring back on for the reproduced case
            "restore_ice": False,
        }
    }

    args = generate_configure_forcing_args(forcing_config)

    assert args["cice_product_name"] == "cice_restart"
    assert args["cice_function_name"] == "get_cice_restart_subset"
    assert args["cice_function_args"] == {
        "restart_path": "/fake/restart.nc",
        "grid_path": "/fake/grid.nc",
    }
    assert args["restore_ice"] is False


def test_configure_forcing_args_conditions_boundaries_win(sample_forcing_config):
    """The conditions block is the authority on boundaries; a configurator's own
    stored copy must not overwrite it."""
    forcing_config = copy.deepcopy(sample_forcing_config)
    forcing_config["tides"]["inputs"]["boundaries"] = ["south"]

    args = generate_configure_forcing_args(forcing_config)

    assert args["boundaries"] == ["north"]


def test_configure_forcing_args_keeps_function_overrides(sample_forcing_config):
    """Access-method arguments the user changed survive dump/fork; the ones
    still at their defaults are left out."""
    forcing_config = copy.deepcopy(sample_forcing_config)
    forcing_config["conditions"]["inputs"].update(
        function_name="get_glorys_data_from_rda",
        function_args={"buf": 2.0, "name": None},
    )

    args = generate_configure_forcing_args(forcing_config)

    assert args["function_overrides"] == {"buf": 2.0}


def test_configure_forcing_args_missing_required_arg_raises(sample_forcing_config):
    forcing_config = copy.deepcopy(sample_forcing_config)
    del forcing_config["bgcic"]["inputs"]["marbl_ic_filepath"]

    with pytest.raises(ValueError, match="marbl_ic_filepath"):
        generate_configure_forcing_args(forcing_config)


def test_recipe_builder_writes_what_load_config_reads(tmp_path):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from CrocoDash.server import app, recipe_from_form

    form = {"action": "recipe", "case.ww3": "on"}
    assert "recipe.yaml" in TestClient(app).post("/", data=form).text

    config = recipe_from_form(form)
    config_file = tmp_path / "recipe.yaml"
    config_file.write_text(yaml.safe_dump(config))
    with pytest.raises(ValueError, match="case.cesmroot"):
        load_config(config_file)
    for key in unfilled(config):
        section, name = key.split(".", 1)
        dates = ["2020-01-01", "2020-01-31"]
        config[section][name] = dates if name == "date_range" else "1"
    config_file.write_text(yaml.safe_dump(config))
    assert load_config(config_file)["case"]["compset"].endswith("WW3")


def test_recipe_builder_redraws_when_a_choice_changes():
    """The builder's only JavaScript: a changed dropdown sends the form."""
    sync_api = pytest.importorskip("playwright.sync_api")
    import threading
    import time

    import uvicorn

    from CrocoDash.server import app

    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.1)
    port = server.servers[0].sockets[0].getsockname()[1]
    try:
        with sync_api.sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(error))
            page.goto(f"http://127.0.0.1:{port}/")
            with page.expect_navigation():
                page.select_option('select[name="topo.source"]', "from_dataset")
            assert page.locator('input[name="topo.bathymetry_path"]').count() == 1
            assert not errors
            browser.close()
    finally:
        server.should_exit = True
        thread.join()
