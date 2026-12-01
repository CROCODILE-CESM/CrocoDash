(installation)=

# Installation

You need a CESM checkout (the `crocodash` branch of
[CROCODILE's CESM](https://github.com/CROCODILE-CESM/CESM)) and the CrocoDash conda
environment. Pick your platform; the tabs switch together.

## Install CESM

::::{tab-set}
:sync-group: platform

:::{tab-item} NCAR (Derecho, Casper)
:sync: ncar

Clone into your work directory, which has more space than home. The checkout takes a while.

```bash
cd /glade/work/$USER
git clone -b crocodash https://github.com/CROCODILE-CESM/CESM
cd CESM
./bin/git-fleximod update
```

Give your cases `machine: derecho` or `machine: casper`.
:::

:::{tab-item} Laptop or other HPC
:sync: other

The checkout takes a while.

```bash
git clone -b crocodash https://github.com/CROCODILE-CESM/CESM
cd CESM
./bin/git-fleximod update
```

CESM runs only on machines it is ported to: port yours (see the
[CIME documentation](https://esmci.github.io/cime/)) or use the container. On a Mac, use
the container.
:::

:::{tab-item} Container
:sync: container

Nothing to install: the `latest` image has CESM in `/workspace/CESM`. See
{ref}`install-container`.
:::
::::

Your CESM path is the `cesmroot` you give CrocoDash.

## Install CrocoDash

::::{tab-set}
:sync-group: platform

:::{tab-item} NCAR (Derecho, Casper)
:sync: ncar

```bash
module load conda
git clone --recurse-submodules https://github.com/CROCODILE-CESM/CrocoDash.git
cd CrocoDash
conda env create -f environment.yml
conda activate CrocoDash
```

Run `module load conda` in each new shell before `conda activate CrocoDash`.
:::

:::{tab-item} Laptop or other HPC
:sync: other

You need conda or mamba, for example from
[Miniforge](https://github.com/conda-forge/miniforge).

```bash
git clone --recurse-submodules https://github.com/CROCODILE-CESM/CrocoDash.git
cd CrocoDash
conda env create -f environment.yml   # mamba env create is faster
conda activate CrocoDash
```
:::

:::{tab-item} Container
:sync: container

Nothing to install: the `latest` image has CrocoDash, its environment and the `crocodash`
command. See {ref}`install-container`.
:::
::::

- Clone with `--recurse-submodules`: `conda env create` fails without the submodules. To
  fix a plain clone, run `git submodule update --init --recursive` in it.
- For a release instead of the latest code, add `-b <tag>` to the clone, with a tag from the
  [releases page](https://github.com/CROCODILE-CESM/CrocoDash/releases).

## Test the install

From the CrocoDash directory, with the environment active:

```bash
pytest tests/test_installation.py
crocodash --help
```

## Next steps

- The {ref}`walkthrough` builds a small case from start to finish.
- [The command line](for_users/cli.md) sets up a case from a YAML file.
- The [CrocoGallery](https://crocodile-cesm.github.io/CrocoGallery/) has full examples and
  science use cases.

(install-container)=

## Run in a container

[CrocoDashContainer](https://github.com/CROCODILE-CESM/CrocoDashContainer) builds and runs
CrocoDash cases without a CESM port or a batch queue: with Podman or Docker on a laptop, or
Apptainer on Derecho.

- Images: `ghcr.io/crocodile-cesm/crocodashcontainer`. `latest` has CESM, CrocoDash and its
  environment.
- Cases inside it use `machine: ubuntu-latest`.
- It is a development and testing tool: it changes often and assumes you know CESM and
  CIME.

To use it, follow its [README](https://github.com/CROCODILE-CESM/CrocoDashContainer#readme).
