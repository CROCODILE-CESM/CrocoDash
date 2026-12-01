"""
Raw Data Access Module Requirements:
1. Must enforce a certain amount of metadata for each product (things like z coordinate name, u velocity name, etc) (from the parent class)
2. Must enforce specific keyword args in each access function (from the parent class)
3. There must be some sort of registry that can list/query all products & access methods
4. As minimal overhead as possible (for me, that meant no initialization!)
5. Should be easy to validate the function (easy to test if they work and the metadata)
6. Should be easy to validate the metadata
7. Need to be able to print out the available products, functions, and their respective descriptions.

How it was solved:
1. There is a set of "abstract" classes that specify an array of "required_metadata". There is no type enforcement currently. This is checked in the _init_subclass hook.
2. There is a set of "abstract" classes that specify an array of "required_args". There is no type enforcement. This is checked in the _init_subclass hook.
3. There is a class called ProductRegistry in the registry.py file that does this
4. The classes are all static.
5. There is a validate method in the BaseProduct class that takes in additional default args from child classes, and the _init_subclass hook validates the args.
6. The metadata is validated in the _init_subclass hook
7. The ProductRegistry holds all of that.
"""

from CrocoDash.raw_data_access.registry import ProductRegistry
import dataclasses
import dataclasses
from dataclasses import dataclass
import inspect
import json
import pandas as pd
import xarray as xr
from CrocoDash.logging import setup_logger
import tempfile
import shutil


@dataclass(frozen=True)
class Calendar:
    """Pairs the calendar name each downstream consumer expects, so a product can't declare one without the others.

    cf is for xarray's own time decode/encode while reading raw data (its CF
    convention name, e.g. "standard" for the real-world calendar).
    cesm is the CESM xml value.
    mom6 (FMS) is the string the netcdf files must have on time:calendar attribute, since it is not necessarily the same as cf OR cesm.
    """

    cf: str
    cesm: str
    mom6: str

    @classmethod
    def from_config(cls, section: dict) -> "Calendar":
        """Rebuild a Calendar from the ``calendar`` object in a config.json section.

        Reads the copy the chl / river-nutrients configurators store in their
        own ``inputs`` block, so the extraction driver can hand those writers
        the whole Calendar rather than one name and a guess about which of its
        roles that name was meant for. The product metadata block is a separate
        copy, written by BaseProduct.write_metadata and read directly by the
        OBC step; it does not come through here.
        """
        return cls(**section["calendar"])


GREGORIAN = Calendar(cf="standard", cesm="GREGORIAN", mom6="gregorian")
NOLEAP = Calendar(cf="noleap", cesm="NO_LEAP", mom6="noleap")


# Declared by a product whose cadence depends on the source the user points it
# at (e.g. a dataset_path of model output), so the user must give it as data_freq.
USER_SPECIFIED = "user_specified"


def frequency_step(freq: str) -> pd.Timedelta:
    """Mean spacing of a pandas frequency alias, to order frequencies by
    coarseness ("MS" has no fixed length, so it can't come from the offset)."""
    try:
        stamps = pd.date_range("2001-01-01", periods=13, freq=freq)
    except ValueError:
        raise ValueError(
            f"{freq!r} isn't a pandas frequency alias, e.g. 'D', 'MS' or '6h'."
        ) from None
    return (stamps[-1] - stamps[0]) / (len(stamps) - 1)


def sample_dates(start, end, freq: str, calendar: str = "standard", use_cftime=None):
    """The days to fetch from [start, end] at freq, in calendar (cftime dates
    for any but "standard", or with use_cftime). A window too short to hold
    one (e.g. an initial condition's single day) falls back to its first day.
    An end on Feb 29 moves to Feb 28 in a calendar without leap days."""

    def in_calendar(date):
        date = pd.Timestamp(date)
        if calendar in ("noleap", "365_day") and (date.month, date.day) == (2, 29):
            date -= pd.Timedelta(days=1)
        return date.strftime("%Y-%m-%d")

    start, end = in_calendar(start), in_calendar(end)
    kwargs = {"calendar": calendar, "use_cftime": use_cftime}
    dates = xr.date_range(start, end, freq=freq, **kwargs)
    return dates if len(dates) else xr.date_range(start, periods=1, **kwargs)


def resolve_time_sampling(
    product, method_name: str, data_freq: str | None = None, freq: str | None = None
):
    """The cadence, a pandas frequency alias, of what a call to
    product.method_name returns, or None for a static snapshot.

    data_freq names the cadence of the data a method reads from a path the
    user gives it (one that takes a data_freq argument, the CESM output
    readers); a USER_SPECIFIED product needs it. freq thins the data to a
    coarser cadence, for a method that takes a freq argument. Raises on a
    value the method can't honour.
    """
    params = inspect.signature(product._access_methods[method_name].__func__).parameters
    name = f"{product.product_name}.{method_name}"
    for value in (data_freq, freq):
        if value is not None:
            frequency_step(value)  # raises on an invalid alias
    native = product.time_sampling
    if native is None:
        if data_freq is not None or freq is not None:
            raise ValueError(f"{name} returns a static snapshot; it takes no freq.")
        return None
    if data_freq is not None:
        if "data_freq" not in params:
            raise ValueError(
                f"{name} reads {product.product_name}'s own data, so it takes no "
                "data_freq."
            )
        native = data_freq
    elif native == USER_SPECIFIED:
        raise ValueError(
            f"{name} reads whatever cadence the data you point it at has, so "
            "it must be given: pass data_freq, e.g. 'MS' for monthly or 'D' for "
            "daily output."
        )
    if freq is None or frequency_step(freq) == frequency_step(native):
        return native
    if "freq" not in params:
        raise NotImplementedError(
            f"{name} returns every {native} record in the requested "
            "range and cannot sub-sample it; drop freq."
        )
    if frequency_step(freq) < frequency_step(native):
        raise ValueError(
            f"{name} has {native} data; freq={freq!r} is finer than "
            "that, so it would silently return fewer records than asked for."
        )
    return freq


def accessmethod(func=None, *, description=None, type=None, how_to_use=None):
    """Mark a function on a product class as one of its access methods.

    The function becomes a static method of the product, and
    `ProductRegistry` lists it. Use it bare (``@accessmethod``) or with
    keywords (``@accessmethod(description=..., type=...)``). The function must
    take the product's ``required_args``.

    Parameters
    ----------
    func : callable, optional
        The function, when the decorator is used bare.
    description : str, optional
        One line on what the method does, shown in the dataset tables.
    type : {"python", "script"}, optional
        ``"python"`` if the method fetches the data itself, ``"script"`` if it
        writes a script that the user runs to fetch it.
    how_to_use : str, optional
        What the user must do for the method to work, e.g. an account or a
        login. Shown in the dataset tables and printed when the method runs.

    Returns
    -------
    staticmethod or callable
        The access method, or, with keywords only, a decorator that makes one.
    """

    def decorator(f):
        f = staticmethod(f)
        f._is_access_method = True
        f._description = description
        f._type = type
        f._how_to_use = how_to_use
        return f

    # Case 1: decorator used WITHOUT args: @accessmethod
    if callable(func):
        return decorator(func)

    # Case 2: decorator used WITH args: @accessmethod(description="foo")
    return decorator


class BaseProduct:
    """Base class of every data product.

    A product is a class that is never instantiated: class attributes hold its
    metadata, and its access methods (marked with `accessmethod`) fetch its
    data. Defining a subclass with a ``product_name`` registers it in
    `ProductRegistry`, after checking that it sets every name in
    ``required_metadata`` and that each access method takes every argument in
    ``required_args``. Subclasses add to both lists.

    Attributes
    ----------
    required_metadata : list of str
        Class attributes a product must set. Here ``product_name``,
        ``description`` and ``link``.
    required_args : list of str
        Arguments every access method must take. Here ``output_folder`` and
        ``output_filename``.
    """

    # Subclasses must define this
    required_metadata = ["product_name", "description", "link"]
    required_args = ["output_folder", "output_filename"]

    _access_methods = {}  # method_name → {func}

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)

        # Only register concrete classes - i.e. how we make all these base classes "abstract" (Not actually abstract because we're not trying to enforce methods in child classes, just attributes)
        if not getattr(cls, "product_name", None):
            cls._is_abstract = True
            return
        else:
            cls._is_abstract = False

        # Assign a logger for each subclass
        cls.logger = setup_logger(cls.__name__)

        cls._access_methods = {}
        for name, attr in cls.__dict__.items():
            if isinstance(attr, staticmethod) and getattr(
                attr, "_is_access_method", False
            ):
                cls._access_methods[name] = attr
        # ---- Validate metadata ----
        for field in cls.required_metadata:
            if not hasattr(cls, field):
                raise ValueError(f"{cls.__name__} missing required metadata: {field}")

        # ---- Validate access methods ----
        for name, entry in cls._access_methods.items():
            func = entry.__func__
            sig = inspect.signature(func)

            # All required args must be present
            missing = [arg for arg in cls.required_args if arg not in sig.parameters]
            if missing:
                raise ValueError(
                    f"Access method '{name}' in {cls.product_name} missing args {missing}"
                )

        # ---- Auto-register product ----
        ProductRegistry.register(cls)

    @classmethod
    def validate_call(cls, method_name, **kwargs):
        """Check that a call to an access method has the required arguments.

        Parameters
        ----------
        method_name : str
            Access method name.
        **kwargs
            The arguments of the call.

        Raises
        ------
        KeyError
            If the product has no such access method.
        ValueError
            If one of ``required_args`` is missing.
        """
        if method_name not in cls._access_methods:
            raise KeyError(f"{method_name} not found for product {cls.product_name}")

        missing = [arg for arg in cls.required_args if arg not in kwargs]
        if missing:
            raise ValueError(f"{cls.product_name}.{method_name} missing args {missing}")

    # Default validation — can be overridden
    @classmethod
    def validate_method(cls, method_name, **kwargs):
        """Check that an access method works by making a small test call.

        The call writes to a temporary directory, which is removed before this
        returns. Subclasses add defaults for their own required arguments
        (dates, a small lat/lon box).

        Parameters
        ----------
        method_name : str
            Access method name.
        **kwargs
            Arguments to pass, in place of the test defaults.

        Returns
        -------
        bool
            True if the call succeeded, False if it raised (the error is
            logged).

        Raises
        ------
        ValueError
            If the product has no such access method.
        """
        if method_name not in cls._access_methods:
            raise ValueError(f"{method_name} not in {cls.__name__}")
        temp_dir = tempfile.mkdtemp()
        default_args = {
            "output_folder": temp_dir,
            "output_filename": "test_file.notreal",
        }
        final_args = {**default_args, **kwargs}

        func = cls._access_methods[method_name].__func__

        # Default “toy call” signature:
        try:
            func(**final_args)
        except Exception as e:
            cls.logger.error(
                f"Validation failed for {cls.product_name}.{method_name}: {e}"
            )
            return False
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)
        return True

    @classmethod
    def write_metadata(cls, file_path: str = None) -> dict:
        """The product's metadata, optionally written to a JSON file.

        Parameters
        ----------
        file_path : str, optional
            If given, also write the metadata there as JSON.

        Returns
        -------
        dict
            Every public class attribute that can be stored as JSON.
        """

        unset = object()

        def to_json_value(value):
            """Return a JSON-serializable form of `value`, else `unset`.

            Dataclasses (e.g. Calendar) are expanded to a named dict so they
            survive into the metadata instead of being silently dropped. The
            sentinel is not None, because None is itself serializable and a
            class attribute set to None should be kept.
            """
            if dataclasses.is_dataclass(value) and not isinstance(value, type):
                value = dataclasses.asdict(value)
            try:
                json.dumps(value)
                return value
            except (TypeError, OverflowError):
                return unset

        metadata = {}
        for name, value in cls.__dict__.items():
            if name.startswith("_") or isinstance(value, (staticmethod, classmethod)):
                continue
            json_value = to_json_value(value)
            if json_value is not unset:
                metadata[name] = json_value
        if file_path is not None:
            with open(file_path, "w") as f:
                json.dump(metadata, f, indent=2)
        return metadata


class DatedBaseProduct(BaseProduct):
    """Specific enforcement needs for Dated Products.

    Every dated product declares its ``time_sampling``: how often its records
    come, as a pandas frequency alias ("D", "MS", "6h"), USER_SPECIFIED when
    the cadence depends on the source the user points it at, or None for a
    static snapshot that ignores ``dates``.
    """

    required_metadata = BaseProduct.required_metadata + ["time_sampling"]
    required_args = BaseProduct.required_args + [
        "dates",
    ]

    def __init_subclass__(cls, **kwargs):
        # Checked before BaseProduct registers the class, so a bad alias never
        # reaches the registry. A missing one is left to BaseProduct's
        # required_metadata check.
        ts = getattr(cls, "time_sampling", None)
        if getattr(cls, "product_name", None) and ts not in (None, USER_SPECIFIED):
            frequency_step(ts)
        super().__init_subclass__(**kwargs)

    @classmethod
    def validate_method(cls, method_name, **kwargs):
        """`BaseProduct.validate_method`, with two test dates by default.

        Parameters
        ----------
        method_name : str
            Access method name.
        **kwargs
            Arguments to pass, in place of the test defaults.

        Returns
        -------
        bool
            True if the call succeeded, False if it raised.
        """
        # Add child-class defaults
        extra_defaults = {
            "dates": ["2000-01-01", "2000-01-02"],
        }
        final_args = {**extra_defaults, **kwargs}

        # Delegate to the base implementation
        return super().validate_method(method_name, **final_args)


class ForcingProduct(DatedBaseProduct):
    """Generic enforcement for any gridded, bounding-box-downloadable forcing
    product. Holds the metadata every such product needs regardless of
    target model: a lat/lon/variables/dates download contract, sane toy-call
    defaults for that contract's lat/lon args, and its own time-axis naming
    (``time_var_name``/``time_units``/``calendar``) --
    every dated forcing product has *some* time coordinate to name, even one
    (like a static restart snapshot) that leaves these unused. Velocity/
    tracer grid-point metadata is NOT here -- see
    ``VelocityTracerForcingProduct``/``MOM6ForcingProduct``.
    """

    required_args = DatedBaseProduct.required_args + [
        "variables",
        "lon_max",
        "lat_max",
        "lon_min",
        "lat_min",
        "name",
    ]

    required_metadata = DatedBaseProduct.required_metadata + [
        "time_var_name",
        "time_units",
        "calendar",
    ]

    def __init_subclass__(cls, **kwargs):
        # Let BaseProduct classify the subclass first: the abstract
        # intermediates in this hierarchy (VelocityTracerForcingProduct,
        # MOM6ForcingProduct) have no product_name and no reason to declare a
        # Calendar, so only concrete products are held to the check below.
        super().__init_subclass__(**kwargs)
        if cls._is_abstract:
            return

        # One Calendar is the whole calendar contract: the three names it
        # carries cannot disagree. write_metadata expands it into a named
        # dict, so it survives into the product metadata block of config.json
        # rather than being dropped by that method's JSON filter; the OBC
        # step reads calendar.mom6 straight out of it.
        calendar = getattr(cls, "calendar", None)
        assert isinstance(calendar, Calendar), (
            f"{cls.__name__} must declare `calendar` as a Calendar instance "
            f"(got {type(calendar).__name__}); use a module-level constant such "
            "as GREGORIAN or NOLEAP rather than bare calendar-name strings."
        )

    @classmethod
    def validate_method(cls, method_name, **kwargs):
        """`DatedBaseProduct.validate_method`, with a small lat/lon box by default.

        Parameters
        ----------
        method_name : str
            Access method name.
        **kwargs
            Arguments to pass, in place of the test defaults.

        Returns
        -------
        bool
            True if the call succeeded, False if it raised.
        """
        # Add child-class defaults
        extra_defaults = {
            "lat_min": 30,
            "lat_max": 30.1,
            "lon_min": 30,
            "lon_max": 30.1,
        }

        # Delegate to the base implementation
        return super().validate_method(method_name, **{**extra_defaults, **kwargs})


class VelocityTracerForcingProduct(ForcingProduct):
    """Coordinate/variable-name metadata for a product's u/v velocity and
    tracer grid points -- the var-map contract consumed by
    ``regional_mom6``'s ``Segment.regrid_velocity_tracers``, not by the
    generic GET layer. Shared by ``MOM6ForcingProduct`` and any future
    model whose velocity/tracer state lives on a plain (nj, ni) index space.
    """

    required_metadata = ForcingProduct.required_metadata + [
        "u_x_coord",
        "u_y_coord",
        "v_x_coord",
        "v_y_coord",
        "tracer_x_coord",
        "tracer_y_coord",
        "u_var_name",
        "v_var_name",
        "tracer_var_names",
        "depth_coord",
    ]


class MOM6ForcingProduct(VelocityTracerForcingProduct):
    """MOM6/regional_mom6-specific regridding metadata on top of
    ``VelocityTracerForcingProduct`` -- SSH and the OBC fill method, neither
    of which generalize to other models. Products that feed CrocoDash's
    MOM6 OBC/IC pipeline (``GLORYS``, ``CESM_POP_OUTPUT``, ``CESM_MOM_OUTPUT``)
    extend this.
    """

    required_metadata = VelocityTracerForcingProduct.required_metadata + [
        "eta_var_name",
        "boundary_fill_method",
    ]

    def __init_subclass__(cls, **kwargs):
        # 1. Let ForcingProduct/BaseProduct do their validation first
        super().__init_subclass__(**kwargs)

        # 2. tracer_var_names must be a dictionary with temp & salt
        assert (
            "temp" in cls.tracer_var_names.keys()
            and "salt" in cls.tracer_var_names.keys()
        ), "keys temp & salt must be in the tracer_var_names variable."

    @classmethod
    def write_metadata(
        cls, file_path: str | None = None, include_marbl_tracers=False
    ) -> dict:
        """The product's metadata, optionally written to a JSON file.

        Parameters
        ----------
        file_path : str, optional
            If given, also write the metadata there as JSON.
        include_marbl_tracers : bool, default False
            If True, add the product's ``marbl_var_names`` to
            ``tracer_var_names``, for a MARBL case.

        Returns
        -------
        dict
            Every public class attribute that can be stored as JSON.

        Raises
        ------
        ValueError
            If `include_marbl_tracers` is True and the product has no
            ``marbl_var_names``.
        """
        # 1. Get base metadata
        base = super().write_metadata()

        # 2. Merge marbl_var_names → tracer_var_names

        if include_marbl_tracers and hasattr(cls, "marbl_var_names"):
            merged = dict(base["tracer_var_names"])  # copy existing
            merged.update(cls.marbl_var_names)
            base["tracer_var_names"] = merged
        elif include_marbl_tracers and not hasattr(cls, "marbl_var_names"):
            raise ValueError(
                "This product does not have marbl tracer var names and cannot be written out as such."
            )
        else:
            # BaseProduct.write_metadata copies every public, JSON-compatible
            # class attribute, so a product that merely *declares*
            # marbl_var_names (CESM_POP_OUTPUT does, so a %MARBL-BIO compset can
            # use it) carries the key into the metadata even when BGC is off.
            # The BGC tracers were never merged into tracer_var_names above, so
            # they are never regridded -- but the OBC step reads the presence of
            # this key as "these were regridded" and then fails looking for
            # <tracer>_segment_NNN. Drop it so the key means what the branch
            # above makes it mean.
            base.pop("marbl_var_names", None)

        # 3. Optionally write file
        if file_path is not None:
            with open(file_path, "w") as f:
                json.dump(base, f, indent=2)

        return base


# The two directional conventions a 2D wave spectrum can be written in.
# Both are in degrees clockwise from true north; they differ by exactly 180.
#
# What ww3_bounc consumes is DIRECTION_TO: it rebuilds WW3's internal
# (Cartesian, CCW-from-east, direction-of-propagation) THETA as
# ``THETA = mod(2.5*pi - deg2rad(direction), 2*pi)`` (ww3_bounc.F90:581),
# which is the exact inverse of what ww3_ounp writes,
# ``mod(450 - th_deg, 360)`` (ww3_ounp.F90:3245). So a product declaring
# DIRECTION_COMING_FROM has to be rotated 180 degrees before it is written
# into a boundary spectrum file -- see forcing/ww3.py::to_direction_to.
DIRECTION_TO = "to"
DIRECTION_COMING_FROM = "coming_from"

# How a product marks the cells that carry no spectrum because there is no
# water there. This cannot be inferred either, and conflating it with a
# genuine zero is a real failure mode: a sea-ice-covered boundary carries
# exactly zero wave energy and is a perfectly valid boundary condition, so
# "all zero" must not be allowed to mean "nothing here" for a product whose
# land is marked some other way. See forcing/ww3.py::_extract_all_stations.
LAND_NAN = "nan"
LAND_ZERO = "zero"


class WW3ForcingProduct(ForcingProduct):
    """Extension point for WW3's own regridding var-name metadata, beyond
    ForcingProduct's generic time-axis contract. No velocity/tracer grid
    metadata here -- WW3 boundary spectra have no such grid.

    ``direction_convention`` and ``land_marker`` are required because they
    are the two pieces of spectral metadata that cannot be inferred from the
    data. A spectrum and the same spectrum rotated 180 degrees are both
    perfectly plausible files; so are a land cell and a becalmed one. Only
    the product knows which it is emitting.
    """

    required_metadata = ForcingProduct.required_metadata + [
        "direction_convention",
        "land_marker",
    ]

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if cls._is_abstract:
            return
        for field, allowed in (
            ("direction_convention", (DIRECTION_TO, DIRECTION_COMING_FROM)),
            ("land_marker", (LAND_NAN, LAND_ZERO)),
        ):
            value = getattr(cls, field)
            if value not in allowed:
                raise ValueError(
                    f"{cls.__name__}.{field} must be one of "
                    f"{'/'.join(repr(a) for a in allowed)}, got {value!r}."
                )


class CICEForcingProduct(VelocityTracerForcingProduct):
    """CICE's own regridding var-name metadata. CICE's B-grid velocity
    (uvel/vvel) and tracer-like state both live on the same (nj, ni) index
    space (no MOM6-style C-grid staggering across separately named dims),
    so this extends VelocityTracerForcingProduct rather than ForcingProduct
    directly -- any concrete CICE product regridded via
    regional_mom6.Segment reuses the same var-map contract MOM6 does."""
