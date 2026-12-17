# Financial Model — UI Validation

Method: headless Microsoft Edge (`msedge --headless --disable-gpu --dump-dom`), served by the real local Flask server at `127.0.0.1:5057` (same origin as the real app), against the real local engine — not a mock. Test site: **Brandywine Savoy**, `opt_select` 1/2/3, via the real `POST /api/hots/calculate` endpoint.

## 1. Syntax check

Extracted the full inline `<script>` to a standalone file and loaded it via `<script src>` with `window.onerror` capturing line/column. Result: no error; `typeof model === "function"` and `typeof fmAnnualTable === "function"` both resolved. (A page-wide syntax error would otherwise prevent every function from hoisting — this is the only reliable way to catch that under headless dump-dom.)

## 2. Live load + render, Option 1

Set `analysisMode='single'`, called `await loadLiveSite('Brandywine Savoy')`, set `option=1; fmOpt=1`, called `go('model')`. Rendered page (47,843 chars of HTML) confirmed to contain:
- Sources card, Uses card, Main Performance card (all three present)
- The annual table (`fm-annual` class present)
- "Gross System Cost" label present
- 75 occurrences of the `fm-na` "not available/not calculated" styling class (i.e. missing/absent fields are visibly flagged, not silently zeroed)
- Backleverage row specifically renders "Not available"
- `scalarKpiNames` for this option/site returned 24 field names from the live API
- `years` returned 16 entries (`Year 0`…`Year 15`)

## 3. Option switch (2A)

Setting `fmOpt=2` and re-rendering produced a page containing the literal "Option 2A" active-state label, confirming the switcher re-renders Sources/Uses/Performance/Annual table together from `LIVE_MODEL_TABLES[2]`.

## 4. Row-value spot check (raw data, via `fmRowMapFor(1)`)

| Field | Year 0 | Year 1 | Year 2 |
|---|---|---|---|
| `Ee_Upfront_Cost_Usd_Yr1__c` (Gross System Cost) | -86,139.45 | 0 | 0 |
| `Ee_Opt_1_Ownr_CapReq_Usd_Yr1__c` (Required Owner Capital) | -86,139.45 | 0 | 0 |
| `Ee_Opt_1_Net_Unlev_Irr_Pct__c` (Lifetime Unlevered IRR) | 0 | -0.0550 | 0 |
| `Ee_Opt_1_Backleverage_Usd_Yr1` | n/a (field absent) | | |
| `Ee_Opt_1_Payback_Unlev_Yrs` | 0 (all years) | | |
| `Ee_Opt_1_Ownr_Cf_At_Usd_Arr` (row 369, pre-capital) | 0 | 2,956.79 | 2,674.56 |
| `Ee_Opt_1_Ownr_Cf_Acpt_At_Usd_Arr` (row 378, post-capital) | -86,139.45 | 2,956.79 | 2,674.56 |

Confirms: capital fields land at Year 0 (not Year 1, not zero); the lifetime IRR lands at Year 1 (not zero, not Year 0); rows 369 and 378 are both populated and differ only in the Year‑0 capital outlay, exactly as `report.py`'s own code comments describe. (The IRR value here, -5.5%, is this specific site/option's actual current live result under the engine's default global assumptions — it is not expected to match the static `.xlsm` snapshot used earlier for ground-truth field mapping, since that snapshot used a different, fixed set of input assumptions. This run validates data *plumbing*, not whether -5.5% is the economically "right" answer for Brandywine Savoy Option 1.)

## 5. Rendered HTML spot check

Extracted the live-rendered Sources card HTML and confirmed: real field value (`0`) rendered for Tax Equity with its inspect button correctly carrying `('Ee_Opt_1_Tax_Equity_Usd_Yr1__c','Tax Equity ($)','$',307,1)`; Backleverage rendered with the `fm-na` "Not available" span instead of a bare `0`.

## 6. Not yet independently verified in this pass

- Visual/pixel review (sticky header behavior while scrolling, frozen-column rendering) was not captured as a screenshot in this validation pass — recommend a manual visual pass before calling the page pixel-complete.
- Option 2B (`fmOpt=3`) was not spot-checked at the raw-value level, only Option 1 and the Option 2A UI-switch; the same code path is shared across all three options via `fmResolveKey`, so this is a reasonably low-risk gap, not a blind spot in the underlying logic.
- The search box and Expand/Collapse-all controls were exercised by code reading only (no simulated click/keystroke in headless Edge in this pass).
