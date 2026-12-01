# 1. Grids

The first step of every CrocoDash workflow is the domain: a horizontal grid
(`Grid`), a bathymetry (`Topo`) and a vertical grid (`VGrid`). This page covers
the two grids. Bathymetry sits between them, because it needs the horizontal grid
and its maximum depth sets the vertical grid; it has its own page,
[Bathymetry](1b_bathymetry.md).

```{mermaid}
flowchart LR
    HG["Horizontal grid<br/>(Grid)"] --> TP["Bathymetry<br/>(Topo)"] --> VG["Vertical grid<br/>(VGrid)"] --> C["Case(...)"]
```

Not sure which method you need? {ref}`explore-domain` walks through the choices.

The grid classes come from [mom6_forge](https://ncar.github.io/mom6_forge/) unchanged.
`CrocoDash.grid`, `CrocoDash.topo` and `CrocoDash.vgrid` re-export them, so
`from CrocoDash.grid import Grid` and `from mom6_forge.grid import Grid` give the same
class. Every parameter is listed in the {ref}`api-reference`.

Examples have a Python tab and, where a `crocodash create` config file can express
the same step, a YAML tab showing the matching section of the config (see the
{ref}`cli-reference`). Examples without a YAML tab are Python only.

(grids-horizontal)=
## Horizontal grid

{py:class}`~CrocoDash.grid.Grid` builds a regular latitude-longitude grid from the
domain's south-west corner, its extent and its resolution:

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
from CrocoDash.grid import Grid

grid = Grid(
    resolution=0.05,  # degrees
    xstart=278.0,     # western edge, degrees east
    lenx=3.0,         # longitude extent, degrees
    ystart=7.0,       # southern edge, degrees north
    leny=3.0,         # latitude extent, degrees
    name="panama1",
)
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
grid:
  resolution: 0.05
  xstart: 278.0
  lenx: 3.0
  ystart: 7.0
  leny: 3.0
  name: panama1
```
:::
::::

- Give either `resolution` or both `nx` and `ny` (the number of cells in each
  direction).
- `name` is required by `Case`: it becomes the CESM ocean grid name, so pick one
  that CESM doesn't already know.
- `grid.plot("tlat")` or `grid.plot("tarea")` draws a grid field on a map, a
  quick check that the domain is where you meant it.

For more grid-building mechanics, see the mom6_forge notebooks `1_spherical_grid`
and `2_equatorial_res` in the [mom6_forge docs](https://ncar.github.io/mom6_forge/).

(grids-pregenerated)=
## Pre-generated grids

Instead of building a grid, you can start from an existing MOM6 supergrid file
(`ocean_hgrid.nc`): either the whole file, or a regional piece of it.

(grids-load-files)=
### Load a supergrid file

Use {py:meth}`~CrocoDash.grid.Grid.from_supergrid` when you already have the
supergrid for your domain, from a previous run or a shared community grid:

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
from CrocoDash.grid import Grid

grid = Grid.from_supergrid("/path/to/ocean_hgrid.nc", name="nwa12")
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
grid:
  supergrid_path: /path/to/ocean_hgrid.nc
  name: nwa12
```
:::
::::

Without `name`, the grid takes the file name (here `ocean_hgrid`). The supergrid can
be rectilinear or curvilinear. On NCAR's GLADE, the Northwest Atlantic (NWA12)
supergrid is at
`/glade/campaign/cesm/cesmdata/inputdata/ocn/mom/croc/crocogallerydata/grids/nwa/ocean_hgrid.nc`.

(grids-subset-supergrid)=
### Subset a supergrid

Use {py:meth}`~CrocoDash.grid.Grid.subgrid_from_supergrid` to cut a regional domain
out of a global or basin-scale supergrid. Give the lower-left and upper-right
corners as `(lat, lon)`:

```python
from CrocoDash.grid import Grid

grid = Grid.subgrid_from_supergrid(
    path="/path/to/global_ocean_hgrid.nc",
    llc=(16.0, 192.0),  # lower-left corner (lat, lon)
    urc=(27.0, 209.0),  # upper-right corner (lat, lon)
    name="hawaii_2",
)
```

The corners snap to the nearest grid points, so the subgrid keeps the parent grid's
cells exactly. On NCAR's GLADE, a global 1/12° tripolar supergrid is at
`/glade/campaign/cesm/cesmdata/inputdata/ocn/mom/croc/crocogallerydata/grids/ocean_hgrid_trimmed.nc`.

The YAML recipe can't subset a grid: write the subgrid to a file with
`grid.write_supergrid("ocean_hgrid_hawaii.nc")` and point `supergrid_path` at it.

(grids-polar)=
## Polar and projected grids

Latitude-longitude cells get long and thin at high latitudes, and the narrow cells
force a short time step. For Arctic and Antarctic domains,
{py:meth}`~CrocoDash.grid.Grid.from_projection` builds a uniform grid in a map
projection (such as polar stereographic) and converts it to the geographic
coordinates MOM6 needs. Extents and resolution are in meters in the projection:

```python
from CrocoDash.grid import Grid

arctic_grid = Grid.from_projection(
    crs="EPSG:3995",        # Arctic polar stereographic
    x_min=-1_000_000, x_max=1_000_000,  # meters from the pole
    y_min=-1_000_000, y_max=1_000_000,
    resolution_m=50_000,    # 50 km
    name="arctic_50km",
)
print(arctic_grid.nx, arctic_grid.ny)
```

| CRS | Region |
|---|---|
| `"EPSG:3995"` | Arctic polar stereographic |
| `"EPSG:3031"` | Antarctic polar stereographic |

`crs` accepts anything pyproj understands: an EPSG string or integer, or a
`pyproj.CRS`. For example, a 3000 km × 3000 km Antarctic domain at 25 km:

```python
antarctic_grid = Grid.from_projection(
    crs="EPSG:3031",
    x_min=-1_500_000, x_max=1_500_000,
    y_min=-1_500_000, y_max=1_500_000,
    resolution_m=25_000,
    name="antarctic_25km",
)
```

### A rotated grid around a point

{py:meth}`~CrocoDash.grid.Grid.from_center` builds a rectangle of a given size
around a centre point, rotated clockwise from north by `angle_deg`. Use it to line a
boundary up with a coastline or an estuary mouth:

```python
grid = Grid.from_center(
    center_lat=29.0, center_lon=-89.5,
    width_m=200_000, height_m=150_000,
    resolution_m=2_000,
    angle_deg=30.0,
    name="delta_rotated",
)
```

Projected and rotated grids are Python only. To use one from a YAML config, write
it with `grid.write_supergrid(...)` and load it with `supergrid_path`.

(grids-creator)=
## Draw a grid interactively (GridCreator)

{py:class}`~CrocoDash.grid_creator.GridCreator` is a Jupyter widget for drawing a
grid on a map. Pick a method, press **Select Region**, then drag a rectangle or
click a centre point:

- **Lat/Lon Corners** builds a `Grid(...)` from the rectangle you drag.
- **From Center** builds a rotated grid with `Grid.from_center(...)`.
- **From Projection** switches the map to the chosen projection (for example
  EPSG:3995 or EPSG:3031) and builds a `Grid.from_projection(...)` grid, the
  interactive route to a polar grid.

```python
%matplotlib ipympl
from CrocoDash.grid_creator import GridCreator

gc = GridCreator()
gc
```

The grid you draw is `gc.grid`. **Save Grid** writes it to `GridLibrary/grid_<name>.nc`
in the working directory, which you can load later with `Grid.from_supergrid(...)`
or `supergrid_path`. Passing a lat-lon grid, `GridCreator(grid=grid)`, opens it for
editing with sliders. The mom6_forge notebook `6_demo_editors` walks through the
widget.

(grids-vertical)=
## Vertical grid

{py:class}`~CrocoDash.vgrid.VGrid` sets the layer thicknesses. Its total depth
normally comes from the bathymetry, `topo.max_depth` (see
[Bathymetry](1b_bathymetry.md)), so build the `Topo` first. In YAML, leaving out
`depth` uses the bathymetry's maximum depth.

**Uniform layers**, all the same thickness. Good for idealized and test cases:

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
from CrocoDash.vgrid import VGrid

vgrid = VGrid.uniform(nk=10, depth=topo.max_depth, name="panama1")
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
vgrid:
  type: uniform
  nk: 10
  name: panama1
  # depth: 1000.0   # optional; defaults to the bathymetry's maximum depth
```
:::
::::

**Hyperbolic layers**, thin near the surface and thicker at depth. `ratio` is the
bottom layer's thickness divided by the top layer's:

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
from CrocoDash.vgrid import VGrid

vgrid = VGrid.hyperbolic(nk=75, depth=topo.max_depth, ratio=20.0)
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
vgrid:
  type: hyperbolic
  nk: 75
  ratio: 20.0
```
:::
::::

**From a file**, such as the vertical grid of an existing run or one saved with
`vgrid.write(...)`:

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
from CrocoDash.vgrid import VGrid

vgrid = VGrid.from_file("/path/to/vgrid.nc", variable_name="dz")
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
vgrid:
  type: from_file
  filename: /path/to/vgrid.nc
  variable_name: dz
```
:::
::::

The file is netCDF. `variable_type` says what the variable holds:
`"layer_thickness"` (the default, `nk` values), `"cell_center"` (layer-centre depths,
`nk` values) or `"cell_interface"` (interface depths, `nk + 1` values).

Check the result with `vgrid.dz` (thicknesses), `vgrid.zl` (layer-centre depths) and
`vgrid.zi` (interface depths), for example:

```python
import matplotlib.pyplot as plt

for z in vgrid.zi:
    plt.axhline(z)
plt.gca().invert_yaxis()
plt.ylabel("Depth (m)")
```

To shape the vertical grid by eye, the
{py:class}`~CrocoDash.vgrid_creator.VGridCreator` widget has sliders for the number
of layers, depth and ratio: `VGridCreator(topo=topo)`. The grid you set is
`.vgrid`, and **Save VGrid** writes it to `VGridLibrary/`.

## Next step

With a `Grid`, `Topo` and `VGrid`, create the case: [Case Setup](2_case_setup.md).

```python
case = Case(ocn_grid=grid, ocn_topo=topo, ocn_vgrid=vgrid, ...)
```

## See also

- [Bathymetry](1b_bathymetry.md): the `Topo` between the two grids.
- {ref}`explore-domain`: which method fits your domain.
- {ref}`api-reference`: every parameter of `Grid`, `Topo` and `VGrid`.
- [mom6_forge documentation](https://ncar.github.io/mom6_forge/): narrative notebooks
  on grids, bathymetry and the editor widgets.
