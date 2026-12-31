"""The recipe builder: a web form that writes a ``crocodash create`` recipe.

One page, drawn on the server, with no JavaScript. Run it with
``crocodash explore --web``. `ask_for_recipe` asks the same fields as
questions instead, for ``crocodash explore``.

How it works:

- The form's fields aren't listed here. They come from the code that reads the
  recipe: mom6_forge's yaml_schema for grid, topo and vgrid, Case's signature
  for case, and `CrocoDash.recipe.forcing_args` for forcings.
- Every field is described by the same small dict (`field_spec`), so one
  function draws all of them and one function writes them into the recipe.
- Changing a dropdown or checkbox posts the whole form back, and the page is
  redrawn with the fields the new choice calls for; Write recipe also shows
  the YAML. Nothing is kept between requests, so several copies of the server
  can run side by side.
- A form field is named ``<section>.<argument>``, e.g. ``grid.lenx``: the
  recipe section it goes in and the argument it sets.
"""

import datetime
import inspect
from html import escape
from pathlib import Path
from urllib.parse import parse_qsl, quote

import yaml
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from mom6_forge.yaml_schema import REQUIRED, grid_sources, topo_sources, vgrid_types

from CrocoDash.case import Case
from CrocoDash.raw_data_access.registry import ProductRegistry
from CrocoDash.recipe import FILL_IN, forcing_args, unfilled
from CrocoDash.shareable import ask_string, ask_yes_no

app = FastAPI(title="CrocoDash recipe builder")

# The grid, topo and vgrid sections each start with a dropdown (the key named
# here) that picks a mom6_forge method; the method's arguments are the rest of
# the section. Each value is {method: {argument: default or REQUIRED}}.
METHOD_CHOICES = {
    "grid": ("source", grid_sources()),
    "topo": ("source", topo_sources()),
    "vgrid": ("type", vgrid_types()),
}

# The optional components, shown as checkboxes; they pick the compset.
COMPONENTS = {"cice": "CICE sea ice", "ww3": "WW3 waves", "marbl": "MARBL BGC"}

# Case arguments the form doesn't ask for: the checkboxes give the compset, the
# other sections build the grids, and override is a `crocodash create` flag.
CASE_ARGS_NOT_ASKED = (
    "self",
    "compset",
    "ocn_grid",
    "ocn_topo",
    "ocn_vgrid",
    "override",
)

# The page's only JavaScript: a changed dropdown or checkbox sends the form, so
# the page is redrawn with the fields that the new choice calls for.
SUBMIT_ON_CHANGE = 'onchange="this.form.submit()"'

# Each forcing function argument, and the product argument whose access
# methods are its choices.
FUNCTION_FOR_PRODUCT = {
    "function_name": "product_name",
    "cice_function_name": "cice_product_name",
    "ww3_obc_function_name": "ww3_obc_product_name",
}


@app.get("/", response_class=HTMLResponse)
def show_empty_form():
    """The form as it first appears."""
    return render_page({})


@app.post("/", response_class=HTMLResponse)
async def show_submitted_form(request: Request):
    """The form redrawn with what was submitted, and the recipe if asked for."""
    body = (await request.body()).decode()
    form = dict(parse_qsl(body, keep_blank_values=True))
    return render_page(form, show_recipe=form.get("action") == "recipe")


@app.get("/health")
def health():
    """For the hosting platform's liveness checks."""
    return {"status": "ok"}


def regional_compset(cice=False, ww3=False, marbl=False):
    """Long name of a JRA-forced regional compset: MOM6 with data ice, or CICE,
    and optionally WW3 waves and MARBL biogeochemistry."""
    ice = "CICE" if cice else "DICE%SSMI"
    ocn = "MOM6%REGIONAL%MARBL-BIO" if marbl else "MOM6%REGIONAL"
    wav = "WW3" if ww3 else "SWAV"
    return f"1850_DATM%JRA-1p5-2023_SLND_{ice}_{ocn}_DROF%GLOFAS_SGLC_{wav}"


def compset_from_form(form):
    """The compset the form's component checkboxes pick."""
    return regional_compset(**{c: f"case.{c}" in form for c in COMPONENTS})


def field_spec(default=None, required=False, comment=None, choices=None):
    """How to show one field: the same keys `forcing_args` gives. choices makes
    it a dropdown; otherwise it's a text box."""
    return {
        "required": required,
        "default": default,
        "comment": comment,
        "choices": choices,
    }


def form_fields(form):
    """Every field the form shows, as {section: {argument: field_spec}}.

    Which fields appear depends on the choices already in form: the method
    picked in grid, topo and vgrid, the compset, and each forcing product.
    """
    fields = {"case": {}}

    # case: Case's arguments. machine has no default in the signature's sense
    # (None) but a recipe needs it.
    for name, param in inspect.signature(Case.__init__).parameters.items():
        if name in CASE_ARGS_NOT_ASKED:
            continue
        no_default = param.default is param.empty
        fields["case"][name] = field_spec(
            default=None if no_default else param.default,
            required=no_default or name == "machine",
        )

    # grid, topo, vgrid: the method dropdown, then that method's arguments.
    for section, (key, methods) in METHOD_CHOICES.items():
        method = form.get(f"{section}.{key}", next(iter(methods)))
        fields[section] = {
            key: field_spec(default=method, required=True, choices=list(methods))
        }
        if section == "topo":
            fields[section]["min_depth"] = field_spec(
                required=True, comment="Shallower points become land (m)"
            )
        for name, default in methods.get(method, {}).items():
            required = default == REQUIRED
            fields[section][name] = field_spec(
                default=None if required else default, required=required
            )
        # build_vgrid fills in depth from the topography when it's left out.
        if section == "vgrid" and "depth" in fields[section]:
            fields[section]["depth"] = field_spec(
                comment="Defaults to the topography's maximum depth"
            )

    # forcings: what the compset needs. Once a product is picked, its function
    # is needed too, and its choices are that product's access methods.
    forcings = forcing_args(compset_from_form(form))
    for function, product_arg in FUNCTION_FOR_PRODUCT.items():
        if function not in forcings:
            continue
        product = form.get(f"forcings.{product_arg}", forcings[product_arg]["default"])
        if product and ProductRegistry.product_exists(product):
            forcings[function]["choices"] = ProductRegistry.list_access_methods(product)
            forcings[function]["required"] = True
    fields["forcings"] = forcings
    return fields


def recipe_from_form(form):
    """The recipe for the form's values, as a dict. A required field left
    empty gets FILL_IN; an optional one is left out, so its default applies."""
    recipe = {}
    for section, fields in form_fields(form).items():
        recipe[section] = {}
        for name, spec in fields.items():
            text = form.get(f"{section}.{name}", starting_value(spec)).strip()
            if text:
                recipe[section][name] = parse_value(text)
            elif spec["required"]:
                recipe[section][name] = FILL_IN
    recipe["case"]["compset"] = compset_from_form(form)
    return recipe


def ask_for_recipe(path="recipe.yaml"):
    """Ask for a recipe one question at a time (terminal, Python or Jupyter)
    and write it to path. Asks the components, then each section's required
    fields and dropdowns; the other fields keep their defaults."""
    form = {}
    for component, label in COMPONENTS.items():
        if ask_yes_no(f"Include {label}?", default=False):
            form[f"case.{component}"] = "on"
    for section in form_fields(form):
        print(f"== {section} ==")
        asked = set()
        # Fields are worked out again after each answer: a choice can add fields.
        while todo := [
            (name, spec)
            for name, spec in form_fields(form)[section].items()
            if (spec["required"] or spec["choices"]) and name not in asked
        ]:
            name, spec = todo[0]
            asked.add(name)
            default = starting_value(spec)
            notes = [spec["comment"], ", ".join(spec["choices"] or [])]
            hint = "".join(f" ({note})" for note in notes if note)
            answer = ask_string(f"  {name}{hint} [{default}]: ", default)
            while spec["choices"] and answer and answer not in spec["choices"]:
                answer = ask_string(f"  Pick one of {', '.join(spec['choices'])}: ")
            form[f"{section}.{name}"] = answer
    recipe = recipe_from_form(form)
    Path(path).write_text(yaml.safe_dump(recipe, sort_keys=False))
    todo = unfilled(recipe)
    if todo:
        print(f"Wrote {path}. Fill in {', '.join(todo)}, then run:")
    else:
        print(f"Wrote {path}. Next:")
    print(f"  crocodash create --config {path}")
    return path


def starting_value(spec):
    """A field's value before anyone types in it: empty for a text box; for a
    dropdown its default, or its first choice when it needs one."""
    if not spec["choices"]:
        return ""
    if spec["default"] in spec["choices"] or not spec["required"]:
        return str(spec["default"] or "")
    return spec["choices"][0]


def parse_value(text):
    """A field's text as YAML, so numbers and lists ([north, south]) come out
    as such. Dates and anything that isn't YAML stay as typed."""
    try:
        value = yaml.safe_load(text)
    except yaml.YAMLError:
        return text
    return text if isinstance(value, (datetime.date, type(None))) else value


def render_page(form, show_recipe=False):
    """The whole page: the form filled in from form, and the recipe below it
    when show_recipe."""
    checkboxes = "".join(
        f'<label class="check"><input type="checkbox" name="case.{c}" {SUBMIT_ON_CHANGE}'
        f'{" checked" if f"case.{c}" in form else ""}> {label}</label>'
        for c, label in COMPONENTS.items()
    )
    sections = "".join(
        f"<fieldset><legend>{section}</legend>"
        + (
            f'<div class="components">Components: {checkboxes}</div>'
            if section == "case"
            else ""
        )
        + "".join(
            render_field(f"{section}.{name}", spec, form)
            for name, spec in fields.items()
        )
        + "</fieldset>"
        for section, fields in form_fields(form).items()
    )
    recipe = render_recipe(recipe_from_form(form)) if show_recipe else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>CrocoDash recipe builder</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>{CSS}</style></head><body>
<header><h1>CrocoDash recipe builder</h1>
<p>Writes a recipe for <code>crocodash create</code>.</p></header>
<main><p class="help">The form redraws when a checkbox or a choice changes. Fields marked
* are needed; empty ones are written as <code>{FILL_IN}</code>. date_range is
[start, end], e.g. [2020-01-01, 2020-01-31].</p>
<form method="post">{sections}
<nav><button name="action" value="recipe" class="primary">Write recipe</button></nav>
</form>{recipe}</main>
</body></html>"""


def render_field(key, spec, form):
    """One labelled text box or dropdown, holding form's value for key."""
    value = form.get(key, starting_value(spec))
    label = escape(key.split(".", 1)[1] + (" *" if spec["required"] else ""))
    if spec["choices"]:
        # An optional dropdown starts with an empty choice: leave it out.
        options = "" if spec["required"] else "<option></option>"
        options += "".join(
            f"<option{' selected' if c.lower() == value.lower() else ''}>{escape(c)}</option>"
            for c in spec["choices"]
        )
        box = f'<select name="{key}" {SUBMIT_ON_CHANGE}>{options}</select>'
    else:
        box = f'<input name="{key}" value="{escape(value)}">'
    hint = spec["comment"] or ""
    if spec["default"] not in (None, "") and not spec["choices"]:
        hint += f" (default: {spec['default']})"
    return f"<label>{label} {box} <small>{escape(hint)}</small></label>"


def render_recipe(recipe):
    """The recipe as YAML, a download link (the YAML inside the link itself, so
    no request is needed) and what's left to fill in."""
    text = yaml.safe_dump(recipe, sort_keys=False)
    todo = unfilled(recipe)
    todo_note = f" Fill in before running: <code>{escape(', '.join(todo))}</code>"
    return f"""<section class="recipe"><h2>recipe.yaml</h2>
<p><a class="download" download="recipe.yaml"
href="data:text/yaml;charset=utf-8,{quote(text)}">Download recipe.yaml</a>
<span class="todo">{todo_note if todo else ""}</span></p>
<pre>{escape(text)}</pre>
<p>Then run <code>crocodash create --config recipe.yaml</code>.</p></section>"""


CSS = """
:root { --ocean: #0b4f6c; --sea: #01baef; --sand: #f6f1e7; --ink: #1d2a33; }
body { font-family: system-ui, sans-serif; color: var(--ink); background: var(--sand);
       margin: 0; }
header { background: linear-gradient(120deg, var(--ocean), var(--sea)); color: white;
         padding: 1.5rem 2rem; }
header h1 { margin: 0; } header p { margin: 0.3rem 0 0; opacity: 0.9; }
main { max-width: 56rem; margin: 0 auto; padding: 1rem; }
.help { color: #4a5a66; }
fieldset, .recipe { background: white; border: none; border-radius: 12px;
                    padding: 1.2rem 2rem; margin: 1rem 0;
                    box-shadow: 0 2px 12px rgba(0, 0, 0, 0.08); }
legend { background: var(--ocean); color: white; border-radius: 999px;
         padding: 0.2rem 0.9rem; font-weight: 600; }
.recipe h2 { margin-top: 0; color: var(--ocean); }
label { display: grid; grid-template-columns: 14rem 18rem 1fr; gap: 0.8rem;
        align-items: center; margin: 0.5rem 0; }
label.check { display: inline-flex; gap: 0.3rem; margin-right: 1.2rem; }
.components { margin: 0.5rem 0 1rem; font-weight: 600; }
input, select { padding: 0.4rem 0.5rem; border: 1px solid #c9d6de; border-radius: 6px;
                font: inherit; }
small { color: #6b7b86; }
nav { display: flex; gap: 0.6rem; justify-content: flex-end; }
nav button { padding: 0.5rem 1.2rem; border-radius: 6px; border: 1px solid #c9d6de;
             background: white; cursor: pointer; font: inherit; }
nav button.primary, .download { background: var(--ocean); color: white;
                                border-color: var(--ocean); }
.download { display: inline-block; padding: 0.5rem 1.2rem; border-radius: 6px;
            text-decoration: none; margin-right: 1rem; }
.todo { color: #b4541a; }
pre { background: #0f2230; color: #d7ecf5; padding: 1rem; border-radius: 8px;
      overflow-x: auto; }
"""
