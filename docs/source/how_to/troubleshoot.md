(troubleshoot)=
# Troubleshoot

Find the message you see, then open it for the cause and the fix.

## Creating a case

:::{dropdown} `Given caseroot ... already exists!` (or `Given inputdir ...`)
**Cause:** `Case(...)` only creates new directories.

**Fix:** Pick new paths, or pass `override=True` (`--override` for `crocodash create`).
`override=True` deletes the whole `inputdir`, forcing included: read the warning in
{ref}`case-standalone` first.
:::

:::{dropdown} `ocn_grid name '...' is already registered in CESM's grid config.`
**Cause:** CESM already knows a grid with this name, usually because a case with this grid
was deleted without `override=True`.

**Fix:** Recreate the case with `override=True`, or give the grid a new `name`.
:::

:::{dropdown} `compset must be a valid CESM compset long name or alias.`
**Cause:** The CESM at `cesmroot` doesn't know this alias. The regional aliases, such as
`CR_JRA`, come with the `crocodash` branch of CROCODILE-CESM/CESM.

**Fix:** Point `cesmroot` at that branch ({ref}`installation`), and check the spelling.
:::

:::{dropdown} `Based on the compset, the valid atmosphere grid name is ..., but got ...`
**Cause:** The compset's data atmosphere allows only one grid, and the `atm_grid_name` you passed
isn't it. `DATM%NYF`, for example, needs `T62`.

**Fix:** Leave `atm_grid_name` out, and CrocoDash picks the compset's grid.
:::

:::{dropdown} `Runoff grid name (rof_grid_name) must be provided.`
**Cause:** The compset's runoff model can run on more than one grid.

**Fix:** Pass one of the listed grids as `rof_grid_name`.
:::

## Forcings

:::{dropdown} `configure_forcings() was called on ..., but ... was created after it in this session`
**Cause:** You created several `Case` objects in one Python session. The CESM settings go
through visualCaseGen, whose state belongs to the case created last, so CrocoDash stops
before writing anything.

**Fix:** Call `configure_forcings()` on each case right after creating it, before creating
the next one.
:::

:::{dropdown} "Too many requests" while fetching GLORYS
**Cause:** Copernicus Marine (`function_name="get_glorys_data_from_cds_api"`) limits how many
requests you send.

**Fix:** Wait, then rerun processing, for example
`crocodash process --caseroot /path/to/case --ic --bc`. A rerun skips the chunks already
downloaded. On GLADE, use `get_glorys_data_from_rda` instead, which has no limit
({doc}`forcings`).
:::

## Where to ask

- Errors from running the model: the
  [common regional MOM6 errors](https://bb.cgd.ucar.edu/cesm/threads/common-regional-mom6-errors.12345/)
  thread.
- Questions about regional cases: the
  [CESM Regional Configurations forum](https://bb.cgd.ucar.edu/cesm/forums/cesm-regional-configurations.170/)
  or [CrocoDash discussions](https://github.com/CROCODILE-CESM/CrocoDash/discussions) on
  GitHub.
- A bug in CrocoDash: open a [GitHub issue](https://github.com/CROCODILE-CESM/CrocoDash/issues).
