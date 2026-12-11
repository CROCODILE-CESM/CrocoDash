from CrocoDash.raw_data_access.datasets import cesm_ocean_output as co
import xarray as xr
import pytest
import numpy as np
import cftime
import pandas as pd
from datetime import timedelta
from pathlib import Path
from CrocoDash.grid import Grid
from CrocoDash.raw_data_access.registry import ProductRegistry
from CrocoDash.raw_data_access.base import MOM6ForcingProduct


def test_get_cesm_single_variable_data_fosi(skip_if_not_glade, tmp_path):
    dates = ["2000-01-01", "2000-01-05"]
    lat_min = 30
    lat_max = 31
    lon_min = 289
    lon_max = 290
    paths = co.CESM_POP_OUTPUT.get_cesm_single_variable_data(
        dates,
        lat_min,
        lat_max,
        lon_min,
        lon_max,
        output_folder=tmp_path,
        output_filename="temp.nc",
        variables=["SSH"],
    )
    dataset = xr.open_dataset(paths[0])
    # Jan 1-5 lies inside one monthly mean: January's, dated at its start.
    assert list(dataset.time.values) == [cftime.DatetimeNoLeap(2000, 1, 1)]
    assert np.abs(dataset.TLAT.values[-1, 0] - lat_max) <= 4
    assert np.abs(dataset.TLAT.values[0, 0] - lat_min) <= 4
    assert np.abs(dataset.TLONG.values[0, -1] - lon_max) <= 4
    assert np.abs(dataset.TLONG.values[0, 0] - lon_min) <= 4


def test_get_cesm_single_variable_data_lens2_member(skip_if_not_glade, tmp_path):
    dates = ["2000-01", "2000-03"]
    lat_min = 30
    lat_max = 31
    lon_min = 289
    lon_max = 290
    paths = co.CESM_POP_OUTPUT.get_cesm_single_variable_data(
        dates,
        lat_min,
        lat_max,
        lon_min,
        lon_max,
        output_folder=tmp_path,
        variables=["SSH"],
        dataset_path="/gdex/data/d651056/CESM2-LE/ocn/proc/tseries/month_1",
        member="LE2-1001.001",
        date_format="%Y%m",
        regex=r"(\d{6})-(\d{6})",
    )
    dataset = xr.open_dataset(paths[0])

    assert np.abs(dataset.TLAT.values[-1, 0] - lat_max) <= 4
    assert np.abs(dataset.TLAT.values[0, 0] - lat_min) <= 4
    assert np.abs(dataset.TLONG.values[0, -1] - lon_max) <= 4
    assert np.abs(dataset.TLONG.values[0, 0] - lon_min) <= 4


@pytest.mark.slow
def test_get_cesm_single_variable_data_validation(skip_if_not_glade, tmp_path):

    assert ProductRegistry.validate_function(
        "cesm_pop_output", "get_cesm_single_variable_data"
    )


def test_get_cesm_single_variable_data_dates_and_thins_pop_means(tmp_path):
    """POP stamps a mean at the end of its month (January's at Feb 1), so it
    is dated at the month's first day; its first month starts a model step
    after midnight. freq thins the months to the ones that cover the sampled
    dates, and a data_freq the files don't have raises."""
    months = [cftime.DatetimeNoLeap(2000, m, 1) for m in range(1, 6)]
    starts = [cftime.DatetimeNoLeap(2000, 1, 1, 0, 31, 40)] + months[1:-1]
    ds = xr.Dataset(
        {
            "SSH": (("time", "nlat", "nlon"), np.zeros((4, 2, 2))),
            "time_bound": (("time", "d2"), np.array([starts, months[1:]]).T),
        },
        coords={
            "time": months[1:],
            "TLAT": (("nlat", "nlon"), [[30.0, 30.0], [31.0, 31.0]]),
            "TLONG": (("nlat", "nlon"), [[289.0, 290.0], [289.0, 290.0]]),
        },
    )
    ds.time.attrs["bounds"] = "time_bound"
    ds.to_netcdf(tmp_path / "pop.SSH.200001-200004.nc")

    def dates_read(out, **kwargs):
        paths = co.CESM_POP_OUTPUT.get_cesm_single_variable_data(
            ["2000-01-01", "2000-04-30"],
            30,
            31,
            289,
            290,
            output_folder=tmp_path / out,
            variables=["SSH"],
            dataset_path=tmp_path,
            **kwargs,
        )
        return list(xr.open_dataset(paths[0]).time.values)

    assert dates_read("all") == months[:-1]
    assert dates_read("thinned", freq="2MS") == [months[0], months[2]]
    with pytest.raises(ValueError, match="data_freq='D'"):
        dates_read("daily", data_freq="D")


def test_pop_velocities_are_rotated_to_east_north(tmp_path):
    """POP stores 0.5 m/s due east on a grid turned 30 degrees along the
    grid's axes; the merged file holds it as east/north (#359)."""
    angle = np.deg2rad(30.0)
    months = [cftime.DatetimeNoLeap(2000, m, 1) for m in (1, 2)]
    for name, value in [("UVEL", np.cos(angle) / 2), ("VVEL", -np.sin(angle) / 2)]:
        ds = xr.Dataset(
            {
                name: (("time", "nlat", "nlon"), np.full((1, 2, 2), value)),
                "time_bound": (("time", "d2"), [months]),
                "ANGLE": (("nlat", "nlon"), np.full((2, 2), angle)),
            },
            coords={
                "time": months[1:],
                "TLAT": (("nlat", "nlon"), [[30.0, 30.0], [31.0, 31.0]]),
                "TLONG": (("nlat", "nlon"), [[289.0, 290.0], [289.0, 290.0]]),
            },
        )
        ds.time.attrs["bounds"] = "time_bound"
        ds.to_netcdf(tmp_path / f"pop.{name}.200001-200001.nc")

    bbox = dict(lat_min=30, lat_max=31, lon_min=289, lon_max=290)
    co.CESM_POP_OUTPUT.get_cesm_single_variable_data(
        ["2000-01-01", "2000-01-05"],
        **bbox,
        output_folder=tmp_path / "out",
        output_filename="merged.nc",
        variables=["UVEL", "VVEL"],
        dataset_path=tmp_path,
    )
    merged = xr.open_dataset(tmp_path / "out" / "merged.nc")
    np.testing.assert_allclose(merged.UVEL, 0.5)
    np.testing.assert_allclose(merged.VVEL, 0.0, atol=1e-12)
    with pytest.raises(ValueError, match="ANGLE"):  # never pass them unrotated
        co.rotate_to_east_north(merged.drop_vars("ANGLE"), "UVEL", "VVEL", "ANGLE")


@pytest.mark.parametrize("hours", [6, 24])
def test_pop_means_are_floored_to_the_day_only_when_a_day_long(hours):
    """POP's first interval starts a model step after midnight. Daily means
    are dated at midnight of their day; 6-hourly ones at their own start, so
    a day's four records don't all land on 00:00."""
    t0 = cftime.DatetimeNoLeap(2000, 1, 1)
    ends = [t0 + timedelta(hours=hours * k) for k in range(1, 5)]
    starts = [cftime.DatetimeNoLeap(2000, 1, 1, 0, 31, 40)] + ends[:-1]
    ds = xr.Dataset(
        {"time_bound": (("time", "d2"), np.array([starts, ends]).T)},
        coords={"time": ends},
    )
    ds.time.attrs["bounds"] = "time_bound"
    midnights = [t0 + timedelta(days=k) for k in range(4)]
    expected = midnights if hours == 24 else starts
    assert list(co.date_means_at_interval_start(ds).time.values) == expected


def test_pop_means_without_time_bounds_raise():
    """Without bounds, end-stamped means can't be re-dated, and would come
    out a month late."""
    ds = xr.Dataset(coords={"time": [cftime.DatetimeNoLeap(2000, 2, 1)]})
    with pytest.raises(ValueError, match="time bounds"):
        co.date_means_at_interval_start(ds)


def test_select_records_thins_records_without_time_bounds():
    """Without time bounds (e.g. MOM6 snapshots, decoded to datetime64), freq
    keeps the record nearest each sampled date."""
    time = pd.date_range("2000-01-01", "2000-03-31", freq="D")
    ds = xr.Dataset({"zos": ("time", np.zeros(len(time)))}, coords={"time": time})
    kept = co.select_records(ds, (time[0], time[-1]), "D", "MS").time
    assert list(kept.dt.strftime("%m-%d").values) == ["01-01", "02-01", "03-01"]


@pytest.mark.parametrize("stamp", ["start", "middle"], ids=["pop_redated", "mom6"])
def test_a_window_keeps_the_months_whose_bounds_overlap_it(stamp):
    """Monthly means are dated at their month's start (CESM-POP, once
    re-dated) or its middle (MOM6: January at Jan 16 12:00). The IC asks for
    its start day and the next, and must get the start's month, not the
    file's first or the month before."""
    firsts = [cftime.DatetimeNoLeap(2000 + m // 12, m % 12 + 1, 1) for m in range(13)]
    lo, hi = np.array(firsts[:-1]), np.array(firsts[1:])
    ds = xr.Dataset(
        {
            "thetao": ("time", np.arange(1, 13)),  # the month's number
            "time_bnds": (("time", "nv"), np.stack([lo, hi], axis=1)),
        },
        coords={"time": lo if stamp == "start" else lo + (hi - lo) / 2},
    )
    ds.time.attrs["bounds"] = "time_bnds"

    def months(*window):
        return list(co.select_records(ds, window, "MS").thetao.values)

    assert months("2000-07-01", "2000-07-02") == [7]
    assert months("2000-07-15", "2000-07-16") == [7]
    assert months("2000-07-31", "2000-08-01") == [7, 8]


@pytest.mark.parametrize(
    ("bounded", "window"),
    [(False, ("2000-07-01", "2000-07-02")), (True, ("2001-03-01", "2001-03-02"))],
    ids=["mom6_month_start_without_bounds", "past_the_end_of_the_data"],
)
def test_a_window_without_a_record_raises(bounded, window):
    """The nearest record would be the wrong month: July 1 is nearer June's
    mid-month stamp than July's, and March 2001 would get December 2000."""
    firsts = [cftime.DatetimeNoLeap(2000 + m // 12, m % 12 + 1, 1) for m in range(13)]
    lo, hi = np.array(firsts[:-1]), np.array(firsts[1:])
    ds = xr.Dataset(coords={"time": lo + (hi - lo) / 2})  # MOM6: Jan 16 12:00
    if bounded:
        ds["time_bnds"] = (("time", "nv"), np.stack([lo, hi], axis=1))
        ds.time.attrs["bounds"] = "time_bnds"
    with pytest.raises(ValueError, match="no record"):
        co.select_records(ds, window, "MS")


def test_consecutive_windows_split_the_records_between_them():
    """Boundary chunks are back-to-back day ranges. Each keeps only its own
    records, or the merged boundary data repeats times and fails (#353).
    Daily means without bounds, stamped at noon."""
    time = pd.date_range("2000-01-01 12:00", periods=31, freq="D")
    ds = xr.Dataset({"zos": ("time", np.zeros(31))}, coords={"time": time})
    chunks = [("2000-01-01", "2000-01-07"), ("2000-01-08", "2000-01-14")]
    days = [list(co.select_records(ds, w, "D").time.dt.day.values) for w in chunks]
    assert days == [list(range(1, 8)), list(range(8, 15))]


def _write_mom6_history_file(
    path, lat_min=20, lat_max=25, lon_min=-90, lon_max=-85, ntime=10
):
    """Writes a synthetic multi-variable native MOM6 history file (one file, many vars)."""
    time = pd.date_range("2000-01-01", periods=ntime, freq="D")
    yh = np.linspace(lat_min, lat_max, 6)
    xh = np.linspace(lon_min, lon_max, 6)
    z_l = np.array([5.0, 50.0])
    shape_3d = (ntime, len(z_l), len(yh), len(xh))
    shape_2d = (ntime, len(yh), len(xh))
    ds = xr.Dataset(
        {
            "thetao": (("time", "z_l", "yh", "xh"), np.random.rand(*shape_3d)),
            "so": (("time", "z_l", "yh", "xh"), np.random.rand(*shape_3d)),
            "uo": (("time", "z_l", "yh", "xh"), np.random.rand(*shape_3d)),
            "vo": (("time", "z_l", "yh", "xh"), np.random.rand(*shape_3d)),
            "zos": (("time", "yh", "xh"), np.random.rand(*shape_2d)),
        },
        coords={"time": time, "z_l": z_l, "yh": yh, "xh": xh},
    )
    ds.to_netcdf(path)
    return path


def test_get_mom6_output_data_missing_dataset_path(tmp_path):
    with pytest.raises(FileNotFoundError):
        co.CESM_MOM_OUTPUT.get_mom6_output_data(
            dates=["2000-01-01", "2000-01-10"],
            data_freq="D",
            lat_min=20,
            lat_max=25,
            lon_min=-90,
            lon_max=-85,
            output_folder=tmp_path,
            dataset_path=tmp_path / "does_not_exist",
        )


def test_get_mom6_output_data_no_matching_files(tmp_path):
    with pytest.raises(FileNotFoundError):
        co.CESM_MOM_OUTPUT.get_mom6_output_data(
            dates=["2000-01-01", "2000-01-10"],
            data_freq="D",
            lat_min=20,
            lat_max=25,
            lon_min=-90,
            lon_max=-85,
            output_folder=tmp_path,
            dataset_path=tmp_path,
            file_glob="no_such_files*.nc",
        )


def test_get_mom6_output_data_reads_multi_var_file(tmp_path):
    lat_min, lat_max, lon_min, lon_max = 20, 25, -90, -85
    _write_mom6_history_file(
        tmp_path / "test_case.region.nc", lat_min, lat_max, lon_min, lon_max
    )

    paths = co.CESM_MOM_OUTPUT.get_mom6_output_data(
        dates=["2000-01-01", "2000-01-10"],
        data_freq="D",
        lat_min=lat_min,
        lat_max=lat_max,
        lon_min=lon_min,
        lon_max=lon_max,
        output_folder=tmp_path,
        output_filename="out.nc",
        variables=["thetao", "so", "uo", "vo", "zos"],
        dataset_path=tmp_path,
        file_glob="test_case.region*.nc",
    )

    ds = xr.open_dataset(paths[0])
    for var in ["thetao", "so", "uo", "vo", "zos"]:
        assert var in ds.data_vars
    assert ds.yh.max() <= lat_max + 1.5
    assert ds.yh.min() >= lat_min - 1.5
    assert ds.xh.max() <= lon_max + 1.5
    assert ds.xh.min() >= lon_min - 1.5


def test_get_mom6_output_data_drops_missing_variables(tmp_path):
    lat_min, lat_max, lon_min, lon_max = 20, 25, -90, -85
    _write_mom6_history_file(
        tmp_path / "test_case.region.nc", lat_min, lat_max, lon_min, lon_max
    )

    paths = co.CESM_MOM_OUTPUT.get_mom6_output_data(
        dates=["2000-01-01", "2000-01-10"],
        data_freq="D",
        lat_min=lat_min,
        lat_max=lat_max,
        lon_min=lon_min,
        lon_max=lon_max,
        output_folder=tmp_path,
        output_filename="out.nc",
        variables=["thetao", "not_a_real_variable"],
        dataset_path=tmp_path,
        file_glob="test_case.region*.nc",
    )

    ds = xr.open_dataset(paths[0])
    assert "thetao" in ds.data_vars
    assert "not_a_real_variable" not in ds.data_vars


def test_get_mom6_output_data_registered():
    # CESM_MOM_OUTPUT has no universal default dataset_path (it's meant to
    # point at any user-supplied directory), so the registry's "toy call"
    # validate_function can't succeed here - just check registration.
    ProductRegistry.load()
    assert "get_mom6_output_data" in ProductRegistry.list_access_methods(
        "cesm_mom_output"
    )


def _write_mom6_tseries_files(
    dataset_path, variables, lat_min=20, lat_max=25, lon_min=-90, lon_max=-85, ntime=10
):
    """Writes synthetic single-variable-per-file MOM6 tseries files (MOM6
    native names), with time_bounds on a real-date calendar as CESM's are."""
    time = pd.date_range("2000-01-01", periods=ntime, freq="D")
    yh = np.linspace(lat_min, lat_max, 6)
    xh = np.linspace(lon_min, lon_max, 6)
    bounds = np.stack([time, time + pd.Timedelta(days=1)], axis=1)
    for var in variables:
        ds = xr.Dataset(
            {
                var: (("time", "yh", "xh"), np.random.rand(ntime, 6, 6)),
                "time_bounds": (("time", "nbnd"), bounds),
            },
            coords={"time": time, "yh": yh, "xh": xh},
        )
        ds.time.attrs["bounds"] = "time_bounds"
        ds.to_netcdf(dataset_path / f"mom_case.{var}.20000101-20000110.nc")


def test_get_mom6_single_variable_data(tmp_path):
    lat_min, lat_max, lon_min, lon_max = 20, 25, -90, -85
    _write_mom6_tseries_files(
        tmp_path, ["thetao", "zos"], lat_min, lat_max, lon_min, lon_max
    )

    co.CESM_MOM_OUTPUT.get_mom6_single_variable_data(
        dates=["2000-01-01", "2000-01-10"],
        data_freq="D",
        lat_min=lat_min,
        lat_max=lat_max,
        lon_min=lon_min,
        lon_max=lon_max,
        output_folder=tmp_path,
        output_filename="out.nc",
        variables=["thetao", "zos"],
        dataset_path=tmp_path,
    )
    ds = xr.open_dataset(tmp_path / "out.nc")
    assert "thetao" in ds.data_vars
    assert "zos" in ds.data_vars
    assert ds.yh.max() <= lat_max + 1.5
    assert ds.yh.min() >= lat_min - 1.5
    # Merged as is, not spread over the grid by the subset's mask (#386).
    assert ds.time_bounds.dims == ("time", "nbnd")


def test_get_mom6_single_variable_data_registered():
    # Same rationale as test_get_mom6_output_data_registered above.
    ProductRegistry.load()
    assert "get_mom6_single_variable_data" in ProductRegistry.list_access_methods(
        "cesm_mom_output"
    )


@pytest.mark.parametrize("product", [co.CESM_POP_OUTPUT, co.CESM_MOM_OUTPUT])
def test_cesm_output_products_are_mom6_forcing_products(product):
    # Both feed the MOM6 IC/OBC pipeline, so they must inherit the
    # MOM6ForcingProduct contract (eta_var_name, boundary_fill_method, and the
    # marbl-aware write_metadata below). Subclassing plain ForcingProduct
    # instead lets them register fine and only fails at process_forcings time.
    assert issubclass(product, MOM6ForcingProduct)


@pytest.mark.parametrize("product", [co.CESM_POP_OUTPUT, co.CESM_MOM_OUTPUT])
def test_cesm_output_write_metadata_accepts_marbl_flag(product, tmp_path):
    # This is the exact call the MOM6 forcing driver makes; on a plain
    # ForcingProduct it raises TypeError on the keyword argument.
    meta = product.write_metadata(
        file_path=tmp_path / f"{product.product_name}.json",
        include_marbl_tracers=False,
    )
    assert {"temp", "salt"} <= set(meta["tracer_var_names"])
    assert meta["eta_var_name"] == product.eta_var_name
    assert "DIC" not in meta["tracer_var_names"]


def test_cesm_pop_output_write_metadata_merges_marbl_tracers(tmp_path):
    meta = co.CESM_POP_OUTPUT.write_metadata(
        file_path=tmp_path / "cesm_pop_output.json", include_marbl_tracers=True
    )
    assert {"temp", "salt", "DIC", "ALK", "O2"} <= set(meta["tracer_var_names"])


def test_parse_dataset(tmp_path, dummy_forcing_factory):

    ds = dummy_forcing_factory(
        36,
        56,
        36,
        56,
    )
    ds.to_netcdf(tmp_path / "east.DOC.20200101.20200102.nc")
    ds.to_netcdf(tmp_path / "west.DOC.20200101.20200102.nc")
    ds.to_netcdf(tmp_path / "north.DIC.20200101.20200102.nc")
    ds.to_netcdf(tmp_path / "south.DIC.20200101.20200102.nc")

    # Generate datasets

    vars = ["DIC", "DOC"]
    variable_info = co.parse_dataset(
        vars, tmp_path, "20200101", "20200131", regex=r"(\d{6,8}).(\d{6,8})"
    )

    assert str(tmp_path / "north.DIC.20200101.20200102.nc") in variable_info["DIC"]
    assert str(tmp_path / "west.DOC.20200101.20200102.nc") in variable_info["DOC"]


def test_subset_dataset(dummy_forcing_factory, get_rect_grid, tmp_path):

    ds = dummy_forcing_factory(
        0,
        15,
        270,
        300,
    )
    ds.to_netcdf(tmp_path / "east.thetao.20200101.20200102.nc")
    ds["time"] = ds.time + 32
    ds.to_netcdf(tmp_path / "west.thetao.20200101.20200102.nc")
    ds["time"] = ds.time + 32
    ds.to_netcdf(tmp_path / "north.so.20200101.20200102.nc")
    ds["time"] = ds.time + 32
    ds.to_netcdf(tmp_path / "south.so.20200101.20200102.nc")

    # Generate datasets

    vars = ["so", "thetao"]
    variable_info = co.parse_dataset(
        vars, tmp_path, "20200101", "20200131", regex=r"(\d{6,8}).(\d{6,8})"
    )

    grid = get_rect_grid
    boundary_info = Grid.get_bounding_boxes(grid)
    co.subset_dataset(
        variable_info=variable_info,
        output_path=tmp_path,
        lat_min=boundary_info["ic"]["lat_min"] - 1,
        lat_max=boundary_info["ic"]["lat_max"] + 1,
        lon_min=boundary_info["ic"]["lon_min"] - 1,
        lon_max=boundary_info["ic"]["lon_max"] + 1,
        lat_name="latitude",
        lon_name="longitude",
        preview=False,
    )
    assert any(p.name.startswith("so_subset") for p in tmp_path.glob("*.nc"))
    assert any(p.name.startswith("thetao_subset") for p in tmp_path.glob("*.nc"))
    matches = list(tmp_path.glob("thetao_subset*.nc"))
    ds = xr.open_dataset(matches[0])
    assert ds["latitude"].max() < boundary_info["ic"]["lat_max"] + 2
    assert ds["latitude"].min() > boundary_info["ic"]["lat_min"] - 2
    assert len(ds.time) == 64


@pytest.mark.parametrize(
    "source_lon",
    [
        pytest.param(np.arange(-180.0, 180.0), id="source_in_-180_180"),
        pytest.param(np.arange(0.0, 360.0), id="source_in_0_360"),
    ],
)
@pytest.mark.parametrize(
    ("lon_min", "lon_max", "label"),
    [
        (20.0, 40.0, "away_from_any_seam"),
        (-10.0, 10.0, "straddling_the_prime_meridian"),
        (170.0, 190.0, "crossing_the_antimeridian"),
        (-180.0, 180.0, "the_whole_globe"),
    ],
)
def test_bbox_mask_selects_the_arc_whatever_the_conventions(
    source_lon, lon_min, lon_max, label
):
    """lon_min/lon_max name a contiguous arc running east from lon_min, the way
    Grid.get_bounding_boxes returns one. An arc that crosses the antimeridian
    ends past 180, and the whole globe is -180 to 180; neither survives having
    each end normalised on its own, which used to select one meridian's worth of
    points, or none at all."""
    ds = xr.Dataset(coords={"lat": np.arange(-10.0, 11.0), "lon": source_lon})

    mask = co.bbox_mask(ds, -5.0, 5.0, lon_min, lon_max)

    width = lon_max - lon_min
    inside = (
        np.ones_like(source_lon, dtype=bool)
        if width >= 360
        else ((source_lon - lon_min) % 360 <= width)
    )
    expected_lat = (ds.lat.values >= -5.0) & (ds.lat.values <= 5.0)
    assert int(mask.sum()) == int(inside.sum() * expected_lat.sum()), label
    assert set(np.round(ds.lon.values[mask.any("lat").values], 6)) == set(
        np.round(source_lon[inside], 6)
    )


def test_bbox_mask_buffer_widens_the_arc_at_both_ends():
    """A buffer has to grow the arc, not push it off the branch it lives on."""
    ds = xr.Dataset(
        coords={"lat": np.arange(-10.0, 11.0), "lon": np.arange(-180.0, 180.0)}
    )

    tight = co.bbox_mask(ds, -5.0, 5.0, 170.0, 190.0)
    buffered = co.bbox_mask(ds, -5.0, 5.0, 170.0, 190.0, buffer_deg=1)

    assert int(buffered.sum()) > int(tight.sum())
    assert bool((buffered | tight == buffered).all()), "buffer must only add points"
