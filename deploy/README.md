# Hosting the recipe builder

The recipe builder is a web page written by a small Python server, `CrocoDash/server.py`, hosted
on NCAR's CIRRUS (Kubernetes) at `https://crocodash.k8s.ucar.edu`. The docs show that page in a
frame. The image runs the same server as `crocodash explore`; nothing here changes it.

| File | What it does |
|---|---|
| `Containerfile` | The server's image: CrocoDash's `environment.yml`, then `uvicorn` on port 8080 |
| `helm/` | How CIRRUS runs it, from CIRRUS's `web-app-helm` example. Only `values.yaml` changes |
| `../.github/workflows/builder_image.yml` | Builds and checks the image, and pushes it as `sha-<commit>` (and the release tag on a release) |

## Releasing a new version

1. Pick an image: the workflow pushes `ghcr.io/crocodile-cesm/crocodash-builder:sha-<commit>` on
   every run (PRs that touch the builder, releases, or a manual run from the Actions tab).
2. Open a PR that sets that tag in `image:` in `helm/values.yaml`.
3. Merge it. CIRRUS's Argo CD sees the change on `main` and rolls it out. To go back, revert the
   PR. Never use `:latest`: Argo CD can't see a change behind the same tag.

## One-time setup

- Make the `crocodash-builder` package public in the CROCODILE-CESM organization's package
  settings on GitHub (a new package starts private, and CIRRUS can't pull it).
- A CIRRUS ticket connects Argo CD to this repository: branch `main`, chart folder `deploy/helm`,
  hostname `crocodash.k8s.ucar.edu`, public (`external`).

## Running it yourself

`crocodash explore` runs the same server on your machine. Or run the image:
`docker run -p 8080:8080 ghcr.io/crocodile-cesm/crocodash-builder:<tag>`, then open
`http://localhost:8080`.
