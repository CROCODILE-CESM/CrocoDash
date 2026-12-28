(get-started)=
(installation)=
# Get started

1. Install CESM and CrocoDash (below).
2. Run the {ref}`Demo Walkthrough <walkthrough>`: a small synthetic case, start to finish, in a few
   minutes.
3. {ref}`Create your own <recipe-builder>`: build a YAML recipe step by step and create the case
   from it.

## Install

CrocoDash needs CESM and its own conda environment. It runs on Linux and Mac.

### CESM

Clone the `crocodash` branch of CROCODILE's [CESM fork](https://github.com/CROCODILE-CESM/CESM),
the branch CrocoDash is built and tested against, and check out its components (this takes a
while):

```bash
git clone https://github.com/CROCODILE-CESM/CESM CROCESM -b crocodash
cd CROCESM
./bin/git-fleximod update
```

This path is the `cesmroot` you give CrocoDash.

### CrocoDash

```bash
git clone --recurse-submodules https://github.com/CROCODILE-CESM/CrocoDash.git
cd CrocoDash
conda env create -f environment.yml   # mamba is faster
conda activate CrocoDash
pytest tests/test_installation.py     # optional: check the install
```

Without `--recurse-submodules` the environment fails to build; fix a plain clone with
`git submodule update --init --recursive`. On NCAR machines, `module load conda` first.

(install-container)=
To build and run cases without a CESM port or a batch queue, there is also a container,
[CrocoDashContainer](https://github.com/CROCODILE-CESM/CrocoDashContainer) (a development and
testing tool).

```{toctree}
:hidden:

Demo Walkthrough <demo>
Create your own <create_your_own>
```
