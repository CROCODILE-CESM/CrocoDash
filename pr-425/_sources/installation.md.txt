(installation)=

# Installation

CrocoDash needs two things: the CrocoDash Python package with its conda environment, and a
CESM checkout to create cases in. CrocoDash builds against the `crocodash` branch of
[CROCODILE's CESM](https://github.com/CROCODILE-CESM/CESM).

Pick where you are installing. The tabs on this page switch together.

## Install CESM

::::{tab-set}
:sync-group: platform

:::{tab-item} NCAR (Derecho, Casper)
:sync: ncar

Clone CESM into your work directory, which has more space than your home directory, and
check out its components. The checkout takes a while.

```bash
cd /glade/work/$USER
git clone -b crocodash https://github.com/CROCODILE-CESM/CESM
cd CESM
./bin/git-fleximod update
```

CESM is already set up for Derecho and Casper: give your cases `machine: derecho` or
`machine: casper`.
:::

:::{tab-item} Laptop or other HPC
:sync: other

Clone CESM and check out its components. The checkout takes a while.

```bash
git clone -b crocodash https://github.com/CROCODILE-CESM/CESM
cd CESM
./bin/git-fleximod update
```

CESM builds and runs cases only on machines it has been ported to. If yours isn't one,
port it (see the [CIME documentation](https://esmci.github.io/cime/)) or use the
container. On a Mac, use the container.
:::

:::{tab-item} Container
:sync: container

Nothing to install: the container's `latest` image has CESM in `/workspace/CESM`. See
{ref}`install-container`.
:::
::::

The path to your CESM checkout is the `cesmroot` you give CrocoDash.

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

Nothing to install: the `latest` image has CrocoDash and its environment, and the
`crocodash` command is ready. See {ref}`install-container`.
:::
::::

Clone with `--recurse-submodules`: the environment installs regional-mom6, visualCaseGen
and the CrocoGallery from CrocoDash's submodules, and `conda env create` fails without them.
If you cloned without it, run `git submodule update --init --recursive` in the clone. To
install a release instead of the latest code, add `-b <tag>` to the clone, with a tag from
the [releases page](https://github.com/CROCODILE-CESM/CrocoDash/releases).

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
CrocoDash cases in CESM without a CESM machine port or a batch queue: on a laptop with
Podman or Docker, or on Derecho with Apptainer. Its images are published as
`ghcr.io/crocodile-cesm/crocodashcontainer`. The `latest` image has CESM, CrocoDash and
its environment, and cases inside it use `machine: ubuntu-latest`.

The container is a development and testing tool. It changes often and assumes you know
your way around CESM and CIME, so it isn't part of the standard CrocoDash workflow. To use
it, follow CrocoDashContainer's
[README](https://github.com/CROCODILE-CESM/CrocoDashContainer#readme).
