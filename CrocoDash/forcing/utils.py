import os
import re
from contextlib import contextmanager, nullcontext
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timedelta
from CrocoDash import logging
from CrocoDash.raw_data_access.registry import ProductRegistry

logger = logging.setup_logger(__name__)


class DownloadScriptWritten(RuntimeError):
    """A script-type access method wrote download requests instead of
    downloading, so the data isn't there until the script runs."""

    def __init__(self, scripts):
        self.scripts = set(scripts)
        super().__init__(
            "Wrote the download requests to "
            + ", ".join(str(script) for script in sorted(self.scripts))
            + ". Run it, then run process_forcings() again."
        )


def read_min_depth(bathymetry_path) -> float:
    """The ``min_depth`` global attribute of a topog file.

    Topog files written by mom6_forge always carry it. A hand-made file may not;
    then 0.0 is assumed, so any cell shallower than MOM6's MINIMUM_DEPTH is
    treated as wet, and a warning says so.
    """
    import xarray as xr

    with xr.open_dataset(bathymetry_path) as ds:
        if "min_depth" in ds.attrs:
            return float(ds.attrs["min_depth"])
    logger.warning(
        "%s has no min_depth global attribute; assuming 0.0, so any cell "
        "shallower than MOM6's MINIMUM_DEPTH is treated as wet.",
        bathymetry_path,
    )
    return 0.0


_NETCDF_MAGIC = (b"\x89HDF", b"CDF\x01", b"CDF\x02")


def parse_dataset_folder(
    folder: str | Path, input_dataset_regex: str, date_format: str
):
    """
    Parse a folder to find and extract dataset file information based on a regex pattern.

    Parameters
    ----------
    folder : str or Path
        Path to the folder containing the dataset files.
    input_dataset_regex : str
        Regular expression pattern to match dataset filenames, for example
        ``(north|east|south|west)_unprocessed\\.(\\d{8})_(\\d{8})\\.nc``
    date_format : str
        Date format string used to parse dates in filenames (e.g., "%Y%m%d").

    Returns
    -------
    dict
        Dictionary mapping boundaries to a list of tuples with:

        - Start date (``datetime``)
        - End date (``datetime``)
        - Full file path (``Path``)

        For example::

            {
                "north": [(datetime(2000, 1, 1), datetime(2000, 1, 2),
                           Path("/path/to/north_20000101_20000102.nc"))],
                "east": [(datetime(2000, 1, 3), datetime(2000, 1, 4),
                          Path("/path/to/east_20000103_20000104.nc"))],
            }

    """
    # Dictionary to store boundary info
    boundary_file_list = defaultdict(list)

    # Regex Pattern for the dataset
    pattern = re.compile(input_dataset_regex)

    # Iterate through the folder provided for dataset files
    for file in os.listdir(folder):

        # Get File Path
        file_path = os.path.join(folder, file)

        # Check if file matches
        match = pattern.match(file)
        if match:

            # Extract information
            boundary, start_date, end_date = match.groups()

            # Convert dates to datetime objects
            start_date = datetime.strptime(start_date, date_format)
            end_date = datetime.strptime(end_date, date_format)

            # Append (file path, start date, end date)
            boundary_file_list[boundary].append((start_date, end_date, file_path))

    # Sort the date ranges for each boundary
    for boundary in boundary_file_list:
        boundary_file_list[boundary].sort()

    return boundary_file_list


def is_valid_netcdf(path: Path) -> bool:
    """Check a file's magic bytes match a known NetCDF format (HDF5, classic, or 64-bit offset)."""
    try:
        with open(path, "rb") as f:
            header = f.read(4)
        return any(header.startswith(m) for m in _NETCDF_MAGIC)
    except OSError:
        return False


@contextmanager
def atomic_write(path):
    """Yield a temp path beside ``path`` to write to, and move it onto ``path``
    only once the block finishes.

    Resuming skips any output that exists and starts with a netCDF signature.
    netCDF4 puts that signature and all metadata on disk before the data, so a
    write killed partway would leave a file that passes, reads back as fill
    values, and is kept. Written this way, the final name only ever holds a
    finished file. A temp left by a killed run is removed before the next try.
    """
    path = Path(path)
    # A prefix, not a suffix: copernicusmarine appends .nc to any other ending,
    # and REGRID globs <boundary>_unprocessed.*.nc.
    tmp = path.with_name(f"_tmp_{path.name}")
    tmp.unlink(missing_ok=True)
    yield tmp
    os.replace(tmp, path)


def get_data_access_function(product_name: str, function_name: str):
    """Load the product registry and return the raw access function for (product_name, function_name)."""
    ProductRegistry.load()
    return ProductRegistry.get_access_function(product_name, function_name)


def fetch_raw_chunk(
    data_access_fn,
    dates: list,
    latlon: dict,
    output_folder: str | Path,
    output_filename: str,
    variables: list,
    extra_args: dict,
    name=None,
) -> Path:
    """Download one raw data chunk, skipping if a valid output file already exists.

    Shared by obc.py and ic.py — both fetch a chunk of raw data
    for a given date range and bounding box, and both need to be idempotent
    across re-runs. Returns the raw file, or, for a script-type access method
    whose file isn't there yet, the script it added the request to.
    """
    output_file = Path(output_folder) / output_filename

    if output_file.exists():
        if not is_valid_netcdf(output_file):
            raise RuntimeError(
                f"{output_file} exists but is not valid NetCDF. Delete it and re-run."
            )
        logger.info(f"{output_file.name} already exists. Skipping.")
        return output_file

    # A "script" function only writes a download script (and returns its
    # path). The download runs later, outside this process, and must land
    # under the final name.
    is_script = getattr(data_access_fn, "_type", None) == "script"
    target = nullcontext(output_file) if is_script else atomic_write(output_file)
    with target as path:
        made = data_access_fn(
            dates=dates,
            lat_min=latlon["lat_min"],
            lat_max=latlon["lat_max"],
            lon_min=latlon["lon_min"],
            lon_max=latlon["lon_max"],
            output_folder=output_folder,
            output_filename=path.name,
            variables=variables,
            name=name,
            **extra_args,
        )
    if is_script:
        return Path(made)
    return output_file


def check_date_continuity(boundary_file_list: dict):
    """
    Check for overlaps or missing dates between consecutive files.
    """
    issues = defaultdict(list)

    for boundary, files in boundary_file_list.items():
        for (prev_start, prev_end, prev_file), (next_start, next_end, next_file) in zip(
            files, files[1:]
        ):
            # Expect next_start == prev_end + 1 day
            expected_next = prev_end + timedelta(days=1)
            if next_start < expected_next:
                issues[boundary].append(
                    f"Overlap: {prev_file} ({prev_start:%Y-%m-%d} → {prev_end:%Y-%m-%d}) "
                    f"and {next_file} ({next_start:%Y-%m-%d} → {next_end:%Y-%m-%d})"
                )
            elif next_start > expected_next:
                issues[boundary].append(
                    f"Gap: {prev_file} ends {prev_end:%Y-%m-%d}, "
                    f"next {next_file} starts {next_start:%Y-%m-%d}"
                )

    return issues
