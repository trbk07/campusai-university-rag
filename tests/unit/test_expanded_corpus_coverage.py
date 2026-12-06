import json
from hashlib import sha256
from pathlib import Path
import re

import pytest
import yaml

from campusai.rag.uet_answer import answer_uet
from campusai.rag.uet_evidence import collect_uet_evidence
from campusai.retrieval.bm25_index import BM25Index
from scripts.operations.uet_lite import load_lite_index

ROOT = Path(__file__).resolve().parents[2]
FROZEN_DIR = ROOT / "data" / "uet" / "index-release-reviewed-final-20261129"
EXPANDED_DIR = ROOT / "data" / "uet" / "index-expanded-20261205"
EXPANDED_CFG = ROOT / "configs" / "uet_expanded_bm25.yaml"
ADMISSIONS_JS = ROOT / "src" / "campusai" / "ui" / "scripts" / "admissions.js"


def _load_expanded():
    if not (EXPANDED_DIR / "bm25.json").exists() or not EXPANDED_CFG.exists():
        pytest.skip("Expanded index not built")
    return load_lite_index(EXPANDED_DIR, config=EXPANDED_CFG)


def test_expanded_manifest_and_source_provenance():
    bm25, manifest = _load_expanded()
    assert manifest["frozen_item_count"] == 242
    assert manifest["added_item_count"] == 13
    assert len(bm25.items) == 255

    js_text = ADMISSIONS_JS.read_text(encoding="utf-8")
    m = re.search(r"const ALLOWED_UET_HOSTS = new Set\(\[(.*?)\]\);", js_text, re.S)
    assert m is not None
    allowed_hosts = set(re.findall(r'"([^"]+)"', m.group(1)))

    from urllib.parse import urlparse
    for item in bm25.items:
        meta = item["metadata"]
        url = meta["canonical_url"]
        assert url.startswith("https://")
        assert urlparse(url).hostname in allowed_hosts, f"Host not in ALLOWED_UET_HOSTS: {url}"
        assert meta["status"] in {"official", "provisional"}


def test_before_vs_after_retrieval_recall_and_coverage(tmp_path):
    expanded_bm25, _ = _load_expanded()
    if (FROZEN_DIR / "bm25.json").exists() and (FROZEN_DIR / "sources.json").exists():
        frozen_bm25, _ = load_lite_index(FROZEN_DIR)
    else:
        import zipfile
        with zipfile.ZipFile(ROOT / "releases" / "uet" / "reviewed-index-20261129.zip") as zf:
            zf.extractall(tmp_path)
        frozen_bm25, _ = load_lite_index(tmp_path)

    # 8 new-knowledge queries + 4 core admissions queries = 12 total
    eval_cases = [
        ("Điều kiện và mức học bổng KKHT UET 2026 là gì?", "1931/QĐ-ĐHCN"),
        ("Nguồn học bổng khuyến khích học tập UET chiếm bao nhiêu phần trăm học phí?", "8%"),
        ("Ngoài học bổng KKHT, UET có học bổng doanh nghiệp ngoài ngân sách không?", "30 loại"),
        ("Điểm rèn luyện UET tính thang bao nhiêu và mức Xuất sắc từ mấy điểm?", "90–100"),
        ("Chính sách miễn 100% và giảm 70% học phí tại UET áp dụng cho ai?", "Miễn 100%"),
        ("Học phí Hệ Chuẩn và Hệ CLC TT23 tại UET thu theo tín chỉ hay niên chế?", "TT23"),
        ("Ký túc xá ĐHQGHN cho sinh viên UET ở Hòa Lạc và Mỹ Đình đăng ký ở đâu?", "dangkynoitru.css.vnu.edu.vn"),
        ("Liên hệ Phòng Công tác Sinh viên CTSV UET ở đâu, số điện thoại và email gì?", "ctsv_dhcn@vnu.edu.vn"),
        ("Quy định chuyển ngành và học song bằng hai chương trình tại UET theo quy chế nào?", "3626/QĐ-ĐHQGHN"),
        ("Cổng việc làm thực tập cho sinh viên UET là trang nào?", "vieclam.uet.vnu.edu.vn"),
        ("Điểm chuẩn ngành CN1 năm 2025 là bao nhiêu?", "CN1"),
        ("Mã trường tuyển sinh UET là gì?", "QHI"),
    ]

    def recall_at_5(bm25_idx):
        hits = 0
        for q, expected_token in eval_cases:
            scope = collect_uet_evidence(q, bm25_idx, None, selected_year=None)
            top5 = scope.get("evidence", [])[:5]
            if any(expected_token.lower() in r["content"].lower() for r in top5):
                hits += 1
        return hits

    before_hits = recall_at_5(frozen_bm25)
    after_hits = recall_at_5(expanded_bm25)
    assert before_hits < after_hits
    assert after_hits == len(eval_cases), f"Expected 12/12 Recall@5, got {after_hits}/12"

    # Also verify core direct lookup has 0 regression on expanded index
    r_qhi = answer_uet("Mã trường UET là gì?", expanded_bm25, None, None)
    assert r_qhi["status"] == "answered"
    assert "QHI" in r_qhi["answer"]

    # Verify E2E degraded-mode answers on all expanded topics (0 crashes, valid citations)
    from campusai.llm.client import LLMRateLimitError

    class _LimitedLLM:
        def generate_json(self, *a, **k):
            raise LLMRateLimitError("limited")

        def complete(self, *a, **k):
            raise LLMRateLimitError("limited")

    llm = _LimitedLLM()
    for q in (
        "Điều kiện và mức học bổng KKHT UET 2026 là gì?",
        "Ký túc xá ĐHQGHN cho sinh viên UET đăng ký ở đâu?",
        "Quy định chuyển ngành và học song bằng tại UET thế nào?",
        "Chính sách miễn giảm học phí 100% tại UET cho đối tượng nào?",
        "Học phí Hệ Chuẩn và Hệ CLC TT23 tại UET thu theo tín chỉ hay niên chế?",
    ):
        res = answer_uet(
            q,
            expanded_bm25,
            None,
            llm,
            generation_mode="natural_grounded",
            allow_provider_fallback=True,
        )
        assert res["status"] == "answered", f"Failed degraded E2E on {q!r}: {res}"
        assert res["citations"], f"Missing citations on {q!r}"
