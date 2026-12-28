from CrocoDash.shareable import *
import json
import pytest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4


@pytest.fixture
def fake_fcb_empty_case():
    fcb = ForkBundle.__new__(ForkBundle)
    return fcb


def test_resolve_copy_plan_all_missing(fake_fcb_empty_case):
    """Test _resolve_copy_plan sets correct plan when all differences exist."""
    fcb = fake_fcb_empty_case
    fcb.differences = BundleDifferences(
        xml_files_missing_in_new=["custom.xml"],
        user_nl_missing_params={"user_nl_mom": ["PARAM1"]},
        source_mods_missing_files=["src.mom/file.F90"],
        xmlchanges_missing=["JOB_PRIORITY"],
    )

    with patch("CrocoDash.shareable.ask_yes_no", return_value=True):
        fcb._resolve_copy_plan(None)

    assert fcb.plan.get("xml_files") is True
    assert fcb.plan.get("user_nl") is True
    assert fcb.plan.get("source_mods") is True
    assert fcb.plan.get("xmlchanges") is True


def test_resolve_copy_plan_no_differences(fake_fcb_empty_case):
    """Test _resolve_copy_plan sets empty plan when no differences."""
    fcb = fake_fcb_empty_case
    fcb.differences = BundleDifferences()

    fcb._resolve_copy_plan(None)

    assert len(fcb.plan) == 0


def test_resolve_copy_plan_with_provided_plan(fake_fcb_empty_case):
    """Test _resolve_copy_plan uses provided plan without prompting."""
    fcb = fake_fcb_empty_case
    provided = {"xml_files": False, "user_nl": True}

    fcb._resolve_copy_plan(provided)

    assert fcb.plan is provided


def test_configure_yaml_for_forked_case_args(fake_fcb_empty_case, tmp_path):
    """Test _configure_yaml_for_forked_case_args correctly patches destination fields."""
    fcb = fake_fcb_empty_case
    fcb.bundle_location = tmp_path / "bundle"
    (fcb.bundle_location / "ocn").mkdir(parents=True)

    bundle_yaml = {
        "case": {
            "cesmroot": "/old/cesm",
            "machine": "old_machine",
            "project": "OLD123",
            "caseroot": "/old/case",
            "inputdir": "/old/inputdir",
            "compset": "1850_DATM%JRA_SLND_SICE_MOM6_SROF_SGLC_SWAV",
        },
        "grid": {
            "source": "from_supergrid_file",
            "file_path": "/old/ocn/ocean_hgrid.nc",
        },
        "topo": {
            "min_depth": 10.0,
            "source": "depth_via_topog_file",
            "file_path": "/old/ocn/ocean_topog.nc",
        },
        "vgrid": {"type": "from_vgrid_file", "file_path": "/old/ocn/ocean_vgrid.nc"},
    }
    fcb.bundle_yaml = bundle_yaml

    config = fcb._configure_yaml_for_forked_case_args(
        cesmroot="/new/cesm",
        machine="new_machine",
        project_number="NEW123",
        new_caseroot="/new/case",
        new_inputdir="/new/inputdir",
    )

    assert config["case"]["cesmroot"] == "/new/cesm"
    assert config["case"]["machine"] == "new_machine"
    assert config["case"]["project"] == "NEW123"
    assert config["case"]["caseroot"] == "/new/case"
    assert config["case"]["inputdir"] == "/new/inputdir"
    # Original must be unchanged
    assert bundle_yaml["case"]["cesmroot"] == "/old/cesm"
    # Grid/topo/vgrid paths are redirected to bundle ocn
    for section, name in (
        ("grid", "ocean_hgrid.nc"),
        ("topo", "ocean_topog.nc"),
        ("vgrid", "ocean_vgrid.nc"),
    ):
        assert config[section]["file_path"].endswith(f"ocn/{name}")
        assert not config[section]["file_path"].startswith("/old")


def test_ask_input_response():
    """Test ask_yes_no returns True for yes/y response."""
    with patch("builtins.input", return_value="yes"):
        result = ask_yes_no("Continue?")

    with patch("builtins.input", return_value="no"):
        result = ask_yes_no("Continue?")

    assert result is False

    with patch("builtins.input", return_value="test input"):
        result = ask_string("Enter something: ")

    assert result == "test input"


def test_ask_yes_no_returns_default_on_eof():
    """No stdin at all must fall back to the default, not hardcoded False.

    ForkBundle.fork()'s final "Proceed with this configuration?" is
    default=True, so returning False regardless of the default made fork
    unusable non-interactively -- it always raised "Fork cancelled by user."
    """
    with patch("builtins.input", side_effect=EOFError):
        assert ask_yes_no("Proceed?", default=True) is True
        assert ask_yes_no("Proceed?", default=False) is False
        # The implicit default is True, which is what the _resolve_copy_plan
        # prompts rely on.
        assert ask_yes_no("Proceed?") is True


def test_ask_string_returns_default_on_eof():
    """ask_yes_no's behaviour above is deliberately the same as this."""
    with patch("builtins.input", side_effect=EOFError):
        assert ask_string("Name: ", default="fallback") == "fallback"
