"""Exposure / lab-result matching by generic antibiotic name. Pure functions.

This only places two recorded facts side by side. It does not infer
resistance (no class or cross-resistance guessing) and does not infer cause.
"""
from services.patterns import load_rules, normalize_name

MATCH_DISCLAIMER = (
    "A match means the same generic antibiotic appears in the recorded history and in a "
    "laboratory result. It does not show that one caused the other."
)


def find_matches(courses, lab_reports, rules=None):
    """courses and lab_reports are the dicts produced by services/database.py."""
    rules = rules or load_rules()
    wanted = set(rules.get("matching", {}).get("interpretations", ["R"]))
    matches = []

    for report in lab_reports:
        for result in report["results"]:
            if result["interpretation"] not in wanted:
                continue
            name = normalize_name(result["antibiotic_name"], rules)
            exposures = [c for c in courses
                         if normalize_name(c["antibiotic_name"], rules) == name]
            if not exposures:
                continue
            exposures.sort(key=lambda c: c["start_date"])
            matches.append({
                "antibiotic_name": name,
                "organism": result["organism"],
                "interpretation": result["interpretation"],
                "report_id": report["id"],
                "sample_id": report["sample_id"],
                "collected_on": report["collected_on"],
                "exposures": [{
                    "course_id": c["id"],
                    "start_date": c["start_date"],
                    "end_date": c["end_date"],
                    "source": c["source"],
                    # ISO date strings compare correctly as text.
                    "timing": ("started on or before sample collection"
                               if c["start_date"] <= report["collected_on"]
                               else "started after sample collection"),
                } for c in exposures],
            })
    return matches
