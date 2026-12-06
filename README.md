# AURHub (ArchStore)

AURHub is a graphical browser for official Arch Linux packages and the Arch User Repository.

[![Build](https://github.com/0x5t4l1n/AURHub/actions/workflows/build.yml/badge.svg)](https://github.com/0x5t4l1n/AURHub/actions/workflows/build.yml)
[![GHCR publishing](https://github.com/0x5t4l1n/AURHub/actions/workflows/package.yml/badge.svg)](https://github.com/0x5t4l1n/AURHub/actions/workflows/package.yml)

See the [desktop guide](docs/README.md) for screenshots and the native package setup.

## Docker

After a successful publish, the image appears in [GitHub Packages](https://github.com/0x5t4l1n/AURHub/pkgs/container/aurhub). The supported container platform is `linux/amd64`.

```sh
docker run --rm -p 127.0.0.1:8000:8000 ghcr.io/0x5t4l1n/aurhub:latest
```

Open <http://localhost:8000>. The example uses disposable storage. For a durable SQLite cache, run `docker compose up -d` from this repository. Compose publishes port 8000 on loopback, drops all capabilities, enables no-new-privileges, and uses a read-only root filesystem. It inherits the image's `/api/health` check and preserves the `aurhub-data` volume across container replacement and `docker compose down`. Use `docker compose down -v` only to discard that data. For plain Docker, add `--mount type=volume,source=aurhub-data,target=/data` to persist it.

The container browses the official Arch Linux HTTPS catalog and the AUR RPC API, shows package metadata and categories, and caches search and package details in SQLite. Package status refers to catalog data. Installed packages and updates are desktop features. The API rejects host inventory, installation, removal, and update operations with HTTP 403. PKGBUILD analysis reads text and applies heuristics. Review the source before installing a package on your desktop.

| Variable | Purpose |
| --- | --- |
| `ARCHSTORE_MODE` | The image sets this to `container`. Leave it unset for native development. |
| `ARCHSTORE_DATA_DIR` | Container SQLite directory, default `/data`. The directory must be writable by UID/GID 10001. |

Keep the localhost binding for personal use. The API has no authentication. The image needs outbound HTTPS to `archlinux.org` and `aur.archlinux.org`; avoid host filesystem, Pacman database, administration socket, and Docker socket mounts.

## Native Arch Linux

```sh
yay -S archstore-git
archstore
```

The desktop installation uses the host Pacman database. Polkit authorizes Pacman changes, and Yay handles AUR management. See the [desktop guide](docs/README.md) for usage and source installation.

## Local development

Run the backend from the repository root with Python 3.12 and use Node.js 24 for the frontend.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r backend/requirements-dev.txt
python -m uvicorn main:app --app-dir backend --reload
```

In a second terminal:

```sh
cd frontend
npm ci
npm run dev
```

Vite serves port 5173 and proxies API requests to port 8000. To develop in catalog mode without Docker, create a writable data directory and set `ARCHSTORE_MODE=container` and `ARCHSTORE_DATA_DIR` before starting Uvicorn. To test the production image locally:

```sh
docker build --platform linux/amd64 -t aurhub:local .
bash .github/scripts/smoke-container.sh aurhub:local
```

## Publishing

Pushes to `main` publish `latest` and `sha-<full-commit>` after validation. Push a `vX.Y.Z` tag on a commit reachable from `main` to publish the version and commit tags. Manual dispatch accepts the same refs. The workflow uses the built-in `GITHUB_TOKEN` and publishes the validated OCI archive with its SBOM and build provenance. The existing SonarQube gate, backend coverage, frontend checks, dependency audits, and Trivy remain release gates.

After the first push, check that **Package settings → Manage Actions access** lists AURHub if an existing GHCR package was created separately. For anonymous pulls, change **Package settings → Change visibility** to **Public** if GitHub created it as private. Confirm `SONAR_TOKEN` is available to Actions for the existing SonarQube gate. [GitHub Container Registry settings](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry)
