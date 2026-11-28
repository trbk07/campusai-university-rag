from hashlib import sha256
import json

import pytest

pytest.importorskip("bs4")

from campusai.ingestion.uet_html import article_blocks, table_grid
from scripts.operations.build_uet_index import image_table_records, records
from scripts.operations.crawl_uet import HSA_OUTLOOK, PORTAL, links_from_html, official_url


def test_html_preserves_evidence_in_note_headings_and_aligned_table_rows():
    raw = b"""
    <h1>Admissions notice</h1><div class="content-inside">
      <nav><p>Menu</p></nav>
      <table>
        <tr><th>Group</th><th>Code</th><th>Score</th></tr>
        <tr><td rowspan="2">Computing</td><td>CN1</td><td>27.5</td></tr>
        <tr><td>CN2</td><td>26.5</td></tr>
      </table>
      <h4 id="notes">Notes</h4>
      <h5>Late applications are ineligible.</h5>
    </div>
    """
    table, heading, note = article_blocks(raw)
    grid = table_grid(table.rows)
    assert [cell.text for cell in grid[2]] == ["Computing", "CN2", "26.5"]
    assert grid[0][2].header
    assert table.headings == ("Admissions notice",)
    assert heading.section_id == "notes"
    assert note.text == "Late applications are ineligible."


def test_source_scope_allows_legacy_wp_article_and_specific_vnu_source():
    origin = f"https://{PORTAL}/page/"
    raw = b"""
    <div class="content-inside">
      <a href="/?p=123">Admissions archive</a>
      <a href="/attachment/notice/">File landing page</a>
      <img src="https://2679558515.e.cdneverest.net/uet.edu.vn/2020/10/cats-1.jpg">
      <a href="https://example.org/private.pdf">External</a>
      <a href="/wp-json/?rest_route=secret">API</a>
    </div>
    """
    assert set(links_from_html(raw, origin, False)[1]) == {
        f"https://{PORTAL}/?p=123",
        f"https://{PORTAL}/attachment/notice/",
        "https://uet.vnu.edu.vn/wp-content/uploads/2020/10/cats-1.jpg",
    }
    assert official_url(HSA_OUTLOOK)
    assert not official_url("https://vnu.edu.vn/another-page")


def test_mixed_year_table_keeps_year_and_method_headers_over_numeric_cells():
    raw = b"""
    <article><div class="article-body"><table>
      <tr><td rowspan="2">Major</td><td colspan="2">2021</td><td colspan="2">2020</td></tr>
      <tr><td>SAT</td><td>THPT</td><td>SAT</td><td>THPT</td></tr>
      <tr><td>CN1</td><td>1440</td><td>28.75</td><td>1360</td><td>28.1</td></tr>
    </table></div></article>
    """
    rows = table_grid(article_blocks(raw)[0].rows)
    assert [row[2].text for row in rows] == ["2021", "THPT", "28.75"]
    assert [row[4].text for row in rows] == ["2020", "THPT", "28.1"]


def test_manifest_projects_reviewed_year_and_rejects_wrong_season(tmp_path):
    raw = """<article><table>
      <tr><th rowspan="2">Code</th><th>Năm 2021</th><th>Năm 2020</th></tr>
      <tr><th>THPT</th><th>THPT</th></tr>
      <tr><td>CN1</td><td>28.75</td><td>28.1</td></tr>
    </table></article>""".encode()
    digest = sha256(raw).hexdigest()
    (tmp_path / digest).write_bytes(raw)
    source = {
        "url": f"https://{PORTAL}/example/",
        "year": 2021, "status": "official", "topic": "cutoff", "sha256": digest,
        "blocks": [{"index": 0, "header_row": 1, "column_indexes": [0, 1],
                    "season_columns": [1], "columns": ["Code", "THPT"]}],
    }
    row, = records([source], tmp_path)
    assert row["content"] == "Code: CN1 | THPT: 28.75"
    assert row["metadata"]["row_index"] == 2
    with pytest.raises(ValueError, match="Reviewed season changed"):
        records([{**source, "year": 2020}], tmp_path)


def test_image_table_records_preserve_conditions_and_verify_attachment(tmp_path):
    page = b"<article>Reviewed cutoff notice</article>"
    page_hash = sha256(page).hexdigest()
    (tmp_path / page_hash).write_bytes(page)
    image = b"official image snapshot"
    image_hash = sha256(image).hexdigest()
    attachment = tmp_path / "2020-cutoff-example.jpg"
    attachment.write_bytes(image)
    review = tmp_path / "review.json"
    review.write_text(json.dumps({
        "admission_year": 2020,
        "method": "THPT",
        "status": "official",
        "canonical_url": f"https://{PORTAL}/notice/",
        "page_sha256": page_hash,
        "tables": [{
            "source_url": f"https://{PORTAL}/example.jpg",
            "sha256": image_hash,
            "columns": ["admission_code", "cutoff", "min_english_exam_score"],
            "rows": [["CN8", "27", "4"]],
        }],
    }), encoding="utf-8")
    review_hash = sha256(review.read_bytes()).hexdigest()
    row, = image_table_records(review, tmp_path, tmp_path, review_hash)
    assert "Điểm thi tiếng Anh tối thiểu: 4" in row["content"]
    assert row["metadata"]["source_sha256"] == image_hash
    assert row["metadata"]["attachment_url"] == f"https://{PORTAL}/example.jpg"
    attachment.write_bytes(b"updated image")
    with pytest.raises(ValueError, match="Image hash mismatch"):
        image_table_records(review, tmp_path, tmp_path, review_hash)
