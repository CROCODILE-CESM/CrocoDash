import pytest
import numpy as np
import pandas as pd
import xarray as xr
from types import SimpleNamespace

from CrocoDash.forcing import mom6
from visualCaseGen import user_nl_blocks
from CrocoDash.forcing.mom6 import _split_bgc_tracers_into_files
from CrocoDash.forcing.obc import _make_date_pairs
from CrocoDash.raw_data_access.registry import ProductRegistry


def test_build_forcing_request_merges_function_args():
    product_info = {
        "u_var_name": "uo",
        "v_var_name": "vo",
        "eta_var_name": "zos",
        "tracer_var_names": {"temp": "thetao", "salt": "so"},
        "dataset_path": "/some/path",
    }

    variables, extra_args = mom6.build_forcing_request(
        product_info, function_args={"member": 5}
    )

    assert extra_args["dataset_path"] == "/some/path"
    assert extra_args["member"] == 5


# =============================================================================
# ConditionsConfigurator.validate_args
# =============================================================================


def _conditions(product_name):
    return mom6.ConditionsConfigurator(
        boundaries=["north"],
        product_name=product_name,
        function_name="get_glorys_data_script_for_cli",
        compset="1850_DATM%JRA_SLND_SICE_MOM6%REGIONAL_SROF_SGLC_SWAV",
        start_date="20200101",
        end_date="20200102",
    )


def test_conditions_configurator_rejects_non_mom6_product():
    # A registered product of the wrong flavor (GLOFAS river discharge) and an
    # entirely unknown name are both rejected, with distinct messages.
    with pytest.raises(ValueError, match="not a MOM6ForcingProduct"):
        _conditions("glofas")

    with pytest.raises(ValueError, match="Unknown forcing product"):
        _conditions("not_a_real_product")


def test_conditions_configurator_accepts_mom6_products():
    # Doesn't raise -- GLORYS plus the CESM POP/MOM output readers all feed the
    # MOM6 IC/OBC pipeline.
    _conditions("glorys")
    _conditions("cesm_pop_output")
    _conditions("cesm_mom_output")


# ---------------------------------------------------------------------------
# BGC tracer splitting
# ---------------------------------------------------------------------------


def _write_segment_file(path, seg, tracers, nt=3, nz=4, nx=5):
    """A stand-in for a merged forcing_obc_segment_NNN.nc holding physical +
    BGC tracers, in the ``<var>_segment_NNN`` / ``dz_<var>_segment_NNN`` layout
    the regrid step produces."""
    ds = xr.Dataset()
    dims = ("time", f"nz_segment_{seg}", f"nx_segment_{seg}")
    for var in ("temp", "salt", *tracers):
        name = f"{var}_segment_{seg}"
        ds[name] = (dims, np.full((nt, nz, nx), float(len(var))))
        ds[f"dz_{name}"] = (dims, np.ones((nt, nz, nx)))
    ds["time"] = ("time", pd.date_range("2020-01-01", periods=nt))
    ds.to_netcdf(path)


def test_split_bgc_tracers_writes_one_file_per_tracer_with_all_segments(tmp_path):
    """Each BGC tracer gets its own file holding every segment.

    MOM6's generic tracer code reads BGC boundary data per tracer, not per
    segment, so OBC_DATA_<tracer> points at <tracer>_obc_segment.nc. Without
    this split those files never exist.
    """
    conversion = {"south": 1, "north": 2, "west": 3, "east": 4}
    tracers = {"o2": "o2", "no3": "no3"}
    for seg in ("001", "002", "003", "004"):
        _write_segment_file(
            tmp_path / f"forcing_obc_segment_{seg}.nc", seg, tracers.keys()
        )

    written = _split_bgc_tracers_into_files(tmp_path, conversion, tracers)

    assert sorted(p.name for p in written) == [
        "no3_obc_segment.nc",
        "o2_obc_segment.nc",
    ]
    for var in tracers:
        with xr.open_dataset(tmp_path / f"{var}_obc_segment.nc") as ds:
            for seg in ("001", "002", "003", "004"):
                assert f"{var}_segment_{seg}" in ds
                assert f"dz_{var}_segment_{seg}" in ds
            # Physical tracers stay in the per-boundary files, not here.
            assert not [v for v in ds.data_vars if v.startswith(("temp", "salt"))]

    # The per-boundary files are left intact for the physical tracers.
    for seg in ("001", "002", "003", "004"):
        with xr.open_dataset(tmp_path / f"forcing_obc_segment_{seg}.nc") as ds:
            assert f"temp_segment_{seg}" in ds


def test_split_bgc_tracers_clips_negative_values_to_zero(tmp_path):
    """Negative BGC boundary values are written as zero; land points keep rm6's
    -1e20 fill (and NaN stays NaN).

    POP output has negative NO3/DOC/phytoplankton; MARBL clips them itself, so
    passing them through breaks its column conservation checks.
    """
    conversion = {"south": 1}
    _write_segment_file(tmp_path / "forcing_obc_segment_001.nc", "001", ["no3"])
    with xr.open_dataset(tmp_path / "forcing_obc_segment_001.nc") as ds:
        ds = ds.load()
    ds["no3_segment_001"][0, 0, :4] = [-0.5, np.nan, 2.0, -1e20]
    ds.to_netcdf(tmp_path / "forcing_obc_segment_001.nc")

    _split_bgc_tracers_into_files(tmp_path, conversion, {"no3": "no3"})

    with xr.open_dataset(tmp_path / "no3_obc_segment.nc") as ds:
        first = ds["no3_segment_001"][0, 0, :4].values
    assert first[0] == 0.0
    assert np.isnan(first[1])
    assert first[2] == 2.0
    assert first[3] == -1e20


def test_split_bgc_tracers_is_a_noop_without_marbl_tracers(tmp_path):
    """Non-BGC cases must not gain any per-tracer files."""
    conversion = {"south": 1}
    _write_segment_file(tmp_path / "forcing_obc_segment_001.nc", "001", [])

    assert _split_bgc_tracers_into_files(tmp_path, conversion, {}) == []
    assert sorted(p.name for p in tmp_path.iterdir()) == ["forcing_obc_segment_001.nc"]


def test_split_bgc_tracers_raises_when_tracer_missing_from_segment(tmp_path):
    """A tracer requested but absent from a segment file is a hard error, not a
    silently truncated output file."""
    conversion = {"south": 1}
    _write_segment_file(tmp_path / "forcing_obc_segment_001.nc", "001", ["o2"])

    with pytest.raises(KeyError, match="alk_segment_001"):
        _split_bgc_tracers_into_files(tmp_path, conversion, {"alk": "alk"})


def test_split_bgc_tracers_resume_rejects_truncated_per_tracer_file(tmp_path):
    """A per-tracer file left truncated by an interrupted run is a hard error,
    not a resume-skip.

    Step 3 strips the BGC tracers out of the per-boundary files, and the
    upstream MERGE phase skips on its own output, so a silent skip here would
    hand MOM6 the truncated file with nothing left to regenerate it from.
    """
    conversion = {"south": 1}
    tracers = {"o2": "o2", "no3": "no3"}
    _write_segment_file(tmp_path / "forcing_obc_segment_001.nc", "001", tracers.keys())

    # A completed run's output, plus one file the kill caught mid-write.
    _split_bgc_tracers_into_files(tmp_path, conversion, tracers)
    (tmp_path / "no3_obc_segment.nc").write_bytes(b"truncated")

    with pytest.raises(RuntimeError, match="not valid NetCDF"):
        _split_bgc_tracers_into_files(tmp_path, conversion, tracers)


# ---------------------------------------------------------------------------
# OBC wiring
# ---------------------------------------------------------------------------


def _bc_context(tmp_path, preview=False):
    """The attributes ConditionsConfigurator.process_bc reads off the context."""
    return SimpleNamespace(
        preview=preview,
        supergrid_path=tmp_path / "supergrid.nc",
        topo_path=tmp_path / "topog.nc",
        raw_data_dir=tmp_path / "raw",
        regridded_data_dir=tmp_path / "regridded",
        output_path=tmp_path / "ocn",
    )


@pytest.mark.parametrize("preview", [False, True])
def test_process_bc_forwards_bathymetry_path(tmp_path, monkeypatch, preview):
    """obc.process_obc_conditions derives a per-boundary download bbox from the
    topography's ocean mask, but only when handed bathymetry_path -- otherwise
    it silently falls back to the full supergrid extent and every boundary
    downloads the whole domain. Both the preview and real calls must pass it.
    """
    cfg = _conditions("glorys")
    cfg.set_output_param(
        "information", ProductRegistry.get_product("glorys").write_metadata()
    )
    cfg.set_output_param("function_args", {})
    cfg.set_output_param("boundary_number_conversion", {"north": 1})
    cfg.set_output_param("get_step_days", 5)
    cfg.set_output_param("regrid_step_days", 5)

    captured = {}
    monkeypatch.setattr(
        mom6.obc, "process_obc_conditions", lambda **kw: captured.update(kw)
    )
    monkeypatch.setattr(mom6, "_split_bgc_tracers_into_files", lambda **kw: [])

    ctx = _bc_context(tmp_path, preview=preview)
    cfg.process_bc(ctx)

    assert captured["bathymetry_path"] == ctx.topo_path


def _configured(**outputs):
    """A configurator carrying the output params process_bc/process_ic read."""
    cfg = _conditions("glorys")
    cfg.set_output_param(
        "information", ProductRegistry.get_product("glorys").write_metadata()
    )
    cfg.set_output_param("function_args", {})
    for key, value in outputs.items():
        cfg.set_output_param(key, value)
    return cfg


def test_process_bc_hands_the_engine_mom6s_own_pieces(tmp_path, monkeypatch):
    """obc.py knows nothing about MOM6: the Segment regrid step, the download
    request built from the product's var names, and the BGC split (which runs
    after the merge, on its output) all have to come from here."""
    cfg = _configured(
        boundary_number_conversion={"north": 1}, get_step_days=5, regrid_step_days=5
    )
    captured, split = {}, []
    monkeypatch.setattr(
        mom6.obc, "process_obc_conditions", lambda **kw: captured.update(kw)
    )
    monkeypatch.setattr(
        mom6, "_split_bgc_tracers_into_files", lambda **kw: split.append(kw)
    )
    ctx = _bc_context(tmp_path)

    cfg.process_bc(ctx)

    # The bathymetry rides along on the regrid step (the engine's signature
    # has no topo), so rm6 can mask the segment and thin its dz.
    fn = captured["regrid_chunk_fn"]
    assert fn.func is mom6._regrid_obc_chunk
    assert fn.keywords == {"bathymetry_path": ctx.topo_path}
    assert captured["variables"] == ["uo", "vo", "zos", "thetao", "so"]
    assert split == [
        {
            "output_path": ctx.output_path,
            "boundary_number_conversion": {"north": 1},
            "marbl_var_names": {},
        }
    ]

    # _regrid_obc_chunk hardwires regional_mom6's fill; anything else has to
    # fail up front rather than be silently ignored.
    cfg.get_output_param("information")["boundary_fill_method"] = "something_else"
    with pytest.raises(ValueError, match="is not supported"):
        cfg.process_bc(ctx)


@pytest.mark.parametrize(
    "freq, stamp",
    [
        ("MS", "start"),  # CESM-POP monthly means, dated at the month's start
        ("MS", "middle"),  # MOM6 monthly means, dated mid-month
        ("5D", "start"),  # CESM-POP 5-day means
    ],
)
def test_boundary_records_bracket_the_run_and_fill_every_chunk(freq, stamp):
    """MOM6 interpolates boundary data in time and stops on a model time
    outside its records. GET and REGRID fail on a chunk with no record, as a
    30-day chunk of monthly data can be."""
    edges = pd.date_range("1999-01-01", "2003-01-01", freq=freq)
    offset = (edges[1:] - edges[:-1]) / 2 if stamp == "middle" else pd.Timedelta(0)
    records = edges[:-1] + offset
    spacing = mom6.record_spacing_days(freq)
    day = pd.Timedelta(days=1)
    for start in pd.date_range("2000-01-01", "2000-12-31", freq="3D"):
        for run_days in (1, 9, 31, 45, 92, 366):
            end = start + run_days * day
            lo, hi = mom6.boundary_window(start, end, spacing)
            assert ((records >= lo) & (records <= start)).any(), (lo, start)
            assert ((records >= end) & (records < hi + day)).any(), (end, hi)
            for step in mom6.chunk_days(spacing):
                for a, b in _make_date_pairs(lo, hi, step, spacing):
                    assert ((records >= a) & (records < b + day)).any(), (a, b)


@pytest.mark.parametrize("with_bathymetry", [True, False])
def test_regrid_obc_chunk_builds_the_segment_with_a_topo(
    get_rect_grid, tmp_path, monkeypatch, with_bathymetry
):
    """Without a topo the segment has no mask and no depth, and rm6 writes the
    full source column at every point instead of thinning dz to the sea floor."""
    grid = get_rect_grid
    grid.write_supergrid(tmp_path / "hgrid.nc")
    hgrid = xr.open_dataset(tmp_path / "hgrid.nc")
    bathymetry_path = None
    if with_bathymetry:
        topo = mom6.Topo(grid=grid, min_depth=9.5, git=False)
        topo.set_flat(100.0)
        bathymetry_path = tmp_path / "topog.nc"
        topo.write_topo(bathymetry_path)

    captured = {}

    def fake_cardinal(*args, **kwargs):
        captured.update(kwargs)
        raise RuntimeError("stop before regridding")

    monkeypatch.setattr(mom6.Segment, "cardinal", fake_cardinal)
    ds = xr.Dataset({"x": ("t", [0.0])})
    with pytest.raises(RuntimeError, match="stop before regridding"):
        mom6._regrid_obc_chunk(
            ds, hgrid, "north", 1, tmp_path, {}, None, None, bathymetry_path
        )

    if with_bathymetry:
        assert captured["topo"].min_depth == 9.5
        assert captured["topo"].tmask.shape == (grid.ny, grid.nx)
    else:
        assert captured["topo"] is None
    # The temp file is cleaned up even when the regrid step fails.
    assert not list(tmp_path.glob("_tmp_*"))


def test_regrid_obc_chunk_leaves_no_temp_file_on_bad_topo(get_rect_grid, tmp_path):
    """A topog that fails to load must not strand the chunk's temp file."""
    get_rect_grid.write_supergrid(tmp_path / "hgrid.nc")
    hgrid = xr.open_dataset(tmp_path / "hgrid.nc")
    bad_topo = tmp_path / "topog.nc"
    bad_topo.write_text("not netcdf")

    ds = xr.Dataset({"x": ("t", [0.0])})
    with pytest.raises(Exception):
        mom6._regrid_obc_chunk(
            ds, hgrid, "north", 1, tmp_path, {}, None, None, bad_topo
        )
    assert not list(tmp_path.glob("_tmp_*"))


def test_regrid_obc_chunk_warns_without_min_depth_attr(
    get_rect_grid, tmp_path, monkeypatch, caplog
):
    """A topog without min_depth still regrids, at 0.0, but says so."""
    grid = get_rect_grid
    grid.write_supergrid(tmp_path / "hgrid.nc")
    hgrid = xr.open_dataset(tmp_path / "hgrid.nc")
    topo = mom6.Topo(grid=grid, min_depth=9.5, git=False)
    topo.set_flat(100.0)
    topo.write_topo(tmp_path / "full.nc")
    with xr.open_dataset(tmp_path / "full.nc") as full:
        stripped = full.load()
    del stripped.attrs["min_depth"]
    stripped.to_netcdf(tmp_path / "topog.nc")

    captured = {}

    def fake_cardinal(*args, **kwargs):
        captured.update(kwargs)
        raise RuntimeError("stop before regridding")

    monkeypatch.setattr(mom6.Segment, "cardinal", fake_cardinal)
    ds = xr.Dataset({"x": ("t", [0.0])})
    with caplog.at_level("WARNING"), pytest.raises(RuntimeError, match="stop"):
        mom6._regrid_obc_chunk(
            ds, hgrid, "north", 1, tmp_path, {}, None, None, tmp_path / "topog.nc"
        )
    assert "no min_depth global attribute" in caplog.text
    assert captured["topo"].min_depth == 0.0


def test_reference_ocean_obc_thins_dz_to_the_sea_floor(get_rect_grid, tmp_path):
    """The no-download reference_ocean product runs through the real OBC
    GET -> REGRID -> MERGE pipeline, and with the bathymetry bound on (as
    process_bc does) each segment column's thicknesses sum to its sea floor."""
    from functools import partial

    grid = get_rect_grid
    hgrid_path = tmp_path / "hgrid.nc"
    grid.write_supergrid(hgrid_path)
    # A sloping sea floor, so a column that wasn't thinned would show up.
    topo = mom6.Topo(grid=grid, min_depth=9.5, git=False)
    depth = np.broadcast_to(np.linspace(50.0, 3000.0, grid.nx), (grid.ny, grid.nx))
    topo.send_entire_depth_change_to_tcm(
        xr.DataArray(depth.copy(), dims=["ny", "nx"], attrs={"units": "m"})
    )
    bathymetry_path = tmp_path / "topog.nc"
    topo.write_topo(bathymetry_path)

    dirs = {k: tmp_path / k for k in ("raw", "regridded", "output")}
    for d in dirs.values():
        d.mkdir()
    ProductRegistry.load()
    mom6.obc.process_obc_conditions(
        start_date="2020-01-01",
        end_date="2020-01-02",
        boundary_number_conversion={"south": 1},
        product_name="reference_ocean",
        function_name="get_reference_ocean_data",
        variables=None,
        extra_args={},
        dataset_varnames=ProductRegistry.get_product(
            "reference_ocean"
        ).write_metadata(),
        hgrid_path=str(hgrid_path),
        raw_dataset_path=str(dirs["raw"]),
        regridded_dataset_path=str(dirs["regridded"]),
        output_path=str(dirs["output"]),
        regrid_chunk_fn=partial(
            mom6._regrid_obc_chunk, bathymetry_path=bathymetry_path
        ),
        bathymetry_path=bathymetry_path,
        regrid_step_days=2,
    )

    with xr.open_dataset(dirs["output"] / "forcing_obc_segment_001.nc") as ds:
        assert np.isfinite(ds["temp_segment_001"].values).all()
        column = (
            ds["dz_temp_segment_001"].isel(time=0).sum("nz_temp_segment_001").values
        )
    seg = mom6.Segment.cardinal(
        xr.open_dataset(hgrid_path), "south", "segment_001", topo=topo
    )
    expected = np.asarray(seg.depth).ravel()
    wet = np.isfinite(expected) & (expected > 0)
    assert wet.sum() > 10
    np.testing.assert_allclose(column.ravel()[wet], expected[wet], rtol=1e-6)


def test_conditions_points_mom6_at_the_filled_ics(monkeypatch):
    """The raw init_*.nc can carry the source's missing values on wet cells;
    MOM6 must read the filled ones."""
    written = []
    monkeypatch.setattr(
        user_nl_blocks,
        "write",
        lambda owner, model, groups, **kw: written.extend(
            pair for _, pairs in groups for pair in pairs
        ),
    )
    _conditions("glorys").configure()
    files = {k: v for k, v in written if k.endswith("_FILE")}
    assert files["TEMP_SALT_Z_INIT_FILE"] == "init_tracers_filled.nc"
    assert files["SURFACE_HEIGHT_IC_FILE"] == "init_eta_filled.nc"
    assert files["VELOCITY_FILE"] == "init_vel_filled.nc"


def test_read_min_depth(tmp_path, caplog):
    """Every topog read goes through one helper: the attribute when present,
    0.0 with a warning when a hand-made file lacks it."""
    from CrocoDash.forcing.utils import read_min_depth

    xr.Dataset(attrs={"min_depth": 9.5}).to_netcdf(tmp_path / "with.nc")
    xr.Dataset().to_netcdf(tmp_path / "without.nc")
    assert read_min_depth(tmp_path / "with.nc") == 9.5
    with caplog.at_level("WARNING"):
        assert read_min_depth(tmp_path / "without.nc") == 0.0
    assert "no min_depth global attribute" in caplog.text


def test_all_written_needs_every_file(tmp_path):
    """A run killed between writing the eta and tracer files must not be
    skipped on the next attempt."""
    paths = [tmp_path / f"{n}.nc" for n in ("a", "b", "c")]
    assert not mom6._all_written(paths)
    xr.Dataset({"x": ("t", [0.0])}).to_netcdf(paths[0])
    assert not mom6._all_written(paths)
    for p in paths[1:]:
        xr.Dataset({"x": ("t", [0.0])}).to_netcdf(p)
    assert mom6._all_written(paths)
    paths[1].write_bytes(b"truncated")
    with pytest.raises(RuntimeError, match="not valid NetCDF"):
        mom6._all_written(paths)


def _regrid_ic_until_setup(grid, tmp_path, dataset_varnames):
    """Run _regrid_ic on a flat 100 m case (min depth 9.5 m) up to rm6's
    setup_initial_condition. create_empty is patched by the caller, and its
    setup_initial_condition must raise RuntimeError("stop")."""
    grid.write_supergrid(tmp_path / "hgrid.nc")
    topo = mom6.Topo(grid=grid, min_depth=9.5, git=False)
    topo.set_flat(100.0)
    topo.write_topo(tmp_path / "topog.nc")
    xr.Dataset({"dz": ("z", np.full(5, 20.0))}).to_netcdf(tmp_path / "vgrid.nc")
    with pytest.raises(RuntimeError, match="stop"):
        mom6._regrid_ic(
            raw_file=tmp_path / "raw.nc",
            hgrid=xr.open_dataset(tmp_path / "hgrid.nc"),
            start_date="2020-01-01",
            output_dir=tmp_path,
            dataset_varnames=dataset_varnames,
            hgrid_path=tmp_path / "hgrid.nc",
            vgrid_path=tmp_path / "vgrid.nc",
            bathymetry_path=tmp_path / "topog.nc",
        )


def test_regrid_ic_gives_the_vgrid_check_the_real_min_depth(
    get_rect_grid, tmp_path, monkeypatch
):
    """create_empty() defaults minimum_depth to 4 m, which made _make_vgrid
    warn about a minimum depth the case doesn't have."""
    seen = {}
    real_create_empty = mom6.rm6.experiment.create_empty

    def create_empty():
        expt = real_create_empty()
        expt._make_vgrid = lambda dz: seen.setdefault("min_depth", expt.minimum_depth)
        expt.setup_initial_condition = lambda *a, **k: (_ for _ in ()).throw(
            RuntimeError("stop")
        )
        return expt

    monkeypatch.setattr(mom6.rm6.experiment, "create_empty", create_empty)
    _regrid_ic_until_setup(get_rect_grid, tmp_path, {})
    assert seen["min_depth"] == 9.5


def test_regrid_ic_leaves_no_init_file_from_an_interrupted_run(
    get_rect_grid, tmp_path, monkeypatch
):
    """rm6 writes init_vel, init_tracers, then init_eta. A run killed during the
    last one left all three in place, so the rerun skipped the IC and kept a
    file that reads back as all NaN."""

    def killed(self, *args, **kwargs):
        for name in ("init_vel", "init_tracers", "init_eta"):
            xr.Dataset().to_netcdf(self.mom_input_dir / f"{name}.nc")
        raise RuntimeError("killed mid-write")

    monkeypatch.setattr(mom6.rm6.experiment, "setup_initial_condition", killed)
    get_rect_grid.write_supergrid(tmp_path / "hgrid.nc")
    xr.Dataset(attrs={"min_depth": 10.0}).to_netcdf(tmp_path / "topog.nc")
    xr.Dataset({"dz": ("z", np.full(5, 20.0))}).to_netcdf(tmp_path / "vgrid.nc")
    with pytest.raises(RuntimeError, match="killed"):
        mom6._regrid_ic(
            raw_file=tmp_path / "raw.nc",
            hgrid=xr.open_dataset(tmp_path / "hgrid.nc"),
            start_date="2020-01-01",
            output_dir=tmp_path,
            dataset_varnames={},
            hgrid_path=tmp_path / "hgrid.nc",
            vgrid_path=tmp_path / "vgrid.nc",
            bathymetry_path=tmp_path / "topog.nc",
        )
    assert not list(tmp_path.glob("init_*.nc"))


def test_regrid_ic_leaves_the_mapping_the_boundaries_use_unchanged(
    get_rect_grid, tmp_path, monkeypatch
):
    """rm6's setup_initial_condition narrows a list depth_coord to its first
    entry in the mapping it is given. process_bc then hands that same mapping
    to the boundaries, where POP's BGC tracers on z_t_150m lost their vertical
    encoding and dz."""
    real_create_empty = mom6.rm6.experiment.create_empty

    def narrow_depth_coord(raw_file, varnames, **kwargs):
        varnames["depth_coord"] = varnames["depth_coord"][0]
        raise RuntimeError("stop")

    def create_empty():
        expt = real_create_empty()
        expt._make_vgrid = lambda dz: None
        expt.setup_initial_condition = narrow_depth_coord
        return expt

    monkeypatch.setattr(mom6.rm6.experiment, "create_empty", create_empty)
    mapping = {"depth_coord": ["z_t", "z_t_150m"]}
    _regrid_ic_until_setup(get_rect_grid, tmp_path, mapping)
    assert mapping == {"depth_coord": ["z_t", "z_t_150m"]}


def test_conditions_turns_off_legacy_bugs(monkeypatch):
    """Thinned segment dz diverges with MOM6's legacy OBC bug flags on."""
    written = []
    # configure() writes into a live case's user_nl_mom; only what it writes
    # matters here.
    monkeypatch.setattr(
        user_nl_blocks,
        "write",
        lambda owner, model, groups, **kw: written.extend(
            pair for _, pairs in groups for pair in pairs
        ),
    )
    cfg = _conditions("glorys")
    cfg.configure()
    assert ("ENABLE_BUGS_BY_DEFAULT", "False") in written


def test_process_ic_binds_grid_paths_onto_the_regrid_step(tmp_path, monkeypatch):
    """ic.py's engine signature has no hgrid/vgrid/bathymetry -- MOM6 binds its
    own onto _regrid_ic with partial before handing it over."""
    cfg = _configured()
    captured = {}
    monkeypatch.setattr(
        mom6.ic_mod, "process_initial_condition", lambda **kw: captured.update(kw)
    )
    ctx = _bc_context(tmp_path)
    ctx.vgrid_path = tmp_path / "vgrid.nc"
    ctx.vgrid_path.touch()

    cfg.process_ic(ctx)

    assert captured["regrid_fn"].func is mom6._regrid_ic
    assert captured["regrid_fn"].keywords == {
        "hgrid_path": ctx.supergrid_path,
        "vgrid_path": ctx.vgrid_path,
        "bathymetry_path": ctx.topo_path,
    }
    assert captured["variables"] == ["uo", "vo", "zos", "thetao", "so"]

    # _regrid_ic reads dz off the vgrid; a missing one otherwise fails deep
    # inside regional_mom6.
    ctx.vgrid_path = tmp_path / "gone.nc"
    with pytest.raises(FileNotFoundError, match="Vgrid file must exist"):
        cfg.process_ic(ctx)


def test_fill_missing_and_write_leaves_no_gaps_for_mom6_to_read(tmp_path):
    """Holes inside the ocean mask are objectively interpolated, land (left at
    0.0 by mom6_forge's fill) is interpolated away, and levels below the source
    data are carried down -- nothing NaN reaches the file MOM6 reads. 3D goes
    level by level because that fill is a 2D solve, with depth as axis 0.
    """
    mask = xr.DataArray(np.ones((4, 5)), dims=("ny", "nx"))
    mask[0, :] = 0  # a row of land
    eta = np.full((4, 5), 5.0)
    eta[0, :], eta[2, 2] = np.nan, np.nan  # land, then a hole in the ocean
    temp = np.full((3, 4, 5), 8.0)
    temp[2], temp[1, 2, 2] = np.nan, np.nan  # a level below the data, then a hole
    xr.Dataset(
        {"eta_t": (("ny", "nx"), eta), "temp": (("zl", "ny", "nx"), temp)},
        coords={"zl": np.arange(3.0)},
    ).to_netcdf(tmp_path / "init.nc")

    mom6._fill_missing_and_write(
        tmp_path / "init.nc",
        tmp_path / "filled.nc",
        [
            {"name": name, "mask": mask, "dims": dims, "encoding": encoding}
            for name, dims, encoding in [
                ("eta_t", ("nx", "ny"), {"_FillValue": None}),
                ("temp", ("nx", "ny", "zl"), {"_FillValue": -1e20}),
            ]
        ],
    )

    with xr.open_dataset(tmp_path / "filled.nc") as filled:
        assert not np.isnan(filled["eta_t"].values).any()
        assert not np.isnan(filled["temp"].values).any()
        assert filled["eta_t"].values[2, 2] == pytest.approx(5.0)
        assert filled["temp"].values[1, 2, 2] == pytest.approx(8.0)
        assert filled["temp"].values[2, 1, 1] == pytest.approx(8.0)
        assert "_FillValue" not in filled["eta_t"].encoding


def _touch_forcing_outputs(inputdir):
    """What process_ic/process_bc leave on disk (override=False layout)."""
    ocn = inputdir / "ocn"
    raw = inputdir / "extract_forcings" / "raw_data"
    regridded = inputdir / "extract_forcings" / "regridded_data"
    for d in (ocn, raw, regridded):
        d.mkdir(parents=True, exist_ok=True)
    made = [
        ocn / f"init_{name}{suffix}.nc"
        for name in ("eta", "vel", "tracers")
        for suffix in ("", "_filled")
    ]
    made += [ocn / "forcing_obc_segment_001.nc", ocn / "DIC_obc_segment.nc"]
    made += [raw / "ic_unprocessed.nc", regridded / "forcing_obc_segment_001_x_y.nc"]
    kept = [ocn / "ocean_hgrid.nc", ocn / "tu_segment_001.nc"]
    for path in made + kept:
        path.touch()
    return ocn, raw.parent, kept


def _conditions_config(start_date="20200101", obc_data='"U=file:a.nc(u)"'):
    return {
        "caseroot": "/case",
        "conditions": {
            "name": "conditions",
            "inputs": {"start_date": start_date, "boundaries": ["north"]},
            "outputs": {
                "boundary_number_conversion": {"north": 1},
                "get_step_days": 7,
                "OBC_SEGMENT_001_DATA": obc_data,
                "preview": False,
            },
        },
    }


def test_conditions_keeps_its_outputs_while_the_configuration_is_unchanged(tmp_path):
    """Resuming a crashed process_forcings() relies on the existing files."""
    _touch_forcing_outputs(tmp_path)
    config = _conditions_config()
    assert _conditions("glorys").stale_outputs(config, config, tmp_path) == []


def test_conditions_keeps_its_outputs_when_only_tides_change(tmp_path):
    """Tides add their own files to OBC_SEGMENT_NNN_DATA, but change neither
    the IC nor the OBC files -- toggling them must not force a re-download."""
    _touch_forcing_outputs(tmp_path)
    previous = _conditions_config()
    current = _conditions_config(obc_data='"U=file:a.nc(u),Uamp=file:tu.nc(uamp)"')
    assert _conditions("glorys").stale_outputs(previous, current, tmp_path) == []


def test_conditions_keeps_its_outputs_across_the_time_sampling_upgrade(tmp_path):
    """A config.json from before products declared time_sampling and access
    methods took freq describes the same files, so configuring again with the
    same settings keeps them. A freq the user sets still counts as a change."""
    _touch_forcing_outputs(tmp_path)

    def config(info, args):
        config = _conditions_config()
        config["conditions"]["inputs"]["function_args"] = args
        config["conditions"]["outputs"] |= {"information": info, "function_args": args}
        return config

    upgraded = {"product_name": "glorys", "time_sampling": "D"}
    before = config({"product_name": "glorys"}, {"buf": 1.0})
    after = config(upgraded, {"buf": 1.0, "freq": None})
    thinned = config(upgraded, {"buf": 1.0, "freq": "7D"})
    assert _conditions("glorys").stale_outputs(before, after, tmp_path) == []
    assert _conditions("glorys").stale_outputs(after, thinned, tmp_path) != []


@pytest.mark.parametrize(
    "previous", [{}, {"caseroot": "/case"}, _conditions_config(start_date="20200102")]
)
def test_conditions_drops_its_outputs_once_the_configuration_changed(
    tmp_path, previous
):
    """The final files carry no date, product or boundary in their names, and
    process_ic/process_bc skip whatever exists -- so they'd be reused silently.
    The raw/regridded intermediates go too (undated IC snapshot, chunks of
    another product or segment order, overlapping chunks of another range)."""
    ocn, extract, kept = _touch_forcing_outputs(tmp_path)
    stale = _conditions("glorys").stale_outputs(
        previous, _conditions_config(), tmp_path
    )
    assert sorted(stale) == sorted(
        [p for p in ocn.iterdir() if p not in kept]
        + [extract / "raw_data", extract / "regridded_data"]
    )
