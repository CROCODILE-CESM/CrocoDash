"""
recipe.py — Creating a Case directly from a YAML config dict or file.

Built on top of case.py, which handles the actual case creation through API calls,
This module adds the layer for creating a case from a yaml file, which is a convenient way to create a case without having to write a script.
The YAML file can be generated from an existing case using the case_to_yaml function, which reads the case's state files and reconstructs a config dict suitable for passing to create_case_from_yaml.

"""

import inspect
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
from CrocoDash.raw_data_access.base import (
    CICEForcingProduct,
    MOM6ForcingProduct,
    WW3ForcingProduct,
)
from CrocoDash.raw_data_access.registry import ProductRegistry
from CrocoDash.grid import Grid
from CrocoDash.topo import Topo
from CrocoDash.vgrid import VGrid
from CrocoDash.logging import setup_logger

logger = setup_logger(__name__)

_TOPO_SOURCE_TYPES = {"flat", "dataset", "from_file"}
_VGRID_TYPES = {"uniform", "hyperbolic", "from_file"}

# A recipe holds this in place of a value the user hasn't given yet.
FILL_IN = "FILL IN WHEN READY"

# The product arguments, and the kind of product each takes.
_PRODUCT_TYPES = {
    "product_name": MOM6ForcingProduct,
    "cice_product_name": CICEForcingProduct,
    "ww3_obc_product_name": WW3ForcingProduct,
}

# Configurator arguments that configure_forcings fills in, not the user.
_NOT_USER_ARGS = {"self", "compset", "start_date", "end_date", "function_args"}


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
    """Read a YAML case config file, validate its structure, and return the config dict."""
    with open(path) as f:
        config = yaml.safe_load(f)
    todo = unfilled(config)
    if todo:
        raise ValueError(f"Fill in {', '.join(todo)} in {path} first.")
    validate_config_structure(config)
    return config


def forcing_args(compset):
    """The forcings section's arguments for a compset long name, as
    {name: {"required", "default", "comment"}}, plus "choices" (product names)
    for the product arguments. A product's access methods, which its function
    argument takes, are `ProductRegistry.list_access_methods`.

    configure_forcings' own arguments come first, then those of each forcing
    configurator the compset requires or allows. An optional configurator's
    arguments are never required: it is active only when they are given.
    """
    ProductRegistry.load()
    args = {}
    sources = [(Case.configure_forcings, True, {})] + [
        (cfg.__init__, cfg.is_required(compset), cfg.input_params)
        for cfg in ForcingConfigRegistry.registered_types
        if cfg.is_required(compset) or cfg.validate_compset_compatibility(compset)
    ]
    for func, required, input_params in sources:
        comments = {p.name: p.comment for p in input_params}
        for name, p in inspect.signature(func).parameters.items():
            if (
                name in args
                or name in _NOT_USER_ARGS
                or name.startswith("case_")
                or p.kind is p.VAR_KEYWORD
            ):
                continue
            args[name] = {
                "required": required and p.default is p.empty,
                "default": None if p.default is p.empty else p.default,
                "comment": comments.get(name),
            }
    for name, product_type in _PRODUCT_TYPES.items():
        if name in args:
            args[name]["choices"] = [
                product
                for product in ProductRegistry.list_products()
                if ProductRegistry.product_is_of_type(product, product_type)
            ]
    return args


def validate_config_structure(config):
    """Fast pre-flight structural checks on a config dict before any expensive work."""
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
    """Build a Grid from a config dict. Uses supergrid_path for file-based grids."""
    if "supergrid_path" in grid_cfg:
        grid = Grid.from_supergrid(grid_cfg["supergrid_path"])
        if grid_cfg.get("name"):
            grid.name = grid_cfg["name"]
        return grid
    return Grid(**grid_cfg)


def build_topo(topo_cfg, grid):
    """Build a Topo from a config dict. Dispatches on topo.source.type."""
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
    """Build a VGrid from a config dict. If depth is omitted, uses topo.max_depth."""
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
    """
    Run the full case creation workflow from a config dict.

    Builds Grid, Topo, and VGrid objects, creates the CESM case, then calls
    configure_forcings and process_forcings. A forcings section is required.
    Returns the Case.

    Parameters
    ----------
    configure_only : bool
        If True, skip process_forcings. Useful when you only need the case
        configured (e.g. to diff against a reference case) without running
        the expensive forcing extraction step.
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
    """Convert a config.json forcing_config dict into configure_forcings kwargs."""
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
    """
    Reconstruct a YAML config dict from an existing case's state files.

    Reads _crocodash_state.json (written by Case.__init__) and, if present,
    extract_forcings/config.json (written by Case.configure_forcings).
    Returns a dict suitable for passing to create_case_from_yaml or writing
    to a YAML file with yaml.dump().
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
