# Add sea ice, waves and other forcings

Each section covers what the case needs and what to pass to `configure_forcings`. The picker
on {ref}`Set up your own domain <own-domain>` shows which of these your compset needs.

(forcings-tides)=
## Tides

Any compset. Tides turn on when you pass all three arguments, on the same open `boundaries`
as the boundary conditions.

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

- Constituents: `M2`, `S2`, `N2`, `K2`, `K1`, `O1`, `P1`, `Q1`, `MM`, `MF`.
- TPXO files: on request from [tpxo.net](https://www.tpxo.net/global); on GLADE, in
  `/glade/campaign/cesm/cesmdata/inputdata/ocn/mom/croc/crocogallerydata/tpxo/`.

Arguments: {ref}`forcing-ref-tides`

(forcings-chlorophyll)=
## Chlorophyll

Any compset except MARBL. A chlorophyll climatology sets how deep shortwave light
penetrates; pass it as `chl_processed_filepath`.

- On GLADE, use `SeaWIFS.L3m.MC.CHL.chlor_a.0.25deg.nc` in
  `/glade/campaign/cesm/cesmdata/inputdata/ocn/mom/croc/chl/data/`.
- Elsewhere, write a download script (needs only `curl`):

  ```python
  from CrocoDash.raw_data_access.datasets.seawifs import SeaWIFS

  SeaWIFS.get_processed_global_seawifs_script_for_cli(
      output_folder="/path/to/data",
      output_filename="SeaWIFS.L3m.MC.CHL.chlor_a.0.25deg.nc",
  )  # then run /path/to/data/get_processed_seawifs.sh
  ```

- The climatology resolves estuaries poorly; for a better product, replace the file
  `CHL_FILE` names.

Arguments: {ref}`forcing-ref-chl`

(forcings-runoff)=
## Runoff

GLOFAS runoff comes with the compset; your own dataset takes more work.

(forcings-runoff-compset)=
### GLOFAS runoff through the compset

Pick a `*_GLOFAS` compset (such as `CR_JRA_GLOFAS`); `Runoff` is then required, with nothing
you must pass. Optional `rmax` and `fold` (km, both or neither) smooth the runoff-to-ocean
map; left out, they follow your grid's resolution. On a large or fine grid, a smaller `rmax`
keeps the map small enough to build.

(forcings-runoff-custom)=
### Custom runoff product (advanced)

Keep a `*_GLOFAS` compset and point its DROF stream at your files. CrocoDash doesn't check
this, so expect to iterate.

1. **Make an ESMF mesh for your data's grid**, here a regular lat-lon grid:

   ```python
   from CrocoDash.grid import Grid
   from CrocoDash.topo import Topo

   grid = Grid(lenx=360, leny=150, ystart=-60, resolution=0.1, cyclic_x=True, name="myrunoff")
   topo = Topo(grid, min_depth=0)
   topo.set_flat(10)  # every cell wet
   topo.write_esmf_mesh("/path/to/myrunoff_mesh.nc")
   ```

2. **Point the stream at your data** (liquid runoff, kg m-2 s-1) in the case's
   `user_nl_drof_streams`; these lines override CrocoDash's stream years:

   ```text
   rof.glofas:meshfile = /path/to/myrunoff_mesh.nc
   rof.glofas:datafiles = /path/to/myrunoff_2020.nc
   rof.glofas:datavars = my_runoff_var Forr_rofl
   rof.glofas:year_first = 2020
   rof.glofas:year_last = 2020
   rof.glofas:year_align = 2020
   ```

3. **Make your mesh the runoff grid**, in the case directory:

   ```bash
   ./xmlchange ROF_DOMAIN_MESH=/path/to/myrunoff_mesh.nc
   ./xmlchange ROF_NX=3600,ROF_NY=1500
   ```

4. **Build the runoff-to-ocean map from your mesh:** pass
   `rof_esmf_mesh_filepath="/path/to/myrunoff_mesh.nc"` to `configure_forcings`.

Arguments: {ref}`forcing-ref-runoff`

(forcings-bgc)=
(case-marbl)=
## Biogeochemistry (MARBL)

Use a compset with `MOM6%REGIONAL%MARBL-BIO`, such as `CR1850MARBL_JRA`. MARBL lowers the
ocean points per core when CrocoDash sizes the processor layout ({ref}`processor-layout`).

```python
case = Case(..., compset="CR1850MARBL_JRA")  # other arguments as usual
```

`configure_forcings` then needs `marbl_ic_filepath` and an ocean product with MARBL tracers:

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
    # Optional, needs a *_GLOFAS compset:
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

- `product_name` must carry MARBL tracers (`cesm_pop_output`, `reference_ocean`); GLORYS is
  rejected. Off GLADE, give `cesm_pop_output` your own `dataset_path` in `function_overrides`.
- `marbl_ic_filepath`: a global MARBL initial condition. On GLADE, in
  `/glade/campaign/cesm/cesmdata/inputdata/ocn/mom/croc/crocogallerydata/bgc/`.
- `global_river_nutrients_filepath` (optional): a file on the runoff grid. On GLADE, in
  `/glade/campaign/cesm/cesmdata/inputdata/ocn/mom/croc/rof/river_nutrients/`.
- Iron sources need nothing; CrocoDash writes them as zero.

Arguments: {ref}`forcing-ref-bgc`, {ref}`forcing-ref-bgcic`,
{ref}`forcing-ref-bgcironforcing`, {ref}`forcing-ref-bgcrivernutrients`

(forcings-cice)=
(case-cice)=
## Sea ice (CICE)

Use a compset with `CICE`, such as `GR_JRA`.

```python
case = Case(..., compset="GR_JRA")  # other arguments as usual
```

`Case(...)` writes a CICE grid to `<inputdir>/ice/` and sets the substeps `ndtd` in
`user_nl_cice`. CICE starts from its default state, and its boundaries are always
zero-gradient. Restoring the boundary toward a source is optional:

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

- Pass all of `restore_ice=True`, `cice_product_name` and `cice_function_name`, or none;
  some is an error.
- CrocoDash writes your domain plus a one-cell halo; CICE starts from it and restores the
  halo toward it.
- Products: `cice_restart` (a global restart and its grid file, as above) or
  `reference_ice` / `get_reference_ice_data` (synthetic; no `cice_function_args`).

Arguments: {ref}`forcing-ref-cice`

### Optional: Warm start from CICE restart files

Start from an earlier run's CICE restart file (same grid) instead of the default state:

1. Find `<case>.cice.r.<date>.nc` under `rest/<date>/` in that case's archive
   (`./xmlquery DOUT_S_ROOT`).
2. Add a line at the end of the new case's `user_nl_cice`, outside the
   `! >>> CrocoDash configure_forcings` block:

   ```text
   ice_ic = '/path/to/archive/rest/0002-01-01-00000/mycase.cice.r.0002-01-01-00000.nc'
   ```

   CICE reads the last `ice_ic`, and `configure_forcings` keeps your line.

- Only restart files (`.r.`) work, not history files (`.h.`).
- With boundary restoring on, `ice_ic` is also the restoring target; replacing it changes both.

(forcings-ww3)=
(case-ww3)=
## Waves (WW3)

Use a compset with `WW3`, such as `CWR_JRA` or `GWR_JRA` (with CICE). `CW_JRA` and `GW_JRA`
are global, not regional.

```python
case = Case(..., compset="CWR_JRA")  # other arguments as usual
```

WW3 runs on your ocean grid and land mask: `Case(...)` writes its grid inputs to
`<inputdir>/wav/` and its time steps to `user_nl_ww3`. `configure_forcings` then needs
`ww3_obc_product_name`: the source of the boundary wave spectra on the open `boundaries`, or
`"none"` for calm boundaries.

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

- Wave products and what each needs: {doc}`/reference/datasets`. For a quick test, use
  `reference_waves` / `get_reference_wave_spectra` (synthetic).
- `ww3_obc_function_overrides` works like `function_overrides`
  ({ref}`forcings-data-products`).
- `get_step_days` and `regrid_step_days` split the work into chunks of days, which helps
  with rate-limited CDS; a rerun skips finished chunks.

Arguments: {ref}`forcing-ref-ww3`
