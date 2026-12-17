# HOTs Underwriting Tool — Artifact

Design/prototype artifact for the HOTs (Energy Efficiency) Underwriting Tool.
`HOTs_Underwriting_Tool.html` is a single-file frontend that can run two ways:

- **Standalone / design mode** — opened directly (or published as a claude.ai
  artifact) with no backend. All calculations shown are either static sample
  data or local "draft" inputs that are not connected to the Python engine.
- **Live mode** — served from the local HOTs engine server below, backed by
  the real, unmodified `peachtree.hots_model` EE engine. Loading a live site
  runs the actual Python financial model and shows its real output.

## Repository layout

```
HOTs_Underwriting_Tool.html   the shared artifact (design + live mode)
HOTs_Local_App/
  index.html                 same file as above, served by the local engine
  hots_local_server.py        local Flask server (JSON API + static file)
  readiness_service.py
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

## Running the local engine server (live mode)

`HOTs_Local_App/hots_local_server.py` serves `HOTs_Local_App/index.html`
plus a small JSON API backed by `peachtree.hots_api` / `peachtree.hots_model`,
both from one `127.0.0.1` origin (no CORS issues).

**Prerequisites:**
- The `peachtree` server repo checked out at `C:\PTRE\server` (branch
  `feat/hots-parity-tests`). The local server imports only the
  self-contained `peachtree.hots_model` package from there — it does **not**
  run the full Flask app, does not touch the database/BigQuery, and never
  writes or pushes results anywhere.
- Python 3.12 with `flask`, `flask-cors`, `pandas`, `simplejson`,
  `openpyxl` installed.

Site/global-assumption data is read fresh from the CSVs in
`SiteDB_Test_Extract/` (sibling of `HOTs_Local_App/`) on every request —
nothing is cached or embedded in the HTML.

**Start it:**

```
cd <repo>\HOTs_Local_App
Start_HOTs.bat
```

This starts the server on port `5057` in its own window and opens
`http://127.0.0.1:5057/` in the browser automatically.

Equivalent manual start (any port):

```
cd <repo>\HOTs_Local_App
python hots_local_server.py 5057
```

Close the server window to stop it.

**Keeping `HOTs_Underwriting_Tool.html` and `HOTs_Local_App/index.html` in
sync**: these are the same file in two places (repo root for sharing, and
inside `HOTs_Local_App` because the server hardcodes that filename). When
one changes, copy it over the other before committing.

## Workflow going forward

Changes to the underwriting logic happen on the server side first —
`C:\PTRE\server\peachtree\hots_model` (Python, branch
`feat/hots-parity-tests`) — so the real calculations stay correct. The
matching UI/behavior change is then made to `HOTs_Underwriting_Tool.html` here, and this
repo is kept in sync as the shared artifact.

PRD and specification documents for this tool will live at the root of
this repo alongside `HOTs_Underwriting_Tool.html` (see the reference layout in
`dmitryptre/power_tool_artifact`), once that work starts.
