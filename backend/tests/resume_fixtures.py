"""Builds real resume files in memory for tests: no binary fixtures in the repo."""

import io
import zipfile

from docx import Document

SAMPLE_RESUME_LINES = [
    "Ada Lovelace",
    "Senior Software Engineer",
    "Phone: +91 98765 43210 | ada@example.com",
    "linkedin.com/in/ada-lovelace | https://github.com/ada | https://ada.dev",
    "Skills: Python, FastAPI, React, TypeScript, MongoDB, Docker, AWS",
    "Experience: Analytical Engines Ltd, 2019 - 2023, built data pipelines with Kafka.",
]


def _escape_pdf_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_pdf(lines: list[str] | None = None) -> bytes:
    """A minimal, valid one-page PDF with a real text layer."""
    lines = SAMPLE_RESUME_LINES if lines is None else lines
    text_ops = "".join(f"({_escape_pdf_text(line)}) Tj T* " for line in lines)
    stream = f"BT /F1 11 Tf 14 TL 50 780 Td {text_ops}ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
    ]
    output = io.BytesIO()
    output.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(output.tell())
        output.write(b"%d 0 obj\n" % number + body + b"\nendobj\n")
    xref_position = output.tell()
    output.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for offset in offsets:
        output.write(b"%010d 00000 n \n" % offset)
    output.write(
        b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
        % (len(objects) + 1, xref_position)
    )
    return output.getvalue()


def build_docx(lines: list[str] | None = None) -> bytes:
    document = Document()
    for line in SAMPLE_RESUME_LINES if lines is None else lines:
        document.add_paragraph(line)
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def build_zip_bomb_docx() -> bytes:
    """Looks like a DOCX but one entry expands enormously."""
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<w:document/>")
        archive.writestr("word/media/padding.bin", b"\0" * (60 * 1024 * 1024))
    return output.getvalue()
