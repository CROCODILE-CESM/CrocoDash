# 3a. Configure forcings

{py:meth}`case.configure_forcings(...) <CrocoDash.case.Case.configure_forcings>`
declares every forcing your case needs: initial and open boundary conditions, plus tides,
chlorophyll, runoff, biogeochemistry, sea ice and waves when you use them. It checks your
choices, writes the CESM settings, and records the plan for
[process forcings](3b_process_forcings.md), which fetches and regrids the data. Call it
after creating the `Case` and before `process_forcings`.

## How it works

Your compset decides which forcing types are required and which are optional. Every keyword
argument you pass goes to whichever forcing type takes it. A required type that is missing
an argument stops the call with an error naming it. An optional type turns on when you pass
all of its required arguments, and stays off otherwise. A few types are ruled out by the
compset: chlorophyll is not allowed with MARBL.

:::{tip}
- {ref}`explore-compsets`: see exactly what your compset needs and get a ready-to-paste call.
- {ref}`forcing-reference`: every argument of every forcing type, with its default.
:::

Each section below shows the same call in Python and as the `forcings:` section of a
`crocodash create` YAML config (see [the CLI page](cli.md)). The YAML keys are passed to
`configure_forcings` unchanged.

When you create a `Case`, CrocoDash prints the forcing types your compset requires. To list
them, and the optional ones, yourself:

```python
from CrocoDash.forcing.base import ForcingConfigRegistry

compset = case.compset_lname
required = ForcingConfigRegistry.find_required_configurators(compset)
optional = [
    c for c in ForcingConfigRegistry.find_valid_configurators(compset) if c not in required
]
for cfg in required + optional:
    print(cfg.name, ForcingConfigRegistry.get_user_args(cfg))
```

These lists name only arguments without a default. Some of them, such as `boundaries` and
`product_name`, already have defaults on `configure_forcings`, and a few defaulted ones are
checked later (WW3 needs `ww3_obc_product_name`). {ref}`explore-compsets` has the full
picture.

(forcings-date-range)=
## Date range and boundaries

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
case.configure_forcings(
    date_range=["2020-01-01 00:00:00", "2020-01-09 00:00:00"],
    boundaries=["south", "east", "west"],
)
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
forcings:
  date_range: ["2020-01-01 00:00:00", "2020-01-09 00:00:00"]
  boundaries: [south, east, west]
```
:::
::::

`date_range` is the one argument every case needs: the start and end of the forcing, as two
date strings. The initial condition is taken at the start date and the boundary conditions
cover the whole range. It also sets the run itself: `RUN_STARTDATE`, `STOP_OPTION="ndays"`
and `STOP_N` (the number of days in the range), and `CALENDAR` from the data product. Tides
and the DATM stream years take their reference dates from it.

`boundaries` lists the open sides of your domain, from `south`, `north`, `west` and `east`.
The default is all four; leave out sides that are entirely land. Tides and WW3 use the same
sides.

Without product arguments, the ocean data comes from GLORYS through
`get_glorys_data_script_for_cli` (see the next section).
Reference: {ref}`forcing-ref-conditions`.

(forcings-data-products)=
## Initial and boundary conditions: choosing a data product

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
case.configure_forcings(
    date_range=["2020-01-01 00:00:00", "2020-01-09 00:00:00"],
    product_name="GLORYS",
    function_name="get_glorys_data_from_rda",
)
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
forcings:
  date_range: ["2020-01-01 00:00:00", "2020-01-09 00:00:00"]
  product_name: GLORYS
  function_name: get_glorys_data_from_rda
```
:::
::::

`product_name` picks the dataset and `function_name` picks how CrocoDash gets it (the access
method). Product names are not case-sensitive.

| `product_name` | `function_name` | What you need |
|---|---|---|
| `GLORYS` | `get_glorys_data_script_for_cli` (default) | A Copernicus Marine account. `process_forcings` writes `get_glorys_data.sh` and stops; log in once with `copernicusmarine login`, run the script in the CrocoDash environment, then run `process_forcings` again |
| `GLORYS` | `get_glorys_data_from_cds_api` | A Copernicus Marine account (`copernicusmarine login` once). Downloads directly |
| `GLORYS` | `get_glorys_data_from_rda` | NCAR GLADE only: reads NCAR's copy of GLORYS. No account |
| `cesm_pop_output` | `get_cesm_single_variable_data` | CESM POP time-series output. The default `dataset_path` is a CESM-HR FOSI-BGC run on GLADE. Carries MARBL tracers |
| `cesm_mom_output` | `get_mom6_output_data`, `get_mom6_single_variable_data` | Output of a parent MOM6 run, for nesting. Pass `dataset_path` and `data_freq` in `function_overrides` |
| `reference_ocean` | `get_reference_ocean_data` | Nothing. Synthetic data, fast, works anywhere. Carries MARBL tracers |

[Datasets](datasets.md) lists every product and access method.

### Quick test with synthetic data

For a first run, or to test the workflow without waiting for downloads, use the synthetic
`reference_ocean` product. It needs no network, no account and no GLADE access:

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
case.configure_forcings(
    date_range=["2020-01-01 00:00:00", "2020-01-09 00:00:00"],
    product_name="reference_ocean",
    function_name="get_reference_ocean_data",
)
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
forcings:
  date_range: ["2020-01-01 00:00:00", "2020-01-09 00:00:00"]
  product_name: reference_ocean
  function_name: get_reference_ocean_data
```
:::
::::

The same goes for the other components: `reference_ice` for CICE and `reference_waves` for
WW3 (see below).

### Changing an access method's defaults

`function_overrides` changes an access method's optional arguments, for example to read a
CESM2 Large Ensemble member instead of the default CESM-HR run:

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
case.configure_forcings(
    date_range=["2000-01-01 00:00:00", "2000-02-01 00:00:00"],
    product_name="cesm_pop_output",
    function_name="get_cesm_single_variable_data",
    function_overrides={
        "dataset_path": "/gdex/data/d651056/CESM2-LE/ocn/proc/tseries/month_1",
        "member": "LE2-1001.001",
    },
)
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
forcings:
  date_range: ["2000-01-01 00:00:00", "2000-02-01 00:00:00"]
  product_name: cesm_pop_output
  function_name: get_cesm_single_variable_data
  function_overrides:
    dataset_path: /gdex/data/d651056/CESM2-LE/ocn/proc/tseries/month_1
    member: LE2-1001.001
```
:::
::::

Only arguments that have a default can be overridden; any other key raises an error.

### Finding products and access methods

{py:class}`~CrocoDash.raw_data_access.registry.ProductRegistry` lists what is available:

```python
from CrocoDash.raw_data_access.registry import ProductRegistry

ProductRegistry.load()
ProductRegistry.list_products()                # every registered product
ProductRegistry.list_access_methods("GLORYS")  # the access methods of one product
ProductRegistry.get_function_default_args(     # what function_overrides can change
    "cesm_pop_output", "get_cesm_single_variable_data"
)
```

The same module downloads data that is not forcing, such as GEBCO bathymetry or the
SeaWIFS chlorophyll used below. See [Datasets](datasets.md).

(forcings-tides)=
## Tides

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
case.configure_forcings(
    date_range=["2020-01-01 00:00:00", "2020-01-09 00:00:00"],
    tidal_constituents=["M2", "S2", "K1", "O1"],
    tpxo_elevation_filepath="/path/to/h_tpxo9.v1.nc",
    tpxo_velocity_filepath="/path/to/u_tpxo9.v1.nc",
)
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
forcings:
  date_range: ["2020-01-01 00:00:00", "2020-01-09 00:00:00"]
  tidal_constituents: [M2, S2, K1, O1]
  tpxo_elevation_filepath: /path/to/h_tpxo9.v1.nc
  tpxo_velocity_filepath: /path/to/u_tpxo9.v1.nc
```
:::
::::

Tides are optional for every compset and turn on when you pass all three arguments.
CrocoDash regrids the TPXO tidal elevation and velocity onto each open boundary and turns
on MOM6's tidal forcing, with the start of `date_range` as the tidal reference date. The
supported constituents are `M2`, `S2`, `N2`, `K2`, `K1`, `O1`, `P1`, `Q1`, `MM` and `MF`.

TPXO files are available on request from [tpxo.net](https://www.tpxo.net/global). On NCAR
GLADE (Derecho and Casper), use
`/glade/campaign/cesm/cesmdata/inputdata/ocn/mom/croc/crocogallerydata/tpxo/h_tpxo9.v1.nc`
and `.../tpxo/u_tpxo9.v1.nc`.
Reference: {ref}`forcing-ref-tides`.

(forcings-chlorophyll)=
## Chlorophyll

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
case.configure_forcings(
    date_range=["2020-01-01 00:00:00", "2020-01-09 00:00:00"],
    chl_processed_filepath="/path/to/SeaWIFS.L3m.MC.CHL.chlor_a.0.25deg.nc",
)
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
forcings:
  date_range: ["2020-01-01 00:00:00", "2020-01-09 00:00:00"]
  chl_processed_filepath: /path/to/SeaWIFS.L3m.MC.CHL.chlor_a.0.25deg.nc
```
:::
::::

Chlorophyll sets how deep shortwave radiation penetrates. CrocoDash interpolates a
processed global SeaWIFS climatology onto your grid and sets `CHL_FROM_FILE`, `CHL_FILE`,
`VAR_PEN_SW` and `PEN_SW_NBANDS` in MOM6. It is optional, and not allowed with MARBL.

On GLADE the global file is
`/glade/campaign/cesm/cesmdata/inputdata/ocn/mom/croc/chl/data/SeaWIFS.L3m.MC.CHL.chlor_a.0.25deg.nc`.
Elsewhere, write a download script (it needs only `curl`):

```python
from CrocoDash.raw_data_access.datasets.seawifs import SeaWIFS

SeaWIFS.get_processed_global_seawifs_script_for_cli(
    output_folder="/path/to/data",
    output_filename="SeaWIFS.L3m.MC.CHL.chlor_a.0.25deg.nc",
)
# then run /path/to/data/get_processed_seawifs.sh
```

:::{caution}
The climatology resolves estuaries and similar small features poorly. If you have a better
product, replace the generated file that `CHL_FILE` names.
:::

Reference: {ref}`forcing-ref-chl`.

(forcings-runoff)=
## Runoff

River runoff adds fresh water at the ocean surface. There are two routes:

- {ref}`forcings-runoff-compset`: GLOFAS runoff, which ships with CESM. Start here.
- {ref}`forcings-runoff-custom`: your own runoff dataset (advanced).

(forcings-runoff-compset)=
### GLOFAS runoff through the compset

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
case.configure_forcings(
    date_range=["2020-01-01 00:00:00", "2020-01-09 00:00:00"],
    # Optional: smoothing of the runoff-to-ocean map, in km. Give both or neither.
    rmax=20,
    fold=40,
)
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
forcings:
  date_range: ["2020-01-01 00:00:00", "2020-01-09 00:00:00"]
  rmax: 20
  fold: 40
```
:::
::::

Runoff is required for any compset with data runoff (`DROF`). Every regional compset
alias uses GLOFAS (`DROF%GLOFAS`); choose the compset when you create the `Case` (see
{ref}`explore-compsets`). There is nothing you must pass: CrocoDash builds the
runoff-to-ocean map from the runoff grid's ESMF mesh, which it takes from the compset.

`rmax` and `fold` are the smoothing radius and e-folding length of that map, in km. Left
out, CrocoDash picks them from your ocean grid's resolution (`rmax` about five grid cells,
`fold` twice that). On a large or fine grid, a smaller `rmax` keeps the map small enough to
build. Pass `rof_esmf_mesh_filepath` only to build the map from another mesh.
Reference: {ref}`forcing-ref-runoff`.

(forcings-runoff-custom)=
### Custom runoff product (advanced)

To force with your own runoff data, keep a GLOFAS compset and point its DROF stream at your
files. This is CESM configuration that CrocoDash does not check, so expect to iterate.

1. **Make an ESMF mesh for your data's grid.** For a regular lat-lon grid, build a matching
   `Grid` and write its mesh:

   ```python
   from CrocoDash.grid import Grid
   from CrocoDash.topo import Topo

   grid = Grid(lenx=360, leny=150, ystart=-60, resolution=0.1, cyclic_x=True, name="myrunoff")
   topo = Topo(grid, min_depth=0)
   topo.set_flat(10)  # every cell wet
   topo.write_esmf_mesh("/path/to/myrunoff_mesh.nc")
   ```

2. **Point the DROF stream at your data.** CESM builds `drof.streams.xml` from its own stream
   definitions on every build, so override the GLOFAS stream in `user_nl_drof_streams` in the
   case directory. The data variable must be liquid runoff in kg m-2 s-1:

   ```text
   rof.glofas:meshfile = /path/to/myrunoff_mesh.nc
   rof.glofas:datafiles = /path/to/myrunoff_2020.nc
   rof.glofas:datavars = my_runoff_var Forr_rofl
   rof.glofas:year_first = 2020
   rof.glofas:year_last = 2020
   rof.glofas:year_align = 2020
   ```

   Lines you write outside CrocoDash's marked blocks take precedence over the stream years
   CrocoDash sets.

3. **Make the runoff grid your mesh**, from the case directory:

   ```bash
   ./xmlchange ROF_DOMAIN_MESH=/path/to/myrunoff_mesh.nc
   ./xmlchange ROF_NX=3600,ROF_NY=1500
   ```

4. **Build the runoff-to-ocean map from your mesh:**

   ::::{tab-set}
   :sync-group: interface

   :::{tab-item} Python
   :sync: python
   ```python
   case.configure_forcings(
       date_range=["2020-01-01 00:00:00", "2020-01-09 00:00:00"],
       rof_esmf_mesh_filepath="/path/to/myrunoff_mesh.nc",
   )
   ```
   :::

   :::{tab-item} YAML
   :sync: yaml
   ```yaml
   forcings:
     date_range: ["2020-01-01 00:00:00", "2020-01-09 00:00:00"]
     rof_esmf_mesh_filepath: /path/to/myrunoff_mesh.nc
   ```
   :::
   ::::

(forcings-bgc)=
## Biogeochemistry (MARBL)

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
case.configure_forcings(
    date_range=["2000-01-01 00:00:00", "2000-02-01 00:00:00"],
    product_name="cesm_pop_output",
    function_name="get_cesm_single_variable_data",
    marbl_ic_filepath="/path/to/ecosys_jan_IC_omip_latlon_1x1_180W_c231221.nc",
    # Optional, needs GLOFAS runoff in the compset:
    global_river_nutrients_filepath="/path/to/river_nutrients.GNEWS_GNM.glofas.20250916.64bit.nc",
)
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
forcings:
  date_range: ["2000-01-01 00:00:00", "2000-02-01 00:00:00"]
  product_name: cesm_pop_output
  function_name: get_cesm_single_variable_data
  marbl_ic_filepath: /path/to/ecosys_jan_IC_omip_latlon_1x1_180W_c231221.nc
  global_river_nutrients_filepath: /path/to/river_nutrients.GNEWS_GNM.glofas.20250916.64bit.nc
```
:::
::::

With MARBL in the compset (`MOM6%REGIONAL%MARBL-BIO`, see
{ref}`choosing a MARBL compset <case-marbl>`), the forcing covers four more things:

- **Boundary tracers.** The `product_name` you choose for the initial and boundary
  conditions must provide the MARBL tracers too. `cesm_pop_output` does (real data), and so
  does `reference_ocean` (synthetic, for tests). GLORYS does not, and is rejected.
- **Initial tracers** (`marbl_ic_filepath`, required): a global MARBL initial-condition
  file, copied into the case.
- **Iron sources** (nothing to pass): CrocoDash writes the iron source file MARBL reads,
  with every source (sediment, reductive sediment, vents) set to zero.
- **River nutrients** (`global_river_nutrients_filepath`, optional): river nutrient fluxes,
  regridded with the runoff map. It needs a compset with both MARBL and DROF, and a file on
  the runoff grid (the file below is on the GLOFAS grid). Without it, MOM6 reads no river
  fluxes.

Chlorophyll is not allowed with MARBL.

On GLADE, the files are
`/glade/campaign/cesm/cesmdata/inputdata/ocn/mom/croc/crocogallerydata/bgc/ecosys_jan_IC_omip_latlon_1x1_180W_c231221.nc`
(initial tracers) and
`/glade/campaign/cesm/cesmdata/inputdata/ocn/mom/croc/rof/river_nutrients/river_nutrients.GNEWS_GNM.glofas.20250916.64bit.nc`
(river nutrients). The default `dataset_path` of `cesm_pop_output` is a monthly CESM-HR
FOSI-BGC run on GLADE; elsewhere, pass your own in `function_overrides`.
Reference: {ref}`forcing-ref-bgc`, {ref}`forcing-ref-bgcic`,
{ref}`forcing-ref-bgcironforcing`, {ref}`forcing-ref-bgcrivernutrients`.

(forcings-cice)=
## Sea ice (CICE)

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
case.configure_forcings(
    date_range=["2020-01-01 00:00:00", "2020-01-09 00:00:00"],
    restore_ice=True,
    cice_product_name="cice_restart",
    cice_function_name="get_cice_restart_subset",
    cice_function_args={
        "restart_path": "/path/to/global.cice.r.0201-01-01-00000.nc",
        "grid_path": "/path/to/cice_grid.nc",
    },
)
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
forcings:
  date_range: ["2020-01-01 00:00:00", "2020-01-09 00:00:00"]
  restore_ice: true
  cice_product_name: cice_restart
  cice_function_name: get_cice_restart_subset
  cice_function_args:
    restart_path: /path/to/global.cice.r.0201-01-01-00000.nc
    grid_path: /path/to/cice_grid.nc
```
:::
::::

With CICE in the compset (see {ref}`choosing a CICE compset <case-cice>`), CrocoDash always sets regional boundaries
in `user_nl_cice` (zero-gradient, upwind advection). Restoring at the boundaries is
optional. To turn it on, pass all three of `restore_ice=True`, `cice_product_name` and
`cice_function_name`; passing only some of them is an error. CrocoDash then writes one
static file: your domain plus a one-cell halo, taken from the product. CICE starts from it
and restores the halo toward it. Pass none of the three and CICE starts from its default
state, with no restoring.

| `cice_product_name` | `cice_function_name` | What you need |
|---|---|---|
| `cice_restart` | `get_cice_restart_subset` | A global CICE restart (`*.cice.r.*.nc`) and its CICE grid file, passed in `cice_function_args` as `restart_path` and `grid_path` |
| `reference_ice` | `get_reference_ice_data` | Nothing. Synthetic ice, for tests and demos; leave out `cice_function_args` |

Reference: {ref}`forcing-ref-cice`.

(forcings-ww3)=
## Waves (WW3)

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
case.configure_forcings(
    date_range=["2020-01-01 00:00:00", "2020-01-09 00:00:00"],
    ww3_obc_product_name="CESM-WW3-JRA",
    ww3_obc_function_name="get_cesm_ww3_jra_spectra",
)
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
forcings:
  date_range: ["2020-01-01 00:00:00", "2020-01-09 00:00:00"]
  ww3_obc_product_name: CESM-WW3-JRA
  ww3_obc_function_name: get_cesm_ww3_jra_spectra
```
:::
::::

With WW3 in the compset (see {ref}`choosing a WW3 compset <case-ww3>`), `ww3_obc_product_name` is required: it names
where the wave spectra on the open boundaries come from. Pass `"none"` (and no function
name) to run without boundary spectra; the boundary then stays calm. Spectra are made for
the same `boundaries` as the ocean.

| `ww3_obc_product_name` | `ww3_obc_function_name` | What you need |
|---|---|---|
| `CESM-WW3-JRA` | `get_cesm_ww3_jra_spectra` | NCAR GLADE only. Reads a global JRA-forced CESM/WW3 run, so its winds match a JRA-forced regional case. No account. The default run is useful from about 2018-12-01 |
| `era5_wave_spectra` | `get_era5_2d_spectra` | A Copernicus Climate Data Store (CDS) API key with access to `reanalysis-era5-complete`, in `~/.cdsapirc_era5` |
| `reference_waves` | `get_reference_wave_spectra` | Nothing. Synthetic spectra, for tests and demos |
| `none` | (leave out) | Nothing. No boundary spectra |

`ww3_obc_function_overrides` changes the access method's optional arguments, as
`function_overrides` does for the ocean. `get_step_days` and `regrid_step_days` split the
fetch and regrid steps into chunks of that many days; small chunks help with slow,
rate-limited services such as CDS, and a rerun skips chunks already on disk:

```python
case.configure_forcings(
    date_range=["2020-01-01 00:00:00", "2020-01-09 00:00:00"],
    ww3_obc_product_name="era5_wave_spectra",
    ww3_obc_function_name="get_era5_2d_spectra",
    ww3_obc_function_overrides={"cdsapi_rc_path": "~/.cdsapirc_cds"},
    get_step_days=1,
)
```

:::{note}
`era5_wave_spectra` needs its own CDS key, separate from the one GLOFAS downloads use.
Register at [cds.climate.copernicus.eu](https://cds.climate.copernicus.eu), accept the
`reanalysis-era5-complete` licence under "Terms of use", and write your credentials to
`~/.cdsapirc_era5` (or another file named by `cdsapi_rc_path`):

```text
url: https://cds.climate.copernicus.eu/api
key: <UID>:<API-key>
```
:::

`configure_forcings` points `WW3_GRID_INP_DIR` at the case's wave input directory
(`<inputdir>/wav`). `process_forcings` writes one spectrum file per boundary station
there, with the `spec.list` and `ww3_bounc.nml` that read them.
Reference: {ref}`forcing-ref-ww3`.

(forcings-stream-years)=
## Atmosphere and runoff stream years

::::{tab-set}
:sync-group: interface

:::{tab-item} Python
:sync: python
```python
case.configure_forcings(
    date_range=["2020-01-01 00:00:00", "2020-03-01 00:00:00"],
    stream_year_padding=1,     # default
    narrow_stream_files=True,  # default
)
```
:::

:::{tab-item} YAML
:sync: yaml
```yaml
forcings:
  date_range: ["2020-01-01 00:00:00", "2020-03-01 00:00:00"]
  stream_year_padding: 1
  narrow_stream_files: true
```
:::
::::

With a JRA atmosphere (`DATM%JRA`), CrocoDash aligns the DATM and DROF data streams with
`date_range` automatically, so model year 2020 reads 2020 data. There is nothing to pass;
it writes `user_nl_datm_streams` and `user_nl_drof_streams` for you.
`stream_year_padding` keeps extra years of data either side of the run, and
`narrow_stream_files` limits each stream's file list to the years the run needs.
Single-year forcing (normal-year NYF, JRA repeat-year RYF) and runs outside the data's
years are left at CESM's defaults, with a warning.
Reference: {ref}`forcing-ref-streamyears`.

## Good to know

- **Running it again is safe.** A new call replaces the earlier configuration. Its
  `user_nl_*` entries sit in `! >>> CrocoDash configure_forcings` blocks that every call
  rewrites; lines you add outside those blocks are kept and take precedence. Forcing files
  that `process_forcings` made for a different configuration are removed, so it regenerates
  them. On a `Case` created with `override=True`, a new call also deletes
  `<inputdir>/extract_forcings`, downloaded data included.
- **Several cases in one session:** call `configure_forcings` on each case right after
  creating it, before creating the next. Otherwise it raises an error rather than write
  into the wrong case.
- **Misspelled arguments are not caught.** An argument no forcing type takes is ignored,
  and an optional type missing an argument stays off. The log says which types turned on:
  `[REQUIRED] Activating ...`, `[OPTIONAL] Activating ...`, or `[SKIP] ...` with the reason.
- **The plan is saved** to `<inputdir>/extract_forcings/config.json`, which
  `process_forcings` reads.
- **To add a new forcing type**, see
  [Adding forcing configurations](../for_developers/adding_forcing_configurations.md).

## Next steps

- [3b. Process forcings](3b_process_forcings.md): generate the forcing files.
- {ref}`walkthrough`: a whole case from start to finish.
- {ref}`api-reference`: the full Python API.
