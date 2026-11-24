"""Features from the ClinicalTrials.gov record of a trial, and from the question itself.

Input records have the shape of CT Open's auxiliary file ({protocolSection,
derivedSection, hasResults}); `registry.load` returns the same shape for
older trials.

Only fields fixed when a trial is registered are read: phase, design,
sponsor class, arms, intervention types, eligibility, countries, conditions.
Deliberately not read, because for a finished trial they describe how it
ended: status, stop reason, dates, enrolment, results flag, references.

Text (condition and intervention terms, the outcome measure) becomes hashed
word buckets, so no embedding model or extra package is needed.
"""

from __future__ import annotations

import math
import re
import zlib

import pandas as pd

AREA_BUCKETS, DRUG_BUCKETS, MEASURE_BUCKETS = 96, 64, 128
STOP = {"the", "and", "for", "with", "from", "that", "this", "than", "study", "arm", "who", "were", "was",
        "are", "has", "have", "not", "all", "any", "per", "its", "their", "over", "into", "each", "after",
        "disease", "diseases", "disorders", "disorder", "agents", "other", "time", "number", "participants",
        "patients", "subjects", "percentage", "change", "baseline", "week", "weeks", "day", "days", "month",
        "months", "up", "to", "at", "of", "in", "by", "or", "on", "as", "a", "an"}
SAFETY = re.compile(r"adverse|safety|tolerab|\bteae|\bsae\b|\baes?\b|toxicit|discontinu|laboratory abnormal|"
                    r"vital sign|electrocardiogram|\becg\b|suicid", re.I)
PK = re.compile(r"pharmacokinetic|\bcmax\b|\btmax\b|\bauc\b|plasma concentration|serum concentration|"
                r"trough|half-life|clearance|bioavailab|anti-drug antibod|immunogenicity", re.I)


def tokens(text) -> list[str]:
    return [w for w in re.findall(r"[a-z][a-z0-9]{2,}", str(text or "").lower()) if w not in STOP]


def hashed(words, buckets: int, prefix: str) -> dict[str, float]:
    """Word presence in `buckets` columns named prefix + number. Stable across runs and machines."""
    out = {}
    for w in set(words):
        out[f"{prefix}{zlib.crc32(w.encode()) % buckets:03d}"] = 1.0
    return out


def _terms(browse: dict | None) -> list[str]:
    browse = browse or {}
    return [t.get("term", "") for key in ("meshes", "ancestors") for t in browse.get(key, []) if isinstance(t, dict)]


def trial_row(nct_id: str, record: dict) -> dict:
    """Numeric features for one trial. Columns start with r_ (structured), a_ (disease area), d_ (drug class)."""
    p = record.get("protocolSection", {}) or {}
    derived = record.get("derivedSection", {}) or {}
    design = p.get("designModule", {}) or {}
    info = design.get("designInfo", {}) or {}
    phases = set(design.get("phases") or [])
    sponsor = ((p.get("sponsorCollaboratorsModule", {}) or {}).get("leadSponsor", {}) or {}).get("class")
    arms_module = p.get("armsInterventionsModule", {}) or {}
    arms = arms_module.get("armGroups") or []
    kinds = {str(i.get("type")).upper() for i in arms_module.get("interventions") or []}
    elig = p.get("eligibilityModule", {}) or {}
    locations = (p.get("contactsLocationsModule", {}) or {}).get("locations") or []
    countries = {loc.get("country") for loc in locations if loc.get("country")}
    outcomes = p.get("outcomesModule", {}) or {}
    masking = str((info.get("maskingInfo", {}) or {}).get("masking")).upper()
    age = str(elig.get("minimumAge", ""))
    row = {
        "nct_id": nct_id,
        "r_phase1": float(bool(phases & {"EARLY_PHASE1", "PHASE1"})),
        "r_phase2": float("PHASE2" in phases),
        "r_phase3": float("PHASE3" in phases),
        "r_industry": float(sponsor == "INDUSTRY"),
        "r_government": float(sponsor in {"NIH", "FED", "OTHER_GOV"}),
        "r_randomized": float(str(info.get("allocation")).upper() == "RANDOMIZED"),
        "r_open_label": float(masking == "NONE"),
        "r_double_blind": float(masking in {"DOUBLE", "TRIPLE", "QUADRUPLE"}),
        "r_crossover": float(str(info.get("interventionModel")).upper() == "CROSSOVER"),
        "r_treatment_purpose": float(str(info.get("primaryPurpose")).upper() == "TREATMENT"),
        "r_prevention_purpose": float(str(info.get("primaryPurpose")).upper() == "PREVENTION"),
        "r_log_arms": math.log1p(len(arms)),
        "r_log_conditions": math.log1p(len((p.get("conditionsModule", {}) or {}).get("conditions") or [])),
        "r_biological": float("BIOLOGICAL" in kinds),
        "r_device_or_procedure": float(bool(kinds & {"DEVICE", "PROCEDURE", "RADIATION"})),
        "r_behavioral": float(bool(kinds & {"BEHAVIORAL", "DIETARY_SUPPLEMENT", "OTHER"})),
        "r_healthy_volunteers": float(bool(elig.get("healthyVolunteers"))),
        "r_children": float(bool(re.match(r"\s*(\d+)\s*(year|month|week|day)", age, re.I))
                            and not re.match(r"\s*(1[89]|[2-9]\d)\s*year", age, re.I)),
        "r_log_countries": math.log1p(len(countries)),
        "r_log_sites": math.log1p(len(locations)),
        "r_us": float("United States" in countries),
        "r_china": float("China" in countries),
        "r_log_primary_outcomes": math.log1p(len(outcomes.get("primaryOutcomes") or [])),
        "r_log_secondary_outcomes": math.log1p(len(outcomes.get("secondaryOutcomes") or [])),
    }
    row.update(hashed([w for t in _terms(derived.get("conditionBrowseModule")) for w in tokens(t)], AREA_BUCKETS, "a_"))
    row.update(hashed([w for t in _terms(derived.get("interventionBrowseModule")) for w in tokens(t)], DRUG_BUCKETS, "d_"))
    row["_primary_measures"] = "\x1f".join(str(o.get("measure", "")).strip().lower()
                                          for o in outcomes.get("primaryOutcomes") or [])
    return row


STRUCTURED = ["r_phase1", "r_phase2", "r_phase3", "r_industry", "r_government", "r_randomized", "r_open_label",
              "r_double_blind", "r_crossover", "r_treatment_purpose", "r_prevention_purpose", "r_log_arms",
              "r_log_conditions", "r_biological", "r_device_or_procedure", "r_behavioral", "r_healthy_volunteers",
              "r_children", "r_log_countries", "r_log_sites", "r_us", "r_china", "r_log_primary_outcomes",
              "r_log_secondary_outcomes"]
AREA = [f"a_{i:03d}" for i in range(AREA_BUCKETS)]
DRUG = [f"d_{i:03d}" for i in range(DRUG_BUCKETS)]
MEASURE = [f"m_{i:03d}" for i in range(MEASURE_BUCKETS)]
QUESTION = ["q_primary", "q_safety", "q_pk", "q_vs_placebo"]
GENETICS = ["g_support", "g_support_phase3", "g_not_linked"]


def trial_table(records: dict[str, dict]) -> pd.DataFrame:
    """One row per trial, every column present (missing buckets are zero)."""
    table = pd.DataFrame([trial_row(n, r) for n, r in records.items()])
    numeric = STRUCTURED + AREA + DRUG
    table = table.reindex(columns=["nct_id", "_primary_measures"] + numeric)  # missing buckets appear as NaN
    table[numeric] = table[numeric].fillna(0.0)
    return table.copy()


def attach(q: pd.DataFrame, trials: pd.DataFrame, options: list[list[str]] | None = None) -> pd.DataFrame:
    """Add trial, question and genetics columns to a questions table (from `features.build`).

    `options` are the answer texts per question, used only to see whether the
    comparison is against placebo.
    """
    out = q.merge(trials, on="nct_id", how="left").copy()
    numeric = STRUCTURED + AREA + DRUG
    out["r_no_record"] = out["r_phase3"].isna().astype(float)
    out[numeric] = out[numeric].fillna(0.0)
    out = out.copy()  # one block again after the wide merge
    measure = out["measure"].fillna("").astype(str)
    primary = out["_primary_measures"].fillna("").astype(str)
    out["q_primary"] = [float(m.strip().lower() in p.split("\x1f")) if m.strip() else 0.0
                        for m, p in zip(measure, primary)]
    out["q_safety"] = measure.map(lambda m: float(bool(SAFETY.search(m))))
    out["q_pk"] = measure.map(lambda m: float(bool(PK.search(m))))
    if options is None:
        out["q_vs_placebo"] = out.get("placebo_control", pd.Series(False, index=out.index)).fillna(False).astype(float)
    else:
        out["q_vs_placebo"] = [float(any(re.search(r"placebo|sham|vehicle", str(o), re.I) for o in opts))
                               for opts in options]
    buckets = pd.DataFrame([hashed(tokens(m), MEASURE_BUCKETS, "m_") for m in measure], index=out.index)
    buckets = buckets.reindex(columns=MEASURE).fillna(0.0)
    out = pd.concat([out.drop(columns=["_primary_measures"]), buckets], axis=1)
    out = out.copy()
    support = out["support"].fillna("none linked")
    out["g_support"] = (support == "yes").astype(float)
    out["g_not_linked"] = (support == "none linked").astype(float)
    out["g_support_phase3"] = out["g_support"] * out["r_phase3"]
    return out
