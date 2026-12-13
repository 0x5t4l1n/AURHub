# AURHub frontend

Use Node.js 24. Follow the [root README](../README.md#local-development) to start the backend on port 8000.

Install the locked dependencies and start the frontend from this directory.

```sh
npm ci
npm run dev
```

Open http://localhost:5173. Vite proxies requests under `/api` to the backend on port 8000.

```sh
npm run lint
npm run build
```

The build type-checks the TypeScript source and writes the production bundle to `frontend/dist`, which the backend serves when present. See the [root README](../README.md#local-development) for the production image smoke test.
