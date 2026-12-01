(user-guide)=
# User guide

How to do each step of setting up a regional case. The pages follow the order you run the
code in; each one starts with the common case and then covers the options.

```{mermaid}
flowchart LR
    S1["1. Grids and bathymetry<br/>Grid, Topo, VGrid"]
    S2["2. Case setup<br/>Case(...)"]
    S3a["3a. Configure forcings<br/>case.configure_forcings(...)"]
    S3b["3b. Process forcings<br/>case.process_forcings()"]

    S1 --> S2 --> S3a --> S3b
```

1. **{doc}`1_grids` and {doc}`1b_bathymetry`**: the horizontal grid, the vertical grid and
   the ocean depth for your domain (built with [mom6_forge](https://ncar.github.io/mom6_forge/)).
2. **{doc}`2_case_setup`**: create a `Case`, which ties your grid to a CESM regional MOM6
   case and decides, through its compset, which forcings it needs.
3. **Forcings**, in two parts, because configuring is quick and processing can take hours:
    - **{doc}`3a_configure_forcings`**: choose the data and dates for each forcing your
      case uses (initial and boundary conditions, tides, sea ice, waves, BGC, runoff, …).
    - **{doc}`3b_process_forcings`**: fetch, regrid and write the input files, in your
      session or as a batch job.

Every step can also be written as a YAML recipe and run with the `crocodash` command: see
{doc}`cli`. To see a whole case built from start to finish, follow the
{ref}`walkthrough <walkthrough>`; to see every option a step has, use {ref}`explore`.

## Common questions

**Which compset should I use, and what does it need?**
: {ref}`explore-compsets` lists every regional compset, which forcings each requires, and a
  `configure_forcings` call to start from.

**Which datasets can CrocoDash read?**
: {doc}`datasets` lists every product and how to fetch it, and which ones need NCAR's GLADE
  file system or a login.

**How do I change a MOM6 parameter?**
: Through `user_nl_mom`; see {doc}`compsets_and_inputs`.

**How do I share a case, or make a new one like it?**
: See {doc}`shareable`.

**Where are full examples?**
: The [Gallery](https://crocodile-cesm.github.io/CrocoGallery/) has the CROCODILE tutorial
  and science use cases.

**Something failed.**
: Search the [common errors thread](https://github.com/CROCODILE-CESM/CrocoDash/discussions/84)
  and [Discussions](https://github.com/CROCODILE-CESM/CrocoDash/discussions), or open an
  [issue](https://github.com/CROCODILE-CESM/CrocoDash/issues).

```{toctree}
:caption: Steps
:maxdepth: 1
:hidden:

1_grids
1b_bathymetry
2_case_setup
3a_configure_forcings
3b_process_forcings
```

```{toctree}
:caption: More
:maxdepth: 1
:hidden:

cli
template
shareable
compsets_and_inputs
additional_resources
```
