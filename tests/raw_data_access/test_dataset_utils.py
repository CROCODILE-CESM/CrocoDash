"""Unit tests for CrocoDash/raw_data_access/datasets/utils.py helpers."""

import os
import stat
from pathlib import Path

import pytest

from CrocoDash.raw_data_access.datasets.gebco import GEBCO
from CrocoDash.raw_data_access.datasets.seawifs import SeaWIFS
from CrocoDash.raw_data_access.datasets.utils import (
    convert_lons_to_180_range,
    write_bash_curl_script,
)


def test_convert_lons_to_180_range_basic():
    """Longitudes > 180 should wrap into [-180, 180)."""
    out = convert_lons_to_180_range(190, 0, -10, 360)
    assert out == [-170, 0, -10, 0]


def test_convert_lons_to_180_range_returns_list():
    """The function always returns a list, even for a single argument."""
    out = convert_lons_to_180_range(45)
    assert isinstance(out, list)
    assert out == [45]


def test_write_bash_curl_script_creates_executable_script(tmp_path):
    """write_bash_curl_script writes a shell script with curl and sets the +x bit,
    creating its folder first."""
    script_path = write_bash_curl_script(
        url="https://example.com/file.nc",
        script_name="download.sh",
        output_folder=str(tmp_path / "not_yet_made"),
        output_filename="file.nc",
    )
    assert os.path.exists(script_path)

    with open(script_path) as f:
        body = f.read()
    assert body.startswith("#!/bin/bash")
    assert "curl -L 'https://example.com/file.nc'" in body
    assert "file.nc" in body

    # Ensure executable bit is set (owner, group, or other).
    mode = os.stat(script_path).st_mode
    assert mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


@pytest.mark.parametrize(
    "method, script_name",
    [
        (SeaWIFS.get_global_seawifs_script_for_cli, "get_seawifs_data.sh"),
        (GEBCO.get_gebco_data_script, "get_gebco_data.sh"),
    ],
)
def test_script_methods_work_on_their_defaults(
    tmp_path, monkeypatch, method, script_name
):
    """With no output_folder, a script method writes its script to the working
    directory and downloads there."""
    monkeypatch.chdir(tmp_path)
    script = Path(method())
    assert script == tmp_path / script_name
    assert "None" not in script.read_text()


GEBCO_CEDA_URL = (
    "https://dap.ceda.ac.uk/bodc/gebco/global/gebco_2024/"
    "ice_surface_elevation/netcdf/GEBCO_2024_CF.nc"
)
GEBCO_METHODS = ["get_gebco_data_with_python", "get_gebco_data_script"]

# netCDF-4 starts with the HDF5 signature, classic netCDF with "CDF" and a version.
NETCDF_BYTES = b"\x89HDF\r\n\x1a\n" + b"synthetic grid payload" * 1000
CLASSIC_BYTES = b"CDF\x02" + b"synthetic grid payload" * 1000
# Responses that merely mention a format are not grids.
NOT_GRIDS = [
    pytest.param(b"HDF5 service is down, try later", id="hdf-text"),
    pytest.param(b"CDF error page", id="cdf-text"),
    pytest.param(b"PK\x03\x04" + b"\0" * 64, id="zip"),
    pytest.param(b"", id="empty"),
]
SCRIPT_FAILS = [*NOT_GRIDS, pytest.param(None, id="curl-fails")]

FAKE_CURL = """#!/bin/bash
# Stands in for `curl -fL URL -o DEST`: DEST is the fourth argument.
if [ -z "$PAYLOAD" ]; then
    echo partial > "$4"
    exit 22
fi
cp "$PAYLOAD" "$4"
"""


def _serve_gebco(monkeypatch, payload, fail_after=None):
    """Make GEBCO's download return these bytes; return the URLs it requests."""
    from contextlib import nullcontext
    from types import SimpleNamespace
    import requests
    import CrocoDash.raw_data_access.datasets.gebco as gebco

    requested = []

    def iter_content(chunk_size):
        for start in range(0, len(payload), chunk_size):
            if fail_after is not None and start >= fail_after:
                raise requests.ConnectionError("connection dropped")
            yield payload[start : start + chunk_size]

    response = SimpleNamespace(
        raise_for_status=lambda: None,
        iter_content=iter_content,
    )

    def fake_get(url, **kwargs):
        requested.append(url)
        return nullcontext(response)

    def no_zip(*args, **kwargs):
        raise AssertionError("the download is a netCDF; nothing should unzip it")

    monkeypatch.setattr(gebco.requests, "get", fake_get)
    monkeypatch.setattr(gebco, "ZipFile", no_zip, raising=False)
    return requested


def _seed_gebco_folder(folder):
    """Add an old grid and an unrelated .part; return the folder's contents."""
    (folder / "GEBCO_2024.nc").write_bytes(b"earlier grid")
    (folder / "GEBCO_2024.nc.part").write_bytes(b"someone else's data")
    return {p.name: p.read_bytes() for p in folder.iterdir()}


@pytest.mark.parametrize("payload", [NETCDF_BYTES, CLASSIC_BYTES])
def test_gebco_python_saves_the_netcdf_as_is(tmp_path, monkeypatch, payload):
    """The URL serves the grid itself: write it unchanged, return its path."""
    before = _seed_gebco_folder(tmp_path)
    requested = _serve_gebco(monkeypatch, payload)
    path = GEBCO.get_gebco_data_with_python(tmp_path)
    assert requested == [GEBCO_CEDA_URL]
    assert path == tmp_path / "GEBCO_2024.nc"
    named = GEBCO.get_gebco_data_with_python(tmp_path, output_filename="g.nc")
    assert named == tmp_path / "g.nc"
    after = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert after == {**before, "GEBCO_2024.nc": payload, "g.nc": payload}


@pytest.mark.parametrize("payload", NOT_GRIDS)
def test_gebco_python_rejects_a_non_grid(tmp_path, monkeypatch, payload):
    """A 200 that is not a grid is an error; the folder is left as it was."""
    before = _seed_gebco_folder(tmp_path)
    _serve_gebco(monkeypatch, payload)
    with pytest.raises(ValueError, match="netCDF"):
        GEBCO.get_gebco_data_with_python(tmp_path)
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


@pytest.mark.parametrize("fail_after", [0, 1], ids=["no-bytes", "mid-stream"])
def test_gebco_python_failure_keeps_files(tmp_path, monkeypatch, fail_after):
    """A dropped connection leaves the earlier grid and any other .part alone."""
    before = _seed_gebco_folder(tmp_path)
    _serve_gebco(monkeypatch, NETCDF_BYTES, fail_after=fail_after)
    with pytest.raises(Exception, match="connection dropped"):
        GEBCO.get_gebco_data_with_python(tmp_path)
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


@pytest.mark.parametrize("method_name", GEBCO_METHODS)
def test_gebco_how_to_use_describes_the_netcdf(method_name):
    how_to_use = GEBCO._access_methods[method_name]._how_to_use
    assert "~7.5 GB netCDF" in how_to_use
    assert "450 MB" not in how_to_use
    assert "zip" not in how_to_use


def test_gebco_script_downloads_the_netcdf_directly(tmp_path):
    """Same URL as the Python method, saved as .nc, with no unzip step."""
    script = GEBCO.get_gebco_data_script(tmp_path).read_text()
    # The output_folder line holds the pytest temp path, not the script's logic.
    lines = [line for line in script.splitlines() if "output_folder=" not in line]
    body = "\n".join(lines)
    assert f'FILE_URL="{GEBCO_CEDA_URL}"' in body
    assert 'FILENAME="GEBCO_2024.nc"' in body
    assert "unzip" not in body
    assert ".zip" not in body
    renamed = GEBCO.get_gebco_data_script(tmp_path, output_filename="g.nc")
    assert 'FILENAME="g.nc"' in renamed.read_text()


def _run_gebco_script(tmp_path, payload):
    """Run the GEBCO script with a stand-in curl; payload None makes curl fail."""
    import shutil
    import subprocess

    if shutil.which("bash") is None:
        pytest.skip("the GEBCO script needs bash")
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "curl").write_text(FAKE_CURL)
    (bindir / "curl").chmod(0o755)
    out = tmp_path / "out"
    script = GEBCO.get_gebco_data_script(out)
    before = _seed_gebco_folder(out)
    env = {**os.environ, "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}"}
    env["PAYLOAD"] = ""
    if payload is not None:
        (tmp_path / "payload.bin").write_bytes(payload)
        env["PAYLOAD"] = str(tmp_path / "payload.bin")
    result = subprocess.run(
        ["bash", str(script)],
        env=env,
        capture_output=True,
        text=True,
    )
    return result, out, before


def test_gebco_script_keeps_a_netcdf_download(tmp_path):
    """A served grid replaces the old one and changes nothing else."""
    result, out, before = _run_gebco_script(tmp_path, NETCDF_BYTES)
    assert result.returncode == 0, result.stderr
    after = {p.name: p.read_bytes() for p in out.iterdir()}
    assert after == {**before, "GEBCO_2024.nc": NETCDF_BYTES}


@pytest.mark.parametrize("payload", SCRIPT_FAILS)
def test_gebco_script_failure_keeps_files(tmp_path, payload):
    """A non-grid 200 or a failed transfer fails the script and changes nothing."""
    result, out, before = _run_gebco_script(tmp_path, payload)
    assert result.returncode != 0
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before
