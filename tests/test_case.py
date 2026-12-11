import os
import datetime as dt
import os
import pytest
from uuid import uuid4


def file_with_prefix_exists(directory, prefix):
    for filename in os.listdir(directory):
        if filename.startswith(prefix):
            return True
    return False


def test_case_init_and_create_grid_input(get_CrocoDash_case):
    case = get_CrocoDash_case
    assert case is not None
    assert os.path.exists(case.caseroot)
    assert os.path.exists(case.inputdir)
    assert file_with_prefix_exists(case.inputdir / "ocn", "ocean_hgrid")
    assert file_with_prefix_exists(case.caseroot, "README")

    files = [
        f
        for f in os.listdir(case.inputdir / "ocn")
        if f.startswith(f"ocean_hgrid_{case.ocn_grid.name}")
    ]
    assert len(files) > 0
    files = [
        f
        for f in os.listdir(case.inputdir / "ocn")
        if f.startswith(f"ocean_topog_{case.ocn_grid.name}")
    ]
    assert len(files) > 0
    files = [
        f
        for f in os.listdir(case.inputdir / "ocn")
        if f.startswith(f"ocean_vgrid_{case.ocn_grid.name}")
    ]
    assert len(files) > 0
    files = [
        f
        for f in os.listdir(case.inputdir / "ocn")
        if f.startswith(f"scrip_{case.ocn_grid.name}")
    ]
    assert len(files) > 0
    files = [
        f
        for f in os.listdir(case.inputdir / "ocn")
        if f.startswith(f"ESMF_mesh_{case.ocn_grid.name}")
    ]
    assert len(files) > 0
    if "CICE" in case.compset_lname:
        files = [
            f
            for f in os.listdir(case.inputdir / "ice")
            if f.startswith(f"cice_grid_{case.ocn_grid.name}")
        ]
        assert len(files) > 0


def test_configure_forcings(get_case_with_cf):
    case = get_case_with_cf
    assert case.expt is not None
    assert case.date_range[0].year == 2020
    assert case.boundaries == ["north", "east"]
    search_string = "OBC_NUMBER_OF_SEGMENTS"
    with open(case.caseroot / "user_nl_mom", "r", encoding="utf-8") as file:
        for line in file:
            if search_string in line:
                found_user_nl_mom_adjusted_var = True
                break
    assert found_user_nl_mom_adjusted_var
    # The run dates went through ./xmlchange; the case object must see them.
    assert case._cime_case.get_value("RUN_STARTDATE") == "2020-01-01"
    assert case._cime_case.get_value("STOP_N") == 31


def test_configure_forcings_invalid_function_overrides(get_CrocoDash_case):
    """
    GLORYS access functions have no non-required args, so any override key is invalid.
    """
    case = get_CrocoDash_case
    with pytest.raises(ValueError):
        case.configure_forcings(
            date_range=["2020-01-01 00:00:00", "2020-02-01 00:00:00"],
            boundaries=["north"],
            function_overrides={"bogus_key": 1},
        )


def test_configure_forcings_rejects_freq_the_get_chunks_cannot_honour(
    get_CrocoDash_case,
):
    """Each 7-day GET chunk samples freq on its own, so "MS" would come out
    weekly: it fails at configure time instead."""
    with pytest.raises(ValueError, match="must divide"):
        get_CrocoDash_case.configure_forcings(
            date_range=["2020-01-01 00:00:00", "2020-02-01 00:00:00"],
            boundaries=["north"],
            function_name="get_glorys_data_from_rda",
            function_overrides={"freq": "MS"},
        )


def _stub_case_for_ncpl(ncpl, dx_m, base_period="day"):
    """A Case with only what _set_cice_ndtd/_coupling_interval read."""
    from types import SimpleNamespace
    import numpy as np
    import CrocoDash.case as case_mod

    case = case_mod.Case.__new__(case_mod.Case)
    values = {
        "NCPL_BASE_PERIOD": base_period,
        "CALENDAR": "GREGORIAN",
        "ICE_NCPL": ncpl,
        "WAV_NCPL": ncpl,
    }
    case._cime_case = SimpleNamespace(get_value=lambda name: values[name])
    cells = np.full((4, 4), dx_m)
    case.ocn_grid = SimpleNamespace(dxt=cells, dyt=cells * 1.2)
    return case


@pytest.mark.parametrize(
    "ncpl, dx_m, expected",
    [
        (24, 5450.0, 3),  # big_alaska.019: 1/8 deg near 67N, hourly ice step
        (48, 5450.0, 2),  # half-hour ice step
        (24, 100_000.0, 1),  # ~1 deg: one step is already enough
    ],
)
def test_set_cice_ndtd_scales_with_grid_and_ice_step(monkeypatch, ncpl, dx_m, expected):
    """One hourly dynamics step on a ~5 km grid made big_alaska.019 abort in
    ridging (aice0 < 0); three substeps ran."""
    import CrocoDash.case as case_mod

    written = {}
    monkeypatch.setattr(
        case_mod,
        "append_user_nl",
        lambda model, pairs, **kw: written.update({model: dict(pairs)}),
    )
    _stub_case_for_ncpl(ncpl, dx_m)._set_cice_ndtd()
    assert written["cice"]["ndtd"] == str(expected)


def test_coupling_interval_rejects_uneven_ncpl():
    with pytest.raises(ValueError, match="ICE_NCPL doesn't divide"):
        _stub_case_for_ncpl(7, 5450.0)._coupling_interval("ICE")


def _stub_case_for_xmlchanges(monkeypatch, batch_system, queues):
    """A Case with only what _apply_final_xmlchanges reads; returns it and
    the xml variables it changes."""
    from types import SimpleNamespace
    import CrocoDash.case as case_mod

    changed = {}
    monkeypatch.setattr(
        case_mod, "xmlchange", lambda var, val, **kw: changed.update({var: val})
    )
    case = case_mod.Case.__new__(case_mod.Case)
    case.machine = "some-machine"
    case.caseroot = "/nonexistent/caseroot"
    case.is_non_local = False
    batch = SimpleNamespace(_get_all_queue_names=lambda: queues)
    grids = {
        "ATM_GRID": "TL319",
        "LND_GRID": "TL319",
        "ROF_GRID": "null",
        "WAV_GRID": "null",
    }
    case._cime_case = SimpleNamespace(
        get_value={"BATCH_SYSTEM": batch_system, **grids}.__getitem__,
        get_env={"batch": batch}.__getitem__,
    )
    tl319 = SimpleNamespace(nx="640", ny="320")
    case.cime = SimpleNamespace(
        domains={"atm": {"TL319": tl319}, "lnd": {"TL319": tl319}, "rof": {}, "wav": {}}
    )
    return case, changed


def test_standard_grids_get_their_nx_and_ny(monkeypatch):
    """CDEPS stops at startup when a data component's NX*NY isn't its mesh size."""
    case, changed = _stub_case_for_xmlchanges(monkeypatch, "pbs", [])
    case._apply_final_xmlchanges()
    assert (changed["ATM_NX"], changed["ATM_NY"]) == ("640", "320")
    assert "ROF_NX" not in changed


@pytest.mark.parametrize(
    "batch_system, queues, expected",
    [
        ("pbs", ["develop", "main"], "develop"),
        ("none", [], None),  # ubuntu-latest: xmlchange rejects any queue
    ],
)
def test_job_queue_is_set_only_on_a_machine_with_a_batch_system(
    monkeypatch, batch_system, queues, expected
):
    case, changed = _stub_case_for_xmlchanges(monkeypatch, batch_system, queues)
    case._apply_final_xmlchanges(job_queue="develop", job_wallclock_time="01:00:00")
    assert changed.get("JOB_QUEUE") == expected
    assert changed["JOB_WALLCLOCK_TIME"] == "01:00:00"


def test_an_unknown_job_queue_lists_the_valid_ones(monkeypatch):
    case, changed = _stub_case_for_xmlchanges(monkeypatch, "pbs", ["develop", "main"])
    with pytest.raises(ValueError, match="Valid queues: develop, main"):
        case._apply_final_xmlchanges(job_queue="mian")
    assert "JOB_QUEUE" not in changed


@pytest.mark.parametrize(
    "caseroot, inputdir, match",
    [
        ("case", "my input", "whitespace"),
        ("my case", "input", "whitespace"),
        ("case", "x" * 128, "128-character"),
    ],
)
def test_paths_the_model_cant_read_are_refused_up_front(
    tmp_path, caseroot, inputdir, match
):
    """MOM6 cuts INPUTDIR at 128 characters, and CIME and NUOPC split paths on
    whitespace. Either way the run failed at start without naming the path."""
    import inspect
    from CrocoDash.case import Case

    # The paths are checked before any other argument is read, so those can be None.
    args = dict.fromkeys(inspect.signature(Case.init_args_check).parameters)
    args.update(caseroot=tmp_path / caseroot, inputdir=tmp_path / inputdir)
    with pytest.raises(ValueError, match=match):
        Case.init_args_check(**args)


@pytest.mark.parametrize(
    "caseroot, inputdir",
    [
        ("case", "case"),
        ("case", "case/input"),
        ("input/ocn", "input"),
        ("input/extract_forcings/case", "input"),
    ],
)
def test_overlapping_caseroot_and_inputdir_are_refused_up_front(
    tmp_path, caseroot, inputdir
):
    """create_newcase needs the caseroot not to exist yet, and inputdir and its
    ocn/ice/wav folders are written first, so either inside the other used to fail
    with an unclear error later on. A caseroot in extract_forcings was deleted by
    configure_forcings on override."""
    from CrocoDash.case import Case

    # The paths are checked before any other argument is read, so those can be None.
    with pytest.raises(ValueError, match="can't be"):
        Case.init_args_check(
            **dict.fromkeys(
                [
                    "cime",
                    "ocn_grid",
                    "ocn_topo",
                    "ocn_vgrid",
                    "compset_lname",
                    "atm_grid_name",
                    "rof_grid_name",
                    "ninst",
                    "machine",
                    "project",
                ]
            ),
            caseroot=tmp_path / caseroot,
            inputdir=tmp_path / inputdir,
            override=False,
        )


def test_a_configuration_error_raises_instead_of_returning_a_half_built_case(
    CrocoDash_case_factory, tmp_path, monkeypatch
):
    import CrocoDash.case as case_mod
    from ProConPy.dev_utils import ConstraintViolation

    def fail(self, *args, **kwargs):
        raise ConstraintViolation("no such grid")

    monkeypatch.setattr(case_mod.Case, "_configure_case", fail)
    with pytest.raises(RuntimeError, match="Case configuration failed: no such grid"):
        CrocoDash_case_factory(tmp_path)


def test_relative_paths_in_missing_folders_give_a_case_with_absolute_paths(
    CrocoDash_case_factory, tmp_path, monkeypatch
):
    """visualCaseGen refused a path whose parent folder was missing. A relative
    inputdir went as is into user_nl_mom and the state file, which are read from
    other folders, and create_newcase put a relative caseroot under $HOME."""
    monkeypatch.chdir(tmp_path)
    name = f"case-{uuid4().hex}"  # the run dir is named after it
    case = CrocoDash_case_factory(
        tmp_path, caseroot=f"cases/{name}", inputdir=f"input/{name}"
    )
    assert case.caseroot == tmp_path.resolve() / "cases" / name
    ocn = tmp_path.resolve() / "input" / name / "ocn"
    assert f"INPUTDIR = {ocn}\n" in (case.caseroot / "user_nl_mom").read_text()


def _fail_create_case(monkeypatch, exc):
    from visualCaseGen.custom_widget_types.case_creator import CaseCreator

    def fail(self, do_exec):
        raise exc

    monkeypatch.setattr(CaseCreator, "create_case", fail)


@pytest.mark.parametrize(
    "exc",
    [RuntimeError("create_newcase failed"), KeyboardInterrupt()],
    ids=["error", "ctrl-c"],
)
def test_a_failed_create_leaves_nothing_behind(
    CrocoDash_case_factory, tmp_path, monkeypatch, exc
):
    """Carrying on after a failed create_newcase only moves the error to
    get_case on a caseroot that was never made. The failed attempt must not
    leave half-made dirs that make a retry fail with "already exists"; with
    override=True (as the factory uses) the previous case is gone either way."""
    previous = tmp_path / "inputdir"
    previous.mkdir()
    (previous / "marker").write_text("previous case")

    _fail_create_case(monkeypatch, exc)
    with pytest.raises(type(exc)):
        CrocoDash_case_factory(tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_override_leaves_the_rest_of_the_output_dir_alone(
    CrocoDash_case_factory, tmp_path, monkeypatch
):
    """<CIME_OUTPUT_ROOT>/<case name> can be any folder there, such as archive/,
    which holds every case's short-term archive. Override removes only the bld
    and run in it, which create_newcase refuses to reuse."""
    import CrocoDash.case as case_mod

    scratch = tmp_path / "scratch"  # stands in for CIME_OUTPUT_ROOT
    name = f"shared-{uuid4().hex}"
    for file in ("bld/old.o", "run/old.nc", "othercase/hist/h.nc"):
        (scratch / name / file).parent.mkdir(parents=True)
        (scratch / name / file).write_text("")
    initialize = case_mod.initialize_visualCaseGen

    def initialize_with_scratch(cesmroot):
        cime = initialize(cesmroot)
        cime.cime_output_root = str(scratch)
        return cime

    monkeypatch.setattr(case_mod, "initialize_visualCaseGen", initialize_with_scratch)
    _fail_create_case(monkeypatch, RuntimeError("create_newcase failed"))
    with pytest.raises(RuntimeError, match="create_newcase failed"):
        CrocoDash_case_factory(tmp_path / "cases", caseroot=tmp_path / "cases" / name)
    left = sorted(p.relative_to(scratch / name) for p in (scratch / name).rglob("*"))
    assert [str(p) for p in left] == [
        "othercase",
        "othercase/hist",
        "othercase/hist/h.nc",
    ]


def test_override_says_what_it_removes(tmp_path, capsys):
    from CrocoDash.case import _remove_previous

    old = tmp_path / "old_case"
    old.mkdir()
    _remove_previous(old)
    _remove_previous(tmp_path / "never_existed")
    assert not old.exists()
    assert capsys.readouterr().out == f"Removing previous case files: {old}\n"


def test_a_failed_attempt_leaves_a_preexisting_dir_alone(tmp_path):
    """The build/run dir may be an earlier case's, left behind (M2) with
    override=False; create_newcase refuses it, and it is not ours to delete."""
    from CrocoDash.case import _remove_failed_attempt

    bld_run, caseroot, inputdir = (tmp_path / n for n in ("bld_run", "case", "input"))
    bld_run.mkdir()
    (bld_run / "marker").write_text("earlier run")
    caseroot.mkdir()
    inputdir.mkdir()
    _remove_failed_attempt(
        [inputdir, caseroot, bld_run, caseroot], preexisting={bld_run}
    )
    assert sorted(p.name for p in tmp_path.iterdir()) == ["bld_run"]
    assert (bld_run / "marker").read_text() == "earlier run"


def test_a_mom6_compset_without_regional_is_refused(tmp_path, gen_grid_topo_vgrid):
    """Without %REGIONAL the case silently gets MOM6's global parameter defaults."""
    from CrocoDash.case import Case

    grid, topo, vgrid = gen_grid_topo_vgrid
    unread = dict.fromkeys(["cime", "atm_grid_name", "rof_grid_name", "ninst"])
    with pytest.raises(ValueError, match="%REGIONAL"):
        Case.init_args_check(
            **unread,
            caseroot=tmp_path / "case",
            inputdir=tmp_path / "input",
            ocn_grid=grid,
            ocn_topo=topo,
            ocn_vgrid=vgrid,
            compset_lname="1850_DATM%JRA_SLND_SICE_MOM6_SROF_SGLC_SWAV",
            machine=None,
            project=None,
            override=False,
        )
