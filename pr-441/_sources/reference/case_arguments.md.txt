# Case Arguments and Properties

## Required arguments

| Argument | Type | Meaning |
|---|---|---|
| `cesmroot` | path | Root of your existing CESM checkout. Must already exist. |
| `caseroot` | path | Where the CESM case directory will be created. Must NOT already exist (unless `override=True`). |
| `inputdir` | path | Where CrocoDash writes grid + forcing input files. Must NOT already exist (unless `override=True`). |
| `compset` | str | Either an alias (e.g. `"CR_JRA"`) or a full long name. See [Compsets & Inputs](compsets_and_inputs.md). |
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
