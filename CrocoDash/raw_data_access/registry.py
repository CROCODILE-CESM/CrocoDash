import inspect
from pathlib import Path

from CrocoDash.raw_data_access.datasets import load_all_datasets


def json_safe(args):
    """Function arguments as config.json stores them: Paths become strings."""
    return {k: v.as_posix() if isinstance(v, Path) else v for k, v in args.items()}


class ProductRegistry:
    """Registry of the data products CrocoDash can read.

    Products register themselves when their module is imported; `load`
    imports them all. Names are case-insensitive.
    """

    loaded = False
    products = {}  # product_name → class

    @classmethod
    def register(cls, product_cls):
        """Add a product class under its lower-cased ``product_name``."""
        cls.products[product_cls.product_name.lower()] = product_cls

    @classmethod
    def list_products(cls):
        """Names of the registered products, in lower case."""
        return list(cls.products.keys())

    @classmethod
    def product_exists(cls, name):
        """Whether a product is registered."""
        return name.lower() in cls.products

    @classmethod
    def product_is_of_type(cls, name, the_class):
        """Whether a product's class is `the_class` or a subclass of it."""
        return issubclass(cls.products[name.lower()], the_class)

    @classmethod
    def get_product(cls, name):
        """A product's class; raises KeyError, listing known products, if unknown."""
        key = name.lower()
        if key not in cls.products:
            raise KeyError(
                f"Unknown product '{name}'. Known products: {sorted(cls.products)}."
            )
        return cls.products[key]

    @classmethod
    def list_access_methods(cls, name):
        """Names of a product's access methods."""
        product = cls.get_product(name)
        return list(product._access_methods.keys())

    @classmethod
    def get_access_function(cls, product_name, method_name):
        """A product's access method, to call with keyword arguments."""
        product = cls.get_product(product_name)
        func = product._access_methods[method_name]

        return func

    @classmethod
    def validate_function(cls, product_name, method_name):
        """Test an access method with a small call (`BaseProduct.validate_method`)."""
        product = cls.get_product(product_name)
        return product.validate_method(method_name)

    @classmethod
    def call(cls, product_name, method_name, **kwargs):
        """Call an access method, checking that it gets the ``required_args``."""
        product = cls.get_product(product_name)
        product.validate_call(method_name, **kwargs)
        method = product._access_methods[method_name]
        return method(**kwargs)

    @classmethod
    def get_function_default_args(cls, product_name, function_name, serializable=False):
        """The optional arguments of an access method and their defaults.

        These are what ``function_overrides`` in
        `CrocoDash.case.Case.configure_forcings` can set. With `serializable`,
        values are as ``config.json`` stores them.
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
        """Import every dataset module, so that all products are registered."""
        loaded = True
        load_all_datasets()
