import os
import requests
import uuid
from pathlib import Path
from CrocoDash.raw_data_access.base import *

# GEBCO_2024 global grid on CEDA. BODC's old /zip/ URL now redirects here and
# no longer serves a zip: this is a ~7.5 GB netCDF file, used as is.
GEBCO_URL = (
    "https://dap.ceda.ac.uk/bodc/gebco/global/gebco_2024/"
    "ice_surface_elevation/netcdf/GEBCO_2024_CF.nc"
)

# A netCDF file starts with the HDF5 signature (netCDF-4) or "CDF" and a version
# byte (classic, 64-bit offset, 64-bit data). Nothing else is a grid.
_NETCDF_SIGNATURES = (
    b"\x89HDF\r\n\x1a\n",
    b"CDF\x01",
    b"CDF\x02",
    b"CDF\x05",
)


def _is_netcdf(head):
    return head.startswith(_NETCDF_SIGNATURES)


class GEBCO(BaseProduct):
    product_name = "gebco"
    description = "GEBCO (General Bathymetric Chart of the Ocean) is a public dataset of global ocean bathymetry"
    link = "https://www.gebco.net/data_and_products/gridded_bathymetry_data/#global"

    @accessmethod(
        description="Python request for global bathymetry data",
        type="python",
        how_to_use="Requires the CrocoDash conda environment. Downloads the full global GEBCO 2024 grid (~7.5 GB netCDF).",
    )
    def get_gebco_data_with_python(
        output_folder=None,
        output_filename=None,
    ):

        filename = output_filename or "GEBCO_2024.nc"
        if output_folder is None:
            output_folder = os.getcwd()  # current directory
        os.makedirs(output_folder, exist_ok=True)
        local_path = Path(output_folder) / filename
        # Download to a name only this call uses, beside the destination, so a bad
        # or interrupted download never replaces the grid or touches another file.
        part_path = local_path.with_name(f"{local_path.name}.{uuid.uuid4().hex}.part")
        part_path.touch(exist_ok=False)
        try:
            # Stream download
            with requests.get(GEBCO_URL, stream=True) as r:
                r.raise_for_status()
                with open(part_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
            # A 200 can still be an HTML or error page; only a netCDF is a grid.
            with open(part_path, "rb") as f:
                head = f.read(8)
            if not _is_netcdf(head):
                raise ValueError(
                    f"{GEBCO_URL} did not return a netCDF grid (it starts "
                    f"with {head!r}). Has GEBCO changed its download?"
                )
            os.replace(part_path, local_path)
        except BaseException:
            part_path.unlink(missing_ok=True)
            raise
        return local_path

    @accessmethod(
        description="get script to download global bathymetry data",
        type="script",
        how_to_use="Only requires `curl`. Downloads the full global GEBCO 2024 grid (~7.5 GB netCDF).",
    )
    def get_gebco_data_script(
        output_folder=None,
        output_filename=None,
    ):
        filename = output_filename or "GEBCO_2024.nc"
        output_folder = Path(output_folder or os.getcwd())
        script = f"""#!/bin/bash
    set -e

    # Variables
    FILE_URL="{GEBCO_URL}"
    output_folder="{output_folder}"
    FILENAME="{filename}"
    NC_PATH="$output_folder/$FILENAME"
    # Download to a name only this run uses, beside the final file
    PART_PATH="$NC_PATH.$$.$RANDOM.part"

    # Make sure the output directory exists
    mkdir -p "$output_folder"

    # Create the download file; noclobber fails rather than reuse an existing one
    (set -C; : > "$PART_PATH")
    trap 'rm -f "$PART_PATH"' EXIT

    # Download the file; --fail stops on an HTTP error status
    curl -fL "$FILE_URL" -o "$PART_PATH"

    # A 200 can still be an HTML or error page; keep only a netCDF grid
    case "$(head -c 8 "$PART_PATH" | od -An -tx1 | tr -d '[:space:]')" in
        894844460d0a1a0a|43444601*|43444602*|43444605*) ;;
        *) echo "$FILE_URL did not return a netCDF grid" >&2; exit 1 ;;
    esac
    mv "$PART_PATH" "$NC_PATH"
    trap - EXIT
    """
        output_folder.mkdir(parents=True, exist_ok=True)
        script_path = output_folder / "get_gebco_data.sh"
        script_path.write_text(script)
        script_path.chmod(0o755)
        return script_path
