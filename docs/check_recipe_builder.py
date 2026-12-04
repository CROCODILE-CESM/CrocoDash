"""Click through the recipe builder in a built docs site and check the recipe it writes.

    python docs/check_recipe_builder.py <built html dir>

For every compset: pick its components, check the long name shown, tick every optional
forcing, walk to the last step, and check the YAML parses and passes
``validate_config_structure`` with that compset and a section for each forcing argument.
Fails on any JavaScript error. Needs playwright
(``pip install playwright && python -m playwright install chromium``).
"""

import functools
import http.server
import json
import sys
import threading
from pathlib import Path

import yaml
from playwright.sync_api import sync_playwright

from CrocoDash.recipe import validate_config_structure


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


# Serve the site over http, as GitHub Pages does (file:// blocks fetch and the theme's fonts).
site = Path(sys.argv[1])
handler = functools.partial(QuietHandler, directory=site)
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_port}/how_to/recipe.html"
data = json.loads((site / "_static" / "croc_builder_data.json").read_text())

errors = []


def console_error(msg):
    # Only errors from the builder's own script; the theme logs its own.
    if msg.type == "error" and "croc_generator" in msg.location.get("url", ""):
        errors.append(msg.text)


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", console_error)
    page.goto(url)
    nav = page.locator(".croc-nav button")
    nav.first.wait_for()
    for i in range(nav.count()):  # reach every step once, so all are unlocked
        nav.nth(i).click()

    case_step = [s["key"] for s in data["steps"]].index("case")
    forcing_step = [s["key"] for s in data["steps"]].index("forcings")
    for combo in data["compsets"]["combos"]:
        nav.nth(case_step).click()
        for dim, value in combo["choice"].items():
            page.select_option(f'select[data-dim="{dim}"]', value)
        assert combo["lname"] in page.text_content(".croc-result"), combo["lname"]

        nav.nth(forcing_step).click()
        for box in page.locator(".croc-cfg-head input[type=checkbox]").all():
            box.check()
        nav.last.click()
        recipe = yaml.safe_load(page.text_content("#croc-yaml"))
        validate_config_structure(recipe)
        assert recipe["case"]["compset"] == combo["lname"], combo["lname"]
        for name in combo["required"] + combo["auto"] + combo["optional"]:
            for f in data["configurators"][name]["fields"]:
                if f["required"]:
                    assert f["name"] in recipe["forcings"], (combo["lname"], f["name"])

    browser.close()
server.shutdown()

assert not errors, errors
print(f"recipe builder OK: {len(data['compsets']['combos'])} compsets")
