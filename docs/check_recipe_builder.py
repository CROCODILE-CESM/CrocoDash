"""Click through the recipe builder and check the recipe it writes.

    python docs/check_recipe_builder.py

Starts the builder's server (`CrocoDash.server`) and, in a headless browser,
tries every grid source and every compset, checking that the YAML passes
``validate_config_structure`` and holds the compset's required forcing
arguments and nothing left at its default. Also checks that Enter and Next
move on (but not past a step whose fields changed), that another product's
access method follows, that answers survive moving between steps, and
Download and Start over. Needs playwright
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
from CrocoDash.server import STEPS, app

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

    def press(selector):
        """Click a button (or link) and wait for the page it brings."""
        page.click(selector)
        page.wait_for_load_state()

    def to(step):
        press(f'.croc-nav button:has-text("{STEPS[step]}")')

    def on():
        return page.text_content("legend")

    def recipe():
        return yaml.safe_load(page.text_content("#croc-yaml"))

    page.goto(f"http://127.0.0.1:{port}/")

    # Enter moves to the next step, keeping what was typed.
    page.fill('[name="grid.name"]', "test")
    page.press('[name="grid.name"]', "Enter")
    page.wait_for_load_state()
    assert on() == STEPS["topo"], on()
    assert recipe()["grid"]["name"] == "test"

    # A date range, typed on one step, rides along on the others.
    to("forcings")
    page.fill('[name="forcings.date_range"]', '["2020-01-01", "2020-01-31"]')

    # Every grid source writes a recipe that passes the checks.
    to("grid")
    for source in schema["grid"]["options"]:
        page.select_option('[name="grid.source"]', source)
        press('button:text-is("Update")')
        config = recipe()
        validate_config_structure(config)
        assert config["grid"]["source"] == source, source

    # Next shows a step again when its fields changed, then moves on.
    page.select_option('[name="grid.source"]', "box")
    press('button:has-text("Next")')
    assert on() == STEPS["grid"] and page.is_visible('[name="grid.box.lenx"]')
    press('button:has-text("Next")')
    assert on() == STEPS["topo"], on()

    # Every compset: the recipe holds its required forcing arguments and none
    # of the optional ones left as they were.
    for alias in compsets:
        to("case")
        page.select_option('[name="case.compset"]', alias)
        press('button:has-text("Next")')
        assert on() == STEPS["forcings"], (alias, on())
        config = recipe()
        validate_config_structure(config)
        assert config["case"]["compset"] == alias, alias
        required = {s.name for s in forcing_specs(alias) if s.required}
        assert set(config["forcings"]) == required, (alias, config["forcings"])

    # Another product: its access method follows, and both are written.
    to("case")
    page.select_option('[name="case.compset"]', "CR_JRA")
    page.fill('[name="case.caseroot"]', "/tmp/cases/mine")
    press('button:has-text("Next")')
    page.click('.croc-cfg:has(strong:text-is("conditions")) summary')
    page.select_option('[name="forcings.product_name"]', "reference_ocean")
    press('button:text-is("Update")')
    config = recipe()
    assert config["forcings"]["product_name"] == "reference_ocean", config
    assert config["forcings"]["function_name"] == "get_reference_ocean_data", config

    # The last step shows the commands for this case; Back returns.
    to("run")
    assert "--caseroot /tmp/cases/mine" in page.text_content(".croc-main")
    press('button:has-text("Back")')
    assert on() == STEPS["forcings"], on()

    # Download saves the recipe shown.
    with page.expect_download() as dl:
        page.click('#croc-out a:text-is("Download")')
    assert Path(dl.value.path()).read_text() == page.text_content("#croc-yaml")

    # Start over brings back a blank recipe.
    press('#croc-out a:text-is("Start over")')
    assert recipe()["case"]["caseroot"] == FILL_IN

    browser.close()
server.should_exit = True

assert not errors, errors
print(f"recipe builder OK: {len(compsets)} compsets")
