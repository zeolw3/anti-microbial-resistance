from io import BytesIO

import pytest

from services.pdf_report import NOT_SHARED, build_pdf

DOCTOR = {"id": "DR001", "name": "Dr. Rao"}


def view(**changes):
    base = {"patient": {"id": "P001", "name": "Asha"}, "courses": None, "notes": None,
            "lab_reports": None, "patterns": None, "exposure_matches": None,
            "clinical_notes": []}
    base.update(changes)
    return base


def text_of(pdf):
    pypdf = pytest.importorskip("pypdf")
    return " ".join(page.extract_text() for page in pypdf.PdfReader(BytesIO(pdf)).pages)


def test_unshared_sections_are_marked():
    text = text_of(build_pdf(view(), DOCTOR))
    assert text.count(NOT_SHARED) == 4
    assert "SYNTHETIC" in text


def test_user_text_is_not_treated_as_markup():
    notes = [{"note_date": "2026-01-01", "note_text": "a < b & <b>unclosed"}]
    assert "<b>unclosed" in text_of(build_pdf(view(notes=notes), DOCTOR))
