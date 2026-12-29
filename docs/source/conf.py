# Configuration file for the Sphinx documentation builder.
#
# For the full list of built-in configuration values, see the documentation:
# https://www.sphinx-doc.org/en/master/usage/configuration.html
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.abspath("../.."))


# output_path_module = Path("_static/module_diagram.svg")
# output_path_workflow = Path("_static/workflow_diagram.svg")
# if not output_path_module.exists():
#     subprocess.run(["bash", "diagrams/module_diagram.sh"], check=True)
# if not output_path_workflow.exists():
#     subprocess.run(["python", "diagrams/workflow_visualize.py"], check=True)
# subprocess.run(["python", "raw_data_access/generate_info.py"], check=True)
# Run the Bash script

# -- Project information -----------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#project-information

project = "CrocoDash"
copyright = "2024, CROCODILE"
author = "CROCODILE"

# -- General configuration ---------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#general-configuration

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
    "myst_nb",  # Markdown (MyST) pages and notebooks
    "sphinxcontrib.mermaid",
    "sphinx_reredirects",  # old page URLs forward to their new location
]

# Pages that moved in the Get Started / How-To / Reference / Explanation layout.
# Each old page becomes a small page that forwards to the new one (path is
# relative to the old page).
redirects = {
    "installation": "get_started/installation.html",
    "for_users/index": "../explanation/index.html",
    "for_users/1_grids": "../explanation/1_grids.html",
    "for_users/2_case_setup": "../explanation/2_case_setup.html",
    "for_users/3a_configure_forcings": "../explanation/3a_configure_forcings.html",
    "for_users/3b_process_forcings": "../explanation/3b_process_forcings.html",
    "for_users/cli": "../reference/cli.html",
    "for_users/compsets_and_inputs": "../reference/compsets_and_inputs.html",
    "for_users/datasets": "../reference/datasets.html",
    "for_users/additional_resources": "../reference/additional_resources.html",
    "for_users/container": "../how_to/container.html",
    "for_users/shareable": "../how_to/shareable.html",
    "for_users/template": "../how_to/cli_workflow.html",
}

# Let MyST recognise ```{mermaid}``` fenced blocks as directives.
myst_enable_extensions = ["colon_fence"]

# Generate anchors for headings up to level 3 so cross-file links of the form
# [text](some_page.md#a-heading-slug) resolve. Without this MyST only knows
# about explicit (target)= labels and silently emits xref warnings.
myst_heading_anchors = 3

templates_path = ["_templates"]
exclude_patterns = []


# -- Options for HTML output -------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#options-for-html-output

html_theme = "pydata_sphinx_theme"
html_static_path = ["_static"]
nb_execution_mode = "off"  # notebooks are shown, not run
html_logo = "_static/crocodile.png"
html_favicon = "_static/crocodile.png"

# Banner on every page asking users to tell us how they use CrocoDash.
# Readers can close it; announcement.js keeps it closed until this text changes.
USE_CASE_FORM_URL = "https://forms.gle/UsgxpqCTyHGn4sLJ9"
ANNOUNCEMENT = (
    "<strong>Using CrocoDash?</strong> Tell us about your project in a "
    f'<a href="{USE_CASE_FORM_URL}" target="_blank" rel="noopener">2-minute form</a>.'
)

# Version dropdown in the header. Every copy of the docs reads the list
# published with latest. The list is written here from the git tags: latest, one
# entry per release (tags vX.Y.Z become vX.Y), then the 2025 workshop copy.
# deploy_sphinx_docs.yml publishes a release tag's build at /CrocoDash/vX.Y/.
PAGES_URL = "https://crocodile-cesm.github.io/CrocoDash"


def release_of(tag):
    return ".".join(tag.split(".")[:2])  # v1.0.1 -> v1.0


tags = subprocess.run(
    ["git", "tag", "--list", "v*"],
    capture_output=True,
    text=True,
    cwd=Path(__file__).parent,
).stdout.split()
releases = {release_of(t) for t in tags if re.fullmatch(r"v\d+\.\d+\.\d+", t)}
versions = [
    {
        "name": "latest",
        "version": "latest",
        "url": f"{PAGES_URL}/latest/",
        "preferred": True,
    }
]
for v in sorted(
    releases, key=lambda v: [int(n) for n in v[1:].split(".")], reverse=True
):
    versions.append({"name": v, "version": v, "url": f"{PAGES_URL}/{v}/"})
versions.append(
    {
        "name": "2025 workshop",
        "version": "workshop_2025",
        "url": f"{PAGES_URL}/workshop_2025/",
    }
)
(Path(__file__).parent / "_static" / "switcher.json").write_text(
    json.dumps(versions, indent=2)
)

# A build of a release tag marks itself as that release; everything else is latest.
DOCS_VERSION = "latest"
if os.environ.get("GITHUB_REF_TYPE") == "tag":
    DOCS_VERSION = release_of(os.environ["GITHUB_REF_NAME"])

# Header: logo, then one tab per entry of the toctree in index.md, then the
# version dropdown, light/dark switch and GitHub icon.
html_theme_options = {
    "announcement": ANNOUNCEMENT,
    "logo": {"text": "CrocoDash"},
    "github_url": "https://github.com/CROCODILE-CESM/CrocoDash",
    "navbar_align": "left",
    "switcher": {
        "json_url": f"{PAGES_URL}/latest/_static/switcher.json",
        "version_match": DOCS_VERSION,
    },
    "navbar_end": ["version-switcher", "theme-switcher", "navbar-icon-links"],
}
html_css_files = ["announcement.css"]
html_js_files = [("announcement.js", {"data-key": ANNOUNCEMENT})]
