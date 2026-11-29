"""Antifungal and steroid knowledge base for the Steroid Guard pages.

Everything here is deterministic. The AI only explains a result; it never
decides whether a product contains a steroid.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

KB_PATH = Path(__file__).resolve().parent.parent / "data" / "knowledge_base.json"

STEROID_INGREDIENTS = (
    "clobetasol", "betamethasone", "beclomethasone", "beclometasone", "mometasone",
)

# Short names people actually type, for brands whose knowledge-base name has a suffix.
EXTRA_ALIASES = {
    "IND_AF_01": ["quadriderm"],
    "IND_AF_02": ["panderm"],
    "IND_AF_03": ["fourderm"],
    "IND_AF_06": ["ketovate", "ketoderm"],
    "IND_AF_07": ["betnovate"],
    "IND_AF_20": ["grisovin"],
}

_GENERIC_WORDS = {
    "cream", "ointment", "tablets", "tablet", "capsules", "capsule",
    "dusting", "powder", "or",
}


@lru_cache(maxsize=1)
def get_kb():
    with open(KB_PATH, "r", encoding="utf-8") as handle:
        return json.load(handle)


def steroid_products():
    return [p for p in get_kb()["products"] if p.get("contains_steroid")]


def _tokens(part):
    words = re.findall(r"[a-z0-9]+", part.lower())
    return [w for w in words if w not in _GENERIC_WORDS and not re.fullmatch(r"\d+mg", w)]


@lru_cache(maxsize=1)
def _index():
    """One regex per brand name, so 'Candid B' and 'Candid-B' both match."""
    index = []
    for product in get_kb()["products"]:
        names = re.sub(r"[()]", "/", product["brand_name"]).split("/")
        token_sets = [t for t in (_tokens(n) for n in names) if t]
        token_sets += [[alias] for alias in EXTRA_ALIASES.get(product["id"], [])]
        seen = set()
        for tokens in token_sets:
            key = tuple(tokens)
            if key in seen:
                continue
            seen.add(key)
            pattern = (r"(?<![a-z0-9])" + r"[\s\-]*".join(re.escape(t) for t in tokens)
                       + r"(?![a-z0-9])")
            index.append((re.compile(pattern), product))
    return index


def scan_text(text):
    """Find known products and steroid ingredient names in free text."""
    text = (text or "").lower()
    hits = [(m.start(), m.end(), product)
            for rx, product in _index() for m in rx.finditer(text)]
    found = {}
    for start, end, product in hits:
        # 'Candid-B' must not also report plain 'Candid': drop matches inside a longer match.
        inside_longer = any(s <= start and end <= e and (e - s) > (end - start)
                            for s, e, _ in hits)
        if not inside_longer:
            found[product["id"]] = product
    ingredients = sorted(w for w in STEROID_INGREDIENTS
                         if re.search(r"(?<![a-z])" + w, text))
    products = list(found.values())
    return {
        "products": products,
        "steroid_ingredients": ingredients,
        "has_steroid": bool(ingredients) or any(p.get("contains_steroid") for p in products),
    }


def summarise(scan):
    """Plain-text version of a scan, handed to the AI as fact."""
    lines = []
    for p in scan["products"]:
        kind = "CONTAINS A STEROID" if p.get("contains_steroid") else "steroid-free"
        lines.append(f"- {p['brand_name']}: {kind}; active ingredients: "
                     f"{', '.join(p['active_ingredients'])}")
    if scan["steroid_ingredients"]:
        lines.append("- Steroid ingredient names mentioned: " + ", ".join(scan["steroid_ingredients"]))
    if not lines:
        lines.append("- No product in the knowledge base matched. Do not guess the contents "
                     "of an unrecognised product.")
    return "\n".join(lines)


def dose_guidance(age_group, palm_areas):
    """Fingertip-unit maths. Applies only to a steroid-free topical antifungal."""
    palms = max(1, min(10, int(palm_areas)))
    if age_group.startswith("Children"):
        low, high = palms * 0.25, palms * 0.35
        text = (f"About {low:.2f} to {high:.2f} g in total per application, "
                "using the child's own palm as the measuring unit.")
    else:
        ftu = palms * 0.5
        text = f"{ftu:g} fingertip units (about {ftu * 0.5:.2f} g) per application."
    return {
        "palms": palms,
        "text": text,
        "note": "This applies only to a steroid-free antifungal cream that a doctor or "
                "pharmacist has confirmed. Follow the product label for how often to apply.",
    }
