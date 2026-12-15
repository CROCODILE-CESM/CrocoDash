import pytest
import numpy as np
import pandas as pd
import xarray as xr
from datetime import datetime
from pathlib import Path

import CrocoDash.forcing.obc as obc_module
from CrocoDash.forcing.obc import (
    process_obc_conditions,
    _merge_boundary,
    _regrid_boundaries,
    _validate_coverage,
    _ocean_bbox_for_boundary,
)
from CrocoDash.forcing.utils import fetch_raw_chunk, is_valid_netcdf
from CrocoDash.forcing.mom6 import _regrid_obc_chunk
from CrocoDash.grid import Grid
from CrocoDash.topo import Topo


def test_date_string_slice_includes_noon_stamped_trailing_day():
    """The per-regrid-chunk slice uses date strings (not chunk_start/chunk_end
    datetimes) because pandas partial-string indexing covers the end string's
    whole calendar day. Daily-mean products like GLORYS stamp each day's value
    at noon, so a midnight-anchored datetime slice would exclude a single-day
    trailing chunk (e.g. a date range that isn't an exact multiple of
    regrid_step_days) entirely, crashing downstream on a zero-size array.
    """
    times = pd.date_range("2020-01-01 12:00", periods=16, freq="D")
    ds_full = xr.Dataset({"var": ("time", np.arange(16))}, coords={"time": times})

    chunk_start, chunk_end = datetime(2020, 1, 16), datetime(2020, 1, 16)
    start_str = chunk_start.strftime("%Y-%m-%d")
    end_str = chunk_end.strftime("%Y-%m-%d")

    sliced = ds_full.sel(time=slice(start_str, end_str))
    assert sliced.sizes["time"] == 1
    assert sliced.time.values[0] == np.datetime64("2020-01-16T12:00:00")


# ---------------------------------------------------------------------------
# Fixture: minimal config.json that process_obc_conditions can load
# ---------------------------------------------------------------------------


@pytest.fixture
def obc_config(tmp_path, get_rect_grid):
    grid = get_rect_grid
    hgrid_path = tmp_path / "hgrid.nc"
    grid.write_supergrid(hgrid_path)

    raw_dir = tmp_path / "raw"
    regridded_dir = tmp_path / "regridded"
    output_dir = tmp_path / "output"
    raw_dir.mkdir()
    regridded_dir.mkdir()
    output_dir.mkdir()

    kwargs = dict(
        start_date="2020-01-01",
        end_date="2020-01-15",
        boundary_number_conversion={"east": 1, "south": 2},
        product_name="GLORYS",
        function_name="get_glorys_data_from_rda",
        variables=[],
        extra_args={},
        dataset_varnames={
            "u_var_name": "uo",
            "v_var_name": "vo",
            "eta_var_name": "zos",
            "tracer_var_names": {"temp": "thetao", "salt": "so"},
            "time": "time",
            "tracer_x_coord": "longitude",
            "tracer_y_coord": "latitude",
            "u_y_coord": "latitude",
            "u_x_coord": "longitude",
            "v_x_coord": "longitude",
            "v_y_coord": "latitude",
            "depth_coord": "depth",
        },
        hgrid_path=str(hgrid_path),
        raw_dataset_path=str(raw_dir),
        regridded_dataset_path=str(regridded_dir),
        output_path=str(output_dir),
        regrid_chunk_fn=_regrid_obc_chunk,
        get_step_days=None,
        regrid_step_days=5,
    )
    return kwargs, tmp_path


# ---------------------------------------------------------------------------
# Regression: bathymetry_path must actually narrow the GET download bbox
# ---------------------------------------------------------------------------


def test_process_obc_conditions_uses_tmask_bbox_for_get(
    obc_config, get_rect_grid, monkeypatch, tmp_path
):
    """bathymetry_path is only useful if the tmask-derived per-boundary bbox
    it produces actually reaches the download call. process_obc_conditions
    computed `boundary_bboxes` from the tmask but never passed it to
    `_get_boundary`, which independently recomputed the *full* supergrid
    bbox regardless of bathymetry_path -- silently making the whole feature
    a no-op. This pins `_get_boundary` to receive the tmask-derived box, and
    that the box is actually narrower than the full-grid one (i.e. the test
    grid's land carving is doing something, not incidentally matching).
    """
    kwargs, case_tmp_path = obc_config
    grid = get_rect_grid

    # Carve land into the western half of the south edge so the south
    # boundary's tmask-derived bbox is narrower than the full grid edge.
    topo = Topo(grid=grid, min_depth=9.5, git=False)
    depth = np.full((grid.ny, grid.nx), 10.0)
    depth[0, : grid.nx // 2] = 0.0  # land: south row, western half
    topo.send_entire_depth_change_to_tcm(
        xr.DataArray(depth, dims=["ny", "nx"], attrs={"units": "m"})
    )
    bathymetry_path = tmp_path / "topo.nc"
    topo.write_topo(bathymetry_path)

    hgrid_path = Path(kwargs["hgrid_path"])
    hgrid_ds = xr.open_dataset(hgrid_path)
    full_south_bbox = Grid.get_bounding_boxes(hgrid_ds)["south"]
    expected_tmask_bbox = _ocean_bbox_for_boundary(
        hgrid_ds, topo.supergridmask, "south"
    )

    # The land carving should have actually narrowed the box -- otherwise
    # this test can't distinguish "tmask bbox used" from "full bbox used".
    assert expected_tmask_bbox["lon_min"] > full_south_bbox["lon_min"]

    captured_latlon = {}

    def fake_get_boundary(boundary, latlon, **_kwargs):
        captured_latlon[boundary] = latlon
        return set()

    monkeypatch.setattr(obc_module, "_get_boundary", fake_get_boundary)
    monkeypatch.setattr(
        obc_module,
        "_regrid_boundaries",
        lambda boundaries, **_k: dict.fromkeys(boundaries, []),
    )
    monkeypatch.setattr(obc_module, "_validate_coverage", lambda *a, **k: [])
    monkeypatch.setattr(obc_module, "_merge_boundary", lambda *a, **k: None)
    # One CPU keeps the stubbed MERGE in-process (a lambda can't go to a pool).
    monkeypatch.setattr(obc_module, "available_cpus", lambda: 1)

    process_obc_conditions(**kwargs, bathymetry_path=bathymetry_path)

    assert captured_latlon["south"] == pytest.approx(expected_tmask_bbox)
    assert captured_latlon["south"] != pytest.approx(full_south_bbox)


# ---------------------------------------------------------------------------
# Preview: verify get_pairs and regrid_pairs are computed correctly
# ---------------------------------------------------------------------------


def test_preview_get_outputs(obc_config):
    kwargs, tmp_path = obc_config
    preview = process_obc_conditions(**kwargs, preview=True)

    # get_step=None → one pair covering the full range
    assert len(preview["get_pairs"]) == 1
    assert preview["get_pairs"][0][0] == datetime.strptime("20200101", "%Y%m%d")
    assert preview["get_pairs"][0][1] == datetime.strptime("20200115", "%Y%m%d")

    # regrid_step=5 → three 5-day chunks: (01-05), (06-10), (11-15)
    assert len(preview["regrid_pairs"]) == 3
    assert preview["regrid_pairs"][0] == (
        datetime.strptime("20200101", "%Y%m%d"),
        datetime.strptime("20200105", "%Y%m%d"),
    )
    assert preview["regrid_pairs"][1] == (
        datetime.strptime("20200106", "%Y%m%d"),
        datetime.strptime("20200110", "%Y%m%d"),
    )
    assert preview["regrid_pairs"][2] == (
        datetime.strptime("20200111", "%Y%m%d"),
        datetime.strptime("20200115", "%Y%m%d"),
    )

    assert set(preview["boundaries"]) == {"east", "south"}


# ---------------------------------------------------------------------------
# Unit test: _merge_boundary - tests merge without any external data
# ---------------------------------------------------------------------------


def test_merge_single_boundary(
    tmp_path, generate_piecewise_raw_data, dummy_mom6_obc_data_factory, get_rect_grid
):
    grid = get_rect_grid
    bounds = Grid.get_bounding_boxes(grid)

    east = dummy_mom6_obc_data_factory(
        bounds["ic"]["lat_min"],
        bounds["ic"]["lat_max"],
        bounds["ic"]["lon_min"],
        bounds["ic"]["lon_max"],
        "001",
        6,
    )
    piecewise_factory = generate_piecewise_raw_data
    regridded_dir = Path(
        piecewise_factory(east, "2020-01-01", "2020-01-10", "forcing_obc_segment_001_")
    )
    output_dir = tmp_path / "output"
    output_dir.mkdir()

    chunk_files = sorted(regridded_dir.glob("forcing_obc_segment_001_*.nc"))
    assert len(chunk_files) > 0

    result = _merge_boundary("001", chunk_files, output_dir)

    assert result.exists()
    assert result.name == "forcing_obc_segment_001.nc"
    ds = xr.open_dataset(result)
    assert "time" in ds.dims
    ds.close()


def test_merge_rejects_non_monotonic_time(
    tmp_path, dummy_mom6_obc_data_factory, get_rect_grid
):
    """Chunks that do not line up on a common epoch must be caught at merge."""
    grid = get_rect_grid
    bounds = Grid.get_bounding_boxes(grid)
    east = dummy_mom6_obc_data_factory(
        bounds["ic"]["lat_min"],
        bounds["ic"]["lat_max"],
        bounds["ic"]["lon_min"],
        bounds["ic"]["lon_max"],
        "001",
        3,
    )
    regridded_dir = tmp_path / "regridded"
    regridded_dir.mkdir()
    # Both chunks start at t=0 -- the shape a zero-based per-chunk axis makes.
    for name in (
        "forcing_obc_segment_001_2020-01-01_2020-01-03.nc",
        "forcing_obc_segment_001_2020-01-04_2020-01-06.nc",
    ):
        east.to_netcdf(regridded_dir / name)
    output_dir = tmp_path / "output"
    output_dir.mkdir()

    with pytest.raises(ValueError, match="not monotonically increasing"):
        _merge_boundary("001", sorted(regridded_dir.glob("*.nc")), output_dir)


def _noleap_chunk(path, days):
    import cftime

    time = [cftime.DatetimeNoLeap(2000, 1, d) for d in days]
    xr.Dataset(
        {"temp_segment_001": (("time", "nx_segment_001"), np.ones((len(days), 2)))},
        coords={"time": time},
    ).to_netcdf(path)


def test_merge_accepts_a_noleap_time_axis(tmp_path):
    """CESM output products run on a noleap calendar, which decodes to cftime
    objects; the time-order check must not choke on them."""
    regridded_dir = tmp_path / "regridded"
    regridded_dir.mkdir()
    _noleap_chunk(regridded_dir / "forcing_obc_segment_001_a.nc", [1, 2, 3])
    _noleap_chunk(regridded_dir / "forcing_obc_segment_001_b.nc", [4, 5, 6])
    output_dir = tmp_path / "output"
    output_dir.mkdir()

    result = _merge_boundary("001", sorted(regridded_dir.glob("*.nc")), output_dir)
    with xr.open_dataset(result) as ds:
        assert ds.sizes["time"] == 6


def test_merge_rejects_a_non_monotonic_noleap_time_axis(tmp_path):
    regridded_dir = tmp_path / "regridded"
    regridded_dir.mkdir()
    _noleap_chunk(regridded_dir / "forcing_obc_segment_001_a.nc", [1, 2, 3])
    _noleap_chunk(regridded_dir / "forcing_obc_segment_001_b.nc", [1, 2, 3])
    output_dir = tmp_path / "output"
    output_dir.mkdir()

    with pytest.raises(ValueError, match="not monotonically increasing"):
        _merge_boundary("001", sorted(regridded_dir.glob("*.nc")), output_dir)


# ---------------------------------------------------------------------------
# Unit test: _regrid_boundaries's num_workers > 1 branch
# ---------------------------------------------------------------------------


def _fake_regrid_chunk_fn(
    ds, hgrid, boundary, seg_id, outfolder, regridders=None, **_kwargs
):
    """Stand-in regrid_chunk_fn: writes the chunk straight through, and fails
    if it is handed another boundary's regridders.

    Must be a module-level function (not a local closure) so it can be
    pickled to the ProcessPoolExecutor workers.
    """
    if regridders not in (None, {"boundary": boundary}):
        raise AssertionError(f"{boundary} was handed regridders {regridders}")
    outfolder = Path(outfolder)
    outfolder.mkdir(parents=True, exist_ok=True)
    ds.to_netcdf(outfolder / f"forcing_obc_segment_{seg_id:03d}.nc")
    return {"boundary": boundary}


def test_regrid_boundaries_shares_one_pool(tmp_path, get_rect_grid, monkeypatch):
    """Every boundary's slices go on one pool, each worker taking a contiguous
    run: 2 boundaries x 3 slices on 4 workers gives runs of 2, 2, 1 and 1, so
    the second run crosses from east into west and must not hand west east's
    regridders. CI's other coverage of the engine is either @pytest.mark.slow
    or monkeypatches it away, so this branch is never exercised for real.
    available_cpus() is pinned so the test doesn't depend on the runner.

    Using one raw file spanning the whole range (get_step_days=None) against
    narrower regrid chunks also exercises the get/regrid chunk-size
    independence _files_overlapping_range restores.
    """
    monkeypatch.setattr(obc_module, "available_cpus", lambda: 4)

    grid = get_rect_grid
    hgrid_path = tmp_path / "hgrid.nc"
    grid.write_supergrid(hgrid_path)

    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    output_dir = tmp_path / "regridded"
    output_dir.mkdir()

    start_date, end_date = datetime(2020, 1, 1), datetime(2020, 1, 6)
    times = pd.date_range("2020-01-01 12:00", periods=6, freq="D")
    raw_ds = xr.Dataset({"var": ("time", np.arange(6))}, coords={"time": times})
    boundaries = {}
    for seg_id, boundary in ((1, "east"), (2, "west")):
        raw_file = raw_dir / f"{boundary}_unprocessed.2020-01-01_2020-01-06.nc"
        raw_ds.to_netcdf(raw_file)
        boundaries[boundary] = (seg_id, [raw_file])

    result = _regrid_boundaries(
        boundaries=boundaries,
        start_date=start_date,
        end_date=end_date,
        regrid_step_days=2,
        hgrid_path=str(hgrid_path),
        output_folder=str(output_dir),
        dataset_varnames={},
        regrid_chunk_fn=_fake_regrid_chunk_fn,
    )

    for boundary, (seg_id, _) in boundaries.items():
        assert [Path(p).name for p in result[boundary]] == [
            f"forcing_obc_segment_{seg_id:03d}_2020-01-0{d}_2020-01-0{d + 1}.nc"
            for d in (1, 3, 5)
        ]
        assert all(Path(p).exists() for p in result[boundary])


def test_regrid_keeps_one_copy_of_a_record_two_raw_chunks_share(
    tmp_path, get_rect_grid, monkeypatch
):
    """July's monthly mean overlaps the GET chunks on both sides of Jul 1/2,
    so both raw files hold it. MERGE and MOM6 need each time once."""
    monkeypatch.setattr(obc_module, "available_cpus", lambda: 1)
    hgrid_path = tmp_path / "hgrid.nc"
    get_rect_grid.write_supergrid(hgrid_path)
    (tmp_path / "regridded").mkdir()
    raw_files = []
    for dates, months in [("06-01_2000-07-01", (6, 7)), ("07-02_2000-08-01", (7, 8))]:
        raw = xr.Dataset(
            {"var": ("time", [float(m) for m in months])},
            coords={"time": [datetime(2000, m, 1) for m in months]},
        )
        raw_files.append(tmp_path / f"east_unprocessed.2000-{dates}.nc")
        raw.to_netcdf(raw_files[-1])

    [regridded] = _regrid_boundaries(
        boundaries={"east": (1, raw_files)},
        start_date=datetime(2000, 6, 1),
        end_date=datetime(2000, 8, 1),
        regrid_step_days=62,
        hgrid_path=str(hgrid_path),
        output_folder=str(tmp_path / "regridded"),
        dataset_varnames={},
        regrid_chunk_fn=_fake_regrid_chunk_fn,
    )["east"]

    with xr.open_dataset(regridded) as ds:
        assert ds["var"].values.tolist() == [6.0, 7.0, 8.0]


# ---------------------------------------------------------------------------
# Slow integration tests (require real data access)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_obc_merge_workflow(
    obc_config, generate_piecewise_raw_data, dummy_mom6_obc_data_factory, get_rect_grid
):
    kwargs, tmp_path = obc_config
    grid = get_rect_grid
    bounds = Grid.get_bounding_boxes(grid)
    raw_dir = tmp_path / "raw"
    regridded_dir = tmp_path / "regridded"
    output_dir = tmp_path / "output"

    east = dummy_mom6_obc_data_factory(
        bounds["ic"]["lat_min"],
        bounds["ic"]["lat_max"],
        bounds["ic"]["lon_min"],
        bounds["ic"]["lon_max"],
        "001",
        6,
    )
    south = dummy_mom6_obc_data_factory(
        bounds["ic"]["lat_min"],
        bounds["ic"]["lat_max"],
        bounds["ic"]["lon_min"],
        bounds["ic"]["lon_max"],
        "002",
        6,
    )
    # get_step=None → one raw file per boundary covering the full range
    for boundary, ds in [("east", east), ("south", south)]:
        ds.to_netcdf(raw_dir / f"{boundary}_unprocessed.2020-01-01_2020-01-15.nc")

    # regrid_step=5 → three regridded chunks per boundary
    for seg, ds in [("001", east), ("002", south)]:
        for fname in [
            f"forcing_obc_segment_{seg}_2020-01-01_2020-01-05.nc",
            f"forcing_obc_segment_{seg}_2020-01-06_2020-01-10.nc",
            f"forcing_obc_segment_{seg}_2020-01-11_2020-01-15.nc",
        ]:
            ds.to_netcdf(regridded_dir / fname)

    process_obc_conditions(**kwargs)

    for seg in ["001", "002"]:
        out = output_dir / f"forcing_obc_segment_{seg}.nc"
        assert out.exists()
        ds = xr.open_dataset(out)
        assert "time" in ds.dims
        ds.close()


# ---------------------------------------------------------------------------
# Unit tests: _validate_coverage (covers success, empty, wrong endpoints, gap, overlap)
# ---------------------------------------------------------------------------


def test_validate_coverage(tmp_path):
    start, end = datetime(2020, 1, 1), datetime(2020, 1, 15)

    def parse(f):
        s, e = f.stem.split("_")
        return datetime.fromisoformat(s), datetime.fromisoformat(e)

    good = [
        tmp_path / "2020-01-01_2020-01-05.nc",
        tmp_path / "2020-01-06_2020-01-10.nc",
        tmp_path / "2020-01-11_2020-01-15.nc",
    ]
    for f in good:
        f.touch()
    result = _validate_coverage(good, parse, "east", start, end)
    assert result == good

    with pytest.raises(FileNotFoundError):
        _validate_coverage([], parse, "east", start, end)

    bad_start = [tmp_path / "2020-01-03_2020-01-15.nc"]
    bad_start[0].touch()
    with pytest.raises(ValueError, match="starts"):
        _validate_coverage(bad_start, parse, "east", start, end)

    gap = [tmp_path / "2020-01-01_2020-01-05.nc", tmp_path / "2020-01-07_2020-01-15.nc"]
    for f in gap:
        f.touch()
    with pytest.raises(ValueError, match="Gap"):
        _validate_coverage(gap, parse, "east", start, end)

    overlap = [
        tmp_path / "2020-01-01_2020-01-05.nc",
        tmp_path / "2020-01-05_2020-01-15.nc",
    ]
    for f in overlap:
        f.touch()
    with pytest.raises(ValueError, match="Overlapping"):
        _validate_coverage(overlap, parse, "east", start, end)


# ---------------------------------------------------------------------------
# Unit tests: corruption detection
# ---------------------------------------------------------------------------


def test_is_valid_netcdf_corrupt_file(tmp_path):
    bad = tmp_path / "corrupt.nc"
    bad.write_bytes(b"not a netcdf file at all")
    assert not is_valid_netcdf(bad)


def test_fetch_raw_chunk_refetches_after_an_interrupted_download(tmp_path):
    """netCDF4 puts its signature on disk before the data, so a download killed
    partway passed is_valid_netcdf and the rerun kept it, all NaN."""

    def download(output_folder, output_filename, killed, **_):
        temp = np.nan if killed else 1.0
        xr.Dataset({"temp": ("t", [temp])}).to_netcdf(output_folder / output_filename)
        if killed:
            raise RuntimeError("killed mid-write")

    bbox = dict.fromkeys(["lat_min", "lat_max", "lon_min", "lon_max"], 0.0)
    fetch = lambda killed: fetch_raw_chunk(
        download, [], bbox, tmp_path, "east.nc", [], {"killed": killed}
    )
    with pytest.raises(RuntimeError, match="killed"):
        fetch(killed=True)
    with xr.open_dataset(fetch(killed=False)) as ds:
        assert ds["temp"].item() == 1.0
    assert [p.name for p in tmp_path.iterdir()] == ["east.nc"]


def test_merge_boundary_corrupt_existing_raises(
    tmp_path, dummy_mom6_obc_data_factory, get_rect_grid
):
    grid = get_rect_grid
    bounds = Grid.get_bounding_boxes(grid)
    east = dummy_mom6_obc_data_factory(
        bounds["ic"]["lat_min"],
        bounds["ic"]["lat_max"],
        bounds["ic"]["lon_min"],
        bounds["ic"]["lon_max"],
        "001",
        6,
    )
    regridded_dir = tmp_path / "regridded"
    regridded_dir.mkdir()
    output_dir = tmp_path / "output"
    output_dir.mkdir()

    chunk_file = regridded_dir / "forcing_obc_segment_001_2020-01-01_2020-01-05.nc"
    east.to_netcdf(chunk_file)

    merged = output_dir / "forcing_obc_segment_001.nc"
    merged.write_bytes(b"corrupted data")

    with pytest.raises(RuntimeError, match="not valid NetCDF"):
        _merge_boundary("001", [chunk_file], output_dir)
