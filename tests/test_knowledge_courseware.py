from pathlib import Path

import pytest
from pptx import Presentation

from word_math_md.knowledge_courseware import (
    _pdf_filename,
    _safe_filename,
    convert_ppt_bytes_to_pdf,
    powerpoint_available,
    serialize_courseware,
    start_courseware_job,
)


def test_safe_filename_accepts_pptx():
    assert _safe_filename("第一章.pptx") == "第一章.pptx"


def test_safe_filename_rejects_pdf():
    with pytest.raises(ValueError, match="ppt"):
        _safe_filename("notes.pdf")


def test_start_job_rejects_non_ppt_before_upload():
    with pytest.raises(ValueError, match="ppt"):
        start_courseware_job("1.1", "notes.pdf", b"not-a-deck")


def test_pdf_filename_replaces_suffix():
    assert _pdf_filename("集合.pptx") == "集合.pdf"


def test_serialize_courseware_uses_pdf_preview():
    row = serialize_courseware(
        {
            "id": "00000000-0000-4000-8000-000000000001",
            "knowledge_code": "1.1",
            "title": "集合",
            "filename": "set.pdf",
            "storage_key": "knowledge-ppt/abc/file.pdf",
            "mime_type": "application/pdf",
            "byte_size": 1024,
            "sort_order": 0,
        }
    )
    assert row["knowledge_code"] == "1.1"
    assert row["filename"] == "set.pdf"
    assert row["mime_type"] == "application/pdf"
    assert "storage/v1/object/public" in row["public_url"]
    assert row["preview_url"] == "/api/exam-bank/knowledge-courseware/00000000-0000-4000-8000-000000000001/file"
    assert row["download_url"].endswith("?download=1")
    assert "view.officeapps.live.com" not in row["preview_url"]


@pytest.mark.skipif(not powerpoint_available(), reason="PowerPoint is required to convert PPT to PDF")
def test_convert_pptx_bytes_to_pdf(tmp_path: Path):
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[0])
    slide.shapes.title.text = "集合的概念"
    src = tmp_path / "probe.pptx"
    deck.save(src)
    pdf = convert_ppt_bytes_to_pdf(src.read_bytes(), ".pptx")
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 100
