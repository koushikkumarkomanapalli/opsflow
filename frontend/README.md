# OpsFlow frontend

React + TypeScript (Vite) UI for the OpsFlow FastAPI backend. No UI
component library — plain CSS in `src/styles.css`.

## Layout

- `src/api.ts` — typed API client (`OpsFlowApi`) + interfaces for every
  backend shape (cases, steps, audit events, metrics, workflows).
- `src/samples.ts` — synthetic sample documents (clean / total mismatch /
  injection attempt / large refund / vendor onboarding).
- `src/App.tsx` — page composition and data loading.
- `src/components/` — `UserSwitcher` (tenant + role), `Dashboard`
  (metrics + workflow definitions), `SubmitCase`, `ReviewQueue`,
  `CaseDetail` (document beside editable extracted fields, approve/reject,
  steps, per-case audit), `CasesList` (status/workflow filters),
  `AuditTrail`, `common` (badges/formatting).

Auth is the backend's local-demo scheme: every request sends
`Authorization: Bearer <tenant>-<role>-token` (tenants `acme`/`globex`,
roles `admin`/`operator`/`reviewer`/`viewer`), chosen in the header.
Submitting/processing needs operator/admin; reviewing needs
reviewer/admin; the backend enforces this (403) and the UI surfaces it.

## Run (dev)

Start the backend first, from the project root (`opsflow/`):

```bash
.venv/bin/uvicorn app.main:app --port 8000
```

Then, in this folder:

```bash
npm install
npm run dev        # http://127.0.0.1:5173
```

Vite proxies `/api` and `/health` to `http://127.0.0.1:8000`
(see `vite.config.ts`), so the browser only talks to the Vite origin.

## Build

```bash
npm run build      # tsc --noEmit, then vite build -> frontend/dist/
npm run typecheck  # type-check only
```

### Serving the build (`base: './'`)

`vite.config.ts` sets `base: './'`, so built asset URLs are **relative**.
That means `frontend/dist/` can be served from any mount point without
rebuilding — e.g. FastAPI `StaticFiles` mounted at `/app/`, a plain
static server, or file hosting. (An absolute base like `/app/` would
also work for that one mount point, but would break everywhere else.)

Note: the app calls the API with absolute paths (`/api/...`, `/health`),
so wherever `dist/` is served, those paths must reach the FastAPI
backend on the same origin. Options:

1. **Same origin (recommended):** mount `dist/` in FastAPI, e.g.
   `app.mount("/app", StaticFiles(directory="frontend/dist", html=True))`
   and open `http://127.0.0.1:8000/app/`. API calls hit the same origin.
   (Backend change — not done here; the backend still serves its own
   static UI at `/`.)
2. **Preview server:** `npm run preview` serves `dist/` at
   `http://127.0.0.1:4173` and proxies `/api` + `/health` to the
   backend, same as dev. Backend must be running on port 8000.
3. **Any static host + reverse proxy:** serve `dist/` and proxy
   `/api` and `/health` to the backend.

Opening `dist/index.html` directly via `file://` will render the shell
but API calls will fail, since there is no `/api` on that origin.
