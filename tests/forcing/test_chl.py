from unittest.mock import patch

from CrocoDash.raw_data_access.datasets.seawifs import SeaWIFS

from CrocoDash.forcing.base import WorkflowContext
from CrocoDash.forcing.chl import ChlConfigurator
from CrocoDash.raw_data_access.base import NOLEAP


@patch("CrocoDash.forcing.chl.rm6_chl.interpolate_and_fill_seawifs", autospec=True)
def test_chl_process(mock_chl, tmp_path, gen_grid_topo_vgrid):
    grid, topo, vgrid = gen_grid_topo_vgrid
    chl_path = tmp_path / "chl_source.nc"
    chl_path.touch()

    configurator = ChlConfigurator(
        chl_processed_filepath=chl_path,
        case_grid_name="test",
        case_session_id="abc123",
        calendar=NOLEAP,
    )
    # Set just the output param process() needs, bypassing configure()'s
    # super().configure() (which writes into a real case dir's user_nl_mom).
    configurator.set_output_param("CHL_FILE", "chl.nc")

    ctx = WorkflowContext(
        inputdir=tmp_path,
        supergrid_path=tmp_path / "grid.nc",
        vgrid_path=tmp_path / "vgrid.nc",
        topo_path=tmp_path / "topo.nc",
        raw_data_dir=tmp_path,
        regridded_data_dir=tmp_path,
        output_path=tmp_path,
        config={},
    )
    ctx.grid = grid
    ctx.ocn_topo = topo

    configurator.process(ctx)

    assert mock_chl.called


def _chl_ctx(tmp_path, grid, topo):
    ctx = WorkflowContext(
        inputdir=tmp_path,
        supergrid_path=tmp_path / "grid.nc",
        vgrid_path=tmp_path / "vgrid.nc",
        topo_path=tmp_path / "topo.nc",
        raw_data_dir=tmp_path,
        regridded_data_dir=tmp_path,
        output_path=tmp_path,
        config={},
    )
    ctx.grid = grid
    ctx.ocn_topo = topo
    return ctx


@patch("CrocoDash.forcing.chl.raw_utils.download_file", autospec=True)
@patch("CrocoDash.forcing.chl.rm6_chl.interpolate_and_fill_seawifs", autospec=True)
def test_chl_downloads_when_no_file_given(
    mock_chl, mock_download, tmp_path, gen_grid_topo_vgrid
):
    grid, topo, _ = gen_grid_topo_vgrid
    configurator = ChlConfigurator(
        case_grid_name="test", case_session_id="abc123", calendar=NOLEAP
    )
    configurator.set_output_param("CHL_FILE", "chl.nc")

    configurator.process(_chl_ctx(tmp_path, grid, topo))

    url, target = mock_download.call_args.args
    assert url == SeaWIFS.processed_url
    assert target.parent == tmp_path
    assert mock_chl.call_args.args[2] == target


@patch("CrocoDash.forcing.chl.raw_utils.download_file", autospec=True)
@patch("CrocoDash.forcing.chl.rm6_chl.interpolate_and_fill_seawifs", autospec=True)
def test_chl_uses_given_file_without_download(
    mock_chl, mock_download, tmp_path, gen_grid_topo_vgrid
):
    grid, topo, _ = gen_grid_topo_vgrid
    chl_path = tmp_path / "chl_source.nc"
    chl_path.touch()
    configurator = ChlConfigurator(
        chl_processed_filepath=chl_path,
        case_grid_name="test",
        case_session_id="abc123",
        calendar=NOLEAP,
    )
    configurator.set_output_param("CHL_FILE", "chl.nc")

    configurator.process(_chl_ctx(tmp_path, grid, topo))

    assert not mock_download.called
