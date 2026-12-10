from pathlib import Path

from regional_mom6 import chl as rm6_chl

from CrocoDash.forcing.base import *
from CrocoDash.raw_data_access.base import Calendar
from CrocoDash.raw_data_access.datasets import utils as raw_utils
from CrocoDash.raw_data_access.datasets.seawifs import SeaWIFS


@register
class ChlConfigurator(BaseConfigurator):
    name = "Chl"
    process_components = {"chl": "process"}
    forbidden_compsets = ["MARBL"]
    input_params = [
        InputFileParam(
            "chl_processed_filepath",
            comment="NetCDF file containing processed chlorophyll data",
            optional=True,
        ),
        InputValueParam("case_grid_name", comment="Case grid name"),
        InputValueParam("case_session_id", comment="Case session identifier"),
        InputValueParam(
            "calendar",
            comment="Calendar names (cf/cesm/mom6) for the chlorophyll output",
        ),
    ]
    output_params = [
        UserNLConfigParam(
            "CHL_FILE",
            comment="Chlorophyll data file",
            user_nl_name="mom",
            is_file=True,
        ),
        UserNLConfigParam(
            "CHL_FROM_FILE", comment="Enable chlorophyll from file", user_nl_name="mom"
        ),
        UserNLConfigParam(
            "VAR_PEN_SW",
            comment="Enable variable penetration for shortwave",
            user_nl_name="mom",
        ),
        UserNLConfigParam(
            "PEN_SW_NBANDS",
            comment="Number of shortwave penetration bands",
            user_nl_name="mom",
        ),
    ]

    @classmethod
    def is_required(cls, compset):
        # On for every compset that can run it: without chlorophyll MOM6 absorbs
        # all shortwave in the top layer.
        return cls.validate_compset_compatibility(compset)

    def __init__(
        self,
        case_grid_name,
        case_session_id,
        chl_processed_filepath=None,
        case_forcing_product=None,
        calendar=None,
    ):
        if calendar is None and case_forcing_product is not None:
            calendar = case_forcing_product.calendar

        super().__init__(
            chl_processed_filepath=chl_processed_filepath,
            case_grid_name=case_grid_name,
            case_session_id=case_session_id,
            calendar=calendar_as_dict(calendar),
        )

    def configure(self):
        regional_chl_file_path = (
            f"seawifs-clim-1997-2010-{self.get_input_param('case_grid_name')}.nc"
        )
        if self.get_input_param("chl_processed_filepath") is None:
            # Use CESM inputdata's copy when it has one; otherwise process()
            # downloads it. Never download into inputdata itself.
            cime_case = getattr(
                getattr(self.registry, "case", None), "_cime_case", None
            )
            din_loc_root = cime_case.get_value("DIN_LOC_ROOT") if cime_case else None
            found = raw_utils.find_in_inputdata(
                SeaWIFS.processed_inputdata_relpath, din_loc_root
            )
            if found is not None:
                self.set_input_param("chl_processed_filepath", str(found))
        self.set_output_param("CHL_FILE", regional_chl_file_path)
        self.set_output_param("CHL_FROM_FILE", "TRUE")
        self.set_output_param("VAR_PEN_SW", "TRUE")
        self.set_output_param("PEN_SW_NBANDS", 3)
        super().configure()

    def process(self, ctx):
        source = self.get_input_param("chl_processed_filepath")
        if source is None:
            source = ctx.raw_data_dir / Path(SeaWIFS.processed_url).name
            if not source.exists():
                if ctx.preview:
                    return
                raw_utils.download_file(SeaWIFS.processed_url, source)
        rm6_chl.interpolate_and_fill_seawifs(
            ctx.grid,
            ctx.ocn_topo,
            source,
            ctx.output_path / self.get_output_param("CHL_FILE"),
            # mom6_forge stamps this straight onto the output time coordinate,
            # which MOM6/FMS then reads, so it needs the mom6 spelling.
            calendar=Calendar(**self.get_input_param("calendar")).mom6,
        )
