"""Resume file validation, text extraction and suggestion rules."""

import pytest

from app.core.errors import ValidationFailedError
from app.modules.resumes.file_validation import (
    ResumeFileKind,
    clean_filename,
    validate_resume_file,
)
from app.modules.resumes.suggestions import suggest_profile_fields
from app.modules.resumes.text_extraction import extract_text
from tests.resume_fixtures import build_docx, build_pdf, build_zip_bomb_docx

MAX_BYTES = 5 * 1024 * 1024


def _rejection(filename: str, content: bytes) -> str:
    with pytest.raises(ValidationFailedError) as caught:
        validate_resume_file(filename, content, max_bytes=MAX_BYTES)
    return caught.value.message


def test_real_pdf_and_docx_are_accepted_with_canonical_content_types() -> None:
    pdf = validate_resume_file("CV.PDF", build_pdf(), max_bytes=MAX_BYTES)
    docx = validate_resume_file("cv.docx", build_docx(), max_bytes=MAX_BYTES)

    assert pdf.kind is ResumeFileKind.PDF
    assert pdf.content_type == "application/pdf"
    assert docx.kind is ResumeFileKind.DOCX
    assert docx.content_type.endswith("wordprocessingml.document")


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        ("resume.pdf", build_docx()),  # DOCX renamed to .pdf
        ("resume.docx", build_pdf()),  # PDF renamed to .docx
        ("resume.pdf", b"MZ\x90\x00 this is an executable"),
        ("resume.pdf", b"<html><script>alert(1)</script></html>"),
        ("resume.docx", b"PK\x03\x04 not really a zip"),
    ],
)
def test_spoofed_files_are_rejected(filename: str, content: bytes) -> None:
    assert "not a real" in _rejection(filename, content)


@pytest.mark.parametrize("filename", ["resume.txt", "resume.exe", "resume.pdf.exe", "resume"])
def test_other_extensions_are_rejected(filename: str) -> None:
    assert "PDF (.pdf) or Word (.docx)" in _rejection(filename, build_pdf())


def test_empty_and_oversized_files_are_rejected() -> None:
    assert "empty" in _rejection("resume.pdf", b"")
    assert "larger than 5 MB" in _rejection("resume.pdf", b"%PDF-" + b"0" * MAX_BYTES)


def test_docx_zip_bomb_is_rejected_without_decompressing() -> None:
    assert "unsafe size" in _rejection("resume.docx", build_zip_bomb_docx())


def test_filenames_are_cleaned_of_paths_and_control_characters() -> None:
    assert clean_filename("../../etc/passwd.pdf") == "passwd.pdf"
    assert clean_filename("C:\\Users\\me\\My CV.docx") == "My CV.docx"
    assert clean_filename("cv\r\n\x00.pdf") == "cv.pdf"
    long_name = clean_filename("a" * 400 + ".pdf")
    assert len(long_name) <= 150
    assert long_name.endswith(".pdf")


def test_text_is_extracted_from_pdf_and_docx() -> None:
    for kind, content in ((ResumeFileKind.PDF, build_pdf()), (ResumeFileKind.DOCX, build_docx())):
        extracted = extract_text(kind, content)
        assert extracted.error is None
        assert "Senior Software Engineer" in extracted.text


def test_a_pdf_without_text_is_reported_not_guessed() -> None:
    extracted = extract_text(ResumeFileKind.PDF, build_pdf(lines=[]))

    assert extracted.error is not None
    assert "scanned image" in extracted.error


def test_a_damaged_pdf_gives_an_error_instead_of_raising() -> None:
    extracted = extract_text(ResumeFileKind.PDF, b"%PDF-1.4\n garbage")

    assert extracted.error is not None


def test_suggestions_find_contact_links_and_known_skills() -> None:
    suggestions = suggest_profile_fields(
        "\n".join(
            [
                "Phone: +91 98765 43210 | ada@example.com",
                "linkedin.com/in/ada-lovelace | https://github.com/ada | www.ada.dev",
                "Skills: Python, FastAPI, Node.js, C++, react",
            ]
        )
    )

    assert suggestions.phone == "+91 98765 43210"
    assert suggestions.linkedin_url == "https://linkedin.com/in/ada-lovelace"
    assert suggestions.github_url == "https://github.com/ada"
    assert suggestions.portfolio_url == "https://www.ada.dev"
    assert {"Python", "FastAPI", "Node.js", "C++", "React"} <= set(suggestions.skills)


def test_suggestions_avoid_common_false_positives() -> None:
    suggestions = suggest_profile_fields(
        "Worked 2019 - 2023 at Acme. Let's go to the R&D lab, e.g. Node.js talks. "
        "Email me at someone@gmail.com. See linkedin.com/in/ for details."
    )

    assert suggestions.phone is None
    assert suggestions.portfolio_url is None
    assert suggestions.linkedin_url is None
    assert "Golang" not in suggestions.skills
