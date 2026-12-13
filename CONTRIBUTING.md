# Contributing to AURHub

Use the [local setup instructions](README.md#local-development) to run the backend and frontend. Run the backend tests from the repo root with `backend` on `PYTHONPATH`.

```sh
PYTHONPATH=backend python -m unittest discover -s backend/tests -v
cd frontend
npm ci
npm run lint
npm run build
```

Open a pull request for each issue and include the checks you ran. For native package management changes, include the Arch environment and helper you used.
