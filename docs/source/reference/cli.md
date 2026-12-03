(cli-reference)=

# Command-line reference

Every `crocodash` subcommand and option, generated from the command's own argument parser. For how the commands fit together, see {ref}`Set up your own domain <own-domain>`.

```{eval-rst}
.. argparse::
   :module: CrocoDash.cli
   :func: build_parser
   :prog: crocodash
   :nodefaultconst:
```
