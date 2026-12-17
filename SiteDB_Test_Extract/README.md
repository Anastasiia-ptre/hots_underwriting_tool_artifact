# SiteDB Test Data Extract

## Source

`Parity_Tests_Checklist\Reference_Excel_Files\261013_HOTs_Bess_model_v52_Brandywine Savoy.xlsm`
(sheets `SiteDB` and `global_inputs`), read with `openpyxl` in read-only mode.

Поки відсутня база даних для підтягування інпутів (на етапі затвердження), ці CSV
дають реальні дані по всіх наявних сайтах для тестування HOTs EE Python engine
без потреби в БД.

## Files

- **`sitedb_extract_all_sites.csv`** — one row per site (995 site columns found
  in `SiteDB`, column I through column AMK/1003), columns = the 196 `DB_Name`
  fields used by the `inputs`/`inpt` sheet schema that `peachtree/hots_model/io_xlsx.py`'s
  `load_inpt()` expects, in the same column order as that sheet's header row.
- **`global_inputs_extract.csv`** — the `global_inputs` sheet as-is
  (`Category`, `Parameter`, `API Name`, `Input Value`), matching
  `load_globals_dict()`'s expected two-column (`API Name` / `Input Value`) format.
- **`sitedb_extract_ee_usable.csv`** — `sitedb_extract_all_sites.csv` filtered
  down to the **522** rows that have a non-blank `Customer_Name__c`,
  `Ee_Active` truthy, and `Elec_Consumption_Annual_Kwh_Yr0__c` populated — the
  realistic candidate set for EE engine test runs. Same column schema/order
  as the unfiltered file.

## Coverage

- 995 site-column slots scanned; **560** have a non-blank `Customer_Name__c`
  (the rest are unused/reserved slots).
- Of those 560 named sites: **553** have `Ee_Active` truthy, **529** have
  `Elec_Consumption_Annual_Kwh_Yr0__c` populated, and **522** have both —
  these 522 are the realistic candidates for EE engine test runs.
- Cross-checked against the workbook's own single-site `inputs` sheet
  (Brandywine Savoy row): all spot-checked fields matched exactly.

## Known gaps

- `Activate` and `Portfolio_Sites` are not present as rows in `SiteDB` — they
  are set manually per run in the `inputs` sheet, not pulled from the database.
  Both columns are blank in the extract; set `Activate=True` per site before
  feeding a row into `load_inpt()`.
- A site with a blank `Customer_Name__c` is an unused slot, not a real site —
  filter those out before use.

## Sensitivity

`SiteDB` contains real customer and site names. This extract is for local
testing only — do not publish it to the claude.ai artifact or commit it to
the `peachtree` git repository.
