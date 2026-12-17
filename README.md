# HOTs Underwriting Tool — Artifact

Design/prototype frontend for the HOTs (Energy Efficiency) Underwriting Tool,
plus the local engine server that lets it run against the real Python
financial engine instead of sample data.

## Why there are two separate pieces

This project is deliberately split into two independent things: **the
artifact** (one HTML file) and **the local engine server** (a small local
Python/Flask app — not to be confused with the actual `peachtree`
production server). They are not two versions of the same thing — they
exist for different reasons and are meant to stay separate:

- **The artifact has to work with no backend at all.** It is the thing we
  share with colleagues (business reviewers, Finance, other teams) to look
  at the workflow, the screens, the field-level proposals, and comment on
  them — often as a published claude.ai artifact link, sometimes with
  people outside the engineering team. It must open and be fully usable in
  a browser with nothing installed, must never require real customer data,
  and must never require the `peachtree` codebase to be present.
- **The financial calculations must only ever come from one place: the
  real Python engine** (`peachtree.hots_model` in the `peachtree` server
  repo). That engine is the single source of truth for every IRR/NPV/cash
  flow number the tool shows — it is not reimplemented in JavaScript, and
  the artifact is not allowed to invent or recompute financial results on
  its own. So anything that needs a *real* number has to go through that
  engine, which means it needs a backend process to call into it — hence
  the local engine server.

In short: the artifact is the shareable, backend-free UI; the local
engine server is the thin local bridge that lets that same UI show
genuine engine output during development and testing, without touching
production infrastructure (no database, no BigQuery, no writes anywhere).

## The artifact — `HOTs_Underwriting_Tool.html`

A single self-contained HTML file (one `<style>`, one inline `<script>`,
no build step, no external requests) that implements the full HOTs
Underwriting Tool UI:

- **Role gate** — on open, the user picks a role (Analyst / Engineer /
  Manager), stored in `localStorage`. Engineer locks consumption/baseline
  and deal-structure fields to read-only; Manager is the only role that
  can Approve a saved result. This is a frontend-only prototype control,
  not real authentication.
- **Site/portfolio views** — single-site underwriting (Baseline, ECM,
  Solar/Storage/EE deal structure, Financial Model, Data & Calculation
  Audit) and a Portfolio view for bulk input editing across sites.
- **Two data modes:**
  - *Draft / sample mode* — works with zero backend. Numbers are either
    static sample data or session-local "draft" input values the user can
    edit for discussion purposes; these never feed into a real
    calculation. The UI says so explicitly wherever this applies.
  - *Live mode* — when the local engine server (below) is running, the
    tool can load a real site from `SiteDB_Test_Extract` and run the real
    engine, showing genuine computed output instead of sample data.
- **Saved Results** — a lightweight CFO-review workflow (save a scenario,
  request changes, approve) persisted in `localStorage`, independent of
  the local engine server.

The file can be opened directly, served by any static file host, or
published as a claude.ai artifact — all without the local engine server.

## The local engine server — `HOTs_Local_App/`

A small local Flask app (`hots_local_server.py`) whose only job is to
expose the real engine to the artifact over HTTP, so the two can run
side by side on `127.0.0.1` with no CORS issues:

- Serves `HOTs_Local_App/index.html` (a copy of the artifact) as static
  content, and a JSON API under `/api/hots/...` (ping, list sites, raw
  site/global data, readiness checks, run a full calculation, ECM
  breakdown, PDF export).
- Imports **only** the self-contained `peachtree.hots_model` package from
  the `peachtree` server repo (`compute_ee`, `io_xlsx`, `report`,
  `hots_api`) — it stubs out `peachtree/__init__.py` so the full app (DB,
  BigQuery, weather, Salesforce, ...) never runs. It never connects to a
  database and never writes or pushes results anywhere; every route only
  computes and returns JSON for that one request.
- Reads site and global-assumption data fresh from the CSVs in
  `SiteDB_Test_Extract/` on every request — nothing is cached in the
  local engine server's process or embedded in the HTML.
- `readiness_service.py` holds the "is this site ready to model" checks
  used by the Data & Calculation Audit tab.

This exists purely for local development/testing. It is not deployed
anywhere and is not part of the production `peachtree` Flask app.

## Repository layout

```
HOTs_Underwriting_Tool.html   the shared artifact (design + live mode)
HOTs_Local_App/
  index.html                 same file as above, served by the local engine
  hots_local_server.py        local engine server (JSON API + static file)
  readiness_service.py        readiness/audit checks used by the local engine server
  Start_HOTs.bat              one-click start (Windows)
  fixtures/                   sample data (e.g. saved results)
  Financial_Model_*           EE financial model field mapping / audit notes
SiteDB_Test_Extract/
  sitedb_extract_ee_usable.csv  site data used by the local engine
  global_inputs_extract.csv     global assumptions used by the local engine
  sitedb_extract_all_sites.csv
```

`SiteDB_Test_Extract` is a real Salesforce data extract (site/customer
names, addresses, areas) kept only because the local engine needs it to
run live calculations. This repo is private — do not make it public or
share the CSVs outside it without checking first.

## Installing and running the local engine server (live mode)

**Prerequisites:**

1. **The `peachtree` production server repo**, checked out at
   `C:\PTRE\server` (branch `feat/hots-parity-tests`). The local engine
   server imports `peachtree.hots_model` straight from there by file
   path — it does not need to be installed as a package, just present at
   that location.
2. **Python 3.12**, with these packages installed (either in that repo's
   own Poetry virtualenv, or in a plain environment — the local engine
   server does not need the rest of `peachtree`'s dependencies, just
   these):

   ```
   pip install flask flask-cors simplejson pandas numpy numpy-financial scipy openpyxl reportlab
   ```

   (`numpy-financial`/`scipy` are used by the IRR solver and goal-seek;
   `reportlab` is used by the PDF export routes.)
3. **This repo**, cloned anywhere — `HOTs_Local_App/` and
   `SiteDB_Test_Extract/` must stay siblings (next to each other), since
   the local engine server locates the data folder relative to its own
   location.

**Start it (Windows, one click):**

```
cd <repo>\HOTs_Local_App
Start_HOTs.bat
```

This starts the local engine server on port `5057` in its own window and
opens `http://127.0.0.1:5057/` in the browser automatically. Close that
window to stop it.

**Equivalent manual start (any port):**

```
cd <repo>\HOTs_Local_App
python hots_local_server.py 5057
```

**Using it without the local engine server:** just open
`HOTs_Underwriting_Tool.html` directly in a browser (or its published
claude.ai artifact link) — everything works except Live mode, which needs
the local engine server running.

**Keeping `HOTs_Underwriting_Tool.html` and `HOTs_Local_App/index.html` in
sync**: these are the same file in two places (repo root for sharing, and
inside `HOTs_Local_App` because the local engine server hardcodes that
filename). When one changes, copy it over the other before committing.

## Workflow going forward

Changes to the underwriting logic happen in the Python engine first —
`C:\PTRE\server\peachtree\hots_model` (branch `feat/hots-parity-tests`,
in the `peachtree` production server repo) — so the real calculations
stay correct. The
matching UI/behavior change is then made to `HOTs_Underwriting_Tool.html`
here, and this repo is kept in sync as the shared artifact.

PRD and specification documents for this tool will live at the root of
this repo alongside `HOTs_Underwriting_Tool.html` (see the reference
layout in `dmitryptre/power_tool_artifact`), once that work starts.
