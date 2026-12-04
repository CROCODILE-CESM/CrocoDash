# Domain: grid, bathymetry and vertical grid

Build the horizontal grid, then the bathymetry, then the vertical grid. YAML tabs show the
matching {ref}`recipe <cli-recipe>` section; no YAML tab means Python only.

(grids-horizontal)=
## Horizontal grid

{py:class}`~CrocoDash.grid.Grid` builds a regular latitude-longitude grid from its
south-west corner, extent and resolution, all in degrees.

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

- Give `resolution`, or both `nx` and `ny`.
- `name` is required: it becomes the CESM ocean grid name, so pick a new one.
- `grid.plot("tlat")` checks the domain is where you meant it.

(grids-pregenerated)=
### Pre-generated grids

Start from an existing MOM6 supergrid file (`ocean_hgrid.nc`), whole or in part.

(grids-load-files)=
#### Load a supergrid file

{py:meth}`~CrocoDash.grid.Grid.from_supergrid` loads a rectilinear or curvilinear
supergrid.

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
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

- Without `name`, the grid takes the file name (`ocean_hgrid`).
- To use a Python-only grid (subset, projected, rotated) in YAML, save it with
  `grid.write_supergrid("ocean_hgrid.nc")` and load it this way.
- On GLADE, the Northwest Atlantic (NWA12) `ocean_hgrid.nc` and `ocean_topo.nc` are in
  `/glade/campaign/cesm/cesmdata/inputdata/ocn/mom/croc/crocogallerydata/grids/nwa/`.

(grids-subset-supergrid)=
#### Subset a supergrid

{py:meth}`~CrocoDash.grid.Grid.subgrid_from_supergrid` cuts a region out of a larger
supergrid. Corners are `(lat, lon)` and snap to the parent's grid points.

```python
grid = Grid.subgrid_from_supergrid(
    path="/path/to/global_ocean_hgrid.nc",
    llc=(16.0, 192.0),  # lower-left corner (lat, lon)
    urc=(27.0, 209.0),  # upper-right corner (lat, lon)
    name="hawaii_2",
)
```

On GLADE, a global 1/12° tripolar supergrid is
`/glade/campaign/cesm/cesmdata/inputdata/ocn/mom/croc/crocogallerydata/grids/ocean_hgrid_trimmed.nc`.

(grids-polar)=
### Polar and projected grids

{py:meth}`~CrocoDash.grid.Grid.from_projection` builds a uniform grid in a map
projection, avoiding the thin high-latitude cells that force a short time step. Extents
and resolution are in meters.

```python
arctic_grid = Grid.from_projection(
    crs="EPSG:3995",        # Arctic polar stereographic
    x_min=-1_000_000, x_max=1_000_000,  # meters from the pole
    y_min=-1_000_000, y_max=1_000_000,
    resolution_m=50_000,    # 50 km
    name="arctic_50km",
)
```

`crs` takes anything pyproj does: `"EPSG:3995"` (Arctic), `"EPSG:3031"` (Antarctic), an
integer EPSG code or a `pyproj.CRS`.

{py:meth}`~CrocoDash.grid.Grid.from_center` builds a rectangle around a centre point,
rotated clockwise from north by `angle_deg`, e.g. to line a boundary up with a coast.

```python
grid = Grid.from_center(
    center_lat=29.0, center_lon=-89.5,
    width_m=200_000, height_m=150_000,
    resolution_m=2_000,
    angle_deg=30.0,
    name="delta_rotated",
)
```

(grids-creator)=
### Draw a grid interactively (GridCreator)

{py:class}`~CrocoDash.grid_creator.GridCreator` is a Jupyter widget for drawing a grid on
a map.

```python
%matplotlib ipympl
from CrocoDash.grid_creator import GridCreator

gc = GridCreator()
gc
```

- Pick a method (**Lat/Lon Corners**, **From Center** or **From Projection**), press
  **Select Region**, then draw.
- The result is `gc.grid`. **Save Grid** writes `GridLibrary/grid_<name>.nc`.
- `GridCreator(grid=grid)` opens a lat-lon grid for editing.

## Bathymetry

Every method fills a {py:class}`~CrocoDash.topo.Topo` made on the grid,
`Topo(grid, min_depth=9.5)`.

- `min_depth` is in meters. Shallower columns become land.
- With a land mask (as {py:meth}`~CrocoDash.topo.Topo.set_from_dataset` makes), the mask
  decides land instead, and shallower ocean cells are set 0.1 m deeper than `min_depth`.

(topo-remap)=
### From a bathymetry dataset

{py:meth}`~CrocoDash.topo.Topo.set_from_dataset` maps a gridded dataset such as
[GEBCO](https://www.gebco.net/) onto the grid.

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
from CrocoDash.topo import Topo

topo = Topo(grid, min_depth=9.5)
topo.set_from_dataset(
    bathymetry_path="/path/to/gebco.nc",
    longitude_coordinate_name="lon",
    latitude_coordinate_name="lat",
    vertical_coordinate_name="elevation",
)
topo.masked_depth.plot()
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
topo:
  min_depth: 9.5
  source: from_dataset
  bathymetry_path: /path/to/gebco.nc
  longitude_coordinate_name: lon
  latitude_coordinate_name: lat
  vertical_coordinate_name: elevation
```
:::
::::

- On GLADE, GEBCO 2026 is
  `/glade/campaign/cgd/oce/projects/CROCODILE/workshops/2026/CrocoDash/data/gebco_2026/GEBCO_2026.nc`.
  `GEBCO_2026_coarse_x8.nc` in the same folder is 8× coarser, for quick tests.
- By default it picks the mask and depth methods and prints why: an ocean-fraction mask
  with Cressman averaging when grid cells are at least 12× the dataset spacing, otherwise
  the Natural Earth coastline with xESMF.

Options (in YAML, under `source`); the rest are in
{py:meth}`~CrocoDash.topo.Topo.set_from_dataset`:

| Option | Meaning |
|---|---|
| `is_input_positive_below_msl` | `True` if the dataset stores depth (positive down), not elevation like GEBCO. |
| `fill_channels` | `True` fills one-cell channels and inland lakes. |
| `mask_method` | `"naturalearth"`, `"ocean_frac"`, `"dataset"`, `"manual"` (set `topo.user_mask` first), or `None` (auto). |
| `depth_method` | `"xesmf"`, `"cressman"`, `"stats"` (cell mean), or `None` (auto). |

(topo-editor)=
### Edit by hand (TopoEditor)

{py:class}`~CrocoDash.topo_editor.TopoEditor` is a Jupyter widget for cell-by-cell fixes:
open or block channels, remove isolated basins, smooth coastlines.

```python
%matplotlib ipympl
from CrocoDash.topo import Topo
from CrocoDash.topo_editor import TopoEditor

topo = Topo(grid, min_depth=9.5, git=True)
topo.set_from_dataset(...)  # or any other method on this page
TopoEditor(topo)
```

- Double-click a cell or select a rectangle to set its depth, land or ocean.
- Edits change `topo` in place: pass the same object to `Case`.
- `git=True` records edits in `TopoLibrary/`, which enables **Undo**, **Redo**, snapshots,
  branches and {py:meth}`~CrocoDash.topo.Topo.from_version_control`. The default
  `git=False` keeps no history.
- The same fixes in code: {py:meth}`~CrocoDash.topo.Topo.keep_largest_basin`,
  {py:meth}`~CrocoDash.topo.Topo.erase_disconnected_basin`,
  {py:meth}`~CrocoDash.topo.Topo.fill_inland_lakes_and_channels`,
  {py:meth}`~CrocoDash.topo.Topo.edit_depth`.

(topo-pregenerated)=
### Pre-generated or synthetic bathymetry

Skip the dataset: load a matching file, or use a flat or idealized bottom.

(topo-load-file)=
#### Load a topography file

{py:meth}`~CrocoDash.topo.Topo.from_topo_file` loads an existing MOM6 topography file.

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
topo = Topo.from_topo_file(grid, "/path/to/ocean_topo.nc", min_depth=5.0)
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
topo:
  min_depth: 5.0
  source: depth_via_topog_file
  file_path: /path/to/ocean_topo.nc
```
:::
::::

- The file needs a `depth` variable (positive down). In Python, `varname=` reads another.
- A file for a larger grid with `geolat` and `geolon` is cut to your grid, so a
  {ref}`subset grid <grids-subset-supergrid>` can reuse its parent's topography.

(topo-flat)=
#### Flat bottom

{py:meth}`~CrocoDash.topo.Topo.set_flat` gives every cell one depth, for idealized and
test cases.

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
topo = Topo(grid, min_depth=10.0)
topo.set_flat(1000.0)
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
topo:
  min_depth: 10.0
  source: flat
  D: 1000.0
```
:::
::::

(topo-synthetic)=
#### Idealized shapes

Basins like MOM6's `TOPO_CONFIG` options.

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
topo = Topo(grid, min_depth=10.0)
topo.set_bowl(max_depth=4000.0, dedge=500.0)
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
topo:
  min_depth: 10.0
  source: bowl          # or spoon
  max_depth: 4000.0
  dedge: 500.0
```
:::
::::

- {py:meth}`~CrocoDash.topo.Topo.set_bowl`: deepest in the middle, shoaling to `dedge` at
  all four edges.
- {py:meth}`~CrocoDash.topo.Topo.set_spoon`: like the bowl, but stays deep at the south
  edge.
- {py:meth}`~CrocoDash.topo.Topo.apply_ridge`: adds a north-south ridge, `height` m high
  and `width` degrees wide, centred on `lon`, from row `ilat[0]` to `ilat[1]`.
- `expdecay` (meters, default 400 km) sets how fast bowl and spoon slopes deepen away from
  the edges.

(grids-vertical)=
## Vertical grid

{py:class}`~CrocoDash.vgrid.VGrid` sets the layer thicknesses. Its depth is normally
`topo.max_depth`, which YAML uses when `depth` is left out.

**Uniform**: equal layers, for idealized and test cases.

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
```
:::
::::

**Hyperbolic**: thin near the surface, thick at depth. `ratio` is bottom over top layer
thickness.

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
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

**From a netCDF file**, e.g. an existing run's or one saved with `vgrid.write(...)`.
`variable_type` is `"layer_thickness"` (default, `nk` values), `"cell_center"` (`nk`) or
`"cell_interface"` (`nk + 1`).

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
vgrid = VGrid.from_file("/path/to/vgrid.nc", variable_name="dz")
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
vgrid:
  type: from_vgrid_file
  file_path: /path/to/vgrid.nc
  variable_name: dz
```
:::
::::

- Check the result with `vgrid.dz`, `vgrid.zl` and `vgrid.zi` (thicknesses, centre and
  interface depths).
- {py:class}`~CrocoDash.vgrid_creator.VGridCreator` (`VGridCreator(topo=topo)`) sets
  layers, depth and ratio with sliders. The result is `.vgrid`; **Save VGrid** writes to
  `VGridLibrary/`.

## Next step

Pass all three to `Case` ({doc}`create_case`):

```python
case = Case(ocn_grid=grid, ocn_topo=topo, ocn_vgrid=vgrid, ...)
```

The classes come from [mom6_forge](https://ncar.github.io/mom6_forge/), whose notebooks go
deeper.
