"""
Local HOTs Underwriting Tool server.

Serves the HOTs Artifact (index.html, same UI/design as the claude.ai design
reference) and a small JSON API backed by the real, unmodified
peachtree.hots_model EE engine (via peachtree.hots_api), both from one
127.0.0.1 origin - no CORS, no browser cross-origin restrictions.

Loads only peachtree.hots_api and the self-contained peachtree.hots_model
package it wraps, WITHOUT executing peachtree/__init__.py (the full app:
DB, BigQuery, weather, Salesforce, ...). Does not modify, import, or depend
on anything in C:\\PTRE\\server beyond that one read-only import, does not
connect to any database, and never writes or pushes results anywhere -
every route here only computes and returns JSON.

Site and global-assumption data is read fresh from local CSV files on every
request; nothing is cached in the server or embedded in the HTML.

Run:  python hots_local_server.py [port]
  or: Start_HOTs.bat  (opens the browser automatically)
"""

import csv
import os
import re
import sys
import types

PEACHTREE_SERVER_DIR = r"C:\PTRE\server"
APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(os.path.dirname(APP_DIR), "SiteDB_Test_Extract")
SITES_CSV = os.path.join(DATA_DIR, "sitedb_extract_ee_usable.csv")
GLOBALS_CSV = os.path.join(DATA_DIR, "global_inputs_extract.csv")
STATIC_ROOT = APP_DIR  # serves index.html (the HOTs Artifact) from this folder

# Stub out the 'peachtree' package before importing, so the heavy
# peachtree/__init__.py (full Flask app, DB, BigQuery, weather, ...) never
# runs - only the self-contained hots_model engine is loaded.
_pkg = types.ModuleType("peachtree")
_pkg.__path__ = [os.path.join(PEACHTREE_SERVER_DIR, "peachtree")]
sys.modules["peachtree"] = _pkg
sys.path.insert(0, PEACHTREE_SERVER_DIR)

import tempfile  # noqa: E402

import pandas as pd  # noqa: E402
import simplejson  # noqa: E402
from flask import Flask, request, send_file, send_from_directory  # noqa: E402
from flask_cors import CORS  # noqa: E402

import peachtree.hots_api as hots_api  # noqa: E402
from peachtree.hots_model.ee_engine import compute_ee  # noqa: E402
from peachtree.hots_model.io_xlsx import build_escalator_overrides, json_to_globals_dict  # noqa: E402
from peachtree.hots_model.report import (  # noqa: E402
    SAMPLE_SUMMARY_COLUMNS,
    build_output_table,
    build_sample_row,
    build_sample_summary_table,
    build_site_summary_data,
    write_report_pdf,
    write_sample_summary_pdf,
)

from readiness_service import evaluate_readiness  # noqa: E402

app = Flask(__name__, static_folder=None)
CORS(app)


def _response(data, error=None, status=200):
    return app.response_class(
        response=simplejson.dumps({"data": data, "error": error}, ignore_nan=True),
        status=status,
        mimetype="application/json",
    )


def _load_sites():
    with open(SITES_CSV, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return [{k: (v if v != "" else None) for k, v in row.items()} for row in rows]


def _load_globals():
    raw = {}
    with open(GLOBALS_CSV, encoding="utf-8") as f:
        for row in csv.reader(f):
            if len(row) >= 4 and row[2] and row[2] != "API Name":
                raw[row[2]] = row[3]
    return json_to_globals_dict(raw)


def _site_series(site_dict):
    """A pandas Series with numeric-looking fields converted, matching how
    pd.read_csv/pd.read_excel types a sheet row for the real engine - a CSV
    DictReader leaves every value as a plain string."""
    df = pd.DataFrame([site_dict])
    for col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="ignore")
    return df.iloc[0]


def _parse_opt_selects(raw):
    """Parse a comma-separated opt_select query param (e.g. "1,2") into a
    sorted, de-duplicated list of ints from {1, 2, 3}; None if missing/invalid."""
    if not raw:
        return None
    try:
        vals = sorted(set(int(x.strip()) for x in raw.split(",") if x.strip()))
    except ValueError:
        return None
    if not vals or any(v not in (1, 2, 3) for v in vals):
        return None
    return vals


def _get_site(site_name):
    sites = _load_sites()
    site = next((s for s in sites if s.get("Site_Original_Name__c") == site_name), None)
    if site is None:
        return None
    site = dict(site)
    site["site_name"] = site.get("Site_Original_Name__c")
    return site


# --- Static frontend (the HOTs Artifact itself) ---


@app.route("/", methods=["GET"])
def index():
    return send_from_directory(STATIC_ROOT, "index.html")


@app.route("/<path:filename>", methods=["GET"])
def static_files(filename):
    # Only ever serves files inside this app's own folder (local artifact assets).
    full_path = os.path.normpath(os.path.join(STATIC_ROOT, filename))
    if not full_path.startswith(os.path.normpath(STATIC_ROOT)):
        return _response(None, "Not found", 404)
    if filename.startswith("api/") or not os.path.isfile(full_path):
        return _response(None, "Not found", 404)
    return send_from_directory(STATIC_ROOT, filename)


# --- API: real EE engine, local-only ---


@app.route("/api/hots/ping", methods=["GET"])
def ping():
    return _response({"status": "ok", "engine": "peachtree.hots_model (local)"})


@app.route("/api/hots/globals-raw", methods=["GET"])
def globals_raw():
    """Global Assumptions screen data: the global_inputs extract rows
    (category, parameter, API name, value), read fresh from disk, same for
    every site - these are not per-site values."""
    rows = []
    with open(GLOBALS_CSV, encoding="utf-8") as f:
        for row in csv.reader(f):
            if len(row) >= 4 and row[2] and row[2] != "API Name":
                rows.append(
                    {
                        "category": row[0],
                        "parameter": row[1],
                        "api_name": row[2],
                        "value": row[3] if row[3] != "" else None,
                    }
                )
    return _response({"rows": rows})


@app.route("/api/hots/sites", methods=["GET"])
def list_sites():
    """Site picker data for the Project & Site screen, read fresh from disk."""
    sites = _load_sites()
    summary = [
        {
            "site_name": s.get("Site_Original_Name__c"),
            "customer": s.get("Customer_Name__c"),
            "city": s.get("City__c"),
            "state": s.get("State__c"),
            "property_type": s.get("Property_Type__c"),
            "property_class": s.get("Property_Class__c"),
            "ee_phase": s.get("Site_Ee_Phase"),
            "site_system_name": s.get("Site_System_Name"),
            "coverage_area": s.get("Coverage_Area__c"),
            "building_sqf": s.get("Building_Sqf__c"),
            "building_sqf_common": s.get("Building_Sqf_Common_Area__c"),
            "buildings_count": s.get("Buildings_Count"),
            "roof_sqf": s.get("Roof_Sqf"),
            "eui_yr0": s.get("EUI_Yr0"),
            "baseline_start_date": s.get("Baseline_Start_Date"),
            "baseline_end_date": s.get("Baseline_End_Date"),
            "elec_kwh_sqf_yr0": s.get("Elec_Kwh_Sqf_Yr0"),
            "elec_consumption_annual_kwh_yr0": s.get("Elec_Consumption_Annual_Kwh_Yr0__c"),
            "elec_peak_demand_kw_yr0": s.get("Elec_Peak_Demand_Kw_Yr0"),
            "fuel_01_type": s.get("Fuel_01_Type"),
            "fuel_01_consumption_therms_yr0": s.get("Fuel_01_Consumption_Therms_Yr0__c"),
            "elec_consumption_growth_pct": s.get("Elec_Consumption_Growth_Pct"),
            "peak_demand_growth_pct": s.get("Peak_Demand_Growth_Pct"),
            "fuel_01_growth_pct": s.get("Fuel_01_Growth_Pct"),
            "sq_bill_usd_yr0": s.get("Sq_Bill_Usd_Yr0__c"),
            "lighting_pct_of_total_elec_yr0": s.get("Lighting_Pct_Of_Total_Elec_Yr0"),
            "plugload_pct_of_total_elec_yr0": s.get("Plugload_Pct_Of_Total_Elec_Yr0"),
            "hvac_pct_of_total_elec_yr0": s.get("Hvac_Pct_Of_Total_Elec_Yr0"),
            "hvac_pct_of_total_fuel_01_yr0": s.get("Hvac_Pct_Of_Total_Fuel_01_Yr0"),
            "elec_supplier_full_name": s.get("Elec_Supplier_Full_Name"),
            "elec_supplier_ticker": s.get("Elec_Supplier_Ticker"),
            "elec_tariff_type": s.get("Elec_Tariff_Type"),
            "elec_blend_usage_rate_usd_per_kwh_yr0": s.get("Elec_Blend_Usage_Rate_Usd_Per_Kwh_Yr0__c"),
            "demand_rate_usd_per_kw_yr0": s.get("Demand_Rate_Usd_Per_Kw_Yr0__c"),
            "fuel_01_rate_usd_per_therm_yr0": s.get("Fuel_01_Rate_Usd_Per_Therm_Yr0__c"),
            "demand_charge_growth_rate_pct": s.get("Demand_Charge_Growth_Rate_Pct"),
            "elec_tariff_growth_rate_pct": s.get("Elec_Tariff_Growth_Rate_Pct"),
            "fuel_01_tariff_growth_rate_pct": s.get("Fuel_01_Tariff_Growth_Rate_Pct"),
        }
        for s in sites
    ]
    return _response({"sites": summary, "count": len(summary)})


@app.route("/api/hots/site-raw", methods=["GET"])
def site_raw():
    """Full raw SiteDB row for one site, for screens that need fields beyond
    the curated /api/hots/sites summary (e.g. EE configuration, ECM schedule)."""
    site_name = request.args.get("site_name")
    if not site_name:
        return _response(None, "site_name is required", 400)
    site = _get_site(site_name)
    if site is None:
        return _response(None, f"site_name '{site_name}' not found", 404)
    return _response({"site": site})


@app.route("/api/hots/readiness", methods=["GET"])
def readiness():
    """Data & Engineering Readiness for one site: Utility Data / ECM Savings /
    EPC Costs / Engineering Approval, evaluated from the real SiteDB row via
    readiness_service - never hardcoded, never random."""
    site_name = request.args.get("site_name")
    if not site_name:
        return _response(None, "site_name is required", 400)
    site = _get_site(site_name)
    if site is None:
        return _response(None, f"site_name '{site_name}' not found", 404)
    return _response(evaluate_readiness(site))


@app.route("/api/hots/summary", methods=["POST", "OPTIONS"])
def site_summary():
    """
    Run the real EE engine for all three business options for one site and
    return the comparison row shape the Investment Summary screen expects.

    POST JSON: {"site_name": "..."}
    """
    data = request.get_json(silent=True) or {}
    site_name = data.get("site_name")
    if not site_name:
        return _response(None, "site_name is required", 400)

    site = _get_site(site_name)
    if site is None:
        return _response(None, f"site_name '{site_name}' not found", 404)
    site_row = _site_series(site)
    globals_dict = _load_globals()

    try:
        res1 = compute_ee(site_row, globals_dict, opt_select=1, verbose=False)
        res2 = compute_ee(site_row, globals_dict, opt_select=2, verbose=False)
        res3 = compute_ee(site_row, globals_dict, opt_select=3, verbose=False)
        sample = build_sample_row(site_name, site_row, globals_dict, res1, res2, res3)
    except Exception as e:  # noqa: BLE001 - surface the real engine error to the UI
        return _response(None, f"Engine error: {e}", 500)

    def g(key):
        v = sample.get(key)
        try:
            if v is None:
                return None
            return float(v)
        except (TypeError, ValueError):
            return None

    options = [
        {
            "owner": "PTRE",
            "irr": g("Ee_Opt_1_Net_Unlev_Irr_Pct__c"),
            "npv": g("Ee_Opt_1_Npv_Ltime_Usd"),
            "cap": g("Ee_Opt_1_Ownr_CapReq_Usd_Yr1__c"),
            "payback_yrs": g("Ee_Opt_1_Payback_Unlev_Yrs"),
            "cust_savings": g("Ee_Opt_1_Cust_Svngs_Usd_Yr1__c"),
            "cust_share_pct": g("Ee_Opt_1_Cust_Share_In_Svngs_Pct__c"),
            "dev_fee": 0.0,
            "pv": g("Ee_Opt_1_Pv_Cf_At_Usd"),
        },
        {
            "owner": "Customer",
            "irr": g("Ee_Opt_2_Net_Unlev_Irr_Pct__c"),
            "npv": g("Ee_Opt_2_Npv_Ltime_Usd"),
            "cap": g("Ee_Opt_2_Ownr_CapReq_Usd_Yr1__c"),
            "payback_yrs": g("Ee_Opt_2_Payback_Unlev_Yrs"),
            "cust_savings": g("Ee_Opt_2_Cust_Svngs_Usd_Yr1__c"),
            "cust_share_pct": g("Ee_Opt_2_Cust_Share_In_Svngs_Pct__c"),
            "dev_fee": g("Ee_Opt_2_Devfee_Usd_Yr1__c"),
            "pv": g("Ee_Opt_2_Pv_Cf_At_Usd"),
        },
        {
            "owner": "Customer",
            "irr": g("Ee_Opt_3_Net_Unlev_Irr_Pct__c"),
            "npv": g("Ee_Opt_3_Npv_Ltime_Usd"),
            "cap": g("Ee_Opt_3_Ownr_CapReq_Usd_Yr1__c"),
            "payback_yrs": g("Ee_Opt_3_Payback_Unlev_Yrs"),
            "cust_savings": g("Ee_Opt_3_Cust_Svngs_Usd_Yr1__c"),
            "cust_share_pct": g("Ee_Opt_3_Cust_Share_In_Svngs_Pct__c"),
            "dev_fee": 0.0,
            "pv": g("Ee_Opt_3_Pv_Cf_At_Usd"),
        },
    ]

    # Full Sample_Summary field set (SAMPLE_SUMMARY_COLUMNS order, same table the
    # xlsx/pdf export writes), for screens that mirror that report layout directly
    # instead of the curated `options` shape above.
    sample_fields = {}

    def sv(key):
        v = sample.get(key)
        if v is None:
            return None
        if isinstance(v, (int, float)):
            try:
                if pd.isna(v):
                    return None
            except (TypeError, ValueError):
                pass
            return float(v)
        return v

    for key in SAMPLE_SUMMARY_COLUMNS:
        if key == "" or key.startswith("--- Section:"):
            continue
        sample_fields[key] = sv(key)

    return _response(
        {
            "site_name": site_name,
            "options": options,
            "sample": sample_fields,
            "layout": SAMPLE_SUMMARY_COLUMNS,
        }
    )


@app.route("/api/hots/ecm-breakdown", methods=["GET"])
def ecm_breakdown():
    """Per-ECM savings inputs (% of baseline, by elec/fuel/total) and EUI
    indicators for one site, via report.py:build_site_summary_data - the same
    data the offline per-site EE Site Summary report (FIN-18) uses. These are
    independent input percentages applied to baseline, not a verified
    engine-attributed decomposition of the total computed savings."""
    site_name = request.args.get("site_name")
    if not site_name:
        return _response(None, "site_name is required", 400)

    site = _get_site(site_name)
    if site is None:
        return _response(None, f"site_name '{site_name}' not found", 404)

    site_row = _site_series(site)
    globals_dict = _load_globals()

    try:
        res1 = compute_ee(site_row, globals_dict, opt_select=1, verbose=False)
        data = build_site_summary_data(site_row, globals_dict, res1, escalated=False)
    except Exception as e:  # noqa: BLE001 - surface the real engine error to the UI
        return _response(None, f"Engine error: {e}", 500)

    def clean(v):
        if isinstance(v, dict):
            return {k: clean(x) for k, x in v.items()}
        if isinstance(v, list):
            return [clean(x) for x in v]
        if isinstance(v, float):
            try:
                if pd.isna(v):
                    return None
            except (TypeError, ValueError):
                pass
            return v
        return v

    return _response(clean(data))


@app.route("/api/hots/calculate", methods=["POST", "OPTIONS"])
def calculate_site():
    """
    Full output table for one site and one business option (raw year-by-year
    arrays), as returned by the real engine's own /api/hots/run-json route.

    POST JSON: {"site_name": "...", "opt_select": 2}
    """
    data = request.get_json(silent=True) or {}
    site_name = data.get("site_name")
    if not site_name:
        return _response(None, "site_name is required", 400)

    opt_select = data.get("opt_select", 2)
    if opt_select not in (1, 2, 3):
        return _response(None, "opt_select must be 1, 2, or 3", 400)

    site = _get_site(site_name)
    if site is None:
        return _response(None, f"site_name '{site_name}' not found", 404)

    # _get_site returns every field as a plain CSV string; json_to_inpt_df
    # (unlike _site_series, used by /api/hots/summary) does not coerce
    # numeric-looking strings back to numbers, so without this step
    # compute_ee silently treats numeric fields as non-numeric and the
    # whole calculation zeroes out.
    site_row = _site_series(site)

    result = hots_api.process_hots_request_from_json(
        sites_data=[site_row.to_dict()],
        globals_data=_load_globals(),
        opt_select=opt_select,
    )
    if "validation_errors" in result.get("metadata", {}):
        return _response(
            None,
            {
                "type": "ValidationError",
                "message": "Input data validation failed",
                "details": result["metadata"]["validation_errors"],
            },
            400,
        )
    return _response(result)


@app.route("/api/hots/pdf/model", methods=["GET"])
def pdf_model():
    """Model PDF export: Performance & Optional KPIs summary page, then the
    full per-year annual model grid, for one site and one business option -
    the same report.py:write_report_pdf used by the offline batch tool."""
    site_name = request.args.get("site_name")
    if not site_name:
        return _response(None, "site_name is required", 400)

    opt_selects = _parse_opt_selects(request.args.get("opt_select"))
    if opt_selects is None:
        return _response(None, "opt_select must be one or more of 1, 2, 3 (comma-separated)", 400)

    site = _get_site(site_name)
    if site is None:
        return _response(None, f"site_name '{site_name}' not found", 404)

    site_row = _site_series(site)
    globals_dict = _load_globals()
    escalator_dir = os.path.join(PEACHTREE_SERVER_DIR, "peachtree", "hots_model", "inputs")
    esc = build_escalator_overrides(globals_dict, site_row, escalator_dir)

    part_paths = []
    combined_path = None
    try:
        for opt_select in opt_selects:
            try:
                res = compute_ee(site_row, globals_dict, opt_select=opt_select, verbose=False, escalator_overrides=esc)
                out_df = build_output_table(site_row, globals_dict, res, opt_select=opt_select, pivot=True, escalator_overrides=esc)
            except Exception as e:  # noqa: BLE001 - surface the real engine error to the UI
                return _response(None, f"Engine error (option {opt_select}): {e}", 500)

            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                part_path = tmp.name
            write_report_pdf(out_df, part_path, title=f"EE Output Report - {site_name} (Option {opt_select})", opt_select=opt_select)
            part_paths.append(part_path)

        if len(part_paths) == 1:
            combined_path = part_paths[0]
        else:
            from pypdf import PdfWriter

            writer = PdfWriter()
            for p in part_paths:
                writer.append(p)
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                combined_path = tmp.name
            with open(combined_path, "wb") as f:
                writer.write(f)

        opts_label = "-".join(str(o) for o in opt_selects)
        return send_file(
            combined_path,
            mimetype="application/pdf",
            as_attachment=True,
            download_name=f"{site_name}_Opt{opts_label}_Model.pdf",
        )
    finally:
        all_paths = set(part_paths)
        if combined_path:
            all_paths.add(combined_path)
        for p in all_paths:
            try:
                os.remove(p)
            except OSError:
                pass


@app.route("/api/hots/pdf/summary", methods=["GET"])
def pdf_summary():
    """Executive Summary PDF export: the Sample_Summary table for the
    selected business options, one site, via report.py:write_sample_summary_pdf -
    the same report used by the offline batch tool's multi-site summary."""
    site_name = request.args.get("site_name")
    if not site_name:
        return _response(None, "site_name is required", 400)

    opt_selects = _parse_opt_selects(request.args.get("opt_select")) or [1, 2, 3]

    site = _get_site(site_name)
    if site is None:
        return _response(None, f"site_name '{site_name}' not found", 404)

    site_row = _site_series(site)
    globals_dict = _load_globals()

    try:
        res1 = compute_ee(site_row, globals_dict, opt_select=1, verbose=False)
        res2 = compute_ee(site_row, globals_dict, opt_select=2, verbose=False)
        res3 = compute_ee(site_row, globals_dict, opt_select=3, verbose=False)
        sample_row = build_sample_row(site_name, site_row, globals_dict, res1, res2, res3)
        sample_df = build_sample_summary_table([sample_row])
    except Exception as e:  # noqa: BLE001 - surface the real engine error to the UI
        return _response(None, f"Engine error: {e}", 500)

    # Drop columns for options the caller didn't select, keeping every
    # shared/section-marker column (anything not Ee_Opt_{n}_-prefixed) intact.
    opt_match = re.compile(r"^Ee_Opt_(\d)_")
    keep_cols = [
        c for c in sample_df.columns
        if not (m := opt_match.match(c)) or int(m.group(1)) in opt_selects
    ]
    sample_df = sample_df[keep_cols]

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        pdf_path = tmp.name
    try:
        write_sample_summary_pdf(sample_df, pdf_path, title=f"Executive Summary - {site_name}")
        return send_file(
            pdf_path,
            mimetype="application/pdf",
            as_attachment=True,
            download_name=f"{site_name}_Executive_Summary.pdf",
        )
    finally:
        try:
            os.remove(pdf_path)
        except OSError:
            pass


@app.route("/api/hots/run-json", methods=["POST", "OPTIONS"])
def hots_run_json():
    """Raw passthrough to the real engine, same contract as the production
    peachtree /api/hots/run-json route, for callers that already have full
    sites/globals payloads (e.g. the smoke-test calculator)."""
    data = request.get_json(silent=True)
    if not data:
        return _response(None, "Request body must be JSON", 400)
    if "sites" not in data or "globals" not in data:
        return _response(None, "Missing required fields 'sites' and 'globals'", 400)

    opt_select = data.get("opt_select", 2)
    if opt_select not in (1, 2, 3):
        return _response(None, "opt_select must be 1, 2, or 3", 400)

    result = hots_api.process_hots_request_from_json(
        sites_data=data["sites"],
        globals_data=data["globals"],
        opt_select=opt_select,
        escalator_dir=data.get("escalator_dir"),
    )
    if "validation_errors" in result.get("metadata", {}):
        return _response(
            None,
            {
                "type": "ValidationError",
                "message": "Input data validation failed",
                "details": result["metadata"]["validation_errors"],
            },
            400,
        )
    return _response(result)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5057
    print(f"HOTs local server running at http://127.0.0.1:{port}/")
    app.run(host="127.0.0.1", port=port, debug=False)
