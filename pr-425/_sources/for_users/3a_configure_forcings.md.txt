# Forcings

After `Case(...)`, two calls make the forcings.
{py:meth}`case.configure_forcings(...) <CrocoDash.case.Case.configure_forcings>` declares them
and writes the CESM settings; {py:meth}`case.process_forcings() <CrocoDash.case.Case.process_forcings>`
writes the files ({ref}`below <process-oneshot>`). {ref}`explore-compsets` gives a
ready-to-paste call for your compset, and {ref}`forcing-reference` lists every argument.

## How it works

- The compset decides which forcing types are required ({ref}`case-compset-requires`).
- Each keyword argument goes to whichever forcing type takes it.
- A required type missing an argument stops the call with an error; an optional type turns
  on when you pass all of its arguments.
- Misspelled arguments are ignored. The log shows which types turned on:
  `[REQUIRED] Activating ...`, `[OPTIONAL] Activating ...` or `[SKIP] ...`.
- In YAML, the arguments go in the `forcings:` section of a `crocodash create` config
  ({doc}`cli`).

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
  boundaries: [south, east, west]
  product_name: GLORYS
  function_name: get_glorys_data_from_rda
```
:::
::::

- `date_range` (required): start and end. The initial condition is at the start; boundary
  conditions cover the range. It also sets the run length and `CALENDAR`.
- `boundaries`: open sides; default all four. Leave out all-land sides. Tides and WW3 use
  the same sides.
- `product_name` and `function_name`: the ocean data (next section). Reference:
  {ref}`forcing-ref-conditions`.

(forcings-data-products)=
## Initial and boundary conditions: choosing a data product

`product_name` picks the dataset and `function_name` how to get it.

| `product_name` | `function_name` | What you need |
|---|---|---|
| `GLORYS` | `get_glorys_data_script_for_cli` (default) | Copernicus Marine account. Processing writes `<inputdir>/extract_forcings/raw_data/get_glorys_data.sh` and stops: run `copernicusmarine login` once, run the script, then process again |
| `GLORYS` | `get_glorys_data_from_cds_api` | Copernicus Marine account. Downloads directly |
| `GLORYS` | `get_glorys_data_from_rda` | NCAR GLADE only. No account, no download |
| `cesm_pop_output` | `get_cesm_single_variable_data` | CESM POP output; default is a CESM-HR FOSI-BGC run on GLADE. Has MARBL tracers |
| `cesm_mom_output` | `get_mom6_output_data`, `get_mom6_single_variable_data` | A parent MOM6 run, for nesting. Pass `dataset_path` and `data_freq` in `function_overrides` |
| `reference_ocean` | `get_reference_ocean_data` | Nothing: synthetic, instant. Has MARBL tracers |

For a quick test, use `reference_ocean` (and `reference_ice`, `reference_waves` for CICE and
WW3). All products: {doc}`datasets`.

### Changing an access method's defaults

`function_overrides` sets an access method's optional arguments. Here, a CESM2 Large
Ensemble member:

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

Any other key raises an error. To list the allowed ones, run `ProductRegistry.load()`, then
`ProductRegistry.get_function_default_args(product_name, function_name)`
(from `CrocoDash.raw_data_access.registry`).

(forcings-tides)=
## Tides

Optional; turns on when you pass all three arguments ({ref}`reference <forcing-ref-tides>`).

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

(forcings-chlorophyll)=
## Chlorophyll

Optional; sets how deep shortwave light penetrates. Pass a chlorophyll climatology as
`chl_processed_filepath`. Not allowed with MARBL ({ref}`reference <forcing-ref-chl>`).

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

(forcings-runoff)=
## Runoff

GLOFAS runoff comes with the compset; your own dataset takes more work.

(forcings-runoff-compset)=
### GLOFAS runoff through the compset

Pick a `*_GLOFAS` compset (such as `CR_JRA_GLOFAS`); `Runoff` is then required, with nothing
you must pass ({ref}`reference <forcing-ref-runoff>`). Optional `rmax` and `fold` (km, both
or neither) smooth the runoff-to-ocean map; left out, they follow your grid's resolution. On
a large or fine grid, a smaller `rmax` keeps the map small enough to build.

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

(forcings-bgc)=
## Biogeochemistry (MARBL)

Needs a MARBL compset ({ref}`case-marbl`). Reference: {ref}`forcing-ref-bgc`,
{ref}`forcing-ref-bgcic`, {ref}`forcing-ref-bgcironforcing`,
{ref}`forcing-ref-bgcrivernutrients`.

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
- `marbl_ic_filepath` (required): a global MARBL initial condition. On GLADE, in
  `/glade/campaign/cesm/cesmdata/inputdata/ocn/mom/croc/crocogallerydata/bgc/`.
- `global_river_nutrients_filepath` (optional): a file on the runoff grid. On GLADE, in
  `/glade/campaign/cesm/cesmdata/inputdata/ocn/mom/croc/rof/river_nutrients/`.
- Iron sources need nothing; CrocoDash writes them as zero.

(forcings-cice)=
## Sea ice (CICE)

Needs a CICE compset ({ref}`case-cice`). Boundaries are always zero-gradient; restoring is
optional ({ref}`reference <forcing-ref-cice>`).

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

- Pass all of `restore_ice=True`, `cice_product_name` and `cice_function_name`, or none
  (CICE then starts from its default state); some is an error.
- CrocoDash writes your domain plus a one-cell halo; CICE starts from it and restores the
  halo toward it.
- Products: `cice_restart` (a global restart and its grid file, as above) or
  `reference_ice` / `get_reference_ice_data` (synthetic; no `cice_function_args`).

(forcings-ww3)=
## Waves (WW3)

Needs a WW3 compset ({ref}`case-ww3`). `ww3_obc_product_name` is required: the source of
the boundary wave spectra, or `"none"` for calm boundaries
({ref}`reference <forcing-ref-ww3>`).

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

| `ww3_obc_product_name` | `ww3_obc_function_name` | What you need |
|---|---|---|
| `CESM-WW3-JRA` | `get_cesm_ww3_jra_spectra` | NCAR GLADE only. A JRA-forced global run, so winds match a JRA case. Useful from about 2018-12-01 |
| `era5_wave_spectra` | `get_era5_2d_spectra` | Its own CDS API key, separate from GLOFAS's, with the `reanalysis-era5-complete` licence accepted, in `~/.cdsapirc_era5` (setup: {doc}`datasets`) |
| `reference_waves` | `get_reference_wave_spectra` | Nothing: synthetic |
| `none` | (leave out) | Nothing. Calm boundaries |

`ww3_obc_function_overrides` works like `function_overrides`. `get_step_days` and
`regrid_step_days` split the work into chunks of days, which helps with rate-limited CDS; a
rerun skips finished chunks.

(forcings-stream-years)=
## Atmosphere and runoff stream years

With a JRA atmosphere (`DATM%JRA`), CrocoDash aligns the DATM and DROF stream years with
`date_range`; nothing to pass ({ref}`reference <forcing-ref-streamyears>`). Single-year
forcing (NYF, RYF) and runs outside the data's years keep CESM's defaults, with a warning.

## Good to know

- **Rerunning is safe.** A new call rewrites only its `! >>> CrocoDash configure_forcings`
  blocks in `user_nl_*`; your lines outside them are kept and win. Forcing files made for
  the old configuration are removed.
- **On a `Case` created with `override=True`**, a new call also deletes
  `<inputdir>/extract_forcings`, downloaded data included.
- **Several cases in one session:** call `configure_forcings` on each right after creating it.

## Processing

Processing fetches the data and writes the forcing files into `inputdir`, where the
namelists already point.

(process-oneshot)=
### Run it from Python

```python
case.process_forcings()                                          # every configured component
case.process_forcings(process_tides=False, process_bgcic=False)  # leave some out
```

It ends with `Case is ready to be built: <caseroot>`; then run `./case.build` and
`./case.submit` there.

(process-offline)=
### Run it from a shell or batch job

`crocodash process` does the same without Python, for example in a batch job or after a
failure. It reads `<inputdir>/extract_forcings/config.json`.

```bash
crocodash process --caseroot /path/to/croc_cases/panama --all
```

Flags and a PBS batch script: {ref}`cli-process`. Large domains can take hours: run them on a
compute node, not a login node.

- Boundary data is fetched and regridded in chunks of days by parallel workers: every core
  of a batch job, at most 4 on a login node (`CROCODASH_MAX_WORKERS` overrides). The PBS
  template asks for one core: raise `ncpus` and `mem`.
- Chunk sizes (`get_step_days`, default 7; `regrid_step_days`, default 30) are in
  `config.json` under `conditions` → `outputs`; a smaller `regrid_step_days` uses less memory.
  Change them before the first run, or first delete `extract_forcings/raw_data/` and
  `regridded_data/`, or old and new chunks clash.
- Copernicus Marine (`get_glorys_data_from_cds_api`) may answer "Too many requests";
  GLADE (`get_glorys_data_from_rda`) has no limit.

(process-components)=
### Components

Leave one out with `process_<name>=False` in Python; pick them with `--<name>` in
`crocodash process`.

| Name | Generates | When |
|---|---|---|
| `ic` | Initial temperature, salinity, sea surface height, velocities | Always |
| `bc` | Open boundary conditions, one file per boundary | Always |
| `tides` | Tidal boundary forcing from TPXO | Tides arguments passed |
| `chl` | Chlorophyll for shortwave penetration | `chl_processed_filepath` passed |
| `runoff` | Runoff-to-ocean map | Compsets with `DROF` |
| `bgcic` | MARBL initial condition | MARBL compsets |
| `bgcironforcing` | MARBL iron sources | MARBL compsets |
| `bgcrivernutrients` | MARBL river nutrient fluxes | MARBL and `DROF`, with `global_river_nutrients_filepath` |
| `cice` | CICE boundary restoring file | CICE compsets with restoring on |
| `ww3` | WW3 boundary spectra | WW3 compsets, unless `ww3_obc_product_name="none"` |

- A component the case didn't configure is skipped with a message.
- MARBL is three components; there is no `bgc`.
- A component another needs runs anyway: `bgcrivernutrients` also runs `runoff`.

### Run it again

Rerunning is safe: a failed or timed-out run resumes where it stopped.

- Initial and boundary conditions skip files that exist: chunks in
  `extract_forcings/raw_data/` and `regridded_data/`, final files in `ocn/`. To remake them
  with the same settings, delete all three first.
- WW3 reuses its chunks in `extract_forcings/ww3/`, and the runoff map is reused if it exists.
- Tides, chlorophyll, MARBL and CICE files are remade every time.
- To redo one component, run it alone, e.g. `crocodash process --caseroot <caseroot> --tides`.
- `configure_forcings` with new settings deletes the old condition files and caches itself.

### Where the files go

```text
<inputdir>/
├── ocn/                  MOM6 grid files (from Case), ic, bc, tides, chl, MARBL files
├── ice/                  CICE grid (from Case), cice_forcing.nc
├── wav/                  WW3 grid inputs (from Case), boundary spectra
├── mapping/              runoff-to-ocean map
└── extract_forcings/
    ├── config.json       the plan, written by configure_forcings
    ├── raw_data/         downloaded chunks (ic, bc)
    ├── regridded_data/   regridded chunks (bc)
    └── cice/, ww3/       CICE and WW3 working files
```

## See also

- {ref}`walkthrough`: a whole case from start to finish.
- {doc}`datasets`: the data sources CrocoDash reads.
- {ref}`architecture-process-pipeline`: how processing works inside, and the
  [regional-mom6 documentation](https://regional-mom6.readthedocs.io/en/latest/) for how
  boundary conditions are regridded.
