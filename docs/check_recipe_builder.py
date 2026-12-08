"""Click through the recipe builder and check the recipe it writes.

    python docs/check_recipe_builder.py

Starts the builder's server (`CrocoDash.server`) and, in a headless browser,
tries every grid source and every compset with all its optional fields shown,
checking that the YAML passes ``validate_config_structure`` and holds the
compset's required forcing arguments and nothing it didn't change. Then picks
another product and checks its access method follows, checks a text field
updates only the recipe, downloads, and starts over. Fails on any browser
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

from CrocoDash.recipe import (
    FILL_IN,
    forcing_specs,
    recipe_schema,
    validate_config_structure,
)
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
compsets = schema["case"]["choices"]["compset"]
errors = []

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))

    def recipe():
        """The recipe shown, once the page has stopped posting."""
        last = None
        while True:
            page.wait_for_timeout(100)
            page.wait_for_function("!document.querySelector('.htmx-request')")
            text = page.text_content("#croc-yaml")
            if text == last:
                return yaml.safe_load(text)
            last = text

    def type_in(name, text):
        """Type into a text field and leave it; the recipe once it has updated."""
        page.fill(f'[name="{name}"]', text)
        page.press(f'[name="{name}"]', "Tab")
        return recipe()

    page.goto(f"http://127.0.0.1:{port}/")
    type_in("forcings.date_range", '["2020-01-01 00:00:00", "2020-01-31 00:00:00"]')

    # Every grid source writes a recipe that passes the checks.
    for source in schema["grid"]["options"]:
        page.select_option('[name="grid.source"]', source)
        config = recipe()
        validate_config_structure(config)
        assert config["grid"]["source"] == source, source

    # Optional fields show when their More options box is ticked.
    page.select_option('[name="grid.source"]', "box")
    recipe()
    assert page.is_hidden('[name="grid.box.nx"]')
    page.click('[name="more"][value="grid"]')
    recipe()
    assert page.is_visible('[name="grid.box.nx"]')

    # Every compset, with every optional field shown: the recipe holds its
    # required forcing arguments, and none of the optional ones left as they were.
    for alias in compsets:
        page.select_option('[name="case.compset"]', alias)
        recipe()
        while (box := page.locator('[name="more"]:not(:checked)')).count():
            box.first.click()
            recipe()
        config = recipe()
        validate_config_structure(config)
        assert config["case"]["compset"] == alias, alias
        required = {s.name for s in forcing_specs(alias) if s.required}
        assert set(config["forcings"]) == required, (alias, config["forcings"])

    # Another product: its access method follows, and both are written.
    page.select_option('[name="case.compset"]', "CR_JRA")
    recipe()
    page.select_option('[name="forcings.product_name"]', "reference_ocean")
    config = recipe()
    assert config["forcings"]["product_name"] == "reference_ocean", config
    assert config["forcings"]["function_name"] == "get_reference_ocean_data", config

    # A text field updates the recipe and leaves the form in place.
    page.evaluate("document.getElementById('croc-form').dataset.kept = 'yes'")
    assert type_in("case.caseroot", "/tmp/cases/mine")["case"]["caseroot"] == (
        "/tmp/cases/mine"
    )
    assert page.get_attribute("#croc-form", "data-kept") == "yes"
    assert "--caseroot /tmp/cases/mine" in page.text_content("#croc-out")

    # Download saves the recipe shown.
    with page.expect_download() as dl:
        page.click('#croc-out a:text-is("Download")')
    assert Path(dl.value.path()).read_text() == page.text_content("#croc-yaml")

    # Start over brings back a blank recipe.
    page.click('#croc-out a:text-is("Start over")')
    assert recipe()["case"]["caseroot"] == FILL_IN

    browser.close()
server.should_exit = True

assert not errors, errors
print(f"recipe builder OK: {len(compsets)} compsets")
