# HOTs Underwriting Tool — Artifact

Design/prototype artifact for the HOTs (Energy Efficiency) Underwriting Tool.
`HOTs_Underwriting_Tool.html` is a single-file frontend that can run two ways:

- **Standalone / design mode** — opened directly (or published as a claude.ai
  artifact) with no backend. All calculations shown are either static sample
  data or local "draft" inputs that are not connected to the Python engine.
- **Live mode** — served from the local HOTs engine server below, backed by
  the real, unmodified `peachtree.hots_model` EE engine. Loading a live site
  runs the actual Python financial model and shows its real output.

## Running the local engine server (live mode)

The server code lives next to this repo, in the working HOTs app folder:

```
D:\Work\PTRE\!HOTs model\2026.11 HOTS Artifact\HOTs_Local_App\
```

It serves this same file (there, named `index.html`) plus a small JSON API backed by
`peachtree.hots_api` / `peachtree.hots_model`, both from one
`127.0.0.1` origin (no CORS issues).

**Prerequisites:**
- The `peachtree` server repo checked out at `C:\PTRE\server` (branch
  `feat/hots-parity-tests`). The local server imports only the
  self-contained `peachtree.hots_model` package from there — it does **not**
  run the full Flask app, does not touch the database/BigQuery, and never
  writes or pushes results anywhere.
- Site/global-assumption data as local CSVs, read fresh on every request,
  in the sibling folder:
  `D:\Work\PTRE\!HOTs model\2026.11 HOTS Artifact\SiteDB_Test_Extract\`
  (`sitedb_extract_ee_usable.csv`, `global_inputs_extract.csv`).
- Python 3.12 with `flask`, `flask-cors`, `pandas`, `simplejson`,
  `openpyxl` installed.

**Start it:**

```
cd "D:\Work\PTRE\!HOTs model\2026.11 HOTS Artifact\HOTs_Local_App"
Start_HOTs.bat
```

This starts the server on port `5057` in its own window and opens
`http://127.0.0.1:5057/` in the browser automatically.

Equivalent manual start (any port):

```
cd "D:\Work\PTRE\!HOTs model\2026.11 HOTS Artifact\HOTs_Local_App"
python hots_local_server.py 5057
```

Close the server window to stop it. Logs print to that window and to
`server.log` in the same folder.

## Workflow going forward

Changes to the underwriting logic happen on the server side first —
`C:\PTRE\server\peachtree\hots_model` (Python, branch
`feat/hots-parity-tests`) — so the real calculations stay correct. The
matching UI/behavior change is then made to `HOTs_Underwriting_Tool.html` here, and this
repo is kept in sync as the shared artifact.

PRD and specification documents for this tool will live at the root of
this repo alongside `HOTs_Underwriting_Tool.html` (see the reference layout in
`dmitryptre/power_tool_artifact`), once that work starts.
