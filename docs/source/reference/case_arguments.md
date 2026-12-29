# Case Arguments and Properties

## Required arguments

| Argument | Type | Meaning |
|---|---|---|
| `cesmroot` | path | Root of your existing CESM checkout. Must already exist. |
| `caseroot` | path | Where the CESM case directory will be created. Must NOT already exist (unless `override=True`). |
| `inputdir` | path | Where CrocoDash writes grid + forcing input files. Must NOT already exist (unless `override=True`). |
| `compset` | str | Either an alias (e.g. `"CR_JRA"`) or a full long name. See [Regional Compsets](compsets.md). |
| `ocn_grid` | `Grid` | Your horizontal grid from Step 1. |
| `ocn_topo` | `Topo` | Your bathymetry from Step 1. |
| `ocn_vgrid` | `VGrid` | Your vertical grid from Step 1. |

## Useful optional arguments

| Argument | Default | Notes |
|---|---|---|
| `machine` | `None` | CESM machine name (e.g. `"derecho"`). Required — `Case` raises a `ValueError` if it can't be determined. |
| `project` | `None` | Project/account code. Required on machines that use accounting. |
| `atm_grid_name` | `"TL319"` | Atmosphere grid (data-atmosphere resolution). |
| `rof_grid_name` | `None` | Runoff grid. Auto-inferred from compset; required only when multiple options are available. |
| `ntasks_ocn` | From ocean points | Number of MPI tasks for MOM6, and for CICE and WW3 when active. Without it, `configure_forcings()` gives one task per 170 ocean points (60 with MARBL). DATM, DROF and the mediator get at least 56 tasks, up to one node. |
| `job_queue` | CESM default | Batch queue. |
| `job_wallclock_time` | CESM default | Wallclock (`hh:mm:ss`). |
| `ninst` | `1` | Number of model instances (ensemble size). |
| `override` | `False` | Delete an existing `caseroot` / `inputdir` first, along with the `bld` and `run` folders a case of the same name left in `CIME_OUTPUT_ROOT/<case name>`. Nothing else there is deleted. |

## Compset properties on the `Case`

`Case` exposes a few convenience properties derived from your compset:

| Property | True when… |
|---|---|
| `case.cice_in_compset` | `"CICE"` appears in the compset longname |
| `case.runoff_in_compset` | `"SROF"` is **not** in the compset longname (i.e. active/data runoff) |
| `case.bgc_in_compset` | `"%MARBL"` appears in the compset longname |
| `case.ww3_in_compset` | `"WW3"` appears in the compset longname |

These are handy for branching in user scripts and are also what the forcing
configurators use internally to decide which configurators are compatible.

## Case State File

At the end of `Case.__init__`, CrocoDash writes a `_crocodash_state.json` file into the caseroot. It records the construction parameters needed to reconstruct or inspect the case later:

```json
{
  "inputdir": "/path/to/croc_input/mycase",
  "cesmroot": "/path/to/CROCESM",
  "supergrid_path": "/path/to/.../ocean_hgrid_mygrid_abc123.nc",
  "topo_path":      "/path/to/.../ocean_topog_mygrid_abc123.nc",
  "vgrid_path":     "/path/to/.../ocean_vgrid_mygrid_abc123.nc",
  "grid_name": "mygrid",
  "session_id": "abc123",
  "compset_lname": "1850_DATM%JRA_SLND_SICE_MOM6%REGIONAL_SROF_SGLC_SWAV",
  "machine": "derecho",
  "project": "NCGD0011",
  "atm_grid_name": "TL319"
}
```

This file is read by `crocodash dump` to reconstruct a YAML config, and by `bundle`/`fork`/`duplicate` to avoid re-parsing CIME. It is the paired counterpart to `inputdir/extract_forcings/config.json`, which records forcing configuration written by `configure_forcings`.

Both files carry a `schema_version`, each versioned on its own. Reading a file whose MAJOR.MINOR doesn't match what the installed CrocoDash supports raises an error; recreate the case with the current CrocoDash. A `config.json` written before versioning has no `schema_version` and is read as `1.0.0`; a `_crocodash_state.json` without one is accepted with a warning.
