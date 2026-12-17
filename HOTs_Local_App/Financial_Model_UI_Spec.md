# Financial Model — UI Specification (as implemented)

Scope: HOTs Energy Efficiency only, local prototype (`HOTs_Local_App/index.html`). No change to Python calculation logic, API contracts, or any other Project Type.

## Data source

The Financial Model view reads directly from `LIVE_MODEL_TABLES[n]`, populated in `loadLiveSite()` by one call per option to `POST /api/hots/calculate` (`{site_name, opt_select: n}`). Each option's response is the raw `output_table` object: `{years, rows, formats, scalarKpiNames, blankYear0IfZeroNames}`. The view no longer uses `outputRowsToRecorded()` / `EE_RECORDED` (the old padded/truncated adapter) — that path is still used elsewhere (legacy `model()` predecessor, now replaced) but is bypassed entirely for this page.

`scalarKpiNames` and `blankYear0IfZeroNames` are backend-computed sets (from `build_output_table()`'s `.attrs`, surfaced in `hots_api.py::convert_output_table_to_json`) and are used, not re-derived, by the frontend to decide whether a field's real value lives in the Year‑0 or Year‑1 column.

## Page layout (one continuous page, in order)

1. **Header** — title, subtitle, and an Option switcher (`Option 1 | Option 2A | Option 2B`) that drives every section below from the same `fmOpt` state.
2. **Sources** / **Uses** / **Main Performance** — three compact two-column tables side by side (`.fm-top` grid). Each row: Field Label, value (or "Not available" / "Not calculated"), and an "ⓘ" inspect button.
3. **Additional Performance** / **Optional KPIs** — two `<details>` panels side by side (`.fm-extra`), collapsed by default, each listing its full field set.
4. **Complete Annual Financial Model** — one continuous table (`table.fm-annual`) covering Model rows 328–387, grouped into 8 visually-separated, individually collapsible sections (group header is a clickable full-width row, not a second table). Columns: Metric (frozen), Unit (frozen), Year 0…Year N (as many as the backend returns — currently 16 for this engine), inspect button. Header row is sticky on scroll.
5. **Returns** is included as the last group of the same annual table (rows 386–387), shown as lifetime scalar values placed under "Year 1" rather than forced into "Year 0".

## Row semantics inside the annual table

- A metric in `blankYear0IfZeroNames`: Year‑0 cell renders "—" (not "0") because that 0 is array padding, not a real value.
- A metric in `scalarKpiNames` (lifetime/period scalars, e.g. the two Returns rows): only the Year‑1 cell renders a value; every other year renders "—", since the number is not actually a year‑by‑year series.
- Everything else renders the real per-year value, formatted by its declared unit.

## Formatting

- `$`: integer, thousands separator, negative in parentheses.
- `%`: one decimal place.
- `yrs`: one decimal place + " yrs".
- `$/kWh`, `$/kW`, `$/therm`: 4 decimals.
- `kWh`, `kW`, `therms`: integer, thousands separator.
- Unavailable/uncalculated values render as a muted italic "Not available" / "Not calculated" — never a bare 0.

## Search / collapse controls

- A search box (`fmSetQuery`) filters annual-table rows by label substring; matching groups auto-expand while a query is active; the group's manual open/closed state is restored once the query is cleared.
- "Expand all" / "Collapse all" toggle every group's `fmGroupOpen` entry at once.
- Each group header is independently clickable to toggle just that group.

## Inspect Source

Clicking the "ⓘ" button on any row calls `fmOpenInspect(key, label, unit, excelRow, n)`, which populates the existing `#drawer` panel (reused from `showDetail()`) with: Original Field Label, API Name, Python Field Path (module + function + field name), Excel Reference (`Model!row N`), Unit, Option, and Mapping Status. This bypasses the page's own `render()` cycle, so opening it does not re-render the (potentially large) annual table.

## Explicitly not done (by design)

- No Sources/Uses "Total" row is computed in the frontend — Excel's Total cells (rows 312, 319) have no dedicated Python output, so the UI marks them "No confirmed backend total field" rather than summing client-side.
- No field is invented, renamed, or silently defaulted to 0.
- No sub-tabs (Owner Cash Flow / Sources & Uses / Energy & Avoided Cost / O&M / Tax / Returns) remain — the old `selectModel`/`modelTab` mechanism was removed entirely.
