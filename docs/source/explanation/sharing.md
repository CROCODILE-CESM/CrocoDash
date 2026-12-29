# Sharing Cases

The `CrocoDash.shareable` module lets you share a configured regional ocean case
with another user — across machines, institutions, or just between collaborators.

It sits on top of [recipe.py](../reference/cli.md), which handles programmatic case creation
from YAML. The shareable layer adds case inspection, bundling, and an interactive
guided review for the recipient.

---

## The model: sender and recipient

The **bundle folder** is the artifact that crosses the user boundary.

**Sender** (Person A, has a working case):
```
CaseBundle(caseroot)
  → identify_non_standard_case_info()   # what makes this case unique?
  → bundle(output_dir)                  # package everything up
```

**Recipient** (Person B, gets the bundle folder):
```
ForkBundle(bundle_dir)
  → fork(cesmroot, machine, ...)        # guided recreation on their machine
```

The recipient can change the compset or forcing configuration during `fork()` —
everything else (grid, bathymetry, vertical grid, non-standard CESM state) is
carried over from the bundle.

`identify_non_standard_case_info()` creates a temporary reference case using
recipe.py (with `configure_only=True` so forcings are not re-processed), then
diffs your case against it. The diff captures everything you added on top of
what CrocoDash sets up by default:

| Category | What's captured |
|---|---|
| `xml_files_missing_in_new` | Extra `.xml` files in your caseroot |
| `user_nl_missing_params` | Parameters added to `user_nl_*` files |
| `source_mods_missing_files` | Files in `SourceMods/` |
| `xmlchanges_missing` | `xmlchange` calls in `replay.sh` |
