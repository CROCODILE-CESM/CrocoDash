import inspect
from pathlib import Path

from CrocoDash.raw_data_access.datasets import load_all_datasets


def json_safe(args):
    """Function arguments as config.json stores them: Paths become strings."""
    return {k: v.as_posix() if isinstance(v, Path) else v for k, v in args.items()}


class ProductRegistry:
    """Registry of the data products CrocoDash can read.

    Each product class (a `CrocoDash.raw_data_access.base.BaseProduct`
    subclass with a ``product_name``) registers itself when its module is
    imported; `load` imports them all. Product names are case-insensitive.
    The registry is never instantiated: every method is a class method.
    """

    loaded = False
    products = {}  # product_name → class

    @classmethod
    def register(cls, product_cls):
        """Add a product class under its ``product_name``.

        `BaseProduct` subclasses call this themselves when they are defined.

        Parameters
        ----------
        product_cls : type
            The product class.
        """
        cls.products[product_cls.product_name.lower()] = product_cls

    @classmethod
    def list_products(cls):
        """Names of the registered products, in lower case.

        Returns
        -------
        list of str
            The product names.
        """
        return list(cls.products.keys())

    @classmethod
    def product_exists(cls, name):
        """Whether a product is registered.

        Parameters
        ----------
        name : str
            Product name.

        Returns
        -------
        bool
            True if it is registered.
        """
        return name.lower() in cls.products

    @classmethod
    def product_is_of_type(cls, name, the_class):
        """Whether a product is a subclass of a product base class.

        Parameters
        ----------
        name : str
            Product name.
        the_class : type
            A product base class, e.g. `ForcingProduct`.

        Returns
        -------
        bool
            True if the product's class is `the_class` or a subclass of it.

        Raises
        ------
        KeyError
            If the product isn't registered.
        """
        return issubclass(cls.products[name.lower()], the_class)

    @classmethod
    def get_product(cls, name):
        """The class of a product.

        Parameters
        ----------
        name : str
            Product name.

        Returns
        -------
        type
            The product class.

        Raises
        ------
        KeyError
            If the product isn't registered; the message lists the known ones.
        """
        key = name.lower()
        if key not in cls.products:
            raise KeyError(
                f"Unknown product '{name}'. Known products: {sorted(cls.products)}."
            )
        return cls.products[key]

    @classmethod
    def list_access_methods(cls, name):
        """Names of a product's access methods.

        Parameters
        ----------
        name : str
            Product name.

        Returns
        -------
        list of str
            The access method names.
        """
        product = cls.get_product(name)
        return list(product._access_methods.keys())

    @classmethod
    def get_access_function(cls, product_name, method_name):
        """An access method of a product, to call with keyword arguments.

        Parameters
        ----------
        product_name : str
            Product name.
        method_name : str
            Access method name.

        Returns
        -------
        callable
            The access method.
        """
        product = cls.get_product(product_name)
        func = product._access_methods[method_name]

        return func

    @classmethod
    def validate_function(cls, product_name, method_name):
        """Check that an access method works, with a small test request.

        Parameters
        ----------
        product_name : str
            Product name.
        method_name : str
            Access method name.

        Returns
        -------
        bool
            True if the test call succeeded; see `BaseProduct.validate_method`.
        """
        product = cls.get_product(product_name)
        return product.validate_method(method_name)

    @classmethod
    def call(cls, product_name, method_name, **kwargs):
        """Call an access method after checking its required arguments.

        Parameters
        ----------
        product_name : str
            Product name.
        method_name : str
            Access method name.
        **kwargs
            The method's arguments; the product's ``required_args`` must be
            among them.

        Returns
        -------
        object
            Whatever the access method returns.

        Raises
        ------
        KeyError
            If the product or method doesn't exist.
        ValueError
            If a required argument is missing.
        """
        product = cls.get_product(product_name)
        product.validate_call(method_name, **kwargs)
        method = product._access_methods[method_name]
        return method(**kwargs)

    @classmethod
    def get_function_default_args(cls, product_name, function_name, serializable=False):
        """The optional arguments of an access method and their defaults.

        These are the arguments ``function_overrides`` in
        `CrocoDash.case.Case.configure_forcings` may set.

        Parameters
        ----------
        product_name : str
            Product name.
        function_name : str
            Access method name.
        serializable : bool, default False
            If True, return the values as ``config.json`` stores them (paths
            as strings).

        Returns
        -------
        dict
            ``{argument: default}`` for every argument that has a default and
            isn't one of the product's ``required_args``.
        """
        product = cls.get_product(product_name)
        func = product._access_methods[function_name].__func__
        sig = inspect.signature(func)
        required = set(product.required_args)
        defaults = {
            name: param.default
            for name, param in sig.parameters.items()
            if name not in required and param.default is not inspect.Parameter.empty
        }
        return json_safe(defaults) if serializable else defaults

    @classmethod
    def load(cls):
        """Import every dataset module, so that all products are registered.

        Safe to call more than once.
        """
        loaded = True
        load_all_datasets()
