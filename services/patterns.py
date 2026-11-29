"""Pattern engine. Pure functions: no database, easy to test.

A flag is a prompt for a human to review a record. It never states or
implies resistance, misuse or causation.
"""
import re
from datetime import date, timedelta
from pathlib import Path

import yaml

RULES_PATH = Path(__file__).resolve().parent.parent / "config" / "rules.yaml"
UNCLASSIFIED = "Unclassified"
PATTERN_NOTE = (
    "Flags are rule-based prompts for review of recorded data. "
    "They are not a diagnosis and do not show resistance or causation."
)


def load_rules(path=RULES_PATH):
    with open(path, encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def normalize_name(name, rules=None):
    """'  Co-Amoxiclav ' -> 'amoxicillin-clavulanate'."""
    rules = rules or load_rules()
    text = " ".join((name or "").lower().split())
    text = re.sub(r"\s*[+/]\s*", "-", text)
    return rules.get("aliases", {}).get(text, text)


def aware_category(name, rules=None):
    rules = rules or load_rules()
    generic = normalize_name(name, rules)
    for category, names in rules.get("aware", {}).items():
        if generic in names:
            return category
    return UNCLASSIFIED


def _largest_window(courses, window_days, minimum):
    """Return the courses in the biggest (then most recent) qualifying window, else []."""
    ordered = sorted(courses, key=lambda c: (c["start_date"], c["id"]))
    best = []
    for index, first in enumerate(ordered):
        limit = date.fromisoformat(first["start_date"]) + timedelta(days=window_days)
        window = [c for c in ordered[index:] if date.fromisoformat(c["start_date"]) <= limit]
        if len(window) >= minimum and len(window) >= len(best):
            best = window
    return best


def _describe(course):
    return f"{course['antibiotic_name']} (started {course['start_date']})"


def _flag(code, severity, title, message, courses, evidence=None):
    return {
        "code": code,
        "severity": severity,              # "review" or "info"
        "title": title,
        "message": message,                # never contains drug names or dates
        "course_ids": [c["id"] for c in courses],
        "evidence": evidence or [_describe(c) for c in courses],
    }


def evaluate_patterns(courses, rules=None):
    """courses: dicts with id, antibiotic_name, start_date (YYYY-MM-DD), prescription."""
    rules = rules or load_rules()
    config = rules["rules"]
    flags = []

    rule = config["frequent_courses"]
    if rule["enabled"]:
        window = _largest_window(courses, rule["window_days"], rule["min_courses"])
        if window:
            flags.append(_flag(
                "frequent_courses", "review", "Frequent antibiotic courses",
                f"{len(window)} courses started within {rule['window_days']} days.", window,
            ))

    rule = config["prescription_gap"]
    if rule["enabled"]:
        for course in courses:
            prescription = course.get("prescription")
            if not prescription:
                continue
            gap = (date.fromisoformat(course["start_date"])
                   - date.fromisoformat(prescription["prescribed_on"])).days
            if gap > rule["max_gap_days"]:
                flags.append(_flag(
                    "prescription_gap", "review", "Gap after prescription date",
                    f"A course started {gap} days after its prescription date "
                    f"(threshold: more than {rule['max_gap_days']} days).",
                    [course],
                    [f"{_describe(course)}; prescribed {prescription['prescribed_on']}"],
                ))

    rule = config["watch_reserve"]
    if rule["enabled"]:
        selected = [c for c in courses
                    if aware_category(c["antibiotic_name"], rules) in rule["categories"]]
        window = _largest_window(selected, rule["window_days"], rule["min_courses"])
        if window:
            flags.append(_flag(
                "watch_reserve", "review", "Repeated Watch/Reserve antibiotics",
                f"{len(window)} Watch/Reserve courses started within {rule['window_days']} days.",
                window,
            ))

    if config["missing_prescription"]["enabled"]:
        missing = [c for c in courses if not c.get("prescription")]
        if missing:
            flags.append(_flag(
                "missing_prescription", "info", "No prescription recorded",
                f"{len(missing)} course(s) have no prescription recorded (information only).",
                missing,
            ))

    return flags
