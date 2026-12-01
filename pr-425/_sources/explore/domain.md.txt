(explore-domain)=
# Build a domain

A domain takes three choices, in this order: a horizontal grid, then the bathymetry
on it, then a vertical grid down to the bathymetry's deepest point. Pick one tab in
each step. Each tab says when to use the method, shows a short example, links to the
user guide, and lists the method's parameters.

## 1. Horizontal grid

::::{tab-set}

:::{tab-item} New rectangle
A regular latitude-longitude grid from a corner, an extent and a resolution. The
usual choice for a new regional domain.

```python
from CrocoDash.grid import Grid

grid = Grid(xstart=278.0, lenx=3.0, ystart=7.0, leny=3.0,
            resolution=0.05, name="panama1")
```

User guide: {ref}`grids-horizontal`

```{eval-rst}
.. autoclass:: CrocoDash.grid.Grid
   :no-index:
   :no-members:
   :class-doc-from: init
```
:::

:::{tab-item} From a supergrid file
You already have the MOM6 supergrid (`ocean_hgrid.nc`) for your domain, from an
earlier run or a community grid.

```python
from CrocoDash.grid import Grid

grid = Grid.from_supergrid("/path/to/ocean_hgrid.nc", name="nwa12")
```

User guide: {ref}`grids-load-files`

```{eval-rst}
.. automethod:: CrocoDash.grid.Grid.from_supergrid
   :no-index:
```
:::

:::{tab-item} Subset of a supergrid
You want a regional piece of a global or basin supergrid, with exactly its cells.

```python
from CrocoDash.grid import Grid

grid = Grid.subgrid_from_supergrid(
    "/path/to/global_ocean_hgrid.nc",
    llc=(16.0, 192.0), urc=(27.0, 209.0), name="hawaii_2",
)
```

User guide: {ref}`grids-subset-supergrid`

```{eval-rst}
.. automethod:: CrocoDash.grid.Grid.subgrid_from_supergrid
   :no-index:
```
:::

:::{tab-item} Polar projection
An Arctic or Antarctic domain, where latitude-longitude cells get too narrow.
For a rotated rectangle elsewhere, see `Grid.from_center` in the user guide.

```python
from CrocoDash.grid import Grid

grid = Grid.from_projection(
    crs="EPSG:3995", resolution_m=50_000, name="arctic_50km",
    x_min=-1_000_000, x_max=1_000_000, y_min=-1_000_000, y_max=1_000_000,
)
```

User guide: {ref}`grids-polar`

```{eval-rst}
.. automethod:: CrocoDash.grid.Grid.from_projection
   :no-index:
```
:::

:::{tab-item} GridCreator (interactive)
You'd rather draw the domain on a map in Jupyter. It builds rectangular, rotated
and polar grids.

```python
%matplotlib ipympl
from CrocoDash.grid_creator import GridCreator

gc = GridCreator()
gc  # draw, then use gc.grid
```

User guide: {ref}`grids-creator`

```{eval-rst}
.. py:class:: CrocoDash.grid_creator.GridCreator(grid=None, working_dir=None)
   :no-index:

   Jupyter widget for drawing a MOM6 horizontal grid on a map. The grid you draw
   is ``.grid``; **Save Grid** writes it to ``GridLibrary/grid_<name>.nc``.

   :param grid: A latitude-longitude ``Grid`` to open for editing with sliders.
      Projected grids can't be opened this way.
   :param working_dir: Folder that holds ``GridLibrary/``. Defaults to the current
      directory.
```
:::

::::

## 2. Topography

Every method fills a `Topo(grid, min_depth)`; cells shallower than `min_depth`
(meters) become land.

::::{tab-set}

:::{tab-item} From a dataset (GEBCO)
A real domain: map a gridded bathymetry such as GEBCO onto your grid.

```python
from CrocoDash.topo import Topo

topo = Topo(grid, min_depth=9.5)
topo.set_from_dataset(
    "/path/to/gebco.nc", longitude_coordinate_name="lon",
    latitude_coordinate_name="lat", vertical_coordinate_name="elevation",
)
```

User guide: {ref}`topo-remap`

```{eval-rst}
.. automethod:: CrocoDash.topo.Topo.set_from_dataset
   :no-index:
```
:::

:::{tab-item} From a topo file
You already have a MOM6 topography file for this grid (or for a larger grid it was
cut from).

```python
from CrocoDash.topo import Topo

topo = Topo.from_topo_file(grid, "/path/to/ocean_topog.nc", min_depth=5.0)
```

User guide: {ref}`topo-load-file`

```{eval-rst}
.. automethod:: CrocoDash.topo.Topo.from_topo_file
   :no-index:
```
:::

:::{tab-item} Flat
An idealized or test case where the bottom shape doesn't matter.

```python
from CrocoDash.topo import Topo

topo = Topo(grid, min_depth=10.0)
topo.set_flat(1000.0)
```

User guide: {ref}`topo-flat`

```{eval-rst}
.. automethod:: CrocoDash.topo.Topo.set_flat
   :no-index:
```
:::

:::{tab-item} Synthetic shapes
An idealized basin with sloping sides, like MOM6's `bowl` and `spoon` configurations.

```python
from CrocoDash.topo import Topo

topo = Topo(grid, min_depth=10.0)
topo.set_bowl(max_depth=4000.0, dedge=500.0)  # or topo.set_spoon(...)
```

User guide: {ref}`topo-synthetic`

```{eval-rst}
.. automethod:: CrocoDash.topo.Topo.set_bowl
   :no-index:

.. automethod:: CrocoDash.topo.Topo.set_spoon
   :no-index:
```
:::

::::

**Then, if needed, edit by hand.** Whichever method you used, the
{py:class}`~CrocoDash.topo_editor.TopoEditor` widget fixes the result cell by cell:
open or block channels, remove isolated basins, change `min_depth`. Create the `Topo`
with `git=True` to get undo, redo and snapshots.

```python
%matplotlib ipympl
from CrocoDash.topo_editor import TopoEditor

TopoEditor(topo)
```

User guide: {ref}`topo-editor`

```{eval-rst}
.. autoclass:: CrocoDash.topo_editor.TopoEditor(topo, build_ui=True)
   :no-index:
   :no-members:
```

## 3. Vertical grid

Use `topo.max_depth` as the depth, so the grid reaches the deepest point.

::::{tab-set}

:::{tab-item} Uniform
Equal layer thicknesses. Simple, and fine for idealized and test cases.

```python
from CrocoDash.vgrid import VGrid

vgrid = VGrid.uniform(nk=10, depth=topo.max_depth)
```

User guide: {ref}`grids-vertical`

```{eval-rst}
.. automethod:: CrocoDash.vgrid.VGrid.uniform
   :no-index:
```
:::

:::{tab-item} Hyperbolic
Thin layers near the surface, thicker at depth: the usual choice for realistic
domains. `ratio` is the bottom layer's thickness over the top layer's.

```python
from CrocoDash.vgrid import VGrid

vgrid = VGrid.hyperbolic(nk=75, depth=topo.max_depth, ratio=20.0)
```

User guide: {ref}`grids-vertical`

```{eval-rst}
.. automethod:: CrocoDash.vgrid.VGrid.hyperbolic
   :no-index:
```
:::

:::{tab-item} From file
Reuse the layers of an existing run or of a vertical grid saved with `vgrid.write`.
The file arguments are `variable_name` (default `"dz"`) and `variable_type`.

```python
from CrocoDash.vgrid import VGrid

vgrid = VGrid.from_file("/path/to/vgrid.nc")
```

User guide: {ref}`grids-vertical`

```{eval-rst}
.. automethod:: CrocoDash.vgrid.VGrid.from_file
   :no-index:
```
:::

::::

## Next: pick a compset

With `grid`, `topo` and `vgrid` ready, choose the CESM components to run:
{ref}`explore-compsets`.
