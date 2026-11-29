"""Exercise PDF table provenance and condition retention without model calls."""

from copy import deepcopy
from hashlib import sha256
from types import SimpleNamespace

import pytest

from scripts.operations import build_uet_index as builder


def test_method_rows_keep_conditions_and_fail_closed_on_source_changes(tmp_path, monkeypatch):
    source_bytes = b"immutable reviewed PDF fixture"
    (tmp_path / "notice.pdf").write_bytes(source_bytes)
    table = [["Certificate", "Score"], ["IELTS 6.0", "8.5"]]
    text = "Conditions: Four skills; valid two years; no online tests. Next section"
    page = SimpleNamespace(extract_tables=lambda: [table], extract_text=lambda: text)

    class PDF:
        pages = [page]

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

    monkeypatch.setattr(builder.pdfplumber, "open", lambda _: PDF())
    source = {
        "file": "notice.pdf", "sha256": sha256(source_bytes).hexdigest(),
        "url": "https://tuyensinh.uet.vnu.edu.vn/notice.pdf", "year": 2026,
        "programme_pages": [], "programme_count": 0, "total_places": 0, "methods": [],
        "method_tables": [{
            "page": 1, "headers": [["Certificate", "Score"]], "row_count": 1,
            "columns": ["Certificate", "Converted score (10-point scale)"],
            "label": "Conversion", "context_ranges": [["Conditions:", "Next section"]],
        }],
    }
    row, = builder.admissions_records(source, tmp_path)
    assert "Converted score (10-point scale): 8.5" in row["content"]
    assert "Four skills; valid two years; no online tests." in row["content"]
    assert row["page"] == 1 and row["metadata"]["source_sha256"] == source["sha256"]

    changed = deepcopy(source)
    changed["method_tables"][0]["row_count"] = 2
    with pytest.raises(ValueError, match="row count changed"):
        builder.admissions_records(changed, tmp_path)
    table[0][1] = "Wrong scale"
    with pytest.raises(ValueError, match="header changed"):
        builder.admissions_records(source, tmp_path)
    table[0][1] = "Score"
    table[1][1] = None
    with pytest.raises(ValueError, match="Incomplete method row"):
        builder.admissions_records(source, tmp_path)
    (tmp_path / "notice.pdf").write_bytes(b"replaced PDF")
    with pytest.raises(ValueError, match="provenance mismatch"):
        builder.admissions_records(source, tmp_path)


def test_pdf_sections_keep_page_boundaries_and_complete_end_conditions():
    text = "Earlier. Scholarship: may be considered; details will follow."
    selection = {"start": "Scholarship:", "end_of_page": "details will follow."}
    assert builder.reviewed_excerpt(text, selection, 12) == (
        "Scholarship: may be considered; details will follow.")
    with pytest.raises(ValueError, match="page ending changed"):
        builder.reviewed_excerpt(text + " Unexpected continuation", selection, 12)
    with pytest.raises(ValueError, match="start changed"):
        builder.reviewed_excerpt(text + " Scholarship:", selection, 12)
    with pytest.raises(ValueError, match="end changed"):
        builder.reviewed_excerpt(text, {"start": "Scholarship:", "end": "Absent section"}, 12)


def test_supersession_checks_embedded_pdf_and_rejects_active_previous_version(tmp_path):
    old_pdf, new_pdf = b"old reviewed PDF", b"amended reviewed PDF"
    previous = {"file": "old.pdf", "url": "https://uet.vnu.edu.vn/old.pdf",
                "sha256": sha256(old_pdf).hexdigest()}
    replacement = {"file": "new.pdf", "url": "https://uet.vnu.edu.vn/new.pdf",
                   "sha256": sha256(new_pdf).hexdigest()}
    (tmp_path / "old.pdf").write_bytes(old_pdf)
    (tmp_path / "new.pdf").write_bytes(new_pdf)
    raw = ('<article><p>Programme codes amended</p><object data="'
           + replacement["url"] + '"></object></article>').encode()
    digest = sha256(raw).hexdigest()
    (tmp_path / digest).write_bytes(raw)
    review = {"announcement": {"url": "https://uet.vnu.edu.vn/amendment/", "sha256": digest,
                               "blocks": [{"index": 0, "expected_text": "Programme codes amended"}]},
              "previous": previous, "replacement": replacement}
    manifest = {"supersessions": [review], "reviewed_admissions_pdfs": [replacement]}
    builder.verify_supersessions(manifest, tmp_path, tmp_path)
    manifest["reviewed_tuition_tables"] = [previous]
    with pytest.raises(ValueError, match="Superseded PDF remains active"):
        builder.verify_supersessions(manifest, tmp_path, tmp_path)
    manifest.pop("reviewed_tuition_tables")
    replacement["url"] = "https://uet.vnu.edu.vn/unlinked.pdf"
    with pytest.raises(ValueError, match="not linked"):
        builder.verify_supersessions(manifest, tmp_path, tmp_path)


def test_html_rows_retain_reviewed_policy_context_and_its_coordinates(tmp_path):
    raw = (b"<article><p>Listed programmes; awards subject to review.</p>"
           b"<table><tr><th>Code</th></tr><tr><td>CN1</td></tr></table></article>")
    digest = sha256(raw).hexdigest()
    (tmp_path / digest).write_bytes(raw)
    source = {"url": "https://uet.vnu.edu.vn/scholarships/", "year": 2026,
              "status": "official", "topic": "scholarships", "sha256": digest,
              "blocks": [{"index": 1, "columns": ["Code"], "context_blocks": [
                  {"index": 0, "expected_text": "Listed programmes; awards subject to review."}]}]}
    row, = builder.records([source], tmp_path)
    assert row["content"] == "Code: CN1 | Listed programmes; awards subject to review."
    assert row["metadata"]["block_index"] == 1
    assert row["metadata"]["context_block_indexes"] == [0]
    source["blocks"][0]["context_blocks"][0]["expected_text"] = "Guaranteed award."
    with pytest.raises(ValueError, match="context changed"):
        builder.records([source], tmp_path)


def test_cross_page_conditions_and_programme_footnotes_keep_their_physical_pages(tmp_path, monkeypatch):
    raw = b"reviewed multi-page PDF fixture"
    (tmp_path / "notice.pdf").write_bytes(raw)
    headers = ["TT", "Mã xét tuyển", "Tên ngành xét tuyển", "Mã ngành1",
               "Tên nhóm ngành2", "Số lượng tuyển sinh", "Phương thức tuyển sinh"]
    pages = [
        SimpleNamespace(extract_tables=lambda: [[headers, ["1.", "CN1", "Programme*", "123", "Group", "1", "Methods"]]],
                        extract_text=lambda: "Awards: eligibility and amount. Next section"),
        SimpleNamespace(extract_text=lambda: "Note: same subject counted once. Stop"),
    ]

    class PDF:
        def __enter__(self):
            return SimpleNamespace(pages=pages)

        def __exit__(self, *_):
            pass

    monkeypatch.setattr(builder.pdfplumber, "open", lambda _: PDF())
    continuation = {"page": 2, "start": "Note:", "end": "Stop"}
    source = {"file": "notice.pdf", "sha256": sha256(raw).hexdigest(),
              "url": "https://uet.vnu.edu.vn/notice.pdf", "year": 2026,
              "programme_pages": [1], "programme_count": 1, "total_places": 1, "methods": [],
              "programme_footnotes": [{"marker": "*", **continuation}],
              "sections": [{"page": 1, "topic": "methods", "start": "Awards:", "end": "Next section",
                            "continuations": [continuation]}]}
    programme, awards = builder.admissions_records(source, tmp_path)
    for record in (programme, awards):
        assert [fragment["page"] for fragment in record["fragments"]] == [1, 2]
        assert record["fragments"][1]["content"] == "Note: same subject counted once."
        assert record["content"].endswith("\n\nNote: same subject counted once.")
        assert record["page"] == 1
    source["sections"][0]["continuations"][0]["end"] = "Missing boundary"
    with pytest.raises(ValueError, match="section end changed on page 2"):
        builder.admissions_records(source, tmp_path)


def test_document_metadata_cannot_replace_scope_or_attach_to_another_url():
    item = {"metadata": {"source_sha256": "source", "canonical_url": "https://uet.vnu.edu.vn/source.pdf",
                         "admission_year": 2026, "topic": "methods", "status": "official"}}
    source = {"canonical_url": "https://uet.vnu.edu.vn/source.pdf", "title": "Source notice",
              "published_at": None, "retrieved_at": "2026-11-28T00:00:00Z", "publication_status": "not_verified",
              "authority": "VNU-UET", "document_type": "pdf", "page_count": 12,
              "admission_year": 2099, "status": "provisional"}
    builder.apply_source_metadata([item], {"source": source})
    assert item["metadata"]["admission_year"] == 2026 and item["metadata"]["status"] == "official"
    assert item["metadata"]["published_at"] is None
    assert item["metadata"]["source_title"] == "Source notice"
    source["canonical_url"] = "https://uet.vnu.edu.vn/other.pdf"
    with pytest.raises(ValueError, match="metadata URL"):
        builder.apply_source_metadata([item], {"source": source})
