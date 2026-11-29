"""PDF reports with ReportLab."""
from datetime import datetime, timezone
from io import BytesIO
from xml.sax.saxutils import escape

from reportslab.lib import colors
from reportslab.lib.pagesizes import A4
from reportslab.lib.styles import getSampleStyleSheet
from reportslab.lib.units import mm
from reportslab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

DISCLAIMER = "SYNTHETIC DEMONSTRATION DATA - not a medical record. Not for clinical use."
NOT_SHARED = "Not shared by the patient."
TEAL = colors.HexColor("#0f766e")


def build_pdf(view, doctor):
    """view: dictionary from get_doctor_patient_view(). Returns PDF bytes."""
    styles = getSampleStyleSheet()
    small = styles["BodyText"].clone("small", fontSize=8, leading=10)
    story = []

    def para(text, style=None):
        # escape() stops user text being read as ReportLab markup.
        return Paragraph(escape(str(text if text not in (None, "") else "-")),
                         style or styles["BodyText"])

    def heading(text):
        story.extend([Spacer(1, 5 * mm), Paragraph(text, styles["Heading2"])])

    def table(header, rows, widths):
        data = [[para(cell, small) for cell in row] for row in [header] + rows]
        grid = Table(data, colWidths=[w * mm for w in widths], repeatRows=1)
        grid.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#ccfbf1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story.append(grid)

    def section(title, items, render):
        heading(title)
        if items is None:
            story.append(para(NOT_SHARED))
        elif not items:
            story.append(para("No records."))
        else:
            render(items)

    patient = view["patient"]
    story.append(Paragraph("AMR Bridge - Patient Report", styles["Title"]))
    story.append(para(DISCLAIMER))
    story.append(para(f"Patient: {patient['name']} ({patient['id']})"))
    story.append(para(f"Prepared for: {doctor['name']} ({doctor['id']})"))
    story.append(para("Generated: " + datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")))

    section("Antibiotic history", view["courses"], lambda courses: table(
        ["Antibiotic", "AWaRe", "Start", "End", "Prescribed on", "Source"],
        [[c["antibiotic_name"], c["aware_category"], c["start_date"], c["end_date"],
          c["prescription"]["prescribed_on"] if c["prescription"] else "Not recorded",
          c["source"]] for c in courses],
        [42, 22, 24, 24, 28, 30]))

    def render_notes(notes):
        for note in notes:
            story.append(para(f"{note['note_date']}: {note['note_text']}"))

    section("Patient notes", view["notes"], render_notes)

    def render_reports(reports):
        for report in reports:
            story.append(para(
                f"Sample {report['sample_id']} ({report['specimen_type']}), collected "
                f"{report['collected_on']}, reported {report['reported_on']}. "
                f"Source: {report['source']}"))
            if report["lab_notes"]:
                story.append(para("Laboratory notes: " + report["lab_notes"]))
            if report["results"]:
                table(["Organism", "Antibiotic", "Result", "MIC", "Source"],
                      [[r["organism"], r["antibiotic_name"], r["interpretation"],
                        r["mic_value"], r["source"]] for r in report["results"]],
                      [48, 48, 18, 24, 32])
            story.append(Spacer(1, 3 * mm))

    section("Laboratory reports", view["lab_reports"], render_reports)

    patterns = view["patterns"]

    def render_flags(flags):
        for flag in flags:
            story.append(para(f"[{flag['severity'].upper()}] {flag['title']}: {flag['message']}"))
            for line in flag["evidence"]:
                story.append(para("    " + line, small))
        story.append(para(patterns["note"], small))

    section("Pattern analysis", None if patterns is None else patterns["flags"], render_flags)

    matches = view["exposure_matches"]
    heading("Exposure and laboratory result matches")
    if matches is None:
        story.append(para("Needs history, laboratory reports and pattern analysis consent."))
    else:
        if not matches["matches"]:
            story.append(para("No matches."))
        for m in matches["matches"]:
            dates = ", ".join(f"{e['start_date']} ({e['timing']})" for e in m["exposures"])
            story.append(para(
                f"{m['antibiotic_name']}: {m['organism']} reported {m['interpretation']} "
                f"(sample {m['sample_id']}, {m['collected_on']}). Recorded courses: {dates}"))
        story.append(para(matches["disclaimer"], small))

    section("Your clinical notes", view["clinical_notes"], lambda notes: [
        story.append(para(f"{n['created_at']}: {n['note_text']}")) for n in notes])

    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(TEAL)
        canvas.drawString(18 * mm, 10 * mm, DISCLAIMER)
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {document.page}")
        canvas.restoreState()

    buffer = BytesIO()
    SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
        title=f"AMR Bridge report {patient['id']}",
    ).build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


def generate_patient_pdf(patient_id, doctor_id):
    """Consent-filtered PDF bytes. Raises PermissionError if nothing is shared."""
    # Imported here so build_pdf() can be used and tested without a database.
    from extensions import db
    from models import Doctor
    from services.database import doctor_dict, get_doctor_patient_view
    from services.permissions import log_event

    doctor = db.session.get(Doctor, doctor_id)
    view = get_doctor_patient_view(patient_id, doctor_id) if doctor else None
    if view is None:
        raise PermissionError("No active consent.")
    pdf = build_pdf(view, doctor_dict(doctor))
    log_event("doctor", doctor_id, "download_report", patient_id=patient_id,
              details=",".join(view["granted_categories"])[:255])
    db.session.commit()
    return pdf
