"""Data for the recipe builder: every step, field, compset and forcing it offers.

`builder_data` returns one JSON-ready dict. The docs build writes it to a static
file and ``crocodash explore`` serves it at ``/api/data``; ``static/croc_generator.js``
renders it as a stepped form and writes the recipe ``CrocoDash.recipe`` reads.

Everything is read from the code (signatures, the forcing and product registries,
mom6_forge's YAML schema) or from CESM's XML, so a new option shows up without
editing the page. Fields are labelled with their argument names. The hand-written
parts are a few example values and the hints, which link to the how-to guides.
"""

import inspect
import json
import os
import xml.etree.ElementTree as ET
from pathlib import Path

from mom6_forge.yaml_schema import REQUIRED, grid_sources, topo_sources, vgrid_types

import CrocoDash.forcing  # noqa: F401  (registers every configurator)
from CrocoDash.case import Case
from CrocoDash.recipe import FILL_IN
from CrocoDash.forcing.base import ForcingConfigRegistry, InputParam
from CrocoDash.raw_data_access.base import (
    CICEForcingProduct,
    MOM6ForcingProduct,
    WW3ForcingProduct,
)
from CrocoDash.raw_data_access.registry import ProductRegistry

# -- Forcing configurators -----------------------------------------------------

# configure_forcings' own arguments, shared by several configurators.
COMMON = {
    name: p.default
    for name, p in inspect.signature(Case.configure_forcings).parameters.items()
    if name not in ("self", "kwargs")
}

# Arguments Case fills in itself, besides the ones named case_*.
FILLED_BY_CASE = {"compset", "function_args", "start_date", "end_date", "calendar"}

# WW3's validate_args needs these, though its signature defaults them to None.
REQUIRED_IN_PRACTICE = {"ww3_obc_product_name", "ww3_obc_function_name"}

# Which kind of product each product argument takes.
PRODUCT_ARGS = {
    "product_name": MOM6ForcingProduct,
    "cice_product_name": CICEForcingProduct,
    "ww3_obc_product_name": WW3ForcingProduct,
}
# The dict of access-function arguments that goes with each function_name.
OVERRIDE_ARGS = {
    "function_overrides": "function_name",
    "cice_function_args": "cice_function_name",
    "ww3_obc_function_overrides": "ww3_obc_function_name",
}


def configurators():
    return sorted(ForcingConfigRegistry.registered_types, key=lambda c: c.name.lower())


def arguments(cfg):
    """The arguments a user passes for this configurator: (name, required, default, comment)."""
    comments = {
        p.name: p.comment or ""
        for p in getattr(cfg, "input_params", [])
        if isinstance(p, InputParam)
    }
    out = []
    for p in list(inspect.signature(cfg.__init__).parameters.values())[1:]:
        if p.kind in (p.VAR_KEYWORD, p.VAR_POSITIONAL):
            continue
        if p.name.startswith("case_") or p.name in FILLED_BY_CASE:
            continue
        # A shared argument's default is configure_forcings', not the configurator's.
        default = COMMON.get(p.name, p.default)
        required = default is p.empty
        default = None if required else default
        out.append((p.name, required, default, comments.get(p.name, "")))
    return out


def own_arguments(cfg):
    return [a for a in arguments(cfg) if a[0] not in COMMON]


def required_args(cfg):
    return [a for a in own_arguments(cfg) if a[1] or a[0] in REQUIRED_IN_PRACTICE]


def status(cfg, lname):
    """``"required"``, ``"optional"`` or None (not available) for this compset."""
    if cfg.is_required(lname):
        return "required"
    if cfg.validate_compset_compatibility(lname):
        return "optional"
    return None


def switch(cfg):
    """What turns an optional configurator on."""
    needed = [a[0] for a in own_arguments(cfg) if a[1]]
    if not needed:
        return "on automatically"
    return "pass " + ", ".join(f"`{n}`" for n in needed)


def products_of(kind):
    ProductRegistry.load()
    return [
        (name, cls)
        for name, cls in sorted(ProductRegistry.products.items())
        if issubclass(cls, kind)
    ]


def access_methods(cls):
    for name, method in cls._access_methods.items():
        yield name, method._description or "", method._type or "", method._how_to_use


# -- CESM compsets -------------------------------------------------------------
# The builder composes a long name from component choices, like visualCaseGen does.
# Every choice is read from CESM except these short lists of regional components.

OCEAN = {"MOM6%REGIONAL": "MOM6", "MOM6%REGIONAL%MARBL-BIO": "MOM6 + MARBL"}
SEA_ICE = {"SICE": "None", "DICE%SSMI": "Data ice", "CICE": "CICE"}
WAVES = {"SWAV": "None", "WW3": "WW3"}
RUNOFF = {"SROF": "None", "DROF%GLOFAS": "GLOFAS"}

# CDEPS DATM options that only force a land model.
LAND_FORCING = {
    "QIA",
    "WISOQIA",
    "CRUJRA2024",
    "CRUJRA2024b",
    "CRUv7",
    "GSWP3v1",
    "NLDAS2",
    "1PT",
    "MOSARTTEST",
}


def cesm_xml(path, cesmroot=None):
    root = cesmroot or os.environ.get("CESMROOT")
    xml = Path(root) / path if root else None
    return ET.parse(xml).getroot() if xml and xml.exists() else None


def datm_options(cesmroot=None):
    """CDEPS's DATM compset options and their descriptions, minus land-only forcing."""
    root = cesm_xml("components/cdeps/datm/cime_config/config_component.xml", cesmroot)
    if root is None:
        return {}
    return {
        d.get("option"): " ".join((d.text or "").split())
        for d in root.find("description").iter("desc")
        if d.get("option") and d.get("option") not in LAND_FORCING
    }


def time_prefixes(cesmroot=None):
    """The time-period prefix CESM's ocean compsets use with each DATM option."""
    regional, other = {}, {}
    root = cesmroot or os.environ.get("CESMROOT")
    for xml in (
        Path(root).glob("components/*/cime_config/config_compsets.xml") if root else []
    ):
        for node in ET.parse(xml).getroot().iter("compset"):
            lname = (node.findtext("lname") or "").strip()
            parts = lname.split("_")
            datm = next((p[5:] for p in parts if p.startswith("DATM%")), None)
            if datm and any(p.startswith(("MOM6", "POP2", "BLOM")) for p in parts):
                (regional if "REGIONAL" in lname else other).setdefault(datm, parts[0])
    return other | regional


def regional_compsets(cesmroot=None):
    """(alias, long name) for every regional MOM6 compset CESM defines, or None."""
    root = cesm_xml("components/mom/cime_config/config_compsets.xml", cesmroot)
    if root is None:
        return None
    out = []
    for node in root.iter("compset"):
        alias, lname = node.findtext("alias"), node.findtext("lname")
        if alias and lname and "MOM6%" in lname and "REGIONAL" in lname:
            out.append((alias.strip(), lname.strip()))
    return out


def atm_grid(datm):
    """visualCaseGen's rule (specs/relational_constraints.py): JRA needs TL319, CORE2 T62."""
    if "JRA" in datm:
        return "TL319"
    return "T62" if datm in ("NYF", "IAF") else None


def lname_of(choice, prefix):
    c = choice
    return f"{prefix}_DATM%{c['atm']}_SLND_{c['ice']}_{c['ocn']}_{c['rof']}_SGLC_{c['wav']}"


def compset_data(cesmroot=None):
    """Every component combination, its long name and which forcings it takes."""
    datms = datm_options(cesmroot)
    prefixes = time_prefixes(cesmroot)
    aliases = {lname: alias for alias, lname in regional_compsets(cesmroot) or []}
    dims = [
        ("atm", "Atmosphere", {k: f"{k}: {v}" for k, v in datms.items()}),
        ("ocn", "Ocean", OCEAN),
        ("ice", "Sea ice", SEA_ICE),
        ("wav", "Waves", WAVES),
        ("rof", "Runoff", RUNOFF),
    ]
    combos = []
    for atm in datms:
        for ocn in OCEAN:
            for ice in SEA_ICE:
                for wav in WAVES:
                    for rof in RUNOFF:
                        choice = dict(atm=atm, ocn=ocn, ice=ice, wav=wav, rof=rof)
                        lname = lname_of(choice, prefixes.get(atm, "2000"))
                        req = [
                            c for c in configurators() if status(c, lname) == "required"
                        ]
                        opt = [
                            c for c in configurators() if status(c, lname) == "optional"
                        ]
                        auto = [c for c in opt if not required_args(c)]
                        combos.append(
                            {
                                "lname": lname,
                                "alias": aliases.get(lname),
                                "atm_grid_name": atm_grid(atm),
                                "choice": choice,
                                "required": [c.name for c in req],
                                "auto": [c.name for c in auto],
                                "optional": [c.name for c in opt if c not in auto],
                                "note": (
                                    "MARBL needs BGC tracers from product_name: use "
                                    "cesm_pop_output (or reference_ocean to test); "
                                    "GLORYS fails."
                                    if "MARBL" in lname
                                    else None
                                ),
                            }
                        )
    return {
        "dimensions": [
            {
                "key": k,
                "label": t,
                "options": [{"value": v, "label": l} for v, l in opts.items()],
            }
            for k, t, opts in dims
        ],
        "combos": combos,
    }


# -- Fields --------------------------------------------------------------------
# A field is {name, label, kind, default, required, hint}. kind is text, number,
# bool, date, json (lists and dicts, written as-is), select (with options),
# checks (a list picked from options), function (an access method of the
# product picked in its product select) or overrides (that method's defaults).


def is_path(name):
    return name == "cesmroot" or name.endswith(("path", "_file"))


def field(name, label=None, kind=None, default=None, required=False, hint="", **extra):
    # A required path the user may not have yet: a marker to replace later.
    if required and default in (None, "") and is_path(name):
        default = FILL_IN
    if kind is None:
        kind = (
            "bool"
            if isinstance(default, bool)
            else (
                "number"
                if isinstance(default, (int, float))
                else "json" if isinstance(default, (list, dict)) else "text"
            )
        )
    return dict(
        name=name,
        label=label or name,
        kind=kind,
        default=default,
        required=required,
        hint=hint,
        **extra,
    )


# Example values for required parameters read from signatures. Fields are
# labelled with the argument name: the key they get in the YAML.
EXAMPLES = {
    "lenx": 10.0,
    "leny": 10.0,
    "resolution": 0.25,
    "xstart": -60.0,
    "ystart": 30.0,
    "center_lat": 40.0,
    "center_lon": -60.0,
    "width_m": 500e3,
    "height_m": 500e3,
    "resolution_m": 10e3,
    "crs": "EPSG:3995",
    "x_min": -500e3,
    "x_max": 500e3,
    "y_min": -500e3,
    "y_max": 500e3,
    "llc": [30.0, -60.0],
    "urc": [40.0, -50.0],
    "D": 1000.0,
    "max_depth": 1000.0,
    "dedge": 10.0,
    "nk": 30,
    "ratio": 10.0,
    "longitude_coordinate_name": "lon",
    "latitude_coordinate_name": "lat",
    "vertical_coordinate_name": "elevation",
    "tidal_constituents": ["M2", "S2", "K1", "O1"],
}
NUMERIC = {"D", "max_depth", "dedge", "nk", "depth", "ratio", "lenx", "leny"}
NUMERIC |= {"resolution", "xstart", "ystart", "nx", "ny", "angle_deg"}
NUMERIC |= {"center_lat", "center_lon", "width_m", "height_m", "resolution_m"}
NUMERIC |= {"x_min", "x_max", "y_min", "y_max"}


def schema_fields(params, optional=(), ask=()):
    """Fields from a mom6_forge schema entry ({param: default_or_REQUIRED}).

    Names in *optional* are left blank and optional even if the schema requires
    them; names in *ask* are required even if the schema has a default.
    """
    out = []
    for name, default in params.items():
        if name in optional:
            out.append(field(name, None, "number", None, False))
            continue
        required = default == REQUIRED or name in ask
        f = field(
            name,
            None,
            "number" if name in NUMERIC else None,
            EXAMPLES.get(name) if required else default,
            required,
        )
        out.append(f)
    return out


def function_defaults(product, method):
    """An access method's optional arguments, as fields to override them with."""
    try:
        defaults = ProductRegistry.get_function_default_args(
            product, method, serializable=True
        )
    except Exception:
        return []
    return [field(k, default=v) for k, v in defaults.items()]


def overrides_field(name, hint=""):
    """A dict of access-function arguments, edited as the chosen function's defaults."""
    return field(name, kind="overrides", function_field=OVERRIDE_ARGS[name], hint=hint)


def product_field(name, kind, required, hint=""):
    """A product select, with each product's access methods for its function field."""
    products = [
        {
            "value": pname,
            "label": cls.product_name,
            "description": getattr(cls, "description", "") or "",
            "functions": [
                {
                    "value": m,
                    "label": m,
                    "description": d,
                    "how": how or "",
                    "defaults": function_defaults(pname, m),
                }
                for m, d, _, how in access_methods(cls)
            ],
        }
        for pname, cls in products_of(kind)
    ]
    return field(
        name,
        kind="select",
        default=products[0]["value"] if products else None,
        required=required,
        options=products,
        functions_field=name.replace("product_name", "function_name"),
        hint=hint,
    )


def configurator_fields(cfg):
    out = []
    for name, required, default, comment in own_arguments(cfg):
        required = required or name in REQUIRED_IN_PRACTICE
        if name in PRODUCT_ARGS:
            out.append(product_field(name, PRODUCT_ARGS[name], required, comment))
        elif name in OVERRIDE_ARGS:
            out.append(overrides_field(name, comment))
        elif name.replace("function_name", "product_name") in PRODUCT_ARGS:
            # Options come from the matching product field.
            out.append(field(name, kind="function", required=required, hint=comment))
        else:
            out.append(
                field(
                    name,
                    default=EXAMPLES.get(name, default),
                    required=required,
                    hint=comment,
                )
            )
    return out


# Case arguments the builder fills in from other steps, or that are CLI flags.
CASE_SKIP = {
    "ocn_grid",
    "ocn_topo",
    "ocn_vgrid",
    "compset",
    "atm_grid_name",
    "override",
}


def case_fields():
    out = [
        field("cesmroot", None, "text", None, True, "Your CESM checkout."),
        field("caseroot", None, "text", "~/croc_cases/{name}", True),
        field("inputdir", None, "text", "~/croc_input/{name}", True),
        field("machine", None, "text", "derecho", True),
        field("project", None, "text", "", False, "Required on Derecho."),
    ]
    named = {f["name"] for f in out}
    # Every other Case argument, as an optional field.
    for name, p in inspect.signature(Case.__init__).parameters.items():
        if name in ("self",) or name in CASE_SKIP or name in named:
            continue
        default = None if p.default is p.empty else p.default
        out.append(field(name, default=default))
    return out


# -- Hints ---------------------------------------------------------------------
# What users tend to miss at each step. ``ref`` is a page and anchor in the docs.

HINTS = {
    "grid": [
        (
            "subgrid_from_supergrid cuts your domain out of a bigger grid file; "
            "from_projection makes polar grids; from_center a rotated box. For a "
            "hand-made grid, save it in Python and use from_supergrid_file.",
            "how_to/domain.html#grids-subset-supergrid",
        ),
        (
            "cyclic_x makes the grid periodic east-west, for a channel or a global band.",
            "how_to/domain.html#grids-horizontal",
        ),
    ],
    "topo": [
        (
            "from_dataset regrids a bathymetry such as GEBCO onto your grid and fills "
            "small channels and lakes; it picks its masking method from your resolution.",
            "how_to/domain.html#topo-remap",
        ),
        (
            "Hand edits (open a strait, deepen a channel) are made in the TopoEditor in "
            "Python; save the result and use depth_via_topog_file.",
            "how_to/domain.html#topo-editor",
        ),
        ("min_depth masks every cell shallower than it as land.", None),
    ],
    "vgrid": [
        (
            "Leave the depth blank to use the deepest point of your topography.",
            "how_to/domain.html#grids-vertical",
        ),
        (
            "hyperbolic puts thin layers near the surface and thick ones at depth: the "
            "usual choice for a realistic case.",
            "how_to/domain.html#grids-vertical",
        ),
    ],
    "case": [
        (
            "The compset decides which forcings the next step asks for: sea ice, waves, "
            "runoff and BGC each add their own.",
            "explanation/index.html",
        ),
        (
            "ntasks_ocn, job_queue and job_wallclock_time set the processor layout and the "
            "batch job; CrocoDash otherwise sizes the layout from your ocean points.",
            "how_to/create_case.html#processor-layout",
        ),
        (
            "MOM6 parameters (time step, viscosity, ...) are changed after creation in "
            "user_nl_mom.",
            "how_to/create_case.html#case-mom6-parameters",
        ),
    ],
    "forcings": [
        (
            "Unticked boundaries are closed walls. Tick only the sides open to the ocean.",
            "how_to/forcings.html#forcings-date-range",
        ),
        (
            "get_glorys_data_from_rda reads GLORYS on GLADE; elsewhere "
            "get_glorys_data_script_for_cli writes a download script to run first.",
            "how_to/forcings.html#forcings-data-products",
        ),
        (
            "Tides, chlorophyll and river runoff are optional forcings most realistic cases "
            "want: tick them below if your compset allows them.",
            "how_to/components.html",
        ),
    ],
}


def known_paths():
    """Dataset paths CrocoGallery knows per machine (e.g. GEBCO on Derecho), if installed."""
    try:
        from importlib.resources import files

        return json.loads((files("crocogallery") / "known_paths.json").read_text())
    except Exception:
        return {}


# -- All of it -----------------------------------------------------------------


def builder_data(cesmroot=None):
    """Everything the recipe builder shows, as one JSON-ready dict."""
    forcing_fields = [
        field("start", "Start date", "date", "2020-01-01", True),
        field("end", "End date", "date", "2020-01-31", True),
        field(
            "boundaries",
            None,
            "checks",
            list(COMMON["boundaries"]),
            True,
            options=[{"value": b, "label": b} for b in COMMON["boundaries"]],
        ),
        product_field("product_name", MOM6ForcingProduct, True),
        field("function_name", None, "function", None, True),
        overrides_field("function_overrides"),
    ]
    for opt in forcing_fields[3]["options"]:
        if opt["value"] == "glorys":
            forcing_fields[3]["default"] = "glorys"

    return {
        "steps": [
            {
                "key": "grid",
                "title": "Horizontal grid",
                "fields": [field("name", None, "text", None, True)],
                "variant": {
                    "name": "source",
                    "options": [
                        {
                            "value": k,
                            "label": k,
                            # The box needs a resolution (or nx and ny) and a corner.
                            "fields": schema_fields(
                                v, ask=("resolution", "xstart", "ystart")
                            ),
                        }
                        for k, v in grid_sources().items()
                    ],
                },
            },
            {
                "key": "topo",
                "title": "Bathymetry",
                "fields": [field("min_depth", None, "number", 10.0, True)],
                "variant": {
                    "name": "source",
                    "options": [
                        {"value": k, "label": k, "fields": schema_fields(v)}
                        for k, v in topo_sources().items()
                    ],
                },
            },
            {
                "key": "vgrid",
                "title": "Vertical grid",
                "fields": [],
                "variant": {
                    "name": "type",
                    "options": [
                        # CrocoDash fills a blank depth with the topography's max.
                        {"value": k, "label": k, "fields": schema_fields(v, ("depth",))}
                        for k, v in vgrid_types().items()
                    ],
                },
            },
            {"key": "case", "title": "Case and compset", "fields": case_fields()},
            {"key": "forcings", "title": "Forcings", "fields": forcing_fields},
        ],
        "compsets": compset_data(cesmroot),
        "configurators": {
            cfg.name: {
                "switch": switch(cfg).replace("`", ""),
                "fields": configurator_fields(cfg),
                "ref": f"reference/forcing_configurators.html#forcing-ref-{cfg.name.lower()}",
            }
            for cfg in configurators()
        },
        "hints": {
            step: [{"text": t, "ref": r} for t, r in hints]
            for step, hints in HINTS.items()
        },
        "known_paths": known_paths(),
        "fill_in": FILL_IN,
    }


def write_json(path, cesmroot=None):
    """Write `builder_data` to *path*, only if it changed (keeps rebuilds quiet)."""
    path = Path(path)
    text = json.dumps(builder_data(cesmroot), default=str, separators=(",", ":"))
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_text() != text:
        path.write_text(text)
