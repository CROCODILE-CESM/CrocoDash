"""The ``crocodash`` command line: create, process, dump and share cases.

Each subcommand wraps a Python entry point, e.g. ``create`` runs
:func:`CrocoDash.recipe.create_case_from_yaml` on a YAML config.
"""

import argparse
import json
import shlex
import sys
from pathlib import Path


class CrocoDashCliError(Exception):
    """A deliberate, user-facing CLI error.

    main() prints this cleanly and exits(1) instead of showing a traceback.
    Only raise this for conditions a user can act on (e.g. "run this other
    command first") -- never to blanket-catch unexpected bugs, which should
    keep their real traceback.
    """


def _download_script_error(written, rerun):
    """DownloadScriptWritten's message with the crocodash command to run next.

    Its own message says to run process_forcings() again, the Python call.
    """
    scripts = ", ".join(str(script) for script in sorted(written.scripts))
    return CrocoDashCliError(
        f"Wrote the download requests to {scripts}. Run it, then run:\n  {rerun}"
    )


def _create(args):
    from CrocoDash.recipe import load_config, create_case_from_yaml
    from CrocoDash.forcing.utils import DownloadScriptWritten

    config = load_config(args.config)
    try:
        create_case_from_yaml(
            config, override=args.override, configure_only=args.configure_only
        )
    except DownloadScriptWritten as written:
        caseroot = Path(config["case"]["caseroot"]).expanduser()
        rerun = ["crocodash", "process", "--caseroot", str(caseroot), "--all"]
        raise _download_script_error(written, shlex.join(rerun))


def _dump(args):
    from CrocoDash.recipe import case_to_yaml
    import yaml

    config = case_to_yaml(args.caseroot)
    yaml.dump(config, sys.stdout, default_flow_style=False, sort_keys=False)


def _process(args):
    from CrocoDash import case_state
    from CrocoDash.forcing.driver import run_workflow, resolve_components
    from CrocoDash.forcing.utils import DownloadScriptWritten
    from CrocoDash.forcing.base import (
        CONFIG_FILENAME,
        ForcingConfigRegistry,
        read_config,
    )

    if args.config:
        config_path = Path(args.config)
    elif args.caseroot:
        caseroot = Path(args.caseroot)
        state = case_state.read(caseroot)
        config_path = Path(state["inputdir"]) / "extract_forcings" / CONFIG_FILENAME
        if not config_path.exists():
            raise CrocoDashCliError(
                f"Forcing configuration not found at {config_path}\n"
                "Run case.configure_forcings() before calling 'crocodash process'."
            )
    elif (Path.cwd() / CONFIG_FILENAME).exists():
        # Ran directly from inside the extract_forcings/ directory
        config_path = Path.cwd() / CONFIG_FILENAME
    else:
        raise CrocoDashCliError(
            "No config.json found in the current directory and no --config or --caseroot provided.\n"
            "Run from inside an extract_forcings/ directory, or pass --caseroot <path> or --config <path>."
        )

    config = read_config(config_path)

    args = resolve_components(args, config)

    flag_names = ForcingConfigRegistry.all_process_flags()
    if not any(getattr(args, name) for name in flag_names):
        args.subparser.print_help()
        return

    try:
        run_workflow(
            config_path=config_path,
            **{name: getattr(args, name) for name in flag_names},
            preview=config["conditions"]["outputs"].get("preview", False),
        )
    except DownloadScriptWritten as written:
        # The same command picks up where this one stopped.
        raise _download_script_error(written, shlex.join(["crocodash", *sys.argv[1:]]))


def _bundle(args):
    from CrocoDash.shareable import CaseBundle  # lazy import for faster startup

    case = CaseBundle(args.caseroot)
    case.identify_non_standard_case_info(
        cesmroot=args.cesmroot,
        machine=args.machine,
        project_number=args.project,
    )
    bundle_path = case.bundle(args.output_dir)
    print(f"Bundle written to: {bundle_path}")


def _duplicate_case(args):
    from CrocoDash.shareable import duplicate_case

    new_case = duplicate_case(
        caseroot=args.source,
        new_caseroot=args.case,
        new_inputdir=args.inputdir,
        bundle_dir=args.bundle_dir,
    )
    print(f"Duplicated case created at: {new_case.caseroot}")


def _template(args):
    """Thin wrapper over crocogallery's template renderer.

    The gallery owns the template sources -- notebooks, known_paths.json, and
    the loose pbs/yaml assets -- so it owns the rendering too. This only maps
    CLI arguments onto that call and keeps the error output friendly.
    """
    from crocogallery import list_notebooks, write_template
    from crocogallery.template import DEFAULT_TEMPLATE_NOTEBOOK_ID, uses_notebook

    try:
        if args.list_notebooks:
            for nb_id in sorted(list_notebooks()):
                print(nb_id)
            return

        if not args.output:
            args.subparser.error(
                "--output is required unless --list-notebooks is given."
            )

        if args.notebook != DEFAULT_TEMPLATE_NOTEBOOK_ID and not uses_notebook(
            args.output, args.kind
        ):
            print(
                f"[info] --notebook is ignored for --kind={args.kind!r} output "
                f"{Path(args.output).suffix!r}; those templates are standalone files."
            )

        output = write_template(
            args.output,
            notebook_id=args.notebook,
            machine=args.machine,
            kind=args.kind,
        )
        print(f"Template written to: {output}")
        if not args.machine:
            print("Tip: rerun with --machine glade to pre-fill known dataset paths.")
    except KeyError as e:
        # KeyError.__str__ reprs its (possibly multi-line) argument, which
        # turns embedded newlines into literal "\n" -- print the original
        # message instead so multi-line "available options" listings stay
        # readable, then exit cleanly instead of a raw traceback.
        print(e.args[0] if e.args else str(e), file=sys.stderr)
        sys.exit(1)
    except FileNotFoundError as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)


def _fork(args):
    from CrocoDash.shareable import ForkBundle

    plan = json.loads(args.plan) if args.plan else None

    forker = ForkBundle(args.bundle)
    forker.fork(
        cesmroot=args.cesmroot,
        machine=args.machine,
        project_number=args.project,
        new_caseroot=args.caseroot,
        new_inputdir=args.inputdir,
        plan=plan,
    )


def _explore(args):
    import threading
    import time
    import webbrowser

    try:
        import uvicorn

        from CrocoDash.server import PORT, app
    except ImportError:
        raise CrocoDashCliError(
            "crocodash explore needs fastapi and uvicorn:\n"
            "  pip install fastapi 'uvicorn[standard]'"
        )

    port = args.port or PORT
    url = f"http://localhost:{port}/"
    print(f"CrocoDash recipe builder: {url}  (Ctrl-C to stop)")

    if not args.no_browser:

        def _open():
            time.sleep(1.5)
            webbrowser.open(url)

        threading.Thread(target=_open, daemon=True).start()

    uvicorn.run(app, host="localhost", port=port, log_level="warning")


def build_parser():
    """The ``crocodash`` parser; each subcommand sets ``func`` to its handler."""
    parser = argparse.ArgumentParser(
        prog="crocodash",
        description="Create, process, inspect and share CrocoDash cases.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # --- create ---
    create_parser = subparsers.add_parser(
        "create",
        help="Create a new CrocoDash case from a YAML config file.",
    )
    create_parser.add_argument(
        "--config", required=True, help="Path to the YAML case config file."
    )
    create_parser.add_argument(
        "--override",
        action="store_true",
        default=False,
        help="Delete any existing caseroot, inputdir and CESM build/run directory "
        "of the same name first, processed forcing files included.",
    )
    create_parser.add_argument(
        "--configure-only",
        action="store_true",
        default=False,
        dest="configure_only",
        help="Configure forcings but skip process_forcings — for cases that need to "
        "stage custom input data before running the forcing extraction.",
    )
    create_parser.set_defaults(func=_create)

    # --- dump ---
    dump_parser = subparsers.add_parser(
        "dump",
        help="Print a YAML representation of an existing CrocoDash case to stdout.",
    )
    dump_parser.add_argument(
        "--caseroot", required=True, help="Path to the existing CESM caseroot."
    )
    dump_parser.set_defaults(func=_dump)

    # --- process ---
    ef_parser = subparsers.add_parser(
        "process",
        help="Run the forcing extraction workflow for an existing CrocoDash case.",
    )
    ef_parser.add_argument(
        "--config",
        default=None,
        help="Path to the case's forcing config "
        "(<inputdir>/extract_forcings/config.json). Takes precedence over --caseroot.",
    )
    ef_parser.add_argument(
        "--caseroot",
        default=None,
        help="Path to the CESM caseroot. With neither --config nor --caseroot, "
        "config.json in the current directory is used.",
    )
    ef_top = ef_parser.add_argument_group("Top-level actions")
    ef_top.add_argument(
        "--all", action="store_true", help="Run every component the case configured."
    )
    ef_components = ef_parser.add_argument_group(
        "Forcing components",
        "One flag per forcing component. A requested component the case did not "
        "configure is skipped with a message.",
    )
    # One flag per process-component any registered forcing type declares --
    # adding a new forcing type's process_components entry surfaces its flag
    # here automatically, no hand-added add_argument() call needed.
    from CrocoDash.forcing.base import ForcingConfigRegistry

    for flag_name in sorted(ForcingConfigRegistry.all_process_flags()):
        ef_components.add_argument(
            f"--{flag_name}", action="store_true", help=f"Run {flag_name}"
        )
    ef_top.add_argument(
        "--skip",
        nargs="*",
        default=[],
        help="Skip components by name (e.g. --skip tides runoff)",
    )
    ef_parser.set_defaults(func=_process, subparser=ef_parser)

    # --- bundle ---
    bundle_parser = subparsers.add_parser(
        "bundle",
        help="Read an existing CrocoDash case and produce a shareable bundle.",
    )
    bundle_parser.add_argument(
        "--caseroot", required=True, help="Path to the existing CESM caseroot."
    )
    bundle_parser.add_argument(
        "--output-dir",
        required=True,
        dest="output_dir",
        help="Directory to write the bundle into.",
    )
    bundle_parser.add_argument(
        "--cesmroot",
        required=True,
        help="CESM source root used to build a temporary reference case; the "
        "bundle records how your case differs from it.",
    )
    bundle_parser.add_argument(
        "--machine",
        required=True,
        help="Machine name for the reference case (e.g. derecho).",
    )
    bundle_parser.add_argument(
        "--project",
        required=True,
        help="Project/account number for the reference case.",
    )
    bundle_parser.set_defaults(func=_bundle)

    # --- duplicate ---
    duplicate_parser = subparsers.add_parser(
        "duplicate", help="Duplicate an existing CrocoDash case to a new location."
    )
    duplicate_parser.add_argument(
        "--source",
        required=True,
        help="Path to the existing CESM caseroot to duplicate from.",
    )
    duplicate_parser.add_argument(
        "--case",
        required=True,
        help="Path for the new duplicated caseroot.",
    )
    duplicate_parser.add_argument(
        "--inputdir",
        required=True,
        help="Path for the new input directory.",
    )
    duplicate_parser.add_argument(
        "--bundle-dir",
        default=None,
        dest="bundle_dir",
        help="Where to keep the bundle (default: inside new caseroot).",
    )
    duplicate_parser.set_defaults(func=_duplicate_case)

    # --- fork ---
    fork_parser = subparsers.add_parser(
        "fork", help="Create a new case from a CrocoDash bundle."
    )
    fork_parser.add_argument(
        "--bundle", required=True, help="Path to the bundle directory."
    )
    fork_parser.add_argument(
        "--caseroot", required=True, help="Path for the new caseroot."
    )
    fork_parser.add_argument(
        "--inputdir", required=True, help="Path for the new input directory."
    )
    fork_parser.add_argument(
        "--cesmroot", required=True, help="Path to the CESM source root."
    )
    fork_parser.add_argument(
        "--machine", required=True, help="Machine name (e.g. derecho)."
    )
    fork_parser.add_argument("--project", required=True, help="Project/account number.")
    fork_parser.add_argument(
        "--plan",
        default=None,
        help='JSON object controlling what non-standard CESM state to copy, e.g. \'{"xml_files": true, "user_nl": true, "source_mods": false, "xmlchanges": true}\'.',
    )
    fork_parser.set_defaults(func=_fork)

    # --- template ---
    template_parser = subparsers.add_parser(
        "template",
        help="Write a starter CrocoDash case file, or a PBS submission script.",
    )
    template_parser.add_argument(
        "--kind",
        choices=["case", "pbs"],
        default="case",
        help=(
            "Kind of template to write. 'case' (default) writes a case definition "
            "-- format picked by --output's suffix (.yaml for a config, .ipynb for "
            "a notebook, .py for a script). 'pbs' writes a PBS batch script for "
            "submitting `crocodash process` to an HPC queue."
        ),
    )
    template_parser.add_argument(
        "--output",
        default=None,
        help="Output path. For --kind case: .yaml, .ipynb, or .py. For --kind pbs: any path, or a .pbs suffix (which also selects the pbs template without needing --kind pbs). Required unless --list-notebooks is given.",
    )
    template_parser.add_argument(
        "--machine",
        default=None,
        help="Pre-fill known dataset paths for this machine (e.g. glade). Omit to leave <KEY> placeholders.",
    )
    from crocogallery.template import DEFAULT_TEMPLATE_NOTEBOOK_ID

    template_parser.add_argument(
        "--notebook",
        default=DEFAULT_TEMPLATE_NOTEBOOK_ID,
        help=(
            "Gallery notebook ID to use as the template source "
            f"(default: {DEFAULT_TEMPLATE_NOTEBOOK_ID}). "
            "Pass --list-notebooks to see all available IDs."
        ),
    )
    template_parser.add_argument(
        "--list-notebooks",
        action="store_true",
        default=False,
        dest="list_notebooks",
        help="Print all available gallery notebook IDs and exit.",
    )
    template_parser.set_defaults(func=_template, subparser=template_parser)

    # --- explore ---
    explore_parser = subparsers.add_parser(
        "explore",
        help="Start the YAML recipe builder server and open it in the browser.",
    )
    explore_parser.add_argument(
        "--port",
        type=int,
        default=8766,
        help="Port for the local server (default: 8766).",
    )
    explore_parser.add_argument(
        "--no-browser",
        action="store_true",
        default=False,
        dest="no_browser",
        help="Start the server without opening the browser.",
    )
    explore_parser.set_defaults(func=_explore, subparser=explore_parser)

    return parser


def main(argv=None):
    """Run the ``crocodash`` command on `argv` (default ``sys.argv[1:]``)."""
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except CrocoDashCliError as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
