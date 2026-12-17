"""
Readiness Evaluation Service for the HOTs Underwriting Tool (local prototype).

Determines Utility Data / ECM Savings / EPC Costs / Engineering Approval
readiness for one site from the actual SiteDB extract row - never hardcoded,
never random, never inferred from the presence of an API name alone.

Grounded in HOTs_Claude_Code_Package_v11/07_DATA_ENGINEERING_READINESS_SPEC.md
(sections 1-9, finalized 14.12.2026) and Field_Validation_Register.csv. Does
not read or alter anything in peachtree.hots_model's financial logic
(ee_engine.py / report.py / io_xlsx.py / devfee_solver.py) - it only reads the
same raw SiteDB row those modules read, independently.

Missing vs. zero: the raw SiteDB row (as loaded by hots_local_server._get_site)
represents an absent field as None (empty CSV cell) and a real zero as the
string "0" / "0.0" - this is the one signal this module trusts to tell
"missing" from "a legitimate zero", per Open Decision O14.
"""

# Status priority, highest wins, used for both field and group aggregation.
# STALE and ESTIMATED_VALUE/VERIFIED_VALUE are part of the taxonomy (design
# doc 2.1) but are never produced by this module for Utility Data / ECM
# Savings / EPC Costs - no freshness field exists (O29) and no provenance
# field exists (O25), so they stay unreachable by construction, not by
# omission.
STATUS_PRIORITY = [
    "UNKNOWN",
    "INVALID",
    "STALE",
    "MISSING",
    "PARTIAL",
    "ESTIMATED",
    "READY",
]


def _is_present(raw):
    return raw is not None and str(raw).strip() != ""


def _parses_as_number(raw):
    try:
        float(str(raw).strip())
        return True
    except (TypeError, ValueError):
        return False


def _field(api_name, raw, applicable=True, numeric=True, notes=""):
    """One field-level readiness check against the raw SiteDB value."""
    if not applicable:
        status = "NOT_APPLICABLE"
    elif not _is_present(raw):
        status = "MISSING"
    elif numeric and not _parses_as_number(raw):
        status = "INVALID"
    else:
        status = "VALID_ZERO" if numeric and float(raw) == 0 else "ACTUAL_VALUE"
    return {
        "api_name": api_name,
        "status": status,
        "value": raw,
        "notes": notes,
    }


def _group_status(fields):
    """Aggregate field-level statuses into one group status (design doc 2.2).
    NOT_APPLICABLE fields are excluded from the denominator."""
    counted = [f for f in fields if f["status"] != "NOT_APPLICABLE"]
    if not counted:
        return "NOT_APPLICABLE"
    statuses = {f["status"] for f in counted}
    if "INVALID" in statuses:
        return "INVALID"
    if "MISSING" in statuses:
        return "MISSING" if all(s == "MISSING" for s in statuses) else "PARTIAL"
    return "READY"


def _overall_status(group_statuses):
    reachable = [g for g in group_statuses if g not in ("NOT_APPLICABLE",)]
    if not reachable:
        return "NOT_APPLICABLE"
    for s in STATUS_PRIORITY:
        if s in reachable:
            return s
    return "UNKNOWN"


def _uses_fuel(site):
    fuel_type = site.get("Fuel_01_Type")
    if not _is_present(fuel_type):
        return False
    return str(fuel_type).strip().lower() not in ("none", "n/a", "na", "no fuel", "0")


def evaluate_utility_data(site):
    fields = [
        _field("Baseline_Start_Date", site.get("Baseline_Start_Date"), numeric=False),
        _field("Baseline_End_Date", site.get("Baseline_End_Date"), numeric=False),
        _field(
            "Elec_Consumption_Annual_Kwh_Yr0__c",
            site.get("Elec_Consumption_Annual_Kwh_Yr0__c"),
        ),
        _field(
            "Elec_Blend_Usage_Rate_Usd_Per_Kwh_Yr0__c",
            site.get("Elec_Blend_Usage_Rate_Usd_Per_Kwh_Yr0__c"),
        ),
    ]

    # Demand fields: required together only if either one is present - a site
    # with neither is read as "not on a demand-metered rate", not MISSING.
    peak_demand = site.get("Elec_Peak_Demand_Kw_Yr0")
    demand_rate = site.get("Demand_Rate_Usd_Per_Kw_Yr0__c")
    demand_applies = _is_present(peak_demand) or _is_present(demand_rate)
    fields.append(_field("Elec_Peak_Demand_Kw_Yr0", peak_demand, applicable=demand_applies))
    fields.append(
        _field("Demand_Rate_Usd_Per_Kw_Yr0__c", demand_rate, applicable=demand_applies)
    )

    fuel_applies = _uses_fuel(site)
    fields.append(
        _field(
            "Fuel_01_Consumption_Therms_Yr0__c",
            site.get("Fuel_01_Consumption_Therms_Yr0__c"),
            applicable=fuel_applies,
        )
    )
    fields.append(
        _field(
            "Fuel_01_Rate_Usd_Per_Therm_Yr0__c",
            site.get("Fuel_01_Rate_Usd_Per_Therm_Yr0__c"),
            applicable=fuel_applies,
        )
    )

    return {"status": _group_status(fields), "fields": fields}


def evaluate_ecm_savings(site):
    fields = []
    included_ecms = []
    for i in range(1, 11):
        name = site.get(f"Ee_Ecm_{i}_Name")
        if not _is_present(name):
            continue  # ECM not used at this site - excluded, not degraded
        included_ecms.append(i)
        if i == 10:
            fields.append(_field("Ee_Ecm_10_Svngs_Usd", site.get("Ee_Ecm_10_Svngs_Usd")))
        elif i == 9:
            fields.append(
                _field(
                    "Ee_Ecm_9_Demand_Svngs_Pct_Yr0_Kw",
                    site.get("Ee_Ecm_9_Demand_Svngs_Pct_Yr0_Kw"),
                )
            )
        else:
            fields.append(
                _field(
                    f"Ee_Ecm_{i}_Elec_Svngs_Pct_Yr0_Kwh",
                    site.get(f"Ee_Ecm_{i}_Elec_Svngs_Pct_Yr0_Kwh"),
                )
            )
            fields.append(
                _field(
                    f"Ee_Ecm_{i}_Demand_Svngs_Pct_Yr0_Kw",
                    site.get(f"Ee_Ecm_{i}_Demand_Svngs_Pct_Yr0_Kw"),
                )
            )
            if _uses_fuel(site):
                fields.append(
                    _field(
                        f"Ee_Ecm_{i}_Fuel_01_Svngs_Pct_Yr0_Therms",
                        site.get(f"Ee_Ecm_{i}_Fuel_01_Svngs_Pct_Yr0_Therms"),
                    )
                )

    return {
        "status": _group_status(fields) if fields else "NOT_APPLICABLE",
        "fields": fields,
        "included_ecms": included_ecms,
    }


def evaluate_epc_costs(site):
    fields = [_field("Ee_Upfront_Cost_Usd_Yr1__c", site.get("Ee_Upfront_Cost_Usd_Yr1__c"))]
    for i in range(1, 11):
        if i == 9:
            continue  # no Ee_Ecm_9_Cost_Usd field exists in SiteDB; ECM9 has no separate cost
        name = site.get(f"Ee_Ecm_{i}_Name")
        if not _is_present(name):
            continue
        key = f"Ee_Ecm_{i}_Cost_Usd"
        fields.append(_field(key, site.get(key)))
    fields.append(_field("Ee_Cash_Rebates_Usd_Yr1", site.get("Ee_Cash_Rebates_Usd_Yr1")))
    return {"status": _group_status(fields), "fields": fields}


def evaluate_engineering_approval(site):
    # No approval data source is integrated yet (O27 - deferred by decision,
    # out of MVP scope). This group can never read as READY/PARTIAL/MISSING
    # until that source is chosen; it is not calculated from the other groups.
    return {
        "status": "UNKNOWN",
        "reason": "Source not connected (Open Decision O27, deferred by decision - out of MVP scope)",
        "fields": [],
    }


def evaluate_readiness(site):
    utility = evaluate_utility_data(site)
    ecm = evaluate_ecm_savings(site)
    epc = evaluate_epc_costs(site)
    approval = evaluate_engineering_approval(site)
    # Engineering Approval stays an independently viewable status, not folded
    # into the calculation-readiness rollup (O28 - presentation only, never a
    # calculation gate).
    overall = _overall_status([utility["status"], ecm["status"], epc["status"]])
    return {
        "utility_data": utility,
        "ecm_savings": ecm,
        "epc_costs": epc,
        "engineering_approval": approval,
        "overall_status": overall,
        "last_data_refresh": None,
    }
