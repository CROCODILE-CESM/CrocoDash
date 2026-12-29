# Developer Guide

Welcome! If you want to understand, modify, or extend CrocoDash, start here.

## Start with the architecture

The **[Architecture](architecture.md)** page covers how the modules fit
together, which registries CrocoDash exposes, and where to add new things. Read
that first if you're new to the codebase. For running the tests, see
[Contributing](contributing.md).

## Extension guides

CrocoDash is designed to be extended without touching core code. Two common
extension points have dedicated guides:

- **[Adding a forcing configuration](adding_forcing_configurations.md)** — a
  new configurator for tides, BGC, rivers, salt restoring, etc.
- **[Adding a data source](adding_data_access.md)** — a new raw dataset in
  `raw_data_access/`.

## Reference

- **[Submodule API usage](submodule_api_usage.md)** — every function CrocoDash
  calls from `regional-mom6`, `mom6_forge`, and `visualCaseGen`. Keep this
  handy when upstreams change.
- **[Writing documentation](edit_docs.md)** — how to build and contribute to
  these docs.

```{toctree}
:caption: Explanation
:maxdepth: 1

architecture
```

```{toctree}
:caption: How-to
:maxdepth: 1

adding_forcing_configurations
adding_data_access
contributing
edit_docs
```

```{toctree}
:caption: Reference
:maxdepth: 1

submodule_api_usage
config_compatibility
Semi-Official ChangeLog <https://github.com/CROCODILE-CESM/CrocoDash/discussions/138>
```

## Project links

- [GitHub Repository](https://github.com/CROCODILE-CESM/CrocoDash)
- [Issues](https://github.com/CROCODILE-CESM/CrocoDash/issues)
- [Pull Requests](https://github.com/CROCODILE-CESM/CrocoDash/pulls)
- [CROCODILE Project](https://github.com/CROCODILE-CESM)

## Questions?

- Search existing [GitHub Discussions](https://github.com/CROCODILE-CESM/CrocoDash/discussions)
- Open a new discussion for questions
