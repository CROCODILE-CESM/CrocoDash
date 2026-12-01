# Data products

CrocoDash reads its raw data through the `raw_data_access` registry: each **product** is a
dataset (GLORYS, CESM output, GEBCO, …), and each product has one or more **access methods**,
the functions that fetch it. You pick them in `configure_forcings` with `product_name` and
`function_name` (and `cice_product_name`, `ww3_obc_product_name` for sea ice and waves); see
{ref}`forcings-data-products`. You can also call them yourself:

```python
from CrocoDash.raw_data_access.registry import ProductRegistry

ProductRegistry.load()
ProductRegistry.list_products()
ProductRegistry.list_access_methods("glorys")
```

A nightly check of whether each source is reachable is published at
[raw_data_status.html](https://crocodile-cesm.github.io/CrocoDash/reports/raw_data_status.html).
The tables below are generated from the registry when these docs are built.

```{include} _datasets_tables.md
```

## Adding a product

See {doc}`/for_developers/adding_data_access`.
