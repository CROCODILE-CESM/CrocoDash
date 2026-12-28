from pathlib import Path

from CrocoDash.forcing import datm

JRA15 = "2000_DATM%JRA-1p5-2023_SLND_SICE_MOM6%REGIONAL_DROF%GLOFAS_SGLC_SWAV"


def test_stream_years_cover_the_run_with_a_year_either_side(monkeypatch):
    """At CDEPS's defaults a JRA case starting in 2020 read 1997. The extra
    year either side, for the time interpolation, stays inside the data: a
    2023 run with JRA 1.5 (1958-2023) doesn't ask for 2024."""
    run = ["2023-01-01", "2024-01-01"]
    coverage = {"datm": (1958, 2023), "drof": (1979, 2024)}
    monkeypatch.setattr(
        datm,
        "_default_years",
        lambda root, comp, lname: dict(
            zip(
                [f"{comp.upper()}_YR_{v}" for v in ("ALIGN", "START", "END")],
                (1, *coverage[comp]),
            )
        ),
    )

    assert datm.stream_years("datm", JRA15, "/cesm", run) == {
        "DATM_YR_ALIGN": 2022,
        "DATM_YR_START": 2022,
        "DATM_YR_END": 2023,
    }
    assert datm.stream_years("drof", JRA15, "/cesm", run)["DROF_YR_END"] == 2024

    # A run past the data (JRA 1.4 ends in 2016) keeps CDEPS's defaults.
    coverage["datm"] = (1958, 2016)
    assert datm.stream_years("datm", JRA15, "/cesm", run) == {
        "DATM_YR_ALIGN": 1,
        "DATM_YR_START": 1958,
        "DATM_YR_END": 2016,
    }

    # A climatology (NYF, RYF) has nothing to align: DATM doesn't activate.
    assert not datm.DATMConfigurator.validate_compset_compatibility(
        "1850_DATM%NYF_SLND_SICE_MOM6%REGIONAL_SROF_SGLC_SWAV"
    )


def _entry(name, default, value, old_2000=""):
    return f"""
  <entry id="{name}">
    <type>integer</type>
    <valid_values></valid_values>
    <default_value>{default}</default_value>
    <values match="last">
      {old_2000}
      <value compset="DATM%JRA-1p5-2023">{value}</value>
    </values>
    <group>run_component_datm</group>
    <file>env_run.xml</file>
    <desc>{name}</desc>
  </entry>"""


def test_cdeps_before_1_0_114_has_no_years(get_cesm_root_path, monkeypatch, tmp_path):
    """Before cdeps1.0.114, JRA and IAF have one placeholder year, or another
    variable's name, where the data years go: that is no years, so DATM can
    say which CDEPS it needs instead of failing on int("$DATM_YR_START")."""
    monkeypatch.syspath_prepend(str(Path(get_cesm_root_path) / "cime"))
    config = tmp_path / "components" / "cdeps" / "datm" / "cime_config"
    config.mkdir(parents=True)
    entries = [
        _entry(
            "DATM_YR_ALIGN",
            1,
            1,
            old_2000='<value compset="2000.*_DATM">$DATM_YR_START</value>',
        ),
        _entry("DATM_YR_START", 2004, 1958),
        _entry("DATM_YR_END", 2004, 2023),
    ]
    (config / "config_component.xml").write_text(
        '<?xml version="1.0"?>\n<entry_id version="3.0">'
        + "<description><desc>DATM</desc></description>"
        + "".join(entries)
        + "\n</entry_id>\n"
    )

    assert datm._default_years(tmp_path, "datm", JRA15) == {
        "DATM_YR_ALIGN": 1,
        "DATM_YR_START": 1958,
        "DATM_YR_END": 2023,
    }
    assert datm._default_years(tmp_path, "datm", "2000_DATM%JRA_SLND") is None
    assert datm._default_years(tmp_path, "datm", "1850_DATM%JRA_SLND") is None
