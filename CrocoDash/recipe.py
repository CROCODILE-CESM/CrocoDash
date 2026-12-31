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
from mom6_forge.yaml_schema import (
    GRID_YAML_SOURCES,
    TOPO_YAML_SOURCES,
    VGRID_YAML_TYPES,
    grid_from_yaml,
    topo_from_yaml,
    vgrid_from_yaml,
)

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


# A recipe holds this in place of a value the user hasn't given yet.
FILL_IN = "FILL IN WHEN READY"

# The product arguments, and the kind of product each takes.
PRODUCT_TYPES = {
    "product_name": MOM6ForcingProduct,
    "cice_product_name": CICEForcingProduct,
    "ww3_obc_product_name": WW3ForcingProduct,
}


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


def forcing_arg(param, required, comment=None):
    """forcing_args' entry for a signature parameter."""
    empty = param.default is param.empty
    return {
        "required": required and empty,
        "default": None if empty else param.default,
        "comment": comment,
        "choices": None,
    }


def forcing_args(compset):
    """The forcings section's arguments for a compset long name, as
    {name: {"required", "default", "comment", "choices"}}. choices lists the
    products of the right kind for a product argument, and is None for the
    rest; a product's access methods, which its function argument takes, are
    `ProductRegistry.list_access_methods`.

    configure_forcings' own arguments come first, then those of each forcing
    configurator the compset requires or allows. An optional configurator's
    arguments are never required: it is active only when they are given.
    """
    ProductRegistry.load()
    args = {
        name: forcing_arg(p, True)
        for name, p in inspect.signature(Case.configure_forcings).parameters.items()
        if name != "self" and p.kind is not p.VAR_KEYWORD
    }
    for cfg in ForcingConfigRegistry.registered_types:
        required = cfg.is_required(compset)
        if not (required or cfg.validate_compset_compatibility(compset)):
            continue
        params = inspect.signature(cfg.__init__).parameters
        comments = {p.name: p.comment for p in cfg.input_params}
        for name in ForcingConfigRegistry.get_user_args(cfg, optional=True):
            arg = args.setdefault(name, forcing_arg(params[name], required))
            arg["comment"] = arg["comment"] or comments.get(name)
    for name, product_type in PRODUCT_TYPES.items():
        if name in args:
            args[name]["choices"] = [
                product
                for product in ProductRegistry.list_products()
                if ProductRegistry.product_is_of_type(product, product_type)
            ]
            # The registry stores names in lower case (GLORYS -> glorys).
            if isinstance(args[name]["default"], str):
                args[name]["default"] = args[name]["default"].lower()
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

    for section, key, allowed in (
        ("grid", "source", GRID_YAML_SOURCES),
        ("topo", "source", TOPO_YAML_SOURCES),
        ("vgrid", "type", VGRID_YAML_TYPES),
    ):
        if upgrade_section(section, config[section])[key] not in allowed:
            raise ValueError(f"{section}.{key} must be one of {list(allowed)}")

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


def upgrade_section(section, cfg):
    """A grid, topo or vgrid section in mom6_forge's yaml_schema format, with
    the older recipe format (``supergrid_path``, ``topo.source.type``, vgrid
    ``from_file``) rewritten into it."""
    cfg = dict(cfg or {})
    if section == "grid":
        if "supergrid_path" in cfg:
            cfg["source"] = "from_supergrid_file"
            cfg["file_path"] = cfg.pop("supergrid_path")
        cfg.setdefault("source", "box")
    elif section == "topo":
        source = cfg.get("source", "flat")
        if isinstance(source, dict):
            source = dict(source)
            kind = source.pop("type", "flat")
            if kind == "flat":
                source = {"source": "flat", "D": source["depth"]}
            elif kind == "dataset":
                source = {"source": "from_dataset", **source}
            elif kind == "from_file":
                source = {
                    "source": "depth_via_topog_file",
                    "file_path": source["topo_file_path"],
                }
            else:
                source = {"source": kind}
            cfg.update(source)
        else:
            cfg["source"] = source
    elif section == "vgrid":
        cfg.setdefault("type", "uniform")
        if cfg["type"] == "from_file":
            cfg["type"] = "from_vgrid_file"
            cfg["file_path"] = cfg.pop("filename")
    return cfg


def build_grid(grid_cfg):
    """Build the horizontal grid from a config's ``grid`` section: ``source``
    (default ``box``) names a `mom6_forge.yaml_schema.GRID_YAML_SOURCES` entry,
    the other keys are its arguments."""
    return grid_from_yaml(upgrade_section("grid", grid_cfg))


def build_topo(topo_cfg, grid):
    """Build the topography from a config's ``topo`` section: ``min_depth``,
    and ``source`` (default ``flat``) naming a
    `mom6_forge.yaml_schema.TOPO_YAML_SOURCES` entry, whose arguments are the
    other keys."""
    return topo_from_yaml(upgrade_section("topo", topo_cfg), grid)


def build_vgrid(vgrid_cfg, topo):
    """Build the vertical grid from a config's ``vgrid`` section: ``type``
    (default ``uniform``) names a `mom6_forge.yaml_schema.VGRID_YAML_TYPES`
    entry, the other keys are its arguments. For ``uniform`` and
    ``hyperbolic``, ``depth`` defaults to the topography's maximum depth."""
    cfg = upgrade_section("vgrid", vgrid_cfg)
    if cfg["type"] in ("uniform", "hyperbolic") and not cfg.get("depth"):
        cfg["depth"] = topo.max_depth
    return vgrid_from_yaml(cfg)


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
