import pytest

pytest.importorskip("bs4")

from campusai.ingestion.uet_html import article_blocks, table_grid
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
      <a href="https://example.org/private.pdf">External</a>
      <a href="/wp-json/?rest_route=secret">API</a>
    </div>
    """
    assert links_from_html(raw, origin, False)[1] == [
        f"https://{PORTAL}/?p=123",
        f"https://{PORTAL}/attachment/notice/",
    ]
    assert official_url(HSA_OUTLOOK)
    assert not official_url("https://vnu.edu.vn/another-page")
