"""CLI-level tests for the `crocodash` entry point.

These stop at argument parsing and dispatch -- what flags exist, and what the
handler forwards -- and stub out the work itself. The behaviour behind each flag
is covered by tests/test_recipe_functions.py.
"""

import logging
import sys

import pytest
import yaml

import CrocoDash.cli as cli
import CrocoDash.recipe as recipe


@pytest.fixture
def captured_create(monkeypatch):
    """Run `crocodash create` without creating anything.

    _create imports load_config/create_case_from_yaml from CrocoDash.recipe at
    call time, so patching them on the module is enough -- no import-order
    juggling needed.
    """
    calls = {}

    monkeypatch.setattr(recipe, "load_config", lambda path: {"path": path})

    def fake_create(config, override=False, configure_only=False):
        calls.update(config=config, override=override, configure_only=configure_only)

    monkeypatch.setattr(recipe, "create_case_from_yaml", fake_create)

    def run(*argv):
        monkeypatch.setattr("sys.argv", ["crocodash", "create", *argv])
        cli.main()
        return calls

    return run


def test_create_configure_only_defaults_off(captured_create):
    """Omitting the flag must keep the full create+process behaviour."""
    calls = captured_create("--config", "case.yaml")
    assert calls["configure_only"] is False


def test_create_configure_only_flag(captured_create):
    """--configure-only stops after configure_forcings.

    Needed by callers that stage their own input data between configuring a
    case and extracting its forcing -- CrocoDashContainer's regional test suite drives
    exactly this split (`crocodash create --configure-only`, stage, then
    `crocodash process`).
    """
    calls = captured_create("--config", "case.yaml", "--configure-only")
    assert calls["configure_only"] is True


def test_create_forwards_override(captured_create):
    """The flag must not disturb the argument that was already there."""
    calls = captured_create("--config", "case.yaml", "--override")
    assert calls["override"] is True
    assert calls["configure_only"] is False


def test_create_says_which_command_to_run_after_a_download_script(
    monkeypatch, tmp_path, capsys
):
    """A script-type product stops `crocodash create` with the command to run
    once the script has fetched the data, not a traceback."""
    from CrocoDash.forcing.utils import DownloadScriptWritten

    script = tmp_path / "get_glorys_data.sh"
    monkeypatch.setattr(
        recipe, "load_config", lambda path: {"case": {"caseroot": "~/cases/mycase"}}
    )

    def fake_create(config, override=False, configure_only=False):
        raise DownloadScriptWritten([script])

    monkeypatch.setattr(recipe, "create_case_from_yaml", fake_create)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr("sys.argv", ["crocodash", "create", "--config", "case.yaml"])

    with pytest.raises(SystemExit) as exc:
        cli.main()

    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert str(script) in err
    assert f"crocodash process --caseroot {tmp_path}/cases/mycase --all" in err


def test_dump_writes_only_yaml_to_stdout(monkeypatch, capsys):
    """Log lines go to stderr, so `crocodash dump > case.yaml` gives a loadable file."""

    def fake_case_to_yaml(caseroot):
        # A handler made now binds sys.stdout, as CrocoDash's and visualCaseGen's do.
        handler = logging.StreamHandler(sys.stdout)
        logger = logging.getLogger("test_dump")
        logger.addHandler(handler)
        logger.warning("a log line")
        logger.removeHandler(handler)
        return {"case": {"caseroot": caseroot}}

    monkeypatch.setattr(recipe, "case_to_yaml", fake_case_to_yaml)
    monkeypatch.setattr("sys.argv", ["crocodash", "dump", "--caseroot", "/a/case"])
    cli.main()
    out, err = capsys.readouterr()
    assert yaml.safe_load(out) == {"case": {"caseroot": "/a/case"}}
    assert "a log line" in err
