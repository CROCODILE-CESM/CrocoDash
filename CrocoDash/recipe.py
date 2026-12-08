"""Create a case from a YAML config, and write a config from an existing case.

A config has five sections: ``grid``, ``topo`` and ``vgrid`` describe the
domain, ``case`` holds `CrocoDash.case.Case` arguments and ``forcings``
`CrocoDash.case.Case.configure_forcings` arguments. ``crocodash create``
and ``crocodash dump`` use this module.
"""

import inspect
import os
from datetime import datetime
from pathlib import Path

import xarray as xr
import yaml
from mom6_forge.yaml_schema import (
    GRID_YAML_SOURCES,
    REQUIRED,
    TOPO_YAML_SOURCES,
    VGRID_YAML_TYPES,
    grid_from_yaml,
    grid_sources,
    topo_from_yaml,
    topo_sources,
    vgrid_from_yaml,
    vgrid_types,
)

from CrocoDash.case import REGIONAL_COMPSETS, Case
from CrocoDash import case_state
from CrocoDash.forcing.base import (
    CONFIG_FILENAME,
    ForcingConfigRegistry,
    ParamSpec,
    iter_configurator_entries,
    read_config,
)
from CrocoDash.raw_data_access.registry import ProductRegistry
from CrocoDash.grid import Grid
from CrocoDash.topo import Topo
from CrocoDash.vgrid import VGrid
from CrocoDash.logging import setup_logger

logger = setup_logger(__name__)

_CASE_PATH_KEYS = ("cesmroot", "caseroot", "inputdir")
_REQUIRED_CASE_KEYS = _CASE_PATH_KEYS + ("compset", "machine")
# Case arguments a recipe doesn't hold: the other sections build the grids, and
# override is a `crocodash create` flag.
_CASE_NOT_IN_RECIPE = ("self", "ocn_grid", "ocn_topo", "ocn_vgrid", "override")

# The recipe builder writes this in place of values the user hasn't given yet.
FILL_IN = "FILL IN WHEN READY"


def unfilled(config, prefix=""):
    """Keys (``case.cesmroot``, ...) whose value still starts with `FILL_IN`."""
    if isinstance(config, dict):
        items = config.items()
    elif isinstance(config, list):
        items = enumerate(config)
    else:
        return [prefix] if str(config).startswith(FILL_IN) else []
    return [k for key, v in items for k in unfilled(v, f"{prefix}.{key}".lstrip("."))]


def load_config(path):
    """Read a YAML case config and check it with `validate_config_structure`.

    ``~`` in ``case.cesmroot``, ``case.caseroot`` and ``case.inputdir`` is
    expanded.
    """
    with open(path) as f:
        config = yaml.safe_load(f)
    todo = unfilled(config)
    if todo:
        raise ValueError(f"Fill in {', '.join(todo)} in {path} first.")
    validate_config_structure(config)
    for key in _CASE_PATH_KEYS:
        config["case"][key] = os.path.expanduser(str(config["case"][key]))
    return config


def validate_config_structure(config):
    """Check a config's sections and keys before any expensive work.

    Raises ValueError at the first problem. Values are checked later, by
    `CrocoDash.case.Case`.
    """
    required_top = {"grid", "topo", "vgrid", "case", "forcings"}
    missing = required_top - set(config.keys())
    if missing:
        raise ValueError(f"Config missing required top-level sections: {missing}")

    case_cfg = config["case"]
    for key in _REQUIRED_CASE_KEYS:
        if key not in case_cfg:
            raise ValueError(f"case.{key} is required")

    source = (config.get("grid") or {}).get("source")
    if source is not None and source not in GRID_YAML_SOURCES:
        raise ValueError(f"grid.source must be one of {list(GRID_YAML_SOURCES)}")

    source = (config.get("topo") or {}).get("source")
    if source is not None and source not in TOPO_YAML_SOURCES:
        raise ValueError(f"topo.source must be one of {list(TOPO_YAML_SOURCES)}")

    vgrid_type = (config.get("vgrid") or {}).get("type")
    if vgrid_type is not None and vgrid_type not in VGRID_YAML_TYPES:
        raise ValueError(f"vgrid.type must be one of {list(VGRID_YAML_TYPES)}")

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


def recipe_schema():
    """A recipe's grid, topo, vgrid and case sections, described for a
    front-end such as the recipe builder (`CrocoDash.server`).

    Each field maps to its default, or `REQUIRED`. In grid, topo and vgrid,
    the ``choose`` key (``source`` or ``type``) picks a mom6_forge method,
    whose fields ``options`` lists. ``choices`` holds the values a field may
    take. The forcings section depends on the compset: see `forcing_specs`.
    """
    vgrid = vgrid_types()
    for vtype in ("uniform", "hyperbolic"):
        vgrid[vtype]["depth"] = None  # build_vgrid takes the topography's
    case = {
        name: REQUIRED if name in _REQUIRED_CASE_KEYS else p.default
        for name, p in inspect.signature(Case.__init__).parameters.items()
        if name not in _CASE_NOT_IN_RECIPE
    }
    return {
        "grid": {
            "fields": {"name": REQUIRED},
            "choose": "source",
            "options": grid_sources(),
        },
        "topo": {
            "fields": {"min_depth": REQUIRED},
            "choose": "source",
            "options": topo_sources(),
        },
        "vgrid": {"fields": {}, "choose": "type", "options": vgrid},
        "case": {"fields": case, "choices": {"compset": list(REGIONAL_COMPSETS)}},
        "required": REQUIRED,
    }


def forcing_specs(compset, values=None):
    """The forcings section's arguments for compset (an alias or long name):
    `ForcingConfigRegistry.param_specs`, plus configure_forcings' own
    function_overrides.

    values ({name: value}) are the ones given so far: they replace the
    defaults and narrow the choices that depend on them, such as a product's
    access methods.
    """
    values = values or {}
    config = {
        cfg.name.lower(): {"inputs": values}
        for cfg in ForcingConfigRegistry.registered_types
    }
    specs = ForcingConfigRegistry.param_specs(
        REGIONAL_COMPSETS.get(compset, compset), config
    )
    specs.append(
        ParamSpec(
            "function_overrides",
            "conditions",
            required=False,
            default=values.get("function_overrides"),
            comment="Optional arguments of function_name to change, as {name: value}",
        )
    )
    return specs


def build_grid(grid_cfg):
    """Build the horizontal grid from a config's ``grid`` section.

    ``source`` names a `mom6_forge.yaml_schema.GRID_YAML_SOURCES` entry:
    ``box`` (the default) takes `CrocoDash.grid.Grid` arguments, the others
    (``from_center``, ``from_supergrid_file``, ...) that ``Grid`` class
    method's arguments.
    """
    cfg = dict(grid_cfg)
    cfg.setdefault("source", "box")
    return grid_from_yaml(cfg)


def build_topo(topo_cfg, grid):
    """Build the topography from a config's ``topo`` section.

    ``source`` names a `mom6_forge.yaml_schema.TOPO_YAML_SOURCES` entry
    (``flat``, ``from_dataset``, ``depth_via_topog_file``, ``spoon``,
    ``bowl``); the other keys besides ``min_depth`` are that ``Topo.set_*``
    method's arguments. It defaults to ``flat``.
    """
    cfg = dict(topo_cfg)
    cfg.setdefault("source", "flat")
    return topo_from_yaml(cfg, grid)


def build_vgrid(vgrid_cfg, topo):
    """Build the vertical grid from a config's ``vgrid`` section.

    ``type`` names a `mom6_forge.yaml_schema.VGRID_YAML_TYPES` entry
    (``uniform``, the default, ``hyperbolic`` or ``from_vgrid_file``); the
    other keys are that `CrocoDash.vgrid.VGrid` method's arguments. For
    ``uniform`` and ``hyperbolic``, ``depth`` defaults to the topography's
    maximum depth.
    """
    cfg = dict(vgrid_cfg)
    cfg.setdefault("type", "uniform")
    if cfg["type"] in ("uniform", "hyperbolic") and not cfg.get("depth"):
        cfg["depth"] = topo.max_depth
    return vgrid_from_yaml(cfg)


def create_case_from_yaml(config, override=False, configure_only=False):
    """Create a case, its grids and its forcing from a config dict.

    Runs ``configure_forcings`` and, unless `configure_only`,
    ``process_forcings``. The config format is in :ref:`cli-recipe`.

    Parameters
    ----------
    config : dict
        A config, e.g. from `load_config` (not a file path). Its
        ``forcings`` section is required, but checked only after the case
        is created.
    override : bool, default False
        As for `CrocoDash.case.Case`: delete an existing caseroot, inputdir
        and build/run directory first.

    Examples
    --------
    >>> config = load_config("case.yaml")
    >>> case = create_case_from_yaml(config)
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

    `remove_configs` names forcing types to leave out, e.g. ``["tides"]``.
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
        derived = {p.name for p in configurator_cls.input_params if p.derived}
        for arg in all_args:
            # case_* args are re-derived from the new Case, and derived ones
            # (dates, calendar) from the other args, not round-tripped.
            if (
                arg.startswith("case_")
                or arg in derived
                or arg in configure_forcing_args
            ):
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
    """Rebuild an existing case's config, for `create_case_from_yaml` or ``yaml.dump``.

    Reads ``_crocodash_state.json`` and, if forcings were configured,
    ``extract_forcings/config.json``; the grids point at the case's own files.
    """
    caseroot = Path(caseroot)
    state = case_state.read(caseroot)

    topo_ds = xr.open_dataset(state["topo_path"])
    min_depth = float(topo_ds.attrs.get("min_depth", 0.0))
    topo_ds.close()

    config = {
        "grid": {
            "name": state["grid_name"],
            "source": "from_supergrid_file",
            "file_path": state["supergrid_path"],
        },
        "topo": {
            "min_depth": min_depth,
            "source": "depth_via_topog_file",
            "file_path": state["topo_path"],
        },
        "vgrid": {
            "type": "from_vgrid_file",
            "file_path": state["vgrid_path"],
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
