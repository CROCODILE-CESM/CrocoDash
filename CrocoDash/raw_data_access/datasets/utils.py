import os
import subprocess
from pathlib import Path

import pandas as pd

INPUTDATA_URL = "https://svn-ccsm-inputdata.cgd.ucar.edu/trunk/inputdata"


def make_dates_end_inclusive(dates):
    """Return (start, end) as "%Y-%m-%d %H:%M:%S" strings, with the end pushed
    to the last second of its day.

    APIs that treat ``end_datetime`` as a literal cutoff (rather than a whole
    day) will otherwise silently drop everything after midnight on the last
    requested day.
    """
    start = pd.Timestamp(dates[0])
    end = pd.Timestamp(dates[-1]).normalize() + pd.Timedelta(
        hours=23, minutes=59, seconds=59
    )
    return start.strftime("%Y-%m-%d %H:%M:%S"), end.strftime("%Y-%m-%d %H:%M:%S")


def convert_lons_to_180_range(*lons):
    lons_adj = []
    for lon in lons:
        lons_adj.append((lon + 180) % 360 - 180)
    return lons_adj


def write_bash_curl_script(url, script_name, output_folder, output_filename):
    os.makedirs(output_folder or ".", exist_ok=True)
    full_script_path = os.path.join(output_folder, script_name)
    full_path = os.path.join(output_folder, output_filename)
    script_lines = [
        "#!/bin/bash",
        "",
        f"mkdir -p {output_folder}",
        f"curl -L '{url}' -o '{full_path}'",
        'echo "Download complete."',
    ]

    with open(full_script_path, "w") as f:
        f.write("\n".join(script_lines))
    os.chmod(full_script_path, 0o755)  # Make it executable
    return full_script_path


def find_in_inputdata(relpath, din_loc_root):
    """The file at ``din_loc_root/relpath``, or None if CESM inputdata doesn't have it."""
    if not din_loc_root:
        return None
    path = Path(din_loc_root) / relpath
    return path if path.is_file() else None


def download_file(url, output_file):
    """Download ``url`` to ``output_file``, through a .partial file so that an
    interrupted download is never mistaken for the real one."""
    output_file = Path(output_file)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    partial = output_file.with_name(output_file.name + ".partial")
    subprocess.run(["curl", "-fL", "-o", str(partial), url], check=True)
    os.replace(partial, output_file)
    return output_file
