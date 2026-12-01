"""Create a case from a YAML config, and write a config from an existing case.

A config has five sections: ``grid``, ``topo`` and ``vgrid`` describe the
domain, ``case`` holds `CrocoDash.case.Case` arguments and ``forcings`` holds
`CrocoDash.case.Case.configure_forcings` arguments. The ``crocodash create``
and ``crocodash dump`` commands are built on `create_case_from_yaml` and
`case_to_yaml`.
"""

from datetime import datetime
from pathlib import Path

import xarray as xr
import yaml

from CrocoDash.case import Case
from CrocoDash import case_state
from CrocoDash.forcing.base import (
    CONFIG_FILENAME,
    ForcingConfigRegistry,
    iter_configurator_entries,
    read_config,
)
from CrocoDash.raw_data_access.registry import ProductRegistry
from CrocoDash.grid import Grid
from CrocoDash.topo import Topo
from CrocoDash.vgrid import VGrid
from CrocoDash.logging import setup_logger

logger = setup_logger(__name__)

_TOPO_SOURCE_TYPES = {"flat", "dataset", "from_file"}
_VGRID_TYPES = {"uniform", "hyperbolic", "from_file"}


def load_config(path):
    """Read a YAML case config and check its structure.

    Parameters
    ----------
    path : str or Path
        The YAML file.

    Returns
    -------
    dict
        The config, ready for `create_case_from_yaml`.

    Raises
    ------
    ValueError
        If a required section or key is missing or invalid; see
        `validate_config_structure`.
    """
    with open(path) as f:
        config = yaml.safe_load(f)
    validate_config_structure(config)
    return config


def validate_config_structure(config):
    """Check a config's structure before any expensive work.

    Checks that the ``grid``, ``topo``, ``vgrid``, ``case`` and ``forcings``
    sections exist; ``case`` has ``cesmroot``, ``caseroot``, ``inputdir``,
    ``compset`` and ``machine``; ``topo.source.type`` and ``vgrid.type`` are
    known; ``forcings.date_range`` has two dates; ``forcings.boundaries`` are
    compass directions; and tidal constituents come with both TPXO files. It
    doesn't check the values themselves: `CrocoDash.case.Case` does that.

    Parameters
    ----------
    config : dict
        The config, as `load_config` or `case_to_yaml` returns it.

    Raises
    ------
    ValueError
        At the first check that fails, naming the missing or invalid key.
    """
    required_top = {"grid", "topo", "vgrid", "case", "forcings"}
    missing = required_top - set(config.keys())
    if missing:
        raise ValueError(f"Config missing required top-level sections: {missing}")

    case_cfg = config["case"]
    for key in ("cesmroot", "caseroot", "inputdir", "compset", "machine"):
        if key not in case_cfg:
            raise ValueError(f"case.{key} is required")

    topo_cfg = config.get("topo", {})
    source_cfg = topo_cfg.get("source", {})
    if "source" in topo_cfg and source_cfg.get("type") not in _TOPO_SOURCE_TYPES:
        raise ValueError(f"topo.source.type must be one of {_TOPO_SOURCE_TYPES}")

    vgrid_cfg = config.get("vgrid", {})
    vgrid_type = vgrid_cfg.get("type")
    if vgrid_type is not None and vgrid_type not in _VGRID_TYPES:
        raise ValueError(f"vgrid.type must be one of {_VGRID_TYPES}")

    forcings_cfg = config["forcings"]
    if "date_range" not in forcings_cfg:
        raise ValueError("forcings.date_range is required")
    dr = forcings_cfg["date_range"]
    if not (isinstance(dr, list) and len(dr) == 2):
        raise ValueError("forcings.date_range must be a list of exactly 2 date strings")
    if "boundaries" in forcings_cfg:
        valid_boundaries = {"north", "south", "east", "west"}
        bad = set(forcings_cfg["boundaries"]) - valid_boundaries
        if bad:
            raise ValueError(f"Invalid boundary values: {bad}")
    if "tidal_constituents" in forcings_cfg:
        for tide_key in ("tpxo_elevation_filepath", "tpxo_velocity_filepath"):
            if tide_key not in forcings_cfg:
                raise ValueError(
                    f"forcings.{tide_key} is required when tidal_constituents is set"
                )


def build_grid(grid_cfg):
    """Build the horizontal grid from a config's ``grid`` section.

    Parameters
    ----------
    grid_cfg : dict
        With ``supergrid_path``, the grid is read from that MOM6 supergrid
        file, and an optional ``name`` replaces its name. Otherwise the keys
        are passed to `CrocoDash.grid.Grid`, e.g. ``lenx``, ``leny``,
        ``resolution``, ``xstart``, ``ystart`` and ``name``.

    Returns
    -------
    Grid
        The horizontal grid.
    """
    if "supergrid_path" in grid_cfg:
        grid = Grid.from_supergrid(grid_cfg["supergrid_path"])
        if grid_cfg.get("name"):
            grid.name = grid_cfg["name"]
        return grid
    return Grid(**grid_cfg)


def build_topo(topo_cfg, grid):
    """Build the topography from a config's ``topo`` section.

    Parameters
    ----------
    topo_cfg : dict
        ``min_depth`` and a ``source`` whose ``type`` is ``"flat"`` (the
        default; takes ``depth``), ``"dataset"`` (the other keys go to
        `CrocoDash.topo.Topo.set_from_dataset`) or ``"from_file"`` (takes
        ``topo_file_path``).
    grid : Grid
        The horizontal grid, from `build_grid`.

    Returns
    -------
    Topo
        The topography.

    Raises
    ------
    ValueError
        If ``source.type`` is unknown.
    """
    min_depth = topo_cfg["min_depth"]
    source = topo_cfg.get("source", {})
    source_type = source.get("type", "flat")

    if source_type == "from_file":
        return Topo.from_topo_file(grid, source["topo_file_path"], min_depth=min_depth)

    topo = Topo(grid, min_depth)

    if source_type == "flat":
        topo.set_flat(source["depth"])
    elif source_type == "dataset":
        topo.set_from_dataset(**{k: v for k, v in source.items() if k != "type"})
    else:
        raise ValueError(f"Unknown topo.source.type: '{source_type}'")

    return topo


def build_vgrid(vgrid_cfg, topo):
    """Build the vertical grid from a config's ``vgrid`` section.

    Parameters
    ----------
    vgrid_cfg : dict
        ``type`` is ``"uniform"`` (the default) or ``"hyperbolic"``, with the
        arguments of `CrocoDash.vgrid.VGrid.uniform` or
        `CrocoDash.vgrid.VGrid.hyperbolic` (e.g. ``nk``, ``ratio``); a missing
        ``depth`` defaults to the topography's maximum depth. ``"from_file"``
        passes the other keys (e.g. ``filename``) to
        `CrocoDash.vgrid.VGrid.from_file`.
    topo : Topo
        The topography, from `build_topo`.

    Returns
    -------
    VGrid
        The vertical grid.

    Raises
    ------
    ValueError
        If ``type`` is unknown.
    """
    vgrid_type = vgrid_cfg.get("type", "uniform")

    if vgrid_type == "from_file":
        return VGrid.from_file(**{k: v for k, v in vgrid_cfg.items() if k != "type"})

    depth = vgrid_cfg.get("depth") or topo.max_depth
    kwargs = {k: v for k, v in vgrid_cfg.items() if k not in ("type", "depth")}
    kwargs["depth"] = depth

    if vgrid_type == "uniform":
        return VGrid.uniform(**kwargs)
    elif vgrid_type == "hyperbolic":
        return VGrid.hyperbolic(**kwargs)
    else:
        raise ValueError(f"Unknown vgrid.type: '{vgrid_type}'")


def create_case_from_yaml(config, override=False, configure_only=False):
    """Create a case from a config: all three steps of `CrocoDash.case.Case`.

    Builds the grid, topography and vertical grid, creates the case, calls
    ``configure_forcings`` with the ``forcings`` section and, unless
    `configure_only`, ``process_forcings``.

    Parameters
    ----------
    config : dict
        The config, as `load_config` or `case_to_yaml` returns it (not a file
        path). It needs a ``forcings`` section.
    override : bool, default False
        Passed to `CrocoDash.case.Case`: if True, delete an existing caseroot,
        inputdir and run directory first, generated forcing included.
    configure_only : bool, default False
        If True, skip ``process_forcings``, e.g. to inspect or compare the
        case's settings without fetching forcing data.

    Returns
    -------
    CrocoDash.case.Case
        The new case.

    Raises
    ------
    ValueError
        If the config has no ``forcings`` section (checked after the case is
        created), or as `CrocoDash.case.Case` and its methods raise.

    See Also
    --------
    load_config : Read the config from a YAML file.
    case_to_yaml : Write the config of an existing case.

    Examples
    --------
    >>> from CrocoDash.recipe import load_config, create_case_from_yaml
    >>> config = load_config("case.yaml")
    >>> case = create_case_from_yaml(config)

    A minimal ``case.yaml``::

        grid: {lenx: 10.0, leny: 10.0, resolution: 1.0,
               xstart: -60.0, ystart: 30.0, name: demo}
        topo: {min_depth: 10.0, source: {type: flat, depth: 1000.0}}
        vgrid: {type: uniform, nk: 10}
        case:
          cesmroot: /path/to/cesm
          caseroot: /path/to/cases/demo
          inputdir: /path/to/inputs/demo
          compset: 1850_DATM%NYF_SLND_SICE_MOM6%REGIONAL_SROF_SGLC_SWAV
          atm_grid_name: T62
          machine: derecho
          project: ABCD0001
        forcings:
          date_range: ["2020-01-01 00:00:00", "2020-01-09 00:00:00"]
          product_name: reference_ocean
          function_name: get_reference_ocean_data
    """
    grid = build_grid(config["grid"])
    topo = build_topo(config["topo"], grid)
    vgrid = build_vgrid(config["vgrid"], topo)

    case = Case(
        ocn_grid=grid,
        ocn_topo=topo,
        ocn_vgrid=vgrid,
        override=override,
        **config["case"],
    )

    if "forcings" not in config:
        raise ValueError(
            "Cannot recreate a case without a forcings configuration. "
            "The original case must have configure_forcings() called before sharing."
        )
    case.configure_forcings(**config["forcings"])
    if not configure_only:
        case.process_forcings()

    return case


def generate_configure_forcing_args(forcing_config, remove_configs=None):
    """Turn a case's ``config.json`` back into ``configure_forcings`` arguments.

    Parameters
    ----------
    forcing_config : dict
        The contents of ``inputdir/extract_forcings/config.json``.
    remove_configs : list of str, optional
        Forcing types (configurator names, e.g. ``"tides"``) to leave out.

    Returns
    -------
    dict
        Keyword arguments for `CrocoDash.case.Case.configure_forcings`:
        ``date_range``, ``boundaries``, ``product_name``, ``function_name``,
        ``function_overrides`` for arguments that differ from the access
        method's defaults, and every argument each other forcing type stored
        (except the ``case_*`` ones, which come from the new case).

    Raises
    ------
    ValueError
        If a forcing type's entry lacks a required argument.
    CrocoDash.forcing.base.ReconfigureRequired
        If ``config.json`` names a forcing type this CrocoDash doesn't know.
    """
    if remove_configs is None:
        remove_configs = []
    logger.info("Setup configuration arguments...")

    start_str = forcing_config["conditions"]["inputs"]["start_date"]
    end_str = forcing_config["conditions"]["inputs"]["end_date"]
    date_format = forcing_config["conditions"]["outputs"]["date_format"]
    start_dt = datetime.strptime(start_str, date_format)
    end_dt = datetime.strptime(end_str, date_format)

    date_range = [
        start_dt.strftime("%Y-%m-%d %H:%M:%S"),
        end_dt.strftime("%Y-%m-%d %H:%M:%S"),
    ]

    product_name = forcing_config["conditions"]["inputs"]["product_name"]
    function_name = forcing_config["conditions"]["inputs"]["function_name"]
    configure_forcing_args = {
        "date_range": date_range,
        "boundaries": list(
            forcing_config["conditions"]["outputs"]["boundary_number_conversion"].keys()
        ),
        "product_name": product_name.upper(),
        "function_name": function_name,
    }
    # config.json keeps the access method's merged arguments; hand back only
    # the ones that differ from its defaults, as configure_forcings takes them.
    function_args = forcing_config["conditions"]["inputs"].get("function_args") or {}
    if function_args:
        ProductRegistry.load()
        defaults = ProductRegistry.get_function_default_args(
            product_name.lower(), function_name, serializable=True
        )
        overrides = {
            name: value
            for name, value in function_args.items()
            if name in defaults and value != defaults[name]
        }
        if overrides:
            configure_forcing_args["function_overrides"] = overrides
    for key, _ in iter_configurator_entries(forcing_config):
        if key == "conditions" or key in remove_configs:
            continue
        configurator_cls = ForcingConfigRegistry.get_configurator_from_name(key)
        # Round-trip every ctor arg, not just required ones -- an all-optional
        # configurator (e.g. CICE) would otherwise silently fall back to
        # defaults instead of reproducing the original case.
        all_args, required_args = ForcingConfigRegistry.get_ctor_signature(
            configurator_cls
        )
        stored_inputs = forcing_config[key].get("inputs", {})
        for arg in all_args:
            # case_* args are re-derived from the new Case, not round-tripped.
            if arg.startswith("case_") or arg in configure_forcing_args:
                continue
            if arg in stored_inputs:
                configure_forcing_args[arg] = stored_inputs[arg]
            elif arg in required_args:
                raise ValueError(
                    f"config.json's '{key}' block is missing required argument "
                    f"'{arg}' for configurator {configurator_cls.name}; the case "
                    "cannot be reproduced from it."
                )
    return configure_forcing_args


def case_to_yaml(caseroot):
    """Write the config of an existing case.

    Reads ``_crocodash_state.json`` (written by `CrocoDash.case.Case`) and,
    if present, ``inputdir/extract_forcings/config.json`` (written by
    ``configure_forcings``). The grid, topography and vertical grid point at
    the case's own input files.

    Parameters
    ----------
    caseroot : str or Path
        The case directory.

    Returns
    -------
    dict
        A config for `create_case_from_yaml`, or for ``yaml.dump``. It has a
        ``forcings`` section only if the case's forcings were configured.

    Raises
    ------
    FileNotFoundError
        If the caseroot has no ``_crocodash_state.json``.
    ValueError
        If that file is from an incompatible CrocoDash version.
    """
    caseroot = Path(caseroot)
    state = case_state.read(caseroot)

    topo_ds = xr.open_dataset(state["topo_path"])
    min_depth = float(topo_ds.attrs.get("min_depth", 0.0))
    topo_ds.close()

    config = {
        "grid": {
            "supergrid_path": state["supergrid_path"],
            "name": state["grid_name"],
        },
        "topo": {
            "min_depth": min_depth,
            "source": {
                "type": "from_file",
                "topo_file_path": state["topo_path"],
            },
        },
        "vgrid": {
            "type": "from_file",
            "filename": state["vgrid_path"],
        },
        "case": {
            # Derived/resolved fields — require explicit mapping from state keys
            "cesmroot": state["cesmroot"],
            "caseroot": str(caseroot),
            "inputdir": state["inputdir"],
            "compset": state["compset_lname"],
            "machine": state["machine"],
            # Scalar init args stored verbatim by Case._init_args — pull dynamically
            # so new Case.__init__ params flow through without touching this function.
            **{k: v for k, v in state.items() if k not in case_state.DERIVED_KEYS},
        },
    }

    forcing_config_path = Path(state["inputdir"]) / "extract_forcings" / CONFIG_FILENAME
    if forcing_config_path.exists():
        forcing_config = read_config(forcing_config_path)
        config["forcings"] = generate_configure_forcing_args(forcing_config)

    return config
