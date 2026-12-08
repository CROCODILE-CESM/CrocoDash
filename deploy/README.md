# Hosting the recipe builder

The docs page *Create your own* runs the recipe builder in the reader's browser. The page asks a
small server what to show and to write the YAML: `CrocoDash/server.py`, hosted on NCAR's CIRRUS
(Kubernetes) at `https://crocodash.k8s.ucar.edu`.

| File | What it does |
|---|---|
| `Containerfile` | The server's image: CrocoDash's `environment.yml`, then `uvicorn` on port 8080 |
| `helm/` | How CIRRUS runs it, from CIRRUS's `web-app-helm` example. Only `values.yaml` changes |
| `../.github/workflows/builder_image.yml` | Builds and checks the image on PRs; pushes it on a release |

## Releasing a new version

1. Publish a CrocoDash release. The workflow pushes `ghcr.io/crocodile-cesm/crocodash-builder:<tag>`.
2. Open a PR that sets that tag as `image:` in `helm/values.yaml` (and `appVersion` in
   `helm/Chart.yaml`).
3. Merge it. CIRRUS's Argo CD sees the change on `main` and rolls it out. To go back, revert the PR.

## One-time setup

- Make the `crocodash-builder` package public in the CROCODILE-CESM organization's package
  settings on GitHub (a new package starts private, and CIRRUS can't pull it).
- A CIRRUS ticket connects Argo CD to this repository: branch `main`, chart folder `deploy/helm`,
  hostname `crocodash.k8s.ucar.edu`, public (`external`).

## Running it yourself

`crocodash explore` runs the same server on your machine. Or run the image:
`docker run -p 8080:8080 ghcr.io/crocodile-cesm/crocodash-builder:<tag>`, then open
`http://localhost:8080`. A page served from another site may call the server only if that site is
in `CROCODASH_CORS_ORIGINS` (default `https://crocodile-cesm.github.io`).
