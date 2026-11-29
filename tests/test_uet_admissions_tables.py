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
