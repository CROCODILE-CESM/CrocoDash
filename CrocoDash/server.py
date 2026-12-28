"""The recipe builder: a web page that writes a ``crocodash create`` recipe.

``crocodash explore`` runs it on your machine; a server at NCAR hosts it for the
docs, which show it in a frame. It is a plain HTML form in steps, with no
JavaScript: Next, Back, Update and the step buttons post the whole form, and
the server sends back a page. The fields come from
`CrocoDash.recipe.recipe_schema` and `CrocoDash.recipe.forcing_specs`, the
YAML beside them from what the form holds. The server keeps nothing between
requests: the other steps' answers ride along in hidden fields.

Form values arrive as text: JSON (numbers, true/false, lists) or a YAML flow
list, or else the text itself. A blank required field is written as
`CrocoDash.recipe.FILL_IN`, an optional one only when it differs from its
default. Requires fastapi and uvicorn
(``pip install fastapi "uvicorn[standard]"``).
"""

import json
import zlib
from functools import cache
from html import escape
from pathlib import Path
from typing import NamedTuple
from urllib.parse import parse_qsl, quote

import yaml
from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from CrocoDash.recipe import (
    FILL_IN,
    REQUIRED,
    forcing_specs,
    recipe_schema,
    unfilled,
    validate_config_structure,
)

PORT = 8766
STEPS = {
    "grid": "Horizontal grid",
    "topo": "Bathymetry",
    "vgrid": "Vertical grid",
    "case": "Case and compset",
    "forcings": "Forcings",
    "run": "Create and run",
}

app = FastAPI(title="CrocoDash recipe builder")
app.mount(
    "/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static"
)
_schema = cache(recipe_schema)


@app.get("/", response_class=HTMLResponse)
def index():
    return _page([])


@app.post("/", response_class=HTMLResponse)
async def update(request: Request):
    pairs = parse_qsl((await request.body()).decode(), keep_blank_values=True)
    return await run_in_threadpool(_page, pairs)


@app.get("/health")
def health():
    return {"status": "ok"}


class _Field(NamedTuple):
    key: str  # its name in the form
    name: str  # its key in the recipe
    text: str  # what the form shows
    required: bool
    written: bool  # whether the recipe holds it
    row: str  # its label and input
    shape: str  # its key, and its choices if a select
    group: str = ""  # its forcing configurator


def _page(pairs):
    """The page for the posted (name, value) pairs: the step asked for, with
    the recipe beside it. A step whose fields changed (another grid source or
    product) is shown again before Next moves on."""
    form = dict(pairs)
    step = int(form.pop("step", 0))
    go = int(form.pop("go", step))
    shape = form.pop("shape", None)
    fields, config = _fields(form)
    keys = list(STEPS)
    if go > step and _shape(fields[keys[step]]) != shape:
        go = step
    step = min(max(go, 0), len(keys) - 1)
    key = keys[step]
    here = fields[key]
    shown = {f.key for f in here}
    hidden = "".join(
        f'<input type="hidden" name="{escape(k)}" value="{escape(v)}">'
        for k, v in form.items()
        if k not in shown
    )
    # The first button is the one Enter presses, so Next comes first.
    buttons = []
    if step < len(keys) - 1:
        buttons.append(f'<button name="go" value="{step + 1}">Next →</button>')
    if here:
        buttons.append(f'<button name="go" value="{step}">Update</button>')
    if step > 0:
        buttons.append(f'<button name="go" value="{step - 1}">← Back</button>')
    nav = "".join(
        f'<button name="go" value="{i}"{" class=croc-on" if i == step else ""}>'
        f"{i + 1}. {title}</button>"
        for i, title in enumerate(STEPS.values())
    )
    body = _run(config) if key == "run" else _step(key, here)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CrocoDash recipe builder</title>
<link rel="stylesheet" href="static/croc_generator.css">
</head>
<body>
<form method="post" action="./" autocomplete="off">
<input type="hidden" name="step" value="{step}">
<input type="hidden" name="shape" value="{_shape(here)}">
{hidden}
<div class="croc-main">
<fieldset><legend>{STEPS[key]}</legend>{body}</fieldset>
<div class="croc-buttons">{"".join(buttons)}</div>
<nav class="croc-nav">{nav}</nav>
</div>
{_recipe(config)}
</form>
</body>
</html>
"""


def _fields(form):
    """Every step's fields for what the form holds, and the recipe they write."""
    schema = _schema()
    fields = {
        key: _section_fields(key, schema[key], form)
        for key in ("grid", "topo", "vgrid", "case")
    }
    config = {key: _written(f) for key, f in fields.items()}
    fields["forcings"] = _forcing_fields(config["case"]["compset"], form)
    config["forcings"] = _written(fields["forcings"])
    fields["run"] = []
    return fields, config


def _section_fields(key, section, form):
    """A grid, topo, vgrid or case section's fields. In the first three, a
    select (``source`` or ``type``) picks a mom6_forge method, whose own
    fields follow."""
    choices = section.get("choices", {})
    fields = [
        _field(form, f"{key}.{name}", name, default, choices.get(name))
        for name, default in section["fields"].items()
    ]
    if choose := section.get("choose"):
        pick = _field(
            form, f"{key}.{choose}", choose, REQUIRED, list(section["options"])
        )
        fields.append(pick)
        fields += [
            _field(form, f"{key}.{pick.text}.{name}", name, default)
            for name, default in section["options"][pick.text].items()
        ]
    return fields


@cache
def _defaults(compset):
    return {spec.name: spec.default for spec in forcing_specs(compset)}


def _forcing_fields(compset, form):
    """The compset's forcing fields. A value can change another field's
    choices (a product, its access methods), so the fields are worked out
    again until they hold still."""
    texts = form
    for _ in range(3):
        values = {
            key.removeprefix("forcings."): _parse(text)
            for key, text in texts.items()
            if key.startswith("forcings.") and text.strip()
        }
        fields = [
            _field(
                texts,
                f"forcings.{spec.name}",
                spec.name,
                (
                    REQUIRED
                    if spec.required
                    else _defaults(compset).get(spec.name, spec.default)
                ),
                spec.choices,
                spec.comment,
            )._replace(group=spec.configurator)
            for spec in forcing_specs(compset, values)
        ]
        shown = {f.key: f.text for f in fields}
        if all(texts.get(key, "").strip() == text for key, text in shown.items()):
            break
        texts = shown
    return fields


def _field(form, key, name, default, choices=None, hint=None):
    """A field, holding the form's text for it, or its default when new. A
    select holds one of its choices: the form's, matched without case, or
    else the first."""
    required = default is REQUIRED
    text = form.get(key, "" if required else _shown(default)).strip()
    if choices:
        options = ([] if required else [""]) + [_shown(c) for c in choices]
        text = next(
            (o for o in options if o.lower() == text.lower()), _shown(choices[0])
        )
        control = "".join(
            f"<option{' selected' if o == text else ''}>{escape(o)}</option>"
            for o in options
        )
        control = f'<select id="{key}" name="{key}">{control}</select>'
        shape = f"{key}={'/'.join(options)}"
    else:
        placeholder = ' placeholder="required"' if required else ""
        control = (
            f'<input type="text" id="{key}" name="{key}" value="{escape(text)}"'
            f"{placeholder}>"
        )
        shape = key
    star = " *" if required else ""
    row = f'<label for="{key}">{escape(name)}{star}</label>{control}'
    if hint:
        row += f'<small class="croc-hint">{escape(hint)}</small>'
    written = required or bool(text and text.lower() != _shown(default).lower())
    return _Field(key, name, text, required, written, row, shape)


def _shape(fields):
    """A short stamp of which fields a step shows and their choices."""
    return str(zlib.crc32("|".join(f.shape for f in fields).encode()))


def _step(key, fields):
    """A step's fields; the forcings in one part per configurator."""
    if key != "forcings":
        return _rows(fields)
    parts = {}
    for f in fields:
        parts.setdefault(f.group, []).append(f)
    return "".join(
        (
            f'<div class="croc-cfg"><strong>{name}</strong>{_rows(part)}</div>'
            if any(f.required for f in part)
            else f'<div class="croc-cfg">{_rows(part, f"{name} (optional)")}</div>'
        )
        for name, part in parts.items()
    )


def _rows(fields, summary="More options"):
    """The required fields, then the optional ones folded away: open when one
    of them is changed. Folded fields are posted too."""
    html = "".join(f.row for f in fields if f.required)
    html = f'<div class="croc-rows">{html}</div>' if html else ""
    optional = [f for f in fields if not f.required]
    if optional:
        is_open = " open" if any(f.written for f in optional) else ""
        rows = "".join(f.row for f in optional)
        html += (
            f"<details{is_open}><summary>{summary}</summary>"
            f'<div class="croc-rows">{rows}</div></details>'
        )
    return html


def _written(fields):
    return {f.name: _parse(f.text) if f.text else FILL_IN for f in fields if f.written}


def _recipe(config):
    """The recipe as YAML, and what it still needs."""
    text = yaml.safe_dump(config, sort_keys=False)
    missing = unfilled(config)
    todo = [f"Still to fill in: {', '.join(missing)}."] if missing else []
    try:
        validate_config_structure(config)
    except ValueError as e:
        todo.append(str(e))
    todo = "".join(f"<li>{escape(t)}</li>" for t in todo)
    return f"""<div id="croc-out">
<strong>recipe.yaml</strong>
<ul class="croc-warn">{todo}</ul>
<pre id="croc-yaml">{escape(text)}</pre>
<a download="recipe.yaml" href="data:text/yaml;charset=utf-8,{quote(text)}">Download</a>
· <a href="./">Start over</a>
</div>"""


def _run(config):
    """The last step: the commands that use the recipe."""
    caseroot = config["case"]["caseroot"]
    caseroot = "<caseroot>" if caseroot == FILL_IN else caseroot
    commands = "\n".join(
        [
            "# make the grids, the case and its forcing, then process the forcing",
            "crocodash create --config recipe.yaml",
            "",
            "# or stop before processing, and process it in a batch job",
            "crocodash create --config recipe.yaml --configure-only",
            f"crocodash process --caseroot {caseroot} --all",
            "",
            "# build and run",
            f"cd {caseroot} && ./case.build && ./case.submit",
        ]
    )
    return (
        "<p>Download the recipe, then on a machine with CESM:</p>"
        f"<pre>{escape(commands)}</pre>"
    )


def _shown(value):
    """A value as the form shows it: text as is, anything else as JSON."""
    if value is None:
        return ""
    return value if isinstance(value, str) else json.dumps(value)


def _parse(text):
    """A form value as the recipe holds it."""
    try:
        return json.loads(text)
    except ValueError:
        pass
    if text[:1] in ("[", "{"):
        try:
            return yaml.safe_load(text)
        except yaml.YAMLError:
            pass
    return text


def show(port: int = PORT, height: int = 900):
    """Embed the recipe builder in a Jupyter cell.

    The server must be running (``crocodash explore --no-browser``) and
    reachable from the browser at ``localhost:<port>``.

    Examples
    --------
    >>> from CrocoDash.server import show
    >>> show()
    """
    from IPython.display import IFrame

    return IFrame(f"http://localhost:{port}/", width="100%", height=height)
