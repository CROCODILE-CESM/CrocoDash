"""Click through the compset picker in a built docs site and check what it shows.

    python docs/check_compset_picker.py <built html dir>

For every compset: pick its components, check the long name shown is that compset's, tick every
optional forcing, and check the Python and YAML it writes parse. Fails on any JavaScript error.
Needs playwright (``pip install playwright && python -m playwright install chromium``).
"""

import ast
import functools
import http.server
import json
import sys
import threading
from pathlib import Path

import yaml
from playwright.sync_api import sync_playwright


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


# Serve the site over http, as GitHub Pages does (file:// blocks the theme's fonts).
handler = functools.partial(QuietHandler, directory=sys.argv[1])
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_port}/get_started/own_domain.html"

errors = []


def console_error(msg):
    # Only errors from the picker's own script; the theme logs its own.
    if msg.type == "error" and "compset_picker" in msg.location.get("url", ""):
        errors.append(msg.text)


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", console_error)
    page.goto(url)
    data = json.loads(page.locator("#compset-picker-data").text_content())

    def pick(key, value):
        if page.locator(f'select[data-dim="{key}"]').count():
            page.select_option(f'select[data-dim="{key}"]', value)
        else:
            page.click(f'[data-dim="{key}"][data-value="{value}"]')

    for compset in data["compsets"]:
        for dim in data["dimensions"]:
            pick(dim["key"], compset["choice"][dim["key"]])
        assert page.text_content("#cp-lname") == compset["lname"], compset["lname"]
        if compset["alias"]:
            assert page.text_content("#cp-alias") == compset["alias"], compset["lname"]

        for name in compset["optional"]:
            page.check(f'[data-forcing="{name}"]')
        python = page.text_content("#cp-code-py")
        ast.parse(python)
        forcings = yaml.safe_load(page.text_content("#cp-code-yaml"))["forcings"]
        assert "date_range" in forcings, compset["lname"]
        for name in compset["required"] + compset["auto"] + compset["optional"]:
            block = data["forcings"][name]["code"]
            assert block is None or block["py"] in python, (compset["lname"], name)

    browser.close()
server.shutdown()

assert not errors, errors
print(f"compset picker OK: {len(data['compsets'])} compsets")
