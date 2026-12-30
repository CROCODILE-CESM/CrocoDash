import inspect
from pathlib import Path

from CrocoDash.raw_data_access.datasets import load_all_datasets


def json_safe(args):
    """Function arguments as config.json stores them: Paths become strings."""
    return {k: v.as_posix() if isinstance(v, Path) else v for k, v in args.items()}


class ProductRegistry:
    """Static registry that tracks all products and provides driver-like introspection."""

    loaded = False
    products = {}  # product_name → class

    @classmethod
    def register(cls, product_cls):
        """Register a product class."""
        cls.products[product_cls.product_name.lower()] = product_cls

    @classmethod
    def list_products(cls):
        return list(cls.products.keys())

    @classmethod
    def product_exists(cls, name):
        return name.lower() in cls.products

    @classmethod
    def product_is_of_type(cls, name, the_class):
        return issubclass(cls.products[name.lower()], the_class)

    @classmethod
    def get_product(cls, name):
        key = name.lower()
        if key not in cls.products:
            raise KeyError(
                f"Unknown product '{name}'. Known products: {sorted(cls.products)}."
            )
        return cls.products[key]

    @classmethod
    def list_access_methods(cls, name):
        product = cls.get_product(name)
        return list(product._access_methods.keys())

    @classmethod
    def check_access_method(cls, product_name, method_name):
        """Raise ValueError unless method_name is one of the product's access methods."""
        methods = cls.list_access_methods(product_name)
        if method_name not in methods:
            raise ValueError(
                f"'{method_name}' is not an access method of {product_name}; "
                f"it has {methods}."
            )

    @classmethod
    def get_access_function(cls, product_name, method_name):
        """Return the raw function (unbound), even if staticmethod."""
        product = cls.get_product(product_name)
        func = product._access_methods[method_name]

        return func

    @classmethod
    def validate_function(cls, product_name, method_name):
        product = cls.get_product(product_name)
        return product.validate_method(method_name)

    @classmethod
    def call(cls, product_name, method_name, **kwargs):
        product = cls.get_product(product_name)
        product.validate_call(method_name, **kwargs)
        method = product._access_methods[method_name]
        return method(**kwargs)

    @classmethod
    def get_function_default_args(cls, product_name, function_name, serializable=False):
        """Return a dict of {param: default} for all non-required parameters of
        an access method; with serializable, as config.json stores them
        (json_safe)."""
        cls.check_access_method(product_name, function_name)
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
        loaded = True
        load_all_datasets()
