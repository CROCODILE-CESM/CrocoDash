"""
Data Access Module -> Glorys
"""

import xarray as xr
import glob
import os
import shlex
import copernicusmarine
from pathlib import Path
import pandas as pd
from CrocoDash.raw_data_access.datasets.utils import make_dates_end_inclusive
from CrocoDash.raw_data_access.base import *
from mom6_forge.utils import longitude_slicer

# GDEX's GLORYS (RDA d010049): one folder per year of daily files.
GDEX_PATH = "/glade/campaign/collections/rda/data/d010049/"


class GLORYS(MOM6ForcingProduct):
    product_name = "glorys"
    description = "GLORYS (Global Ocean Physics Reanalysis) is a public dataset provided through the copernicus marine service."
    link = "https://data.marine.copernicus.eu/product/GLOBAL_MULTIYEAR_PHY_001_030/description"
    time_var_name = "time"
    time_units = "days"
    boundary_fill_method = "regional_mom6"
    tracer_x_coord = "longitude"
    tracer_y_coord = "latitude"
    u_var_name = "uo"
    v_var_name = "vo"
    u_y_coord = "latitude"
    u_x_coord = "longitude"
    v_x_coord = "longitude"
    v_y_coord = "latitude"
    u_lat_coord = "latitude"
    u_lon_coord = "longitude"
    v_lat_coord = "latitude"
    v_lon_coord = "longitude"
    tracer_lat_coord = "latitude"
    tracer_lon_coord = "longitude"
    eta_var_name = "zos"
    depth_coord = "depth"
    tracer_var_names = {"temp": "thetao", "salt": "so"}
    calendar = GREGORIAN
    # Daily means, stamped at noon.
    time_sampling = "D"

    @accessmethod(
        description="Gathers GLORYS data from RDA on computers with access to glade/rda",
        type="python",
        how_to_use="Requires read access to /glade/campaign/collections/rda/data/d010049/ (or to a copy laid out the same way, given as data_path) and the CrocoDash conda environment.",
    )
    def get_glorys_data_from_rda(
        dates: list,
        lat_min,
        lat_max,
        lon_min,
        lon_max,
        name=None,
        output_folder=Path(""),
        output_filename="raw_glorys.nc",
        variables=[
            "time",
            "latitude",
            "longitude",
            "depth",
            "zos",
            "uo",
            "vo",
            "so",
            "thetao",
        ],
        buf=1.0,
        freq=None,
        data_path=None,
    ) -> xr.Dataset:
        """
        Gather GLORYS Data on Derecho Computers from the campaign storage and return the dataset sliced to the llc and urc coordinates at the specific dates

        data_path is the folder holding the archive: one folder per year of daily files named
        ``*_YYYYMMDD_*.nc``, as GDEX (RDA d010049) has it. Point it at a copy laid out the same
        way (e.g. one rechunked for faster regional reads) with
        ``configure_forcings(function_overrides={"data_path": ...})``. None reads GDEX_PATH,
        and keeps the path out of config.json.
        """
        freq = resolve_time_sampling(GLORYS, "get_glorys_data_from_rda", freq=freq)
        dates = sample_dates(dates[0], dates[1], freq).to_pydatetime().tolist()
        path = Path(output_folder) / output_filename
        ds_in_path = GDEX_PATH if data_path is None else data_path
        GLORYS.logger.info(f"Downloading Glorys data from {ds_in_path} to {path}")

        ds_in_files = []
        date_strings = [date.strftime("%Y%m%d") for date in dates]

        for date in date_strings:
            # Files are filed under a year subdirectory matching their own date
            # (e.g. d010049/1993/..._19930909_...nc). Scoping the glob to that
            # subdirectory avoids a recursive walk of the entire multi-decade
            # archive for every single day requested.
            pattern = os.path.join(ds_in_path, date[:4], f"*_{date}_*.nc")
            matches = glob.glob(pattern)
            if not matches:
                raise FileNotFoundError(f"No GLORYS file found for {date} at {pattern}")
            ds_in_files.extend(matches)
        ds_in_files = sorted(ds_in_files)

        ds = xr.open_mfdataset(
            ds_in_files,
            decode_times=False,
            engine="h5netcdf",
            parallel=True,
        )[variables]

        ds = ds.sel(latitude=slice(lat_min - buf, lat_max + buf))
        dataset = longitude_slicer(
            ds, [lon_min - buf, lon_max + buf], longitude_coords="longitude"
        )

        dataset.to_netcdf(path)
        GLORYS.logger.info(f"Download of {path} complete.")
        return path

    @accessmethod(
        description="Python request with copernicusmarine api",
        type="python",
        how_to_use="Requires the CrocoDash conda environment and a Copernicus Marine account. Log in once with `copernicusmarine login` before use.",
    )
    def get_glorys_data_from_cds_api(
        dates,
        lat_min,
        lat_max,
        lon_min,
        lon_max,
        name=None,
        output_folder=None,
        output_filename=None,
        variables=["zos", "uo", "vo", "so", "thetao"],
    ):
        """
        Using the copernucismarine api, query GLORYS data (any dates)
        """
        start_datetime, end_datetime = make_dates_end_inclusive(dates)
        dataset_id = "cmems_mod_glo_phy_my_0.083deg_P1D-m"
        response = copernicusmarine.subset(
            dataset_id=dataset_id,
            minimum_longitude=lon_min - 1,
            maximum_longitude=lon_max + 1,
            minimum_latitude=lat_min - 1,
            maximum_latitude=lat_max + 1,
            start_datetime=start_datetime,
            end_datetime=end_datetime,
            variables=variables,
            output_directory=output_folder,
            output_filename=output_filename,
            # Otherwise a file already there (a partial download, say) stays,
            # and the new one is written as <name>_(1).nc.
            overwrite=True,
        )
        return Path(output_folder) / output_filename

    @accessmethod(
        description="Generates bash script for direct CLI run with the copernicusmarine package",
        type="script",
        how_to_use="The generated get_glorys_data.sh requires the CrocoDash conda environment to run (`conda activate CrocoDash`). A Copernicus Marine account is needed — log in once with `copernicusmarine login` before running the script.",
    )
    def get_glorys_data_script_for_cli(
        dates: tuple,
        lat_min,
        lat_max,
        lon_min,
        lon_max,
        output_folder,
        output_filename,
        variables=None,
        name=None,
        **kwargs,
    ) -> Path:
        """
        Add this request's copernicusmarine subset line to get_glorys_data.sh
        in output_folder, so one script fetches every chunk of every
        boundary. A request already in it is not added again. variables=None
        fetches every variable.
        """
        # Just under three GLORYS cells (3 x 1/12), as regional_mom6's script used.
        buf = 0.24
        start, end = make_dates_end_inclusive(dates)
        line = (
            "copernicusmarine subset --dataset-id cmems_mod_glo_phy_my_0.083deg_P1D-m"
            + "".join(f" --variable {variable}" for variable in variables or [])
            + f" --start-datetime {start.replace(' ', 'T')}"
            f" --end-datetime {end.replace(' ', 'T')}"
            f" --minimum-longitude {lon_min - buf:.4f}"
            f" --maximum-longitude {lon_max + buf:.4f}"
            f" --minimum-latitude {lat_min - buf:.4f}"
            f" --maximum-latitude {lat_max + buf:.4f}"
            " --minimum-depth 0 --maximum-depth 6000"
            f" -o {shlex.quote(str(output_folder))} -f {shlex.quote(output_filename)}"
            # A rerun after a failed download skips the chunks already fetched,
            # instead of fetching them again as *_(1).nc copies.
            " --skip-existing"
        )
        path = Path(output_folder) / "get_glorys_data.sh"
        if not path.exists():
            path.write_text("#!/bin/bash\n")
        if line not in path.read_text().splitlines():
            with open(path, "a") as f:
                f.write(line + "\n")
        GLORYS.logger.info(
            f"This data access method returns a script at path {path} to run to get access data "
        )
        return path
