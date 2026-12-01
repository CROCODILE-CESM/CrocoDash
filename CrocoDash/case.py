"""A regional MOM6 case inside CESM: the `Case` class.

`Case` writes the grid, topography and vertical grid input files, creates the
CESM case through visualCaseGen, and then configures and generates the forcing
files the case needs.
"""

from pathlib import Path
import uuid
import shutil
import subprocess
from datetime import datetime
import math
import pandas as pd
import regional_mom6 as rmom6
from CrocoDash.grid import Grid
from CrocoDash.topo import Topo
from CrocoDash.vgrid import VGrid
from CrocoDash.forcing.base import (
    CONFIG_FILENAME,
    ForcingConfigRegistry,
    read_config,
    write_config,
)
from CrocoDash.raw_data_access.registry import ProductRegistry, json_safe
from CrocoDash.raw_data_access.base import (
    ForcingProduct,
    frequency_step,
    resolve_time_sampling,
)
from CrocoDash.forcing.mom6 import GET_STEP_DAYS
from ProConPy.config_var import ConfigVar, cvars
from ProConPy.stage import Stage
from ProConPy.dev_utils import ConstraintViolation
from visualCaseGen.initialize import initialize as initialize_visualCaseGen
from visualCaseGen.custom_widget_types.case_creator import CaseCreator
from visualCaseGen.custom_widget_types.case_tools import xmlchange, append_user_nl
from CrocoDash.forcing import cice, user_nl_blocks
from CrocoDash.forcing.driver import run_workflow

from CrocoDash import case_state
from CrocoDash.logging import quiet_visualcasegen_info

quiet_visualcasegen_info()


def _remove_previous(path):
    """Delete a directory left by an earlier case of the same name (override=True)."""
    if path.exists():
        print(f"Removing previous case files: {path}")
        shutil.rmtree(path)


def _remove_failed_attempt(paths, preexisting):
    """Delete the dirs a failed Case() created, so that retrying it is not
    refused with "already exists". One that was already there before the
    attempt (the build/run dir, with override=False) is not ours to delete.
    """
    for path in paths:
        if path not in preexisting and path.exists():
            print(f"Removing files from the failed attempt: {path}")
            shutil.rmtree(path, ignore_errors=True)


# Seconds in each NCPL_BASE_PERIOD; year/decade assume a NO_LEAP calendar.
_NCPL_BASE_SECONDS = {
    "hour": 3600,
    "day": 86400,
    "year": 365 * 86400,
    "decade": 3650 * 86400,
}


class Case:
    """A regional MOM6 case inside CESM.

    A usable case takes three steps:

    1. ``Case(...)`` writes the grid, topography and vertical grid files to
       `inputdir` and creates the CESM case in `caseroot`.
    2. `configure_forcings` records the forcing: dates, open boundaries, data
       product, and the arguments of each forcing type the compset activates.
       It sets the run dates and writes the namelist and XML settings.
    3. `process_forcings` fetches the data and writes the forcing files.

    The case is then built and submitted with CESM's own ``./case.build`` and
    ``./case.submit``.

    Parameters
    ----------
    cesmroot : str or Path
        Root of the CESM source tree to create the case from.
    caseroot : str or Path
        Directory to create the CESM case in. It must not exist, unless
        `override` is True.
    inputdir : str or Path
        Directory for the case's input files: grids, topography and forcing.
        It must not exist, unless `override` is True. It can't be the caseroot
        or inside it, and the caseroot can't be inside the folders CrocoDash
        makes in it (``ocn``, ``ice``, ``wav``, ``mapping``,
        ``extract_forcings``).
    compset : str
        Compset alias or long name: a regional MOM6 compset with stub land
        (SLND) and glacier (SGLC), and no data wave model (DWAV). For example
        the alias ``"CR_JRA"`` or the long name
        ``"1850_DATM%NYF_SLND_SICE_MOM6%REGIONAL_SROF_SGLC_SWAV"``.
    ocn_grid : Grid
        Horizontal ocean grid. It must have a name, and that name must not be
        in CESM's grid config already (left by an earlier case with this grid),
        unless `override` is True.
    ocn_topo : Topo
        Ocean topography on `ocn_grid`.
    ocn_vgrid : VGrid
        Ocean vertical grid.
    atm_grid_name : str, default "TL319"
        Atmosphere grid, one of CESM's atmosphere domains, e.g. ``"TL319"``
        for JRA or ``"T62"`` for NYF forcing. When the compset allows only one
        atmosphere grid, it must be that one.
    rof_grid_name : str, optional
        Runoff grid, only for a compset with a runoff model (not SROF). If
        None, the one the compset implies; if it allows several, the error
        lists them.
    ninst : int, default 1
        Number of model instances.
    machine : str, optional
        CESM machine name, e.g. ``"derecho"``. If None, the machine CIME
        detects.
    project : str, optional
        Project (account) code for the batch jobs. Required on machines that
        need one.
    override : bool, default False
        If True, first delete any existing caseroot, inputdir and the case's
        build and run directory, forcing files included, and allow reusing the
        grid name. Every `configure_forcings` call on such a case also deletes
        ``inputdir/extract_forcings``.
    ntasks_ocn : int, optional
        Number of MOM6 MPI tasks. If given, it sets ``NTASKS_OCN`` and reruns
        ``case.setup --reset``; other components keep CIME's layout. If None,
        CrocoDash picks CIME's ``S``, ``M`` or ``L`` PE layout from the number
        of ocean points: at about 170 points per task (60 with MARBL) and the
        machine's ``MAX_TASKS_PER_NODE``, one node gives ``S``, two or three
        ``M``, more ``L``. If the machine's node size is unknown, CIME's
        default layout is used.
    job_queue : str, optional
        Batch queue for the run and archive jobs, one of the machine's queues.
        If None, CESM's default. Ignored, with a warning, on a machine with no
        batch system (e.g. ``ubuntu-latest``).
    job_wallclock_time : str, optional
        Wall-clock limit for the jobs, as ``"hh:mm:ss"``. If None, CESM's
        default.

    Raises
    ------
    ValueError
        If caseroot or inputdir exists without `override`, or they overlap as
        described above; the atmosphere or runoff grid is unknown; the ocean
        grid has no name or its name is already registered; the machine is
        unknown or can't be detected; a required project is missing; or
        `job_queue` isn't one of the machine's queues.
    TypeError
        If an argument has the wrong type.
    AssertionError
        If the compset isn't supported (see `compset`).
    RuntimeError
        If visualCaseGen can't configure the case from these arguments (e.g.
        an atmosphere or runoff grid the compset doesn't allow), or
        ``case.setup --reset`` fails after setting `ntasks_ocn`.

    See Also
    --------
    configure_forcings : Step 2, record the forcing configuration.
    process_forcings : Step 3, generate the forcing files.
    CrocoDash.recipe.create_case_from_yaml : All three steps from a YAML config.

    Notes
    -----
    If creating the case fails, the directories it made are removed, so the
    same call can be retried. On success it prints the forcing types the
    compset requires and the arguments each needs in `configure_forcings`.

    Examples
    --------
    A 10° x 10° box at 1° resolution with flat 1000 m bathymetry, forced by
    CrocoDash's synthetic reference data:

    >>> from CrocoDash.grid import Grid
    >>> from CrocoDash.topo import Topo
    >>> from CrocoDash.vgrid import VGrid
    >>> from CrocoDash.case import Case
    >>> grid = Grid(lenx=10.0, leny=10.0, resolution=1.0,
    ...             xstart=-60.0, ystart=30.0, name="demo")
    >>> topo = Topo(grid, min_depth=10.0)
    >>> topo.set_flat(1000.0)
    >>> vgrid = VGrid.uniform(nk=10, depth=1000.0)
    >>> case = Case(
    ...     cesmroot="/path/to/cesm",
    ...     caseroot="/path/to/cases/demo",
    ...     inputdir="/path/to/inputs/demo",
    ...     compset="1850_DATM%NYF_SLND_SICE_MOM6%REGIONAL_SROF_SGLC_SWAV",
    ...     ocn_grid=grid, ocn_topo=topo, ocn_vgrid=vgrid,
    ...     atm_grid_name="T62", machine="derecho", project="ABCD0001",
    ... )
    >>> case.configure_forcings(
    ...     date_range=["2020-01-01 00:00:00", "2020-01-09 00:00:00"],
    ...     product_name="reference_ocean",
    ...     function_name="get_reference_ocean_data",
    ... )
    >>> case.process_forcings()
    """

    def __init__(
        self,
        *,
        cesmroot: str | Path,
        caseroot: str | Path,
        inputdir: str | Path,
        compset: str,
        ocn_grid: Grid,
        ocn_topo: Topo,
        ocn_vgrid: VGrid,
        atm_grid_name: str = "TL319",
        rof_grid_name: str | None = None,
        ninst: int = 1,
        machine: str | None = None,
        project: str | None = None,
        override: bool = False,
        ntasks_ocn: int | None = None,
        job_queue: str | None = None,
        job_wallclock_time: str | None = None,
    ):
        # Parameters are documented in the class docstring (numpydoc style).

        # Capture scalar init args for state serialization before any local vars are added.
        _locals = locals()
        self._init_args = {
            k: v for k, v in _locals.items() if k not in case_state.INIT_ARGS_EXCLUDE
        }

        # Initialize visualCaseGen system and get the CIME interface
        self.cime = initialize_visualCaseGen(cesmroot)

        # Determine compset alias and long name
        if compset in self.cime.compsets:
            compset_alias = compset
            compset_lname = self.cime.compsets[compset].lname
        else:
            compset_alias = None
            compset_lname = compset

        # Sanity checks on the input arguments
        Case.init_args_check(
            cime=self.cime,
            caseroot=caseroot,
            inputdir=inputdir,
            ocn_grid=ocn_grid,
            ocn_topo=ocn_topo,
            ocn_vgrid=ocn_vgrid,
            compset_lname=compset_lname,
            atm_grid_name=atm_grid_name,
            rof_grid_name=rof_grid_name,
            ninst=ninst,
            machine=machine,
            project=project,
            override=override,
            ntasks_ocn=ntasks_ocn,
            job_queue=job_queue,
            job_wallclock_time=job_wallclock_time,
        )

        # Set instance attributes from arguments, in argument order
        self.cesmroot = Path(cesmroot)
        self.caseroot = Path(caseroot)
        self.inputdir = Path(inputdir)
        self.ocn_grid = ocn_grid
        self.ocn_topo = ocn_topo
        self.ocn_vgrid = ocn_vgrid
        self.atm_grid_name = atm_grid_name
        self.rof_grid_name = rof_grid_name
        self.ninst = ninst
        self.machine = machine or self.cime.machine
        self.project = project
        self.override = override
        self.ntasks_ocn = ntasks_ocn
        self.job_queue = job_queue
        self.job_wallclock_time = job_wallclock_time

        # Derived from compset argument
        self.compset_alias = compset_alias
        self.compset_lname = compset_lname

        # Internal state (not from arguments)
        self.ProductRegistry = ProductRegistry
        self.forcing_product_name = None
        self._configure_forcings_called = False

        # Using visualCaseGen's configuration system, set the configuration variables for the case
        # based on the provided arguments. This includes setting the compset, grid, and launch variables.
        try:
            self._configure_case(
                atm_grid_name,
                rof_grid_name,
                ntasks_ocn_specified=ntasks_ocn is not None,
            )
        except Exception as e:
            raise RuntimeError(f"Case configuration failed: {e}") from e

        case_dirs = [
            self.inputdir,
            self.caseroot,
            Path(self.cime.cime_output_root) / self.caseroot.name,
        ]
        if override:
            for path in case_dirs:
                _remove_previous(path)
        preexisting = {path for path in case_dirs if path.exists()}
        try:
            # Before creating the case, we need to create the grid input files (except for mapping files,
            # which will be created later in process_forcings if needed).
            self._create_grid_input_files()

            # Having set the configuration variables and created the grid input files, we can now create the case instance.
            self._create_newcase()

            # After creating the case, instantiate the CIME case object for later use.
            self._cime_case = self.cime.get_case(
                self.caseroot, non_local=self.cc._is_non_local()
            )

            # Need the case: they read <COMP>_NCPL and write user_nl_<comp>.
            if self.ww3_in_compset:
                self._set_ww3_timesteps()
            if self.cice_in_compset:
                self._set_cice_ndtd()

            self.is_non_local = self.cc._is_non_local()

            self._apply_final_xmlchanges(ntasks_ocn, job_queue, job_wallclock_time)

            self._write_state()
        except BaseException:
            _remove_failed_attempt(case_dirs, preexisting)
            raise

        required_configurators = ForcingConfigRegistry.find_required_configurators(
            self.compset_lname
        )

        if len(required_configurators) > 0:
            print(
                "The following additional configuration options are required to run and must be provided with any listed arguments in configure_forcings:"
            )

            for configurator in required_configurators:
                user_args = ForcingConfigRegistry.get_user_args(configurator)
                args_str = ", ".join(user_args) if user_args else "no arguments"
                print(f"  - {configurator.name}: {args_str}")

    @property
    def cice_in_compset(self):
        """True if the compset includes the CICE sea ice model."""
        return "CICE" in self.compset_lname

    @property
    def ww3_in_compset(self):
        """True if the compset includes the WW3 wave model."""
        return "WW3" in self.compset_lname

    @property
    def runoff_in_compset(self):
        """True if the compset includes a runoff model (not SROF)."""
        return "SROF" not in self.compset_lname

    @property
    def bgc_in_compset(self):
        """True if the compset includes MARBL biogeochemistry."""
        return "%MARBL" in self.compset_lname

    @classmethod
    def init_args_check(
        cls,
        *,
        cime,
        caseroot: str | Path,
        inputdir: str | Path,
        ocn_grid: Grid,
        ocn_topo: Topo,
        ocn_vgrid: VGrid,
        compset_lname: str,
        atm_grid_name: str,
        rof_grid_name: str | None,
        ninst: int,
        machine: str | None,
        project: str | None,
        override: bool,
        ntasks_ocn: int | None = None,
        job_queue: str | None = None,
        job_wallclock_time: str | None = None,
    ):
        """Check `Case` arguments before anything is written.

        `Case` calls this first; it is public so the checks can be run on
        their own.

        Parameters
        ----------
        cime : visualCaseGen.cime_interface.CIME_interface
            visualCaseGen's view of the CESM source tree, which lists the
            grids and machines CESM knows.
        compset_lname : str
            Compset long name (an alias already expanded).
        caseroot, inputdir, ocn_grid, ocn_topo, ocn_vgrid, atm_grid_name, rof_grid_name, ninst, machine, project, override, ntasks_ocn, job_queue, job_wallclock_time
            As for `Case`.

        Raises
        ------
        ValueError, TypeError, AssertionError
            As listed for `Case`.
        """

        # The grid files are written to inputdir before create_newcase runs, and
        # create_newcase refuses a caseroot that already exists. The same goes
        # for the folders CrocoDash makes in the inputdir, and configure_forcings
        # deletes extract_forcings on override.
        caseroot_path = Path(caseroot).resolve()
        inputdir_path = Path(inputdir).resolve()
        if inputdir_path.is_relative_to(caseroot_path):
            raise ValueError(
                f"inputdir {inputdir} can't be the caseroot {caseroot} or inside it. "
                "Put the inputdir beside the caseroot instead."
            )
        for folder in ("ocn", "ice", "wav", "mapping", "extract_forcings"):
            if caseroot_path.is_relative_to(inputdir_path / folder):
                raise ValueError(
                    f"caseroot {caseroot} can't be inside the inputdir's {folder} "
                    "folder, which CrocoDash writes to. Put the caseroot beside the "
                    "inputdir instead."
                )
        if Path(caseroot).exists() and not override:
            raise ValueError(
                f"Given caseroot {caseroot} already exists! "
                "To overwrite it, use override=True."
            )
        if Path(inputdir).exists() and not override:
            raise ValueError(
                f"Given inputdir {inputdir} already exists! "
                "To overwrite it, use override=True."
            )
        if not isinstance(ocn_grid, Grid):
            raise TypeError("ocn_grid must be a Grid object.")
        if not isinstance(ocn_vgrid, VGrid):
            raise TypeError("ocn_vgrid must be a VGrid object.")
        if not isinstance(compset_lname, str) or len(compset_lname) == 0:
            raise TypeError("compset must be a non-empty string.")
        assert (
            compset_lname.count("_") >= 6
        ), "compset must be a valid CESM compset long name or alias."
        assert (
            "MOM6" in compset_lname
        ), "In CrocoDash, only MOM6-based compsets are supported."
        assert "SLND" in compset_lname, (
            "Currently, active or data land models are not supported by CrocoDash."
            "Please use a compset with SLND."
        )
        assert "SGLC" in compset_lname, (
            "Currently, active or data glacier models are not supported by CrocoDash."
            "Please use a compset with SGLC."
        )
        assert "DWAV" not in compset_lname, (
            "Currently, data wave models (DWAV) are not supported by CrocoDash. "
            "Please use a compset with SWAV or WW3."
        )
        if not isinstance(ocn_topo, Topo):
            raise TypeError("ocn_topo must be a Topo object.")
        if atm_grid_name not in (available_atm_grids := cime.domains["atm"].keys()):
            raise ValueError(f"atm_grid_name must be one of {available_atm_grids}.")
        if rof_grid_name is not None:
            assert "SROF" not in compset_lname, (
                "When a runoff grid is specified, "
                "the compset must include an active or data runoff model."
            )
            if rof_grid_name not in (available_rof_grids := cime.domains["rof"].keys()):
                raise ValueError(f"rof_grid_name must be one of {available_rof_grids}.")
        if ocn_grid.name is None:
            raise ValueError(
                "ocn_grid must have a name. Please set it using the 'name' attribute."
            )
        if ocn_grid.name in cime.domains["ocnice"] and not override:
            raise ValueError(
                f"ocn_grid name '{ocn_grid.name}' is already registered in CESM's grid config. "
                "This happens when a previous case with this grid was deleted without using override=True. "
                "To recreate the case, use override=True."
            )
        if not isinstance(ninst, int):
            raise TypeError("ninst must be an integer.")
        if machine is None:
            raise ValueError(
                "Couldn't determine machine. Please provide the machine argument."
            )
        if not isinstance(machine, str):
            raise TypeError("machine must be a string.")
        if not machine in cime.machines:
            raise ValueError(f"machine must be one of {cime.machines}.")
        if cime.project_required[machine] is True:
            if project is None:
                raise ValueError(f"project is required for machine {machine}.")
            if not isinstance(project, str):
                raise TypeError("project must be a string.")
        if ntasks_ocn is not None and not isinstance(ntasks_ocn, int):
            raise TypeError("ntasks_ocn must be an integer.")
        if job_queue is not None and not isinstance(job_queue, str):
            raise TypeError("job_queue must be a str")
        if job_wallclock_time is not None and not isinstance(job_wallclock_time, str):
            raise TypeError("job_wallclock_time must be a str of format hh:mm:ss")

    def _create_grid_input_files(self):

        inputdir = self.inputdir
        ocn_grid = self.ocn_grid
        ocn_topo = self.ocn_topo
        ocn_vgrid = self.ocn_vgrid

        inputdir.mkdir(parents=True, exist_ok=False)

        ocn_dir = inputdir / "ocn"
        ocn_dir.mkdir()

        # suffix for the MOM6 grid files
        session_id = cvars["MB_ATTEMPT_ID"].value
        suffix = f"{ocn_grid.name}_{session_id}"

        # MOM6 supergrid file
        self.supergrid_path = str(ocn_dir / f"ocean_hgrid_{suffix}.nc")
        ocn_grid.write_supergrid(self.supergrid_path)

        # MOM6 topography file
        self.topo_path = str(ocn_dir / f"ocean_topog_{suffix}.nc")
        ocn_topo.write_topo(self.topo_path)

        # MOM6 vertical grid file
        self.vgrid_path = str(ocn_dir / f"ocean_vgrid_{suffix}.nc")
        ocn_vgrid.write(self.vgrid_path)

        # SCRIP grid file (needed for runoff remapping)
        ocn_topo.write_scrip_grid(ocn_dir / f"scrip_{suffix}.nc")

        # ESMF mesh file:
        self.esmf_mesh_path = str(ocn_dir / f"ESMF_mesh_{suffix}.nc")
        ocn_topo.write_esmf_mesh(self.esmf_mesh_path)

        # CICE grid file (if needed)
        if self.cice_in_compset:
            ice_dir = inputdir / "ice"
            ice_dir.mkdir(exist_ok=True)
            self.ocn_topo.write_cice_grid(ice_dir / f"cice_grid_{suffix}.nc")

        # WW3 grid file (if needed)
        if self.ww3_in_compset:
            wav_dir = inputdir / "wav"
            wav_dir.mkdir(exist_ok=True)
            self.ocn_topo.write_ww3_input(wav_dir, grid_alias=ocn_grid.name)

    def _coupling_interval(self, comp):
        """Coupling interval of a component in seconds, from <COMP>_NCPL."""
        base_period = self._cime_case.get_value("NCPL_BASE_PERIOD")
        if base_period not in _NCPL_BASE_SECONDS:
            raise ValueError(f"Invalid NCPL_BASE_PERIOD {base_period}")
        calendar = self._cime_case.get_value("CALENDAR")
        if base_period in ("year", "decade") and calendar != "NO_LEAP":
            raise ValueError(
                f"Invalid CALENDAR {calendar} for NCPL_BASE_PERIOD {base_period}"
            )

        basedt = _NCPL_BASE_SECONDS[base_period]
        ncpl = int(self._cime_case.get_value(f"{comp}_NCPL"))
        cpl_dt, remainder = divmod(basedt, ncpl)
        if remainder:
            raise ValueError(f"{comp}_NCPL doesn't divide the base dt evenly")
        return cpl_dt

    def _set_ww3_timesteps(self):
        """Scale the WW3 time steps to the grid via user_nl_ww3."""

        cpl_dt = self._coupling_interval("WAV")
        dt = self.ocn_topo.ww3_timesteps(float(cpl_dt))
        append_user_nl(
            "ww3",
            [(k, f"{dt[k]:.1f}") for k in ("dtmax", "dtcfl", "dtcfli", "dtmin")],
            do_exec=True,
            comment=(
                f"WW3 time steps from the grid's smallest cell and the {cpl_dt} s "
                "coupling interval (CESM defaults are per wav_grid alias, not "
                "per resolution)"
            ),
        )

    def _set_cice_ndtd(self):
        """Scale CICE's dynamics substeps (ndtd) to the grid via user_nl_cice."""

        ice_dt = self._coupling_interval("ICE")
        min_dx = min(float(self.ocn_grid.dxt.min()), float(self.ocn_grid.dyt.min()))
        ndtd = cice.dynamics_substeps(ice_dt, min_dx)
        append_user_nl(
            "cice",
            [("ndtd", str(ndtd))],
            do_exec=True,
            comment=(
                f"CICE dynamics substeps: ice at {cice.MAX_ICE_SPEED} m/s crosses at "
                f"most {cice.MAX_CELL_FRACTION} of the smallest cell ({min_dx:.0f} m) "
                f"per substep of the {ice_dt} s ice time step"
            ),
        )

    def _create_newcase(self):
        """Create the case instance."""
        if not self.caseroot.parent.exists():
            self.caseroot.parent.mkdir(parents=True, exist_ok=False)

        self.cc = CaseCreator(
            self.cime, allow_xml_override=self.override, add_grids_to_ccs_config=False
        )

        try:
            self.cc.create_case(do_exec=True)
        except Exception:
            self.cc.revert_launch(do_exec=True)
            raise

    def configure_forcings(
        self,
        date_range: list[str],
        boundaries: list[str] = ["south", "north", "west", "east"],
        product_name: str = "GLORYS",
        function_name: str = "get_glorys_data_script_for_cli",
        function_overrides: dict = None,
        **kwargs,
    ):
        """Record the forcing configuration for this case.

        Decides which forcing types the compset activates, checks their
        arguments, writes their namelist (``user_nl_*``) and XML settings, and
        saves everything ``process_forcings`` needs in
        ``inputdir/extract_forcings/config.json``. No data is fetched yet.
        It also sets the run dates: ``RUN_STARTDATE`` to the first date,
        ``STOP_OPTION=ndays`` and ``STOP_N`` to the days between the two dates,
        and ``CALENDAR`` to the product's calendar.

        Parameters
        ----------
        date_range : list of str
            Start and end of the run, e.g.
            ``["2020-01-01 00:00:00", "2020-02-01 00:00:00"]``. Any format
            pandas parses.
        boundaries : list of str, default ["south", "north", "west", "east"]
            Open boundaries, any of ``"north"``, ``"south"``, ``"east"`` and
            ``"west"``. Their order sets the MOM6 OBC segment numbers.
        product_name : str, default "GLORYS"
            Data product for the initial and open boundary conditions, a
            registered MOM6 forcing product (case-insensitive), such as
            ``"GLORYS"`` or the synthetic ``"reference_ocean"``. See
            :ref:`data-access`.
        function_name : str, default "get_glorys_data_script_for_cli"
            The product's access method that fetches the data. The default
            makes ``process_forcings`` write a download script, to run before
            calling ``process_forcings`` again; ``"get_glorys_data_from_rda"``
            reads NCAR's copy of GLORYS directly.
        function_overrides : dict, optional
            Values for `function_name`'s optional arguments, e.g.
            ``{"member": 3}`` for an ensemble member. Keys must be arguments of
            that function that have defaults. If None, its defaults are used.
        **kwargs
            Arguments for the forcing configurators your compset activates;
            see :ref:`forcing-reference`. A configurator the compset requires
            needs all its required arguments; an optional one (e.g. tides) is
            turned on by giving all of its required arguments. Arguments no
            active configurator takes are ignored.

        Raises
        ------
        TypeError
            If `date_range` or `boundaries` isn't a list of strings, or
            `function_overrides` isn't a dict.
        ValueError
            If `date_range` doesn't have two dates; `product_name` isn't a
            MOM6 forcing product; a `function_overrides` key isn't an optional
            argument of `function_name`; a ``data_freq`` or ``freq`` override
            doesn't suit the product; or a required configurator is missing
            arguments.
        NotImplementedError
            If a ``freq`` override asks an access method that can't thin its
            data to do so.
        KeyError
            If `function_name` isn't an access method of the product.
        RuntimeError
            If another case was created after this one in the same session
            (see Notes).

        See Also
        --------
        process_forcings : Fetch the data and write the forcing files.

        Notes
        -----
        Calling it again replaces the previous configuration. Its ``user_nl``
        entries sit in ``! >>> CrocoDash configure_forcings`` blocks, which
        every call rewrites; values set outside those blocks are kept and take
        precedence. Files ``process_forcings`` made for a different
        configuration are removed, so that it regenerates them.

        With several cases in one session, call it on each case right after
        creating it: it writes through visualCaseGen's global state, which
        belongs to the case created last.
        """

        # Set up Forcings Folder
        self.extract_forcings_path = self.inputdir / "extract_forcings"
        config_path = self.extract_forcings_path / CONFIG_FILENAME
        # What an earlier call configured, to tell which of the files its
        # process_forcings() made still match. A config.json from an
        # incompatible CrocoDash counts as no record, so those files go.
        try:
            previous_config = read_config(config_path)
        except (OSError, ValueError):
            previous_config = {}

        # Validate date_range's raw shape and set case-level state. Everything else
        # (boundaries/product_name validity, IC/OBC user_nl params, config.json
        # "conditions" entry) is handled by ConditionsConfigurator's validate_args()/
        # configure() (see forcing/mom6.py).
        if not (
            isinstance(date_range, list)
            and all(isinstance(date, str) for date in date_range)
        ):
            raise TypeError("date_range must be a list of strings.")
        if len(date_range) != 2:
            raise ValueError("date_range must have exactly two elements.")
        if function_overrides is not None and not isinstance(function_overrides, dict):
            raise TypeError("function_overrides must be a dict.")

        self.forcing_product_name = product_name.lower()
        self.boundaries = boundaries
        self.date_range = pd.to_datetime(date_range)

        ProductRegistry.load()
        if not (
            ProductRegistry.product_exists(product_name)
            and ProductRegistry.product_is_of_type(product_name, ForcingProduct)
        ):
            raise ValueError("Product / Data Path is not supported quite yet")
        self.forcing_product = ProductRegistry.get_product(self.forcing_product_name)

        function_args = ProductRegistry.get_function_default_args(
            self.forcing_product_name, function_name
        )
        if function_overrides:
            invalid = set(function_overrides) - set(function_args)
            if invalid:
                raise ValueError(
                    f"Invalid function_overrides key(s) {sorted(invalid)}; "
                    f"valid overridable args are {sorted(function_args)}"
                )
            function_args.update(function_overrides)
        # Fail here, not deep inside process_forcings, on a data_freq or freq
        # the access method can't honour, or a product that needs a data_freq.
        resolve_time_sampling(
            ProductRegistry.get_product(self.forcing_product_name),
            function_name,
            function_args.get("data_freq"),
            function_args.get("freq"),
        )
        # Each GET chunk samples freq on its own, from its own first day, so a
        # freq that doesn't divide the chunk comes out at the wrong cadence
        # ("MS" weekly, "2D" with a 1-day step at each chunk edge), and thinned
        # monthly data repeats a record across chunks. Lifted once chunk
        # sizes follow the data's time sampling.
        freq = function_args.get("freq")
        step = pd.Timedelta(days=GET_STEP_DAYS)
        if freq is not None and step % frequency_step(freq) != pd.Timedelta(0):
            raise ValueError(
                f"freq={freq!r} isn't supported yet: forcing is fetched in "
                f"{GET_STEP_DAYS}-day chunks that each sample freq on their own, "
                f"so freq must divide {GET_STEP_DAYS} days (e.g. 'D', '7D' or 'W')."
            )

        # function_args is written straight to config.json (via ConditionsConfigurator's
        # "function_args" ConfigOutputParam); coerce Path values (e.g. a dataset_path
        # override) to strings so they're JSON-serializable.
        function_args = json_safe(function_args)

        inputs = kwargs | {
            "date_range": pd.to_datetime(date_range),
            "boundaries": boundaries,
            "product_name": product_name,
            "function_name": function_name,
            "function_args": function_args,
        }

        # Every user_nl and xml change below goes through visualCaseGen's global
        # state, which belongs to the case created last in this session.
        active_caseroot = Path(cvars["CASEROOT"].value)
        if active_caseroot != self.caseroot:
            raise RuntimeError(
                f"configure_forcings() was called on {self.caseroot.name}, but "
                f"{active_caseroot.name} was created after it in this session, and "
                "the namelist and xml changes would be written into that case. "
                "Call configure_forcings() on each case right after creating it, "
                "before creating the next one."
            )

        self.session_id = cvars["MB_ATTEMPT_ID"].value
        self.grid_name = self.ocn_grid.name

        self.fcr = ForcingConfigRegistry(self.compset_lname, inputs, self)
        # Every input is validated by now, so replace the previous call's
        # user_nl entries. If anything from here on fails, the user_nl files
        # are put back, and config.json -- the record stale_outputs() compares
        # against -- is left as it was.
        user_nl_before = user_nl_blocks.snapshot(self.caseroot)
        try:
            edited = user_nl_blocks.strip(self.caseroot)
            config = {"caseroot": str(self.caseroot)}
            config |= self.fcr.run_configurators()
            user_nl_blocks.report_edits(self.caseroot, edited)

            stale = self.fcr.stale_outputs(previous_config, config, self.inputdir)
            for path in stale:
                if path.is_dir():
                    shutil.rmtree(path)
                else:
                    path.unlink()
            if self.override is True and self.extract_forcings_path.exists():
                shutil.rmtree(self.extract_forcings_path)
            # Last, so that it never describes files that are still to be removed.
            self.extract_forcings_path.mkdir(parents=True, exist_ok=True)
            write_config(config_path, config)
        except BaseException:
            user_nl_blocks.restore(self.caseroot, user_nl_before)
            raise
        if stale:
            print(
                "Removed forcing files made for another configuration "
                "(process_forcings() regenerates them): "
                + ", ".join(str(path.relative_to(self.inputdir)) for path in stale)
            )

        xmlchange(
            "CALENDAR",
            self.forcing_product.calendar.cesm,
            is_non_local=self.cc._is_non_local(),
        )
        xmlchange(
            "RUN_STARTDATE",
            str(self.date_range[0])[:10],
            is_non_local=self.cc._is_non_local(),
        )
        xmlchange(
            "STOP_OPTION",
            "ndays",
            is_non_local=self.cc._is_non_local(),
        )
        xmlchange(
            "STOP_N",
            (self.date_range[1] - self.date_range[0]).days,
            is_non_local=self.cc._is_non_local(),
        )
        # Every xml change since Case() went through ./xmlchange, which the
        # open case object doesn't see, so read the case again.
        self._cime_case = self.cime.get_case(
            self.caseroot, non_local=self.cc._is_non_local()
        )
        if self._configure_forcings_called:
            print(
                "configure_forcings() replaced this case's previous forcing configuration."
            )
        self._configure_forcings_called = True

    def process_forcings(self, **kwargs):
        """Fetch the forcing data and write the forcing files.

        Runs every forcing component recorded by `configure_forcings` (e.g.
        initial conditions, open boundary conditions, tides), in dependency
        order, through `CrocoDash.forcing.driver.run_workflow`. Files go to
        ``inputdir/ocn`` (and ``ice``/``wav`` where those models are active);
        raw and intermediate data go to ``inputdir/extract_forcings``. The
        ``crocodash process`` command does the same from the shell.

        Parameters
        ----------
        **kwargs : bool
            ``process_<name>=False`` skips a component, e.g.
            ``process_ic=False`` or ``process_tides=False``. Every configured
            component runs by default. Valid names are those the configured
            forcing types declare: ``ic``, ``bc``, ``tides``, ``chl``,
            ``runoff``, ``bgcic``, ``bgcironforcing``, ``bgcrivernutrients``,
            ``cice``, ``ww3``. A component another one needs is run anyway.

        Raises
        ------
        RuntimeError
            If `configure_forcings` hasn't been called on this object.
        TypeError
            If a keyword isn't ``process_<name>`` for a configured component.
        CrocoDash.forcing.utils.DownloadScriptWritten
            If the access method wrote a download script instead of fetching
            (e.g. ``get_glorys_data_script_for_cli``). The other components
            still run; run the script, then call this again.
        CrocoDash.forcing.base.ReconfigureRequired
            If ``config.json`` was written by an incompatible CrocoDash
            version; call `configure_forcings` again.

        See Also
        --------
        configure_forcings : Must be called first.
        """
        if not self._configure_forcings_called:
            raise RuntimeError(
                "configure_forcings() must be called before process_forcings()."
            )

        config_path = self.extract_forcings_path / CONFIG_FILENAME
        config = read_config(config_path)

        flag_names = ForcingConfigRegistry.resolve_process_targets(config).keys()
        valid_kwargs = {f"process_{name}" for name in flag_names}
        unrecognized = sorted(set(kwargs) - valid_kwargs)
        if unrecognized:
            raise TypeError(
                f"process_forcings() got unrecognized keyword argument(s): {unrecognized}. "
                f"Valid arguments are: {sorted(valid_kwargs)}."
            )
        flags = {name: kwargs.get(f"process_{name}", True) for name in flag_names}

        run_workflow(config_path=config_path, **flags)

        print(f"Case is ready to be built: {self.caseroot}")

    @property
    def name(self) -> str:
        """The case name: the last part of `caseroot`."""
        return self.caseroot.name

    @property
    def expt(self) -> rmom6.experiment:
        """A regional_mom6 ``experiment`` for this case's grids and directories.

        Before `configure_forcings`, it uses placeholder dates (1850-1851),
        all four boundaries and the M2 tide.
        """
        if not hasattr(self, "date_range"):
            print("Date not found so using a dummy date of 1850-1851")
            date_range = ("1850-01-01 00:00:00", "1851-01-01 00:00:00")  # Dummy times
        else:
            date_range = tuple(
                ts.strftime("%Y-%m-%d %H:%M:%S") for ts in self.date_range
            )
        if not hasattr(self, "boundaries"):
            print("Boundaries not found so using default")
            self.boundaries = ["north", "south", "east", "west"]
        if not hasattr(self, "tidal_constituents"):
            print("tidal_constituents not found so using only M2")
            self.tidal_constituents = ["M2"]

        # hgrid_type/vgrid_type take mom6_forge Grid/VGrid objects directly
        # now -- "from_file" + a separate hgrid_path/vgrid_path kwarg no
        # longer exists, and hgrid/vgrid are read-only properties derived
        # from them (no more assigning after construction).
        expt = rmom6.experiment(
            date_range=date_range,
            resolution=None,
            number_vertical_layers=None,
            layer_thickness_ratio=None,
            depth=self.ocn_topo.max_depth,
            mom_run_dir=self._cime_case.get_value("RUNDIR"),
            mom_input_dir=self.inputdir / "ocn",
            hgrid_type=self.ocn_grid,
            vgrid_type=self.ocn_vgrid,
            minimum_depth=self.ocn_topo.min_depth,
            tidal_constituents=self.tidal_constituents,
            expt_name=self.caseroot.name,
            boundaries=self.boundaries,
        )
        return expt

    def _configure_case(self, atm_grid_name, rof_grid_name, ntasks_ocn_specified=False):
        """Using visualCaseGen's case configuration pipeline, set the variables for the case based
        on the provided arguments. This includes setting the compset, grid, and launch variables.
        """

        # 1. Compset
        if self.compset_alias is not None:
            self._configure_standard_compset(self.compset_alias)
        else:
            self._configure_custom_compset(self.compset_lname)

        # 2. Grid
        self._configure_custom_grid(atm_grid_name, rof_grid_name)

        # 3. Launch
        self._configure_launch(ntasks_ocn_specified=ntasks_ocn_specified)

    def _configure_standard_compset(self, compset_alias: str):
        """Configure the case for a standard component set."""

        assert Stage.active().title == "1. Component Set"
        cvars["COMPSET_MODE"].value = "Standard"

        assert Stage.active().title == "Support Level"
        cvars["SUPPORT_LEVEL"].value = "All"

        # Apply filters
        for comp_class in self.cime.comp_classes:
            cvars[f"COMP_{comp_class}_FILTER"].value = "any"

        ## Pick a standard compset by alias
        cvars["COMPSET_ALIAS"].value = compset_alias

    def _configure_custom_compset(self, compset_lname: str):
        """Configure the case for a custom component set by setting individual component variables,
        which occurs in 4 stages:
          1. Time Period
          2. Models (e.g. cam, cice, mom6, etc.)
          3. Model Physics (e.g. CAM60, MOM6, etc.)
          4. Physics Options (i.e., modifiers for the physics, e.g. %JRA, %MARBL-BIO, etc.)
        """

        assert Stage.first().enabled
        cvars["COMPSET_MODE"].value = "Custom"

        # Stage: Time Period
        assert Stage.active().title.startswith("Time Period")
        inittime = compset_lname.split("_")[0]
        cvars["INITTIME"].value = inittime

        # Generate a mapping from physics to models, e.g., "CAM60" -> "cam"
        phys_to_model = {}
        for model, phys_list in self.cime.comp_phys.items():
            for phys in phys_list:
                phys_to_model[phys] = model

        # Split the compset_lname into components
        components = self.cime.get_components_from_compset_lname(compset_lname)

        # Stage: Components (i.e., models, e.g., cam, cice, mom6, etc.)
        assert Stage.active().title.startswith("Components")
        for comp_class, phys in components.items():
            phys = phys.split("%")[0]  # Get the physics part
            if phys not in phys_to_model:
                raise ValueError(f"Model physics {phys} not found.")
            model = phys_to_model[phys]
            cvars[f"COMP_{comp_class}"].value = model

        # Stage: Model Physics (e.g, CAM60, MOM6, etc.)
        if Stage.active().title.startswith("Component Physics"):
            for comp_class, phys in components.items():
                phys = phys.split("%")[0]  # Get the physics part
                cvars[f"COMP_{comp_class}_PHYS"].value = phys
        else:
            # Physics and/or Options stages may be auto-completed if each chosen model has
            # exactly one physics and modifier option (though, this is unlikely).
            assert Stage.active().title.startswith(
                "Component Options"
            ) or Stage.active().title.startswith("2. Grid")

        # Stage: Component Physics Options (i.e., modifiers for the physics, e.g. %JRA, %MARBL-BIO, etc.)
        if Stage.active().title.startswith("Component Options"):
            for comp_class, phys in components.items():
                opt = "%".join(phys.split("%")[1:]) if "%" in phys else None
                if opt is not None:
                    cvars[f"COMP_{comp_class}_OPTION"].value = opt
                else:
                    cvars[f"COMP_{comp_class}_OPTION"].value = "(none)"

        # Confirm successful configuration of custom component set
        assert Stage.active().title == "2. Grid"

        # VCG's Z3 solver cannot handle multi-select option values (e.g., "REGIONAL%MARBL-BIO")
        # as assignment assertions, so only the first modifier was set above. Directly assign
        # the full correct COMPSET_LNAME now that the options stage is complete and its
        # options assertions have been cleared.
        cvars["COMPSET_LNAME"].value = compset_lname

    def _configure_custom_grid(self, atm_grid_name, rof_grid_name):
        """Assign the custom grid variables for the case."""

        # 2. Grid
        assert Stage.active().title == "2. Grid"
        cvars["GRID_MODE"].value = "Custom"

        assert Stage.active().title == "Custom Grid"
        cvars["CUSTOM_GRID_PATH"].value = self.inputdir.as_posix()

        self._configure_custom_atmosphere_grid(atm_grid_name)
        self._configure_custom_ocean_grid()
        self._configure_custom_runoff_grid(rof_grid_name)
        self._configure_custom_wave_grid()

    def _configure_custom_atmosphere_grid(self, atm_grid_name):
        """Configure the atmosphere grid for the case. To be called by _configure_custom_grid()"""

        # Check if we are in the Atmosphere Grid stage. If so, that means there are multiple (or no) options for
        # the atm grid name. In that case, we need to check if the atm_grid_name is provided and valid.
        # If not, raise an error. If specified, then we can just set the atm grid name to the provided value.
        if Stage.active().title == "Atmosphere Grid":
            if not atm_grid_name:
                atm_grid_options = cvars["CUSTOM_ATM_GRID"].valid_options
                raise ValueError(
                    f"Atmosphere grid name (atm_grid_name) must be provided.\n  Valid options are: {atm_grid_options}"
                )
            cvars["CUSTOM_ATM_GRID"].value = atm_grid_name

        # If we are not in the Atmosphere Grid stage, that means atmosphere grid name is already set to the only
        # valid option available. In that case, check if the provided atm_grid_name is same as the valid option.
        elif atm_grid_name is not None:
            valid_atm_grid_name = cvars["CUSTOM_ATM_GRID"].value
            if atm_grid_name != valid_atm_grid_name:
                raise ValueError(
                    f"Based on the compset, the valid atmosphere grid name is {valid_atm_grid_name}, but got {atm_grid_name}."
                )

    def _configure_custom_ocean_grid(self):
        """Configure the ocean grid for the case. To be called by _configure_custom_grid()"""

        assert Stage.active().title == "Ocean Grid Mode"
        cvars["OCN_GRID_MODE"].value = "Create New"

        assert Stage.active().title == "Custom Ocean Grid"
        cvars["OCN_GRID_EXTENT"].value = "Regional"
        cvars["OCN_CYCLIC_X"].value = "False"
        cvars["OCN_NX"].value = self.ocn_grid.nx
        cvars["OCN_NY"].value = self.ocn_grid.ny
        cvars["OCN_LENX"].value = (
            self.ocn_grid.tlon.max().item() - self.ocn_grid.tlon.min().item()
        )
        cvars["OCN_LENY"].value = (
            self.ocn_grid.tlat.max().item() - self.ocn_grid.tlat.min().item()
        )
        cvars["CUSTOM_OCN_GRID_NAME"].value = self.ocn_grid.name
        cvars["MB_ATTEMPT_ID"].value = str(uuid.uuid1())[:6]
        cvars["MOM6_BATHY_STATUS"].value = "Complete"
        if Stage.active().title == "Custom Ocean Grid":
            Stage.active().proceed()

        assert Stage.active().title == "New Ocean Grid Initial Conditions"
        cvars["OCN_IC_MODE"].value = "From File"

        assert Stage.active().title == "Initial Conditions from File"
        cvars["TEMP_SALT_Z_INIT_FILE"].value = "TBD"
        cvars["IC_PTEMP_NAME"].value = "TBD"
        cvars["IC_SALT_NAME"].value = "TBD"

    def _configure_custom_runoff_grid(self, rof_grid_name):
        """Configure the runoff grid for the case. To be called by _configure_custom_grid()"""

        # Check if we are in the Runoff Grid stage. If so, that means there are multiple (or no) options for
        # the rof grid name. In that case, we need to check if the rof_grid_name is provided and valid.
        # If not, raise an error. If specified, then we can just set the rof grid name to the provided value.
        if Stage.active().title == "Runoff Grid":
            if rof_grid_name is None:
                rof_grid_options = cvars["CUSTOM_ROF_GRID"].valid_options
                raise ValueError(
                    f"Runoff grid name (rof_grid_name) must be provided.\n  Valid options are: {rof_grid_options}"
                )
            cvars["CUSTOM_ROF_GRID"].value = rof_grid_name
        elif rof_grid_name is not None:
            valid_rof_grid_name = cvars["CUSTOM_ROF_GRID"].value
            if rof_grid_name != valid_rof_grid_name:
                raise ValueError(
                    f"Based on the compset, the valid runoff grid name is {valid_rof_grid_name}, but got {rof_grid_name}."
                )
        if Stage.active().title == "Runoff to Ocean Mapping":
            cvars["ROF_OCN_MAPPING_STATUS"].value = (
                "skip"  # to be generated later in process_forcings
            )

    def _configure_custom_wave_grid(self):
        """Configure the wave grid for the case. To be called by _configure_custom_grid().

        Only reached for an active wave model (WW3); for stub waves (SWAV) the Wave Grid
        stages are auto-skipped (irrelevant), this method is a no-op.
        """
        if Stage.active().title == "Wave Grid Mode":
            cvars["WAV_GRID_MODE"].value = "Custom Ocean Grid"
            # The WW3 grid-preprocessor input files are generated separately in
            # _create_grid_input_files() via ocn_topo.write_ww3_input(); mark the
            # input-file generation sub-stage complete so the flow proceeds to Launch.
            assert Stage.active().title == "Wave Input Files"
            cvars["WW3_INPUT_STATUS"].value = "Complete"

    def _max_tasks_per_node(self):
        """Return MAX_TASKS_PER_NODE for the target machine, or None if unavailable.

        Read from the machine XML config rather than from a CIME case object, because
        PECOUNT must be set before create_newcase runs, i.e. before self._cime_case
        exists.
        """
        from CIME.XML.machines import Machines
        from CIME.utils import CIMEError

        machs_file = self.cime._files.get_value("MACHINES_SPEC_FILE")
        try:
            machines_obj = Machines(machs_file, machine=self.machine)
        except CIMEError:
            print(
                f"WARNING: machine {self.machine} not found in the CESM machines XML "
                "file, so MAX_TASKS_PER_NODE could not be determined."
            )
            return None

        max_tasks_per_node = machines_obj.get_value("MAX_TASKS_PER_NODE")
        if max_tasks_per_node is None:
            print(f"WARNING: MAX_TASKS_PER_NODE is not set for machine {self.machine}.")
            return None
        return int(max_tasks_per_node)

    def _compute_pecount(self):
        """Compute the CIME pecount tier based on active ocean points and compset.

        Uses target pts/core ratios derived from tx2_3v3 benchmarks:
          - without MARBL: ~170 pts/core
          - with MARBL:    ~60  pts/core

        MOM6 is allocated whole nodes, so the active point count is converted to a
        node count using the machine's MAX_TASKS_PER_NODE, and that node count is
        mapped to a CIME --pecount keyword. Returns None when no tier should be
        requested (the domain fits in the default layout, or the node size is
        unknown), in which case CIME's default PE layout is left in place.
        """
        max_tasks_per_node = self._max_tasks_per_node()
        if max_tasks_per_node is None:
            return None
        pts_per_core = 60 if self.bgc_in_compset else 170
        ocean_pts = int(self.ocn_topo.tmask.sum())
        nodes_needed = math.ceil(ocean_pts / (pts_per_core * max_tasks_per_node))
        if nodes_needed < 1:
            return None
        elif nodes_needed == 1:
            return "S"
        elif nodes_needed <= 3:
            return "M"
        else:
            return "L"

    def _configure_launch(self, ntasks_ocn_specified=False):
        """Assign the launch variables for the case."""

        assert Stage.active().title == "3. Launch"
        cvars["CASEROOT"].value = self.caseroot.as_posix()
        cvars["MACHINE"].value = self.machine
        if self.project is not None:
            cvars["PROJECT"].value = self.project

        # Variables that are not included in a stage:
        cvars["NINST"].value = self.ninst
        if not ntasks_ocn_specified:
            pecount = self._compute_pecount()
            if pecount is not None:
                cvars["PECOUNT"].value = pecount

    def _write_state(self):
        """Write case creation parameters to _crocodash_state.json in caseroot."""
        case_state.write(
            self.caseroot,
            {
                # Derived / resolved fields that can't come from init args directly
                "inputdir": str(self.inputdir),
                "cesmroot": str(self.cesmroot),
                "supergrid_path": self.supergrid_path,
                "topo_path": self.topo_path,
                "vgrid_path": self.vgrid_path,
                "grid_name": self.ocn_grid.name,
                "session_id": cvars["MB_ATTEMPT_ID"].value,
                "compset_lname": self.compset_lname,
                "machine": self.machine,
                # Scalar init args captured at construction time
                **self._init_args,
            },
        )

    def _apply_final_xmlchanges(
        self, ntasks_ocn=None, job_queue=None, job_wallclock_time=None
    ):
        """Apply final XML changes after the case has been configured, and before the user
        configures the forcings."""

        xmlchange(
            "MOM6_MEMORY_MODE",
            "dynamic_symmetric",
            is_non_local=self.is_non_local,
        )

        if ntasks_ocn is not None:
            xmlchange("NTASKS_OCN", ntasks_ocn, is_non_local=self.is_non_local)
            # visualCaseGen has already run case.setup, which locked the PE
            # layout, and CIME won't build a case whose layout changed until
            # case.setup --reset runs.
            cmd = ["./case.setup", "--reset"]
            if self.is_non_local:
                cmd.append("--non-local")
            out = subprocess.run(cmd, cwd=self.caseroot, capture_output=True, text=True)
            if out.returncode != 0:
                raise RuntimeError(
                    f"{' '.join(cmd)} failed in {self.caseroot}:\n{out.stderr}"
                )
        # This will trigger for both the run and the archiver.
        if job_queue is not None:
            # xmlchange rejects a JOB_QUEUE the machine doesn't list, and a
            # machine with no batch system (e.g. ubuntu-latest) lists none.
            if self._cime_case.get_value("BATCH_SYSTEM") == "none":
                print(
                    f"WARNING: ignoring job_queue={job_queue!r}: machine "
                    f"{self.machine} has no batch system."
                )
            else:
                queues = self._cime_case.get_env("batch")._get_all_queue_names()
                if job_queue not in queues:
                    raise ValueError(
                        f"job_queue={job_queue!r} is not a queue on machine "
                        f"{self.machine}. Valid queues: {', '.join(queues) or 'none'}."
                    )
                xmlchange("JOB_QUEUE", job_queue, is_non_local=self.is_non_local)
        if job_wallclock_time is not None:
            xmlchange(
                "JOB_WALLCLOCK_TIME",
                job_wallclock_time,
                is_non_local=self.is_non_local,
            )

    def validate_case(self):
        """Print each forcing type whose output files aren't in ``inputdir/ocn`` yet.

        Call it after `configure_forcings`.
        """
        # Ensure configurations are done
        for name, configurator in self.fcr.active_configurators.items():
            if not configurator.validate_output_filepaths(self.inputdir / "ocn"):
                print(
                    f"{name} is not valid yet — process this forcing and generate "
                    f"the files using your case's extract_forcings module: "
                    f"{self.inputdir / 'extract_forcings'}"
                )
