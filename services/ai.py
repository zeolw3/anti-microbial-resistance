"""Gemini wrapper for the Steroid Guard pages. The AI explains; the knowledge base decides."""
import io
import json
import logging
import os
from functools import lru_cache

from services import knowledge

log = logging.getLogger(__name__)

DISCLAIMER = ("Educational AI Copilot - verify oral prescriptions and steroid tapering "
              "with a licensed dermatologist.")


class AIUnavailable(Exception):
    """The AI could not answer. The caller shows the knowledge-base results anyway."""


@lru_cache(maxsize=1)
def _client():
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise AIUnavailable("The AI explanation is switched off because GEMINI_API_KEY is not set.")
    try:
        from google import genai
        from google.genai import types
    except ImportError as error:
        raise AIUnavailable("The AI library is not installed (add google-genai to requirements.txt).") from error
    return genai.Client(api_key=key, http_options=types.HttpOptions(timeout=30000)), types


def _models():
    primary = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
    fallback = os.environ.get("GEMINI_FALLBACK_MODEL", "gemini-3.6-flash")
    return [primary] + ([fallback] if fallback and fallback != primary else [])


def _generate(contents, *, system=None, temperature=0.2, json_mode=False):
    client, types = _client()
    config = types.GenerateContentConfig(
        system_instruction=system,
        temperature=temperature,
        response_mime_type="application/json" if json_mode else None,
    )
    for model in _models():
        try:
            response = client.models.generate_content(model=model, contents=contents, config=config)
            if response.text:
                return response.text.strip()
        except Exception as error:  # network, quota, unknown model name
            log.warning("Gemini call failed on %s: %s", model, error)
    raise AIUnavailable("The AI explanation is not available right now. The checks above still apply.")


@lru_cache(maxsize=1)
def _system_prompt():
    kb = json.dumps(knowledge.get_kb(), separators=(",", ":"))
    return f"""You are MycoSafe AI, a dermatology and pharmacology education assistant built for India.
Use ONLY the knowledge base below, plus standard medical safety.

KNOWLEDGE BASE:
{kb}

RULES:
1. The app has already checked the product against the knowledge base. Treat the APP CHECK section of the message as fact and never contradict it. If it lists a steroid, start with a RED ALERT: steroids give short relief but let fungal infections spread deeper and become harder to treat, thin the skin, and with heavy use can cause Cushing's syndrome (moon face, rapid weight gain).
2. Tailor dose rules, meal timing and food advice strictly to the patient's age group.
3. If symptoms are described, say which condition they most likely fit and whether it is fungal or a non-fungal mimic (for example night-time itch between the fingers points to scabies, not fungus). Outline steroid-free treatment classes and say to continue topical treatment for 14 days after the skin looks clear.
4. Give no numeric oral doses or durations that are not in the knowledge base. Do not diagnose. Tell the person to see a doctor for infants, pregnancy, rashes on the face or groin, or no improvement in 2 weeks.
5. Reply in plain text only: no markdown, no asterisks, no # headings. Use short paragraphs and lines that start with "- " for lists.
6. Do not add a disclaimer. The app adds it."""


def load_image(raw):
    """Validate an uploaded photo and shrink it. Raises ValueError for anything else."""
    from PIL import Image
    try:
        Image.open(io.BytesIO(raw)).verify()
        image = Image.open(io.BytesIO(raw))
        if image.format not in ("JPEG", "PNG"):
            raise ValueError
        image = image.convert("RGB")
        image.thumbnail((1280, 1280))
        return image
    except Exception as error:
        raise ValueError("Upload a JPG or PNG photo.") from error


def read_package(image):
    """Read brand and ingredient names off a photo. Returns plain text for scan_text()."""
    raw = _generate(
        ["Read the medicine packaging in this photo. Return JSON with two lists: "
         "brand_names and active_ingredients. Include only text you can actually read. "
         "Use empty lists if it is unreadable.", image],
        temperature=0, json_mode=True,
    )
    try:
        data = json.loads(raw)
    except ValueError:
        return ""
    if not isinstance(data, dict):
        return ""
    words = []
    for key in ("brand_names", "active_ingredients"):
        items = data.get(key)
        if isinstance(items, list):
            words += [str(item) for item in items]
    return " ".join(words)[:500]


def guidance(question, age_group, palm_areas, check_summary, image=None):
    header = (f"[Patient age group: {age_group} | Affected area: {palm_areas} palm areas]\n"
              f"APP CHECK:\n{check_summary}\n"
              f"User question: {question}")
    contents = [header] + ([image] if image is not None else [])
    return _generate(contents, system=_system_prompt())


def doctor_note(product, weeks, signs):
    prompt = (
        "Write a structured clinical management note for a dermatologist. "
        f"The patient used {product['brand_name']} ({', '.join(product['active_ingredients'])}) "
        f"for {weeks} weeks without supervision. Observed: {', '.join(signs) or 'none recorded'}. "
        "Cover: (1) how to taper the topical steroid safely to avoid a rebound flare, "
        "(2) a steroid-free antifungal plan using only the knowledge base, "
        "(3) what to monitor, such as blood sugar, blood pressure and signs of adrenal suppression, "
        "(4) sodium and sugar advice. Mark every decision that belongs to the doctor as "
        "'Clinician to decide'."
    )
    return _generate(prompt, system=_system_prompt())
