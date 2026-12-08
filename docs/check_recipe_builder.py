"""Click through the recipe builder and check the recipe it writes.

    python docs/check_recipe_builder.py

Starts the builder's server (`CrocoDash.server`) and, in a headless browser,
tries every grid source and every compset with all its optional forcings open,
checking that the YAML parses and passes ``validate_config_structure`` with the
compset and every required forcing argument. Then picks another product, checks
its access method follows, reloads, and downloads. Fails on any JavaScript
error. Needs playwright
(``pip install playwright && python -m playwright install chromium``).
"""

import socket
import threading
import time
from pathlib import Path

import uvicorn
import yaml
from playwright.sync_api import sync_playwright

from CrocoDash.recipe import forcing_specs, recipe_schema, validate_config_structure
from CrocoDash.server import app

with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
server = uvicorn.Server(
    uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
)
threading.Thread(target=server.run, daemon=True).start()
while not server.started:
    time.sleep(0.1)

schema = recipe_schema()
errors = []

# Counts the page's requests in flight, so the check can wait for the form to settle.
COUNT_FETCHES = """
window.__pending = 0;
const fetch_ = window.fetch;
window.fetch = (...args) => {
  window.__pending++;
  return fetch_(...args).finally(() => setTimeout(() => window.__pending--, 0));
};
"""

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    page.add_init_script(COUNT_FETCHES)

    def recipe():
        """The recipe shown, once the form has stopped posting."""
        last = None
        while True:
            page.wait_for_timeout(250)  # the form posts 150 ms after a change
            page.wait_for_function("window.__pending === 0")
            text = page.text_content("#croc-yaml")
            if text == last:
                return yaml.safe_load(text)
            last = text

    def step(title):
        page.click(f'.croc-nav button:has-text("{title}")')

    def visible(selector):
        return page.locator(f".croc-step:not([hidden]) {selector}")

    page.goto(f"http://127.0.0.1:{port}/")
    page.locator(".croc-nav button").first.wait_for()

    step("Forcings")
    recipe()
    visible('input[placeholder="required"]').first.fill(
        '["2020-01-01 00:00:00", "2020-01-31 00:00:00"]'
    )

    # Every grid source writes a recipe that passes the checks.
    step("Horizontal grid")
    for source in schema["grid"]["options"]:
        visible("select").first.select_option(source)
        config = recipe()
        validate_config_structure(config)
        assert config["grid"]["source"] == source, source

    # Every compset, with every optional forcing open.
    for alias in schema["case"]["choices"]["compset"]:
        step("Case and compset")
        page.select_option(".croc-step:not([hidden]) select", alias)
        recipe()
        step("Forcings")
        for d in visible("details").all():
            d.evaluate("d => d.open = true")
        config = recipe()
        validate_config_structure(config)
        assert config["case"]["compset"] == alias, alias
        for spec in forcing_specs(alias):
            if spec.required:
                assert spec.name in config["forcings"], (alias, spec.name)

    # Another product: its access method follows, and both are written.
    step("Case and compset")
    page.select_option(".croc-step:not([hidden]) select", "CR_JRA")
    recipe()
    step("Forcings")
    visible('select:has(option[value="reference_ocean"])').select_option(
        "reference_ocean"
    )
    config = recipe()
    assert config["forcings"]["product_name"] == "reference_ocean", config["forcings"]
    assert config["forcings"]["function_name"] == "get_reference_ocean_data", config[
        "forcings"
    ]

    # A reload keeps the step and what was typed.
    page.reload()
    page.locator(".croc-nav button").first.wait_for()
    assert recipe()["forcings"]["product_name"] == "reference_ocean"
    assert "croc-on" in page.get_attribute(
        '.croc-nav button:has-text("Forcings")', "class"
    )

    # Download saves the recipe shown.
    with page.expect_download() as dl:
        page.click('.croc-out button:text-is("Download")')
    assert Path(dl.value.path()).read_text() == page.text_content("#croc-yaml")

    browser.close()
server.should_exit = True

assert not errors, errors
print(f"recipe builder OK: {len(schema['case']['choices']['compset'])} compsets")
