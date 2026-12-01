# Regional compsets & input parameters

## Available compset aliases

The regional compsets come with the `crocodash` branch of the
[CROCODILE-CESM/CESM](https://github.com/CROCODILE-CESM/CESM) fork, which defines them in
MOM_interface (`components/mom/cime_config/config_compsets.xml`). You can pass `Case` an
alias or a full long name. {ref}`explore-compsets` lists every regional alias, generated
from those compset definitions, with the forcings each one needs; {doc}`2_case_setup`
explains how to choose one.

The `%REGIONAL` option on MOM6 in these long names sets the case variable
`MOM6_DOMAIN_TYPE=REGIONAL`, which switches MOM6's input parameters to their regional
defaults. In the `CWR_*` and `GWR_*` aliases, the `W` adds the WW3 wave model in place of
the stub `SWAV`; CrocoDash uses the regional ocean grid as the wave grid, so there is no
separate wave grid to supply.

## Input parameters

MOM6 reads its settings from a parameter file (`MOM_input`) and its output settings from
the diagnostic table (`diag_table`). CESM's MOM_interface (`components/mom` in your CESM
checkout) generates both with defaults for your grid and compset, and the `%REGIONAL`
option picks the regional ones.

CrocoDash then adds the settings your case needs to the case's `user_nl_mom`:

- `Case(...)` writes the grid settings (grid, bathymetry and vertical grid file names,
  domain size, depth limits) and the time steps `DT` and `DT_THERM`, which it picks from the
  grid spacing.
- `configure_forcings` writes the initial condition, open boundary, tide and other forcing
  settings inside blocks marked `! >>> CrocoDash configure_forcings`. Each call rewrites
  these blocks.

### Change a parameter in `user_nl_mom`

Add your changes to `user_nl_mom` in the case directory. CESM applies them on top of the
defaults (as `MOM_override` in the run directory):

```text
! In user_nl_mom
ENERGYSAVEDAYS = 1.0
```

A parameter that belongs to a module goes inside that module's block:

```text
KPP%
N_SMOOTH = 3
%KPP
```

Two rules keep this working with CrocoDash:

- **List each parameter once.** MOM_interface stops with an error when `user_nl_mom` sets a
  parameter twice. To change a value CrocoDash wrote outside its blocks, such as `DT`, edit
  that line instead of adding another.
- **Set your own values outside CrocoDash's blocks.** Lines inside a
  `! >>> CrocoDash configure_forcings` block are replaced the next time `configure_forcings`
  runs. To override a value from a block, move the line out of the block and change it
  there; CrocoDash then leaves that parameter out of its block.

You don't need to rebuild the case after changing parameters: CESM regenerates the
parameter files when the run is submitted. To check the result first, run
`./preview_namelists` and look at `CaseDocs/MOM_input` and `CaseDocs/diag_table`.

### Change the time step

`DT` is MOM6's baroclinic (dynamics) time step and `DT_THERM` its thermodynamic and tracer
time step, both in seconds. `Case(...)` sets both in `user_nl_mom`: `DT` about 7200 s per
degree of grid spacing (600 s at 1/12°), rounded to a divisor of 1800 s, and `DT_THERM` a
multiple of `DT` that also divides 1800 s. To change them, edit those two lines:

```text
DT = 300.0
DT_THERM = 1200.0
```

MOM6 shortens `DT` if needed so that it divides the ocean coupling interval evenly.
`DT_THERM` should be a multiple of `DT` and no longer than the coupling interval.

### Replace a whole file with SourceMods (not recommended)

To take full control of a file, generate the defaults, copy them to `SourceMods`, and edit
the copies:

```bash
./preview_namelists
cp CaseDocs/MOM_input SourceMods/src.mom/
cp CaseDocs/diag_table SourceMods/src.mom/
```

Use it to change the `diag_table` (output variables and frequencies), or to share a full
parameter set outside CESM. The `user_nl_mom` changes, CrocoDash's included,
still apply on top of a `MOM_input` copy. But a copy hides what you changed and doesn't
pick up later changes to the defaults, so prefer `user_nl_mom` for parameters. Don't put a
`MOM_override` file in `SourceMods/src.mom/`: MOM_interface refuses it alongside
`user_nl_mom` changes, and CrocoDash always writes some.

### Forcing parameters

Parameters that belong to a forcing, such as tides, biogeochemistry or runoff, come from
`configure_forcings`: change its arguments rather than the lines it writes. See
{doc}`3a_configure_forcings`.

## Tips

- **Start from the defaults** and change only what you need.
- **Comment your changes** in `user_nl_mom` (lines starting with `!`), saying why.
- **Watch for interactions:** some parameters depend on others, so changing one may mean
  changing another.

For what each parameter does, see the [MOM6 documentation](https://mom6.readthedocs.io/)
and the comments in `CaseDocs/MOM_input`.
