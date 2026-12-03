# Configure and process forcings

After `Case(...)`,
{py:meth}`case.configure_forcings(...) <CrocoDash.case.Case.configure_forcings>` declares the
forcings and writes the CESM settings;
{py:meth}`case.process_forcings() <CrocoDash.case.Case.process_forcings>` writes the files.
The picker on {ref}`Set up your own domain <own-domain>` gives a call for your compset to
start from. In YAML, the arguments go in the `forcings:` section of a `crocodash create`
config ({doc}`run_and_share`). Background: {ref}`explanation-configure-process`.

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
  conditions cover the range. It also sets the run length, `CALENDAR` and, with a JRA
  atmosphere, the stream years ({ref}`forcings-stream-years`).
- `boundaries`: open sides; default all four. Leave out all-land sides. Tides and WW3 use
  the same sides.
- `product_name` and `function_name`: the ocean data (next section). Reference:
  {ref}`forcing-ref-conditions`.

(forcings-data-products)=
## Choose a data product for initial and boundary conditions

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
WW3). All products: {doc}`/reference/datasets`.

### Change an access method's defaults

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

Tides, sea ice, waves and other forcings: {doc}`components`.

(processing)=
## Process the forcings

Processing fetches the data and writes the forcing files into `inputdir`, where the
namelists already point. Large domains can take hours: run them as a batch job, not on a
login node. When it fails: {ref}`troubleshoot`.

(process-oneshot)=
### From Python

```python
case.process_forcings()                     # every configured component
case.process_forcings(process_tides=False)  # leave out a configured component
```

It ends with `Case is ready to be built: <caseroot>`; then run `./case.build` and
`./case.submit` there.

(process-offline)=
(cli-process)=
### From a shell or batch job

`crocodash process` does the same from a shell: in a batch job, after
`crocodash create --configure-only` or a download script, or to redo one part. It reads
`<inputdir>/extract_forcings/config.json`.

```bash
crocodash process --caseroot /path/to/croc_cases/panama --all
```

`crocodash template` writes a PBS script: set your case directory and project code in it,
raise `ncpus` and `mem` (it asks for one core), then submit it:

```bash
crocodash template --output submit_forcings.pbs --machine glade
qsub submit_forcings.pbs
```

All flags: {ref}`cli-reference`.

- Boundary data is fetched and regridded in chunks of days by parallel workers: every core
  of a batch job, at most 4 on a login node (`CROCODASH_MAX_WORKERS` overrides).
- Chunk sizes are in `config.json` under `conditions` → `outputs`: `get_step_days`
  (default 7) and `regrid_step_days` (default 30; smaller uses less memory). Change them
  before the first run, or delete `extract_forcings/raw_data/` and `regridded_data/` first.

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

- For a component the case didn't configure, `crocodash process` prints a message and
  `process_forcings` raises an error.
- MARBL is three components; there is no `bgc`.
- A component another needs runs anyway: `bgcrivernutrients` also runs `runoff`.

### Run it again

Rerunning is safe: a failed or timed-out run resumes where it stopped. Where each file
goes: {ref}`explanation-files`.

- Initial and boundary conditions skip files that exist: chunks in
  `extract_forcings/raw_data/` and `regridded_data/`, final files in `ocn/`. To remake them
  with the same settings, delete all three first.
- WW3 reuses its chunks in `extract_forcings/ww3/`, and the runoff map is reused if it exists.
- Tides, chlorophyll, MARBL and CICE files are remade every time.
- To redo one component, run it alone, e.g. `crocodash process --caseroot <caseroot> --tides`.
- `configure_forcings` again rewrites only its `! >>> CrocoDash configure_forcings` blocks
  in `user_nl_*` (your lines outside them win) and deletes files made for old settings.

Reference: {ref}`forcing arguments <forcing-reference>` · {doc}`data products </reference/datasets>` · Background: {ref}`how CrocoDash works <explanation>`
