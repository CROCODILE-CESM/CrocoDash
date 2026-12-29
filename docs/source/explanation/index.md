# Explanation

The CrocoDash workflow has four steps. Each step maps onto one module of the
package, so you can read the docs in the same order you'd actually run the code.

## The workflow at a glance

```{mermaid}
flowchart LR
    S1["Step 1: Grids<br/>hgrid, topo, vgrid<br/>mom6_forge"]
    S2["Step 2: Case setup<br/>Case(...)<br/>visualCaseGen"]
    S3a["Step 3a: Configure forcings<br/>case.configure_forcings(...)<br/>forcing_configurations"]
    S3b["Step 3b: Process forcings<br/>case.process_forcings(...)<br/>extract_forcings"]

    S1 --> S2 --> S3a --> S3b
```

1. **[Grids](1_grids.md)** — build the horizontal grid, bathymetry, and vertical
   grid for your domain (using [mom6_forge](https://ncar.github.io/mom6_forge/)).
2. **[Case setup](2_case_setup.md)** — create a `Case` object that ties your
   grid to a CESM regional MOM6 case (using
   [VisualCaseGen](https://github.com/ESMCI/VisualCaseGen) under the hood).
3. **Forcings.** This step is split in two because the configuration is
   lightweight but the processing is HPC-scale.
    - **[3a. Configure forcings](3a_configure_forcings.md)** — declare which
      forcings your case needs (tides, BGC, runoff, …) and validate the choices.
    - **[3b. Process forcings](3b_process_forcings.md)** — run the extraction,
      regridding, and formatting. Submittable as a standalone batch job.

```{toctree}
:caption: Workflow
:maxdepth: 1

1_grids
2_case_setup
3a_configure_forcings
3b_process_forcings
```

```{toctree}
:maxdepth: 1

sharing
```
