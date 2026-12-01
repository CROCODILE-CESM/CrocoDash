(api-reference)=
# API reference

Every public class and function a CrocoDash script or notebook uses, one page each.
A case is built in three steps: make the grids ({ref}`api-grids`), create the
{ref}`api-case`, then call `configure_forcings` and `process_forcings` on it. A YAML
file can drive the same steps ({ref}`api-recipe`).

(api-case)=
## Case

```{eval-rst}
.. autosummary::
   :toctree: generated/
   :nosignatures:

   CrocoDash.case.Case
```

(api-recipe)=
## Recipe (YAML)

Create a case from a YAML config, or write one from an existing case. The
`crocodash create` and `crocodash dump` commands call these.

```{eval-rst}
.. autosummary::
   :toctree: generated/
   :nosignatures:

   CrocoDash.recipe.load_config
   CrocoDash.recipe.validate_config_structure
   CrocoDash.recipe.create_case_from_yaml
   CrocoDash.recipe.case_to_yaml
   CrocoDash.recipe.generate_configure_forcing_args
   CrocoDash.recipe.build_grid
   CrocoDash.recipe.build_topo
   CrocoDash.recipe.build_vgrid
```

(api-grids)=
## Grids and topography

The horizontal grid, topography and vertical grid come from
[mom6_forge](https://github.com/NCAR/mom6_forge); CrocoDash re-exports them, so
`from CrocoDash.grid import Grid` and `from mom6_forge.grid import Grid` give the same class.
The pages below show mom6_forge's own documentation.

```{eval-rst}
.. autosummary::
   :toctree: generated/
   :nosignatures:

   CrocoDash.grid.Grid
   CrocoDash.topo.Topo
   CrocoDash.vgrid.VGrid
```

Notebook widgets for drawing a grid, editing the topography and designing a vertical grid:

```{eval-rst}
.. autosummary::
   :toctree: generated/
   :nosignatures:

   CrocoDash.grid_creator.GridCreator
   CrocoDash.topo_editor.TopoEditor
   CrocoDash.vgrid_creator.VGridCreator
```

(forcing)=
## Forcing

`Case.configure_forcings` hands its arguments to the configurators the compset
activates; each writes namelist and XML settings and, in `process_forcings`, its
forcing files. {ref}`forcing-reference` lists every configurator's arguments.

```{eval-rst}
.. autosummary::
   :toctree: generated/
   :nosignatures:

   CrocoDash.forcing.base.ForcingConfigRegistry
   CrocoDash.forcing.base.BaseConfigurator
   CrocoDash.forcing.mom6.ConditionsConfigurator
   CrocoDash.forcing.tides.TidesConfigurator
   CrocoDash.forcing.chl.ChlConfigurator
   CrocoDash.forcing.runoff.RunoffConfigurator
   CrocoDash.forcing.bgc.BGCConfigurator
   CrocoDash.forcing.bgc.BGCICConfigurator
   CrocoDash.forcing.bgc.BGCIronForcingConfigurator
   CrocoDash.forcing.bgc.BGCRiverNutrientsConfigurator
   CrocoDash.forcing.cice.CICEConfigurator
   CrocoDash.forcing.ww3.WW3Configurator
   CrocoDash.forcing.atm.StreamYearConfigurator
```

(data-access)=
## Data access

Each dataset is a product class with access methods that fetch its data. The
classes below are the registry and the base classes products extend; the
products themselves are listed in [Datasets](../for_users/datasets.md).

```{eval-rst}
.. autosummary::
   :toctree: generated/
   :nosignatures:

   CrocoDash.raw_data_access.registry.ProductRegistry
   CrocoDash.raw_data_access.base.accessmethod
   CrocoDash.raw_data_access.base.BaseProduct
   CrocoDash.raw_data_access.base.DatedBaseProduct
   CrocoDash.raw_data_access.base.ForcingProduct
   CrocoDash.raw_data_access.base.VelocityTracerForcingProduct
   CrocoDash.raw_data_access.base.MOM6ForcingProduct
   CrocoDash.raw_data_access.base.CICEForcingProduct
   CrocoDash.raw_data_access.base.WW3ForcingProduct
```

(api-sharing)=
## Sharing

Bundle a case for another user, recreate a case from a bundle, or copy a case.
The `crocodash bundle`, `fork` and `duplicate` commands call these.

```{eval-rst}
.. autosummary::
   :toctree: generated/
   :nosignatures:

   CrocoDash.shareable.CaseBundle
   CrocoDash.shareable.ForkBundle
   CrocoDash.shareable.duplicate_case
```

(api-logging)=
## Logging

```{eval-rst}
.. autosummary::
   :toctree: generated/
   :nosignatures:

   CrocoDash.logging.setup_logger
```

(api-internals)=
## Internals

Modules the classes above use. Their contents may change between releases.

```{eval-rst}
.. autosummary::
   :toctree: generated/

   CrocoDash.forcing.driver
   CrocoDash.forcing.ic
   CrocoDash.forcing.obc
   CrocoDash.forcing.utils
   CrocoDash.forcing.user_nl_blocks
   CrocoDash.forcing.cdeps_streams
   CrocoDash.case_state
```
