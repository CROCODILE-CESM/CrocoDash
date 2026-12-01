# 1b. Bathymetry

The bathymetry (`Topo`) sits between the two grids: it needs a horizontal grid to
live on (see {ref}`Grids <grids-horizontal>`), and its maximum depth,
`topo.max_depth`, usually sets the depth of the vertical grid (see
{ref}`Grids <grids-vertical>`).

Not sure which method you need? {ref}`explore-domain` walks through the choices.

Every bathymetry starts as an empty {py:class}`~CrocoDash.topo.Topo` on a grid, which
one of the methods below then fills:

```python
from CrocoDash.topo import Topo

topo = Topo(grid, min_depth=9.5)
```

`min_depth` is in meters. Columns shallower than it become land. When a land mask
is set (as {py:meth}`~CrocoDash.topo.Topo.set_from_dataset` does), the mask decides
what is ocean instead, and ocean cells shallower than `min_depth` are set to 0.1 m
deeper than it.

`Topo` comes from [mom6_forge](https://ncar.github.io/mom6_forge/) unchanged. Its
bathymetry notebooks (`3_custom_bathy`, `4_ingest_landmask`, `5_modify_existing`,
`6_coarsen_existing`, `10_cressman_interpolation`) go deeper than this page. As on
the [Grids](1_grids.md) page, the YAML tabs show the `topo` section of a
`crocodash create` config ({ref}`cli-reference`).

(topo-remap)=
## From a bathymetry dataset

{py:meth}`~CrocoDash.topo.Topo.set_from_dataset` maps a gridded bathymetry dataset
such as [GEBCO](https://www.gebco.net/) onto your grid. Give it the file and the
names of its longitude, latitude and elevation variables:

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
  source:
    type: dataset
    bathymetry_path: /path/to/gebco.nc
    longitude_coordinate_name: lon
    latitude_coordinate_name: lat
    vertical_coordinate_name: elevation
```
:::
::::

On NCAR's GLADE, NCAR accounts can read GEBCO 2026 at
`/glade/campaign/cgd/oce/projects/CROCODILE/workshops/2026/CrocoDash/data/gebco_2026/GEBCO_2026.nc`.
The same folder has `GEBCO_2026_coarse_x8.nc`, eight times coarser, which is much
faster for quick tests.

`set_from_dataset` runs several steps: it compares the grid's resolution with the
dataset's, builds a land mask, maps the depths, and optionally fills small channels.
By default it picks the mask and depth methods for you and prints why. When your
grid cells are at least 12 times the dataset's spacing (and the dataset over your
domain isn't too large to process), it uses an ocean-fraction mask and ocean-aware
Cressman averaging, which keep land out of coastal depths; otherwise it uses the
Natural Earth coastline as the mask and regrids with xESMF. Look at the result and
fix details by hand afterwards (see {ref}`topo-editor`).

The main options (in YAML they go under `source` with the rest):

`fill_channels`
: `True` fills one-cell-wide channels and inland lakes. Default `False`.

`is_input_positive_below_msl`
: `True` when the dataset stores depth (positive down) rather than elevation
  (positive up, like GEBCO). Default `False`.

`mask_method`
: How to decide land and ocean: `"naturalearth"` (Natural Earth coastline),
  `"ocean_frac"` (fraction of ocean in each cell, from the dataset), `"dataset"`
  (wherever the mapped depth is deeper than `min_depth`), `"manual"` (a mask you
  set beforehand with `topo.user_mask = ...`), or `None` to choose automatically.

`depth_method`
: How to map depths: `"xesmf"` (regrid with xESMF), `"cressman"` (ocean-aware
  distance-weighted average), `"stats"` (mean of the dataset points in each cell),
  or `None` to choose automatically.

`regridding_method`
: The xESMF method when depths are regridded with xESMF. Default `"bilinear"`.

`nx_sub`, `ny_sub`, `mask_hmin`
: Sub-sampling factors and masking depth for the `"ocean_frac"` and `"stats"`
  methods. Computed from the two resolutions when left out.

(topo-editor)=
## Edit by hand (TopoEditor)

{py:class}`~CrocoDash.topo_editor.TopoEditor` is a Jupyter widget for fixing the
bathymetry cell by cell: deepen or block a channel, remove an isolated basin, smooth
a coastline. Open it on any `Topo`:

```python
%matplotlib ipympl
from CrocoDash.topo import Topo
from CrocoDash.topo_editor import TopoEditor

topo = Topo(grid, min_depth=9.5, git=True)
topo.set_from_dataset(...)  # or any other method on this page
TopoEditor(topo)
```

Double-click a cell, or select a rectangle, to set its depth or mark it land or
ocean. The editor also changes `min_depth`, shows the depth, mask or basin map, and
erases disconnected basins. Edits change `topo` in place, so pass the same object
to `Case`.

With `git=True`, every edit is recorded in a `TopoLibrary/` folder in the working
directory. That turns on **Undo** and **Redo**, named snapshots and branches, and
lets you reload the edited bathymetry later with
{py:meth}`~CrocoDash.topo.Topo.from_version_control`. With the default
`git=False`, the editor works but keeps no history.

The same fixes are available in code, for scripts and YAML-built cases you edit
afterwards: {py:meth}`~CrocoDash.topo.Topo.keep_largest_basin`,
{py:meth}`~CrocoDash.topo.Topo.erase_disconnected_basin`,
{py:meth}`~CrocoDash.topo.Topo.fill_inland_lakes_and_channels` and
{py:meth}`~CrocoDash.topo.Topo.edit_depth`. The mom6_forge notebook
`6_demo_editors` walks through the widget.

(topo-pregenerated)=
## Pre-generated or synthetic bathymetry

Three ways to get a `Topo` without mapping a dataset: load a file that already
matches your grid, use a flat bottom, or use an idealized shape.

(topo-load-file)=
### Load a topography file

Use {py:meth}`~CrocoDash.topo.Topo.from_topo_file` when you already have a MOM6
topography file for your grid, from a previous run or a shared community grid:

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
from CrocoDash.grid import Grid
from CrocoDash.topo import Topo

grid = Grid.from_supergrid("/path/to/ocean_hgrid.nc", name="nwa12")
topo = Topo.from_topo_file(grid, "/path/to/ocean_topog.nc", min_depth=5.0)
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
grid:
  supergrid_path: /path/to/ocean_hgrid.nc
  name: nwa12

topo:
  min_depth: 5.0
  source:
    type: from_file
    topo_file_path: /path/to/ocean_topog.nc
```
:::
::::

The file must hold a `depth` variable (positive down) on the grid's cells; in Python,
`varname=` reads another variable. If the file covers a larger grid and has `geolat`
and `geolon` variables, the piece matching your grid is cut out, so a grid made with
{py:meth}`~CrocoDash.grid.Grid.subgrid_from_supergrid` can reuse its parent's
topography. On NCAR's GLADE, the Northwest Atlantic (NWA12) pair is in
`/glade/campaign/cesm/cesmdata/inputdata/ocn/mom/croc/crocogallerydata/grids/nwa/`
(`ocean_hgrid.nc` and `ocean_topo.nc`).

(topo-flat)=
### Flat bottom

{py:meth}`~CrocoDash.topo.Topo.set_flat` gives every cell the same depth, useful for
idealized and test cases:

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
from CrocoDash.topo import Topo

topo = Topo(grid, min_depth=10.0)
topo.set_flat(1000.0)
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
topo:
  min_depth: 10.0
  source:
    type: flat
    depth: 1000.0
```
:::
::::

(topo-synthetic)=
### Idealized shapes

`Topo` can also build the idealized basins of MOM6's `TOPO_CONFIG` options. These
are Python only:

```python
topo = Topo(grid, min_depth=10.0)
topo.set_bowl(max_depth=4000.0, dedge=500.0)
```

- {py:meth}`~CrocoDash.topo.Topo.set_bowl`: deepest in the middle, shoaling to
  `dedge` at all four edges.
- {py:meth}`~CrocoDash.topo.Topo.set_spoon`: shoals to `dedge` at the east, west
  and north edges, and stays deep at the south edge.
- {py:meth}`~CrocoDash.topo.Topo.apply_ridge`: raises a north-south ridge on the
  current depths, `height` meters high and `width` degrees of longitude wide,
  centred on longitude `lon`, from row `ilat[0]` up to row `ilat[1]`.

`expdecay` (meters, default 400 km) sets how quickly the bowl and spoon slopes
deepen away from the edges.

## Next step

Build the vertical grid from `topo.max_depth`: {ref}`Vertical grid <grids-vertical>`.
Then create the case: [Case Setup](2_case_setup.md).
