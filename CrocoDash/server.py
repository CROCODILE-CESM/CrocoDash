"""The recipe builder: a web page that writes a ``crocodash create`` recipe.

``crocodash explore`` runs it on your machine; ``deploy/`` hosts it for the
docs, which show it in a frame. Python writes the whole page: the fields come
from `CrocoDash.recipe.recipe_schema` and `CrocoDash.recipe.forcing_specs`, the
YAML from what the form holds. There is no JavaScript of our own: htmx
(``static/htmx.min.js``, version 2.0.11, used as is) posts the form when a
field changes and puts the reply in place. A select or a tick box can change
which fields there are, so it brings back the whole form; a text field only
the recipe.

Form values arrive as text: JSON (numbers, true/false, lists) or a YAML flow
list, or else the text itself. A blank required field is written as
`CrocoDash.recipe.FILL_IN`, an optional one only when it differs from its
default. Requires fastapi and uvicorn
(``pip install fastapi "uvicorn[standard]"``).
"""

import json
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
TITLES = {
    "grid": "Horizontal grid",
    "topo": "Bathymetry",
    "vgrid": "Vertical grid",
    "case": "Case and compset",
}
# What a text field does on a change: post the form and swap in the recipe.
_TEXT_POSTS = (
    'hx-post="./" hx-trigger="change consume" '
    'hx-target="#croc-out" hx-select="#croc-out"'
)

app = FastAPI(title="CrocoDash recipe builder")
app.mount(
    "/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static"
)
_schema = cache(recipe_schema)


@app.get("/", response_class=HTMLResponse)
def index():
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CrocoDash recipe builder</title>
<link rel="stylesheet" href="static/croc_generator.css">
<script src="static/htmx.min.js"></script>
</head>
<body>
{_form([])}
</body>
</html>
"""


@app.post("/", response_class=HTMLResponse)
async def update(request: Request):
    pairs = parse_qsl((await request.body()).decode(), keep_blank_values=True)
    return await run_in_threadpool(_form, pairs)


@app.get("/health")
def health():
    return {"status": "ok"}


class _Field(NamedTuple):
    name: str  # its key in the recipe
    text: str  # what the form shows
    required: bool
    written: bool  # whether the recipe holds it
    row: str  # its label and input


def _form(pairs):
    """The form for the (name, value) pairs it posted, and the recipe beside it."""
    form = dict(pairs)
    more = {value for name, value in pairs if name == "more"}
    schema = _schema()
    config, boxes = {}, []
    for key, title in TITLES.items():
        fields = _section_fields(key, schema[key], form)
        config[key] = _written(fields)
        boxes.append(
            f"<fieldset><legend>{title}</legend>{_rows(key, fields, more)}</fieldset>"
        )
    fields, box = _forcings(config["case"]["compset"], form, more)
    config["forcings"] = _written(fields)
    boxes.append(box)
    return (
        '<form id="croc-form" autocomplete="off" hx-post="./" hx-trigger="change" '
        'hx-target="this" hx-swap="outerHTML" hx-sync="closest form:replace">'
        f'<div>{"".join(boxes)}</div>{_recipe(config)}</form>'
    )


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


def _forcings(compset, form, more):
    """The compset's forcing fields, and their box: one part per configurator.
    A value can change another field's choices (a product, its access
    methods), so the fields are worked out again until they hold still."""
    texts = form
    for _ in range(3):
        values = {
            key.removeprefix("forcings."): _parse(text)
            for key, text in texts.items()
            if key.startswith("forcings.") and text.strip()
        }
        specs = forcing_specs(compset, values)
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
            )
            for spec in specs
        ]
        shown = {f"forcings.{f.name}": f.text for f in fields}
        if all(texts.get(key, "").strip() == text for key, text in shown.items()):
            break
        texts = shown
    parts = {}
    for spec, field in zip(specs, fields):
        parts.setdefault(spec.configurator, []).append(field)
    box = "".join(
        f'<div class="croc-cfg"><strong>{name}'
        f'{"" if any(f.required for f in part) else " (optional)"}</strong>'
        f'{_rows(f"forcings.{name}", part, more)}</div>'
        for name, part in parts.items()
    )
    return fields, f"<fieldset><legend>Forcings</legend>{box}</fieldset>"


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
    else:
        placeholder = ' placeholder="required"' if required else ""
        control = (
            f'<input type="text" id="{key}" name="{key}" value="{escape(text)}"'
            f"{placeholder} {_TEXT_POSTS}>"
        )
    star = " *" if required else ""
    row = f'<label for="{key}">{escape(name)}{star}</label>{control}'
    if hint:
        row += f'<small class="croc-hint">{escape(hint)}</small>'
    written = required or bool(text and text.lower() != _shown(default).lower())
    return _Field(name, text, required, written, row)


def _rows(key, fields, more):
    """The required fields, then the optional ones: shown when the More
    options box is ticked, and posted either way."""
    html = "".join(f.row for f in fields if f.required)
    html = f'<div class="croc-rows">{html}</div>' if html else ""
    optional = "".join(f.row for f in fields if not f.required)
    if optional:
        on = key in more
        html += (
            f'<label class="croc-more"><input type="checkbox" id="more.{key}" '
            f'name="more" value="{key}"{" checked" if on else ""}> More options</label>'
            f'<div class="croc-rows"{"" if on else " hidden"}>{optional}</div>'
        )
    return html


def _written(fields):
    return {f.name: _parse(f.text) if f.text else FILL_IN for f in fields if f.written}


def _recipe(config):
    """The recipe as YAML, what it still needs, and the commands that use it."""
    text = yaml.safe_dump(config, sort_keys=False)
    missing = unfilled(config)
    todo = [f"Still to fill in: {', '.join(missing)}."] if missing else []
    try:
        validate_config_structure(config)
    except ValueError as e:
        todo.append(str(e))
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
    todo = "".join(f"<li>{escape(t)}</li>" for t in todo)
    return f"""<div id="croc-out">
<strong>recipe.yaml</strong>
<ul class="croc-warn">{todo}</ul>
<pre id="croc-yaml">{escape(text)}</pre>
<a download="recipe.yaml" href="data:text/yaml;charset=utf-8,{quote(text)}">Download</a>
· <a href="./">Start over</a>
<p>Save the recipe, then on a machine with CESM:</p>
<pre>{escape(commands)}</pre>
</div>"""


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
