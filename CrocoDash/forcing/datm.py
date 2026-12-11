"""The data atmosphere: a JRA or CORE2 IAF DATM reads the run's own years of
its forcing. Runoff does the same for a JRA or GLOFAS DROF (see stream_years)."""

from pathlib import Path

import pandas as pd

from CrocoDash.forcing.base import *

# The modes whose streams read <COMP>_YR_* (CDEPS's own compset patterns).
INTERANNUAL_MODES = {
    "datm": ["DATM%JRA_", "DATM%JRA-1p4-2018", "DATM%JRA-1p5-2023", "DATM%IAF"],
    "drof": [
        "DROF%JRA_",
        "DROF%JRA-1p4-2018",
        "DROF%JRA-1p5-2023",
        "DROF%IAF",
        "DROF%GLOFAS",
    ],
}
# The first CDEPS whose interannual streams read <COMP>_YR_*.
MIN_CDEPS = "cdeps1.0.114"


def _default_years(srcroot, component, compset):
    """This compset's defaults of <COMP>_YR_ALIGN/_START/_END, by name: for
    an interannual stream, START-END are the years its data covers. None when
    this CESM's CDEPS doesn't give them (before cdeps1.0.114)."""
    # CIME is on sys.path once a Case exists.
    from CIME.XML.component import Component

    config = Path(srcroot) / "components" / "cdeps" / component / "cime_config"
    comp = Component(str(config / "config_component.xml"), component[1:].upper())
    years = {}
    for var in ("ALIGN", "START", "END"):
        name = f"{component.upper()}_YR_{var}"
        node = comp.get_optional_child("entry", {"id": name})
        if node is None:
            return None
        # How create_newcase picks a compset's default. Older CDEPS gives some
        # compsets another variable's name instead ("$DATM_YR_START").
        try:
            years[name] = int(comp.get_default_value(node, {"compset": compset}))
        except ValueError:
            return None
    # Older CDEPS gives JRA and IAF one placeholder year.
    if years[f"{component.upper()}_YR_START"] >= years[f"{component.upper()}_YR_END"]:
        return None
    return years


def stream_years(component, compset, srcroot, date_range):
    """The <COMP>_YR_ALIGN/_START/_END that make ``component`` ("datm" or
    "drof") read the run's own years of its interannual streams (JRA, CORE2
    IAF, GLOFAS), for a run over ``date_range``. They take one data year
    either side of the run, for the time interpolation at its ends, inside the
    years the data covers. None when this CESM's CDEPS is older than
    cdeps1.0.114, whose streams don't read them. Only for a compset whose
    ``component`` mode is in INTERANNUAL_MODES.

    CDEPS then lists only those years' files. At its defaults (align 1, data
    from 1958) model year 2020 would read JRA's 1997. A run outside the
    data's years keeps those defaults, cycling through the data, with a
    warning.
    """
    comp = component.upper()
    defaults = _default_years(srcroot, component, compset)
    if defaults is None:
        return None
    data_first, data_last = defaults[f"{comp}_YR_START"], defaults[f"{comp}_YR_END"]

    # The run is the days from the start date to the end date, as STOP_N counts them.
    start, end = pd.to_datetime(date_range)
    run_first, run_last = start.year, (end - pd.Timedelta(days=1)).year
    if run_first < data_first or run_last > data_last:
        logger.warning(
            f"The run's {run_first}-{run_last} fall outside the "
            f"{data_first}-{data_last} that {comp}'s data covers: {comp} cycles "
            f"through its data at CDEPS's default years."
        )
        return defaults
    first, last = max(data_first, run_first - 1), min(data_last, run_last + 1)
    return {
        f"{comp}_YR_ALIGN": first,
        f"{comp}_YR_START": first,
        f"{comp}_YR_END": last,
    }


@register
class DATMConfigurator(BaseConfigurator):
    name = "DATM"
    required_for_compsets = INTERANNUAL_MODES["datm"]

    @classmethod
    def validate_compset_compatibility(cls, compset):
        # Only these modes have years to align. Taking no inputs, DATM would
        # otherwise activate, and fail, on every DATM compset (NYF, RYF).
        return cls.is_required(compset)

    input_params = []
    output_params = [
        XMLConfigParam("DATM_YR_ALIGN", comment="Model year that reads DATM_YR_START"),
        XMLConfigParam("DATM_YR_START", comment="First year of DATM data read"),
        XMLConfigParam("DATM_YR_END", comment="Last year of DATM data read"),
    ]

    def __init__(self):
        super().__init__()

    def configure(self):
        case = self.registry.case
        years = stream_years("datm", case.compset_lname, case.cesmroot, case.date_range)
        if years is None:
            raise ValueError(
                f"This CESM's CDEPS is older than {MIN_CDEPS}: its JRA and CORE2 IAF "
                "streams don't read DATM_YR_*, so DATM would read other years than "
                f"the run's. Use a CESM with {MIN_CDEPS} or later."
            )
        for name, year in years.items():
            self.set_output_param(name, year)
        super().configure()
