# Regional Compsets

## Available Compset Aliases

Regional compsets are available by checking out the `crocodash` branch of the CROCODILE-CESM/CESM fork. You can always use the long names of the compsets instead.

The only job of the %REGIONAL flag on MOM6 in the compset longnames below is to set an xml variable MOM6_DOMAIN_TYPE=REGIONAL, which shifts input parameters to regional defaults.

| Alias | Long name | Description |
|---|---|---|
| CR_JRA | 1850_DATM%JRA-1p5-2023_SLND_DICE%SSMI_MOM6%REGIONAL_SROF_SGLC_SWAV | Standalone ocean with data sea ice from SSMI and data atmosphere from JRA |
| CR_JRA_RYF | 2000_DATM%JRA-RYF9091_SLND_DICE%SSMI_MOM6%REGIONAL_SROF_SGLC_SWAV | Standalone ocean with data sea ice from SSMI and repeat-year (1990-91) data atmosphere from JRA |
| CR1850MARBL_JRA | 1850_DATM%JRA-1p5-2023_SLND_DICE%SSMI_MOM6%REGIONAL%MARBL-BIO_SROF_SGLC_SWAV | Ocean coupled with MARBL BGC model with data sea ice from SSMI and data atmosphere from JRA |
| CR_JRA_GLOFAS | 1850_DATM%JRA-1p5-2023_SLND_DICE%SSMI_MOM6%REGIONAL_DROF%GLOFAS_SGLC_SWAV | Standalone ocean with data sea ice from SSMI, data atmosphere from JRA, and data runoff from GLOFAS |
| CR1850MARBL_JRA_GLOFAS | 1850_DATM%JRA-1p5-2023_SLND_DICE%SSMI_MOM6%REGIONAL%MARBL-BIO_DROF%GLOFAS_SGLC_SWAV | Ocean coupled with MARBL BGC model with data sea ice from SSMI, data atmosphere from JRA, and data runoff from GLOFAS |
| CWR_JRA | 1850_DATM%JRA-1p5-2023_SLND_DICE%SSMI_MOM6%REGIONAL_SROF_SGLC_WW3 | Ocean coupled with WW3 wave model with data sea ice from SSMI and data atmosphere from JRA |
| CWR_JRA_RYF | 2000_DATM%JRA-RYF9091_SLND_DICE%SSMI_MOM6%REGIONAL_SROF_SGLC_WW3 | Ocean coupled with WW3 wave model with data sea ice from SSMI and repeat-year (1990-91) data atmosphere from JRA |
| CWR1850MARBL_JRA | 1850_DATM%JRA-1p5-2023_SLND_DICE%SSMI_MOM6%REGIONAL%MARBL-BIO_SROF_SGLC_WW3 | Ocean coupled with MARBL BGC model and WW3 wave model with data sea ice from SSMI and data atmosphere from JRA |
| CWR_JRA_GLOFAS | 1850_DATM%JRA-1p5-2023_SLND_DICE%SSMI_MOM6%REGIONAL_DROF%GLOFAS_SGLC_WW3 | Ocean coupled with WW3 wave model with data sea ice from SSMI, data atmosphere from JRA, and data runoff from GLOFAS |
| CWR1850MARBL_JRA_GLOFAS | 1850_DATM%JRA-1p5-2023_SLND_DICE%SSMI_MOM6%REGIONAL%MARBL-BIO_DROF%GLOFAS_SGLC_WW3 | Ocean coupled with MARBL BGC model and WW3 wave model with data sea ice from SSMI, data atmosphere from JRA, and data runoff from GLOFAS |
| GR_JRA | 1850_DATM%JRA-1p5-2023_SLND_CICE_MOM6%REGIONAL_SROF_SGLC_SWAV | Ocean coupled with CICE sea ice model with data atmosphere from JRA |
| GR1850MARBL_JRA | 1850_DATM%JRA-1p5-2023_SLND_CICE_MOM6%REGIONAL%MARBL-BIO_SROF_SGLC_SWAV | Ocean coupled with MARBL BGC model and CICE sea ice model with data atmosphere from JRA |
| GR_JRA_GLOFAS | 1850_DATM%JRA-1p5-2023_SLND_CICE_MOM6%REGIONAL_DROF%GLOFAS_SGLC_SWAV | Ocean coupled with CICE sea ice model with data atmosphere from JRA and data runoff from GLOFAS |
| GR1850MARBL_JRA_GLOFAS | 1850_DATM%JRA-1p5-2023_SLND_CICE_MOM6%REGIONAL%MARBL-BIO_DROF%GLOFAS_SGLC_SWAV | Ocean coupled with MARBL BGC model and CICE sea ice model with data atmosphere from JRA and data runoff from GLOFAS |
| GWR_JRA | 1850_DATM%JRA-1p5-2023_SLND_CICE_MOM6%REGIONAL_SROF_SGLC_WW3 | Ocean coupled with CICE sea ice model and WW3 wave model with data atmosphere from JRA |
| GWR1850MARBL_JRA | 1850_DATM%JRA-1p5-2023_SLND_CICE_MOM6%REGIONAL%MARBL-BIO_SROF_SGLC_WW3 | Ocean coupled with MARBL BGC model, CICE sea ice model, and WW3 wave model with data atmosphere from JRA |
| GWR_JRA_GLOFAS | 1850_DATM%JRA-1p5-2023_SLND_CICE_MOM6%REGIONAL_DROF%GLOFAS_SGLC_WW3 | Ocean coupled with CICE sea ice model and WW3 wave model with data atmosphere from JRA and data runoff from GLOFAS |
| GWR1850MARBL_JRA_GLOFAS | 1850_DATM%JRA-1p5-2023_SLND_CICE_MOM6%REGIONAL%MARBL-BIO_DROF%GLOFAS_SGLC_WW3 | Ocean coupled with MARBL BGC model, CICE sea ice model, and WW3 wave model with data atmosphere from JRA and data runoff from GLOFAS |


The `W` in `CWR_*`/`GWR_*` denotes an active wave model (WW3) in place of the stub
`SWAV`. For these compsets CrocoDash reuses the regional ocean grid as the wave grid
and runs the WW3 grid preprocessor, so no separate wave grid needs to be supplied.
