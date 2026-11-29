"""Steroid and antifungal guard. Patients check a product; doctors plan a steroid taper."""
from flask import Blueprint, flash, g, render_template, request

from extensions import db
from services import ai, knowledge
from services.permissions import log_event, role_required

bp = Blueprint("guard", __name__, url_prefix="/guard")

MAX_IMAGE_BYTES = 2 * 1024 * 1024
SIGNS = [
    "Moon face or facial puffiness",
    "Rapid weight gain",
    "Skin thinning or stretch marks",
    "Rebound fiery redness",
    "Excess hair growth",
]


def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@bp.route("/patient", methods=["GET", "POST"])
@role_required("patient")
def patient_tool():
    kb = knowledge.get_kb()
    age_groups = list(kb["age_guidelines"])
    values = {"age_group": age_groups[1] if len(age_groups) > 1 else age_groups[0],
              "palm_areas": 2, "question": ""}
    result = None
    if request.method == "POST":
        values = {
            "age_group": request.form.get("age_group", ""),
            "palm_areas": _int(request.form.get("palm_areas"), 2),
            "question": (request.form.get("question") or "").strip(),
        }
        result = _check_product(kb, values)
    return render_template("guard/patient.html", age_groups=age_groups, values=values, result=result)


def _check_product(kb, values):
    if values["age_group"] not in kb["age_guidelines"]:
        flash("Choose an age group.", "error")
        return None
    if not 1 <= values["palm_areas"] <= 10:
        flash("Affected area must be between 1 and 10 palm areas.", "error")
        return None
    if len(values["question"]) > 1000:
        flash("Keep the question under 1000 characters.", "error")
        return None

    image = None
    upload = request.files.get("image")
    if upload and upload.filename:
        raw = upload.read(MAX_IMAGE_BYTES + 1)
        if len(raw) > MAX_IMAGE_BYTES:
            flash("The photo is larger than 2 MB.", "error")
            return None
        try:
            image = ai.load_image(raw)
        except ValueError as error:
            flash(str(error), "error")
            return None
    if not values["question"] and image is None:
        flash("Describe your symptoms, name a product, or upload a photo.", "error")
        return None

    notices = []
    scan_text = values["question"]
    if image is not None:
        try:
            scan_text += " " + ai.read_package(image)
        except ai.AIUnavailable:
            notices.append("The photo could not be read automatically. Type the product name to check it.")
    scan = knowledge.scan_text(scan_text)

    question = values["question"] or "Explain the product in the photo for my age group."
    answer = None
    try:
        answer = ai.guidance(question, values["age_group"], values["palm_areas"],
                             knowledge.summarise(scan), image)
    except ai.AIUnavailable as error:
        notices.append(str(error))

    # The question text is not stored. Only whether a steroid was found.
    log_event("patient", g.user["id"], "steroid_check", patient_id=g.user["id"],
              details="steroid found" if scan["has_steroid"] else "no steroid found")
    db.session.commit()

    return {
        "scan": scan,
        "dose": knowledge.dose_guidance(values["age_group"], values["palm_areas"]),
        "age": kb["age_guidelines"][values["age_group"]],
        "answer": answer,
        "notices": notices,
        "disclaimer": ai.DISCLAIMER,
    }


@bp.route("/doctor", methods=["GET", "POST"])
@role_required("doctor")
def doctor_tool():
    products = knowledge.steroid_products()
    values = {"product": "", "weeks": 6, "signs": []}
    result = None
    if request.method == "POST":
        values = {
            "product": request.form.get("product", ""),
            "weeks": _int(request.form.get("weeks")),
            "signs": request.form.getlist("signs"),
        }
        result = _plan_taper(products, values)
    return render_template("guard/doctor.html", products=products, sign_options=SIGNS,
                           values=values, result=result)


def _plan_taper(products, values):
    product = next((p for p in products if p["id"] == values["product"]), None)
    if product is None:
        flash("Choose the steroid cream the patient used.", "error")
        return None
    if not 1 <= values["weeks"] <= 52:
        flash("Duration must be between 1 and 52 weeks.", "error")
        return None
    if any(s not in SIGNS for s in values["signs"]):
        flash("One of the selected side effects is not valid.", "error")
        return None

    notice = None
    note = None
    try:
        note = ai.doctor_note(product, values["weeks"], values["signs"])
    except ai.AIUnavailable as error:
        notice = str(error)

    log_event("doctor", g.user["id"], "taper_plan", patient_id=None, details=product["id"])
    db.session.commit()

    return {
        "product": product,
        "weeks": values["weeks"],
        "signs": values["signs"],
        "do_not_stop_abruptly": values["weeks"] > 3,
        "note": note,
        "notice": notice,
        "disclaimer": ai.DISCLAIMER,
    }
