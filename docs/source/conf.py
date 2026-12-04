# Sphinx configuration for the CrocoDash docs.
# https://www.sphinx-doc.org/en/master/usage/configuration.html
#
# Build locally (from the repo root):
#   sphinx-build -D nb_execution_mode=off docs/source _build     # fast, notebooks not run
#   sphinx-build docs/source _build                               # runs the walkthrough
# The walkthrough needs CESMROOT and CIME_MACHINE (and PROJECT on NCAR machines);
# see for_developers/edit_docs.md.
import os
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE / "_generate"))

# -- Project information -----------------------------------------------------

project = "CrocoDash"
copyright = "2024-2026, CROCODILE"
author = "CROCODILE"

# -- Extensions --------------------------------------------------------------

extensions = [
    "myst_nb",  # Markdown (MyST) and notebooks; runs notebooks at build time
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "numpydoc",
    "sphinx.ext.intersphinx",
    "sphinx_design",  # cards, tabs, dropdowns
    "sphinx_copybutton",
    "sphinxarg.ext",  # CLI reference from the argparse parser
    "sphinx_reredirects",
    "sphinxcontrib.mermaid",
]

myst_enable_extensions = ["colon_fence", "deflist"]
# Anchors for headings up to level 3, so [text](page.md#a-heading) links resolve.
myst_heading_anchors = 3
# Keep "--flag" and quotes in code-like text as typed (the CLI reference needs it).
smartquotes = False

templates_path = ["_templates"]
exclude_patterns = [
    "_build",
    "**.ipynb_checkpoints",
    "_generate",
    "raw_data_access",
    "**/_*.md",  # generated pieces, included by the page next to them
]

# -- Notebooks (myst-nb) -----------------------------------------------------
# Notebooks are committed without outputs and run on every build. A cell that
# fails stops the build, so the walkthrough on the site is always one that ran.
# `-D nb_execution_mode=off` skips running them for a quick local build.

nb_execution_mode = "force"
nb_execution_timeout = 900
nb_execution_raise_on_error = True
nb_execution_show_tb = True
nb_merge_streams = True
nb_kernel_rgx_aliases = {".*": "python3"}

# -- API reference -----------------------------------------------------------

autosummary_generate = True
# Only documented members are shown: autodoc treats any "undoc-members" value as on.
autodoc_default_options = {"members": True}
autodoc_member_order = "bysource"
autodoc_typehints = "none"
numpydoc_show_class_members = False
numpydoc_xref_param_type = False
# Report public objects with no docstring, and documented parameters that don't
# exist. Undocumented parameters are fine: docstrings stay short (edit_docs.md).
numpydoc_validation_checks = {"GL08", "PR02"}
# Classes re-exported from mom6_forge are documented there.
numpydoc_validation_exclude = {
    r"^CrocoDash\.(grid|topo|vgrid|grid_creator|topo_editor|vgrid_creator)\.",
}

intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
    "numpy": ("https://numpy.org/doc/stable/", None),
    "xarray": ("https://docs.xarray.dev/en/stable/", None),
}

# -- Pages that moved --------------------------------------------------------

redirects = {
    # Diátaxis restructure. Whole pages move without a #fragment: the redirect keeps the
    # reader's own #label, and every old label still exists on the new page.
    "installation": "get_started/index.html",
    "walkthrough": "get_started/demo.html",
    "explore/index": "../get_started/own_domain.html",
    "for_users/index": "../how_to/index.html",
    "for_users/1_grids": "../how_to/domain.html",
    "for_users/2_case_setup": "../how_to/create_case.html",
    "for_users/3a_configure_forcings": "../how_to/forcings.html",
    "for_users/cli": "../get_started/own_domain.html",
    "for_users/datasets": "../reference/datasets.html",
    "for_users/additional_resources": "../reference/additional_resources.html",
    # Pages merged away earlier
    "for_users/container": "../get_started/index.html#install-container",
    "for_users/1b_bathymetry": "../how_to/domain.html#topo-remap",
    "for_users/compsets_and_inputs": "../how_to/create_case.html#case-mom6-parameters",
    "for_users/3b_process_forcings": "../how_to/forcings.html#processing",
    "for_users/template": "../get_started/own_domain.html#cli-templates",
    "for_users/shareable": "../how_to/run_and_share.html#cli-sharing",
    "api-docs/modules": "../reference/api.html",
    "api-docs/CrocoDash": "../reference/api.html",
    "api-docs/CrocoDash.forcing": "../reference/api.html#forcing",
    "api-docs/CrocoDash.raw_data_access": "../reference/api.html#data-access",
    "api-docs/CrocoDash.raw_data_access.datasets": "../reference/api.html#data-access",
}

# -- HTML output -------------------------------------------------------------

html_theme = "pydata_sphinx_theme"
# ../../CrocoDash/static: the recipe builder JS/CSS, shared with `crocodash explore`.
html_static_path = ["_static", "../../CrocoDash/static"]
html_logo = "_static/crocodile.png"
html_favicon = "_static/crocodile.png"
html_title = "CrocoDash"

# Banner on every page asking users to tell us how they use CrocoDash.
# Readers can close it; announcement.js keeps it closed until this text changes.
USE_CASE_FORM_URL = "https://forms.gle/UsgxpqCTyHGn4sLJ9"
ANNOUNCEMENT = (
    "<strong>Using CrocoDash?</strong> Tell us about your project in a "
    f'<a href="{USE_CASE_FORM_URL}" target="_blank" rel="noopener">2-minute form</a>.'
)
html_theme_options = {
    "announcement": ANNOUNCEMENT,
    "logo": {"text": "CrocoDash"},
    "github_url": "https://github.com/CROCODILE-CESM/CrocoDash",
    "external_links": [
        {"name": "Gallery", "url": "https://crocodile-cesm.github.io/CrocoGallery/"}
    ],
    "header_links_before_dropdown": 7,
    "navbar_align": "left",
    "show_toc_level": 2,
    "use_edit_page_button": True,
}
# "Edit this page" links to the source file on GitHub.
html_context = {
    "github_user": "CROCODILE-CESM",
    "github_repo": "CrocoDash",
    "github_version": "main",
    "doc_path": "docs/source",
}
html_css_files = ["announcement.css", "compset_picker.css", "croc_generator.css"]
html_js_files = [
    ("announcement.js", {"data-key": ANNOUNCEMENT}),
    ("compset_picker.js", {"defer": "defer"}),
    ("croc_generator.js", {"defer": "defer"}),
]


# -- Generated pages ---------------------------------------------------------
# The option explorer and the forcing reference are written from the forcing
# and product registries before every build (see _generate/explorer.py).


def _generate_pages(app):
    import explorer

    explorer.write_all(HERE)


def setup(app):
    app.connect("builder-inited", _generate_pages)
