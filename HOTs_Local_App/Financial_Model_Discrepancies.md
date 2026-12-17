# Financial Model — Discrepancies & Mapping Issues

Scope: HOTs Energy Efficiency only. None of these were fixed in Python; this document records what the audit found and what the UI now does to work around or surface each issue honestly.

## 1. Root cause of "Gross System Cost shows 0 / Required Owner Capital shows 0 / Lifetime IRR shows 0.0%"

These were **not** backend bugs. `build_output_table()` in `report.py` correctly places:
- capital-stack fields (Gross System Cost, Required Owner Capital, the other Sources/Uses rows) at **Year 0**, and
- lifetime/period scalar KPIs (IRR variants, ROI variants, NPV, average CF, etc.) at **Year 1**, with Year 0 and all other years left as `0.0` padding.

The old frontend adapter (`outputRowsToRecorded()`), followed by the old `model()` function's `arr5`/`yr0`/`at` helpers, read these arrays with a naive off-by-one: `outputRowsToRecorded` prepends an extra `0` to every array, shifting everything right by one index. The old UI then displayed index 0 (now the prepended padding `0`) as "Year 0," which is why capital and lifetime-IRR fields rendered as `0`/`0.0%`.

**Fix applied in this redesign:** the Financial Model page now reads directly from the raw `/api/hots/calculate` `output_table` (no `outputRowsToRecorded` transform), and uses the backend's own `scalarKpiNames` / `blankYear0IfZeroNames` metadata (new fields added to `convert_output_table_to_json` in `hots_api.py`) to decide, per row, whether Year 0 or Year 1 holds the real value. No classification logic was duplicated in the frontend — the backend's existing classification (already computed inside `build_output_table`) is simply surfaced through the API response.

## 2. Row 369 vs row 378 — same Excel db_name, two different Python fields

Excel's db_name is the identical `Ee_Opt_{n}_Ownr_Cf_At_Usd_Arr` for both:
- **Row 369** — the clean per-year System Owner Unlevered Post-Tax Free Cash Flow, *before* the Year‑0 capital outlay is booked.
- **Row 378** — the same cash-flow series but *with* the Year‑0 capital outlay booked at index 0 (used for payback/cumulative-CF/IRR math).

`report.py` (lines ~283–296, with an explicit code comment to this effect) disambiguates these under two different Python field names: row 369 keeps `Ee_Opt_{n}_Ownr_Cf_At_Usd_Arr`; row 378 is stored as `Ee_Opt_{n}_Ownr_Cf_Acpt_At_Usd_Arr` (the `_Acpt_` infix = "after capital"). The UI's Annual table uses each distinct Python field for its respective row, so both are shown correctly and independently — this is a resolved naming collision on the Excel side, not an unresolved ambiguity in the live data.

(Note: the user's spec described this as rows 369/378 sharing one API Name in the *current* Excel workbook, with an expectation that they are in fact different. Our reading of `report.py`'s own comments is that the **Excel** db_name is what collides; Python already carries two distinct names. We did not re-open the `.xlsm` to re-verify this cell-by-cell for this pass — flagging as **unconfirmed against the live workbook**, confirmed only against `report.py`'s code comments.)

## 3. Row 335 — case mismatch

Excel's cached db_name is `Demand_Svngs_Pct_Kw_Arr` (capital "K" in "Kw"). The actual Python field is lower-case: `Ee_Demand_Svngs_Pct_kw_Arr`. The UI maps to the real (lower-case) Python field; this is cosmetic (Excel's own cache has the wrong case for its own backing field), not a data problem.

## 4. Row 376 — "Required Owner Capital" in the Capital & Incentives block

Excel's cached db_name for this specific row is `Ee_Opt_{n}_Uf_Ownr_CapReq_Usd_Yr1`, which does not exist in Python (confirmed by grep against `report.py`). The UI substitutes the real, already-computed `Ee_Opt_{n}_Ownr_CapReq_Usd_Yr1__c` — the same field used for Sources (row 311) and Main Performance (row 312) — since it is the same economic quantity.

## 5. Row 367 — "Tax Expense on Pre-Depreciation Income"

Excel's cached db_name is `Ee_Pre_Depr_Tax_Expense_Usd_Arr`, which does not exist in Python. The UI substitutes `Ee_Depr_Tax_Outflow_Usd_Arr`, the field `report.py` actually computes for this row.

## 6. Fields confirmed entirely absent from the Python backend

- **Backleverage ($)** (Sources, row 308) — no `Backleverage` field exists anywhere in `report.py`. Shown in the UI as "Not available," not as `0`.
- **Net Cost ($)** (Uses, row 317) — no `Net_Cost_Usd_Yr1` field exists in `report.py`. Shown as "Not available."

Both are confirmed absent by exhaustive grep against `report.py`, not inferred from a single failed lookup.

## 7. Sources / Uses "Total" rows

Excel rows 312 and 319 ("Total") have no dedicated API Name of their own — they are plain Excel `SUM()` formulas over the rows above them, with no corresponding Python output field. Per the requirement not to recompute financial totals in the frontend, the UI shows "No confirmed backend total field" rather than summing the component rows itself.

## 8. Payback Period showing 0.0 yrs for some options/sites

`Ee_Opt_{n}_Payback_Unlev_Yrs` is an array that is `0.0` everywhere except the single index where payback actually occurs; if payback never occurs within the modeled horizon (e.g. a negative-IRR scenario), every entry stays `0.0`. This is a legitimate "payback not reached" result, not a missing-data placeholder — but the UI currently cannot visually distinguish "payback occurred in year 0" from "payback never occurred," since both render as `0.0 yrs`. Flagging this as a product question for Python/engine owners, not fixed here.

## 9. Financial Model vs Investment Summary — shared calculation context

The Financial Model page now calls the same `/api/hots/calculate` endpoint, for the same `LIVE_SITE_NAME`, as the rest of the live Investment Summary flow (`loadLiveSite()` populates `LIVE_SUMMARY`, `LIVE_SITE_RAW`, and `LIVE_MODEL_TABLES` together, in the same call). Both views therefore read the same live calculation run; there is no remaining path where Investment Summary shows live data while Financial Model silently shows a recorded snapshot, for the live-site flow. The separate Demo Mode / recorded-fixture path (`EE_RECORDED`) is untouched and still used by `model()`'s "no live site loaded" fallback message wording — it is not substituted into the real data path.
