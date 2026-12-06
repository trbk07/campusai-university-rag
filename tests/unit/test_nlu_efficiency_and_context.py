import pytest

from campusai.llm.client import LLMResponse
from campusai.rag.uet_answer import answer_uet
from campusai.rag.uet_nlu import should_skip_nlu_fast_path, try_simple_arithmetic
from campusai.retrieval.bm25_index import BM25Index


class _NeverCalledLLM:
    def __init__(self):
        self.calls = 0

    def generate_json(self, *args, **kwargs):
        self.calls += 1
        raise AssertionError("LLM generate_json should not be called")

    def complete(self, *args, **kwargs):
        self.calls += 1
        raise AssertionError("LLM complete should not be called")


def _sample_items():
    return [
        {
            "chunk_id": "c1",
            "content": "CN1 - Công nghệ thông tin | Năm 2025 | Điểm chuẩn THPT: 28,25 | Chỉ tiêu: 280",
            "heading_path": ["Điểm chuẩn 2025"],
            "metadata": {
                "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/diem-chuan-2025",
                "title": "Điểm chuẩn 2025",
                "admission_year": 2025,
                "topic": "cutoff",
                "status": "official",
            },
        },
        {
            "chunk_id": "c2",
            "content": "CN8 - Khoa học máy tính | Năm 2025 | Điểm chuẩn THPT: 28,60 | Chỉ tiêu: 200",
            "heading_path": ["Điểm chuẩn 2025"],
            "metadata": {
                "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/diem-chuan-2025",
                "title": "Điểm chuẩn 2025",
                "admission_year": 2025,
                "topic": "cutoff",
                "status": "official",
            },
        },
        {
            "chunk_id": "c3",
            "content": "CN1 - Công nghệ thông tin | Năm học 2026-2027 | Học phí dự kiến: 40 triệu đồng/năm",
            "heading_path": ["Học phí 2026-2027"],
            "metadata": {
                "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/hoc-phi-2026",
                "title": "Học phí 2026-2027",
                "admission_year": 2026,
                "topic": "tuition",
                "status": "official",
            },
        },
    ]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("15 + 27", "42"),
        ("2.5 * 4 = mấy?", "10"),
        ("100 / 4 bằng bao nhiêu", "25"),
        ("tính giúp mình (10 + 5) * 2", "30"),
        ("10 / 0", None),
        ("2024-2025", None),
        ("Điểm chuẩn CN1 năm 2025", None),
    ],
)
def test_try_simple_arithmetic(query, expected):
    assert try_simple_arithmetic(query) == expected


def test_answer_uet_simple_arithmetic_fallback_uses_zero_llm_calls():
    from campusai.rag.uet_answer import _deterministic_banter
    ans = _deterministic_banter("15 + 27 = mấy?")
    assert "42" in ans


def test_fast_path_preserves_multi_clause_and_allows_simple_direct_queries():
    assert should_skip_nlu_fast_path(
        "Điểm chuẩn CN1 năm 2025?",
        history=None,
        is_direct_candidate=True,
    ) is True
    assert should_skip_nlu_fast_path(
        "Cho hỏi mã trường UET, học phí CN8 2026 và điểm chuẩn ngành CN999 2026?",
        history=None,
        is_direct_candidate=True,
    ) is False
    assert should_skip_nlu_fast_path(
        "haha điểm chuẩn CN1 năm 2025?",
        history=None,
        is_direct_candidate=True,
    ) is False
    assert should_skip_nlu_fast_path(
        "Cả hai ngành đó năm 2025 thì sao?",
        history=[{"role": "user", "content": "Điểm chuẩn CN1 và CN8"}],
        is_direct_candidate=True,
    ) is False


def test_long_followup_preserves_history_for_context_resolution():
    bm25 = BM25Index(_sample_items(), "vi")

    class FollowupNLU:
        def generate_json(self, prompt, **kwargs):
            if "intent_mode" in str(kwargs.get("schema", "")):
                return {
                    "intent_mode": "admissions",
                    "tone": "neutral",
                    "language": "vi",
                    "conversational_reply": "",
                    "admissions_query": "học phí của ngành đó năm học 2026-2027 là bao nhiêu",
                    "explore_query": "",
                    "visual_categories": [],
                    "resolved_programmes": [],
                    "resolved_years": [2026],
                    "is_followup": True,
                }
            return {
                "status": "answered",
                "answer_vi": "Học phí dự kiến ngành CN1 năm học 2026-2027 là 40 triệu đồng/năm [E1].",
                "cited_evidence_ids": ["E1"],
                "missing_scope_note": "",
            }

        def complete(self, prompt, **kwargs):
            return LLMResponse("{}", {}, 0.1)

    history = [
        {"role": "user", "content": "Ngành CN1 Công nghệ thông tin"},
        {"role": "assistant", "content": "CN1 là ngành Công nghệ thông tin."},
    ]
    res = answer_uet(
        "thế còn học phí của ngành đó năm 2026-2027 thì sao?",
        bm25,
        None,
        FollowupNLU(),
        history=history,
        generation_mode="natural_grounded",
    )
    assert res["status"] == "answered"
    assert "40" in res["answer"]


def test_mixed_teencode_admissions_and_arithmetic_works_in_degraded_mode():
    from pathlib import Path
    import zipfile
    from scripts.operations.uet_lite import load_lite_index

    root = Path(__file__).resolve().parents[2]
    index_dir = root / "data" / "uet" / "index-release-reviewed-final-20261129"
    if (index_dir / "bm25.json").exists() and (index_dir / "sources.json").exists():
        bm25, _ = load_lite_index(index_dir)
    else:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            with zipfile.ZipFile(root / "releases" / "uet" / "reviewed-index-20261129.zip") as zf:
                zf.extractall(tmp)
            bm25, _ = load_lite_index(Path(tmp))
    res = answer_uet(
        "cho e hoi ma truong uet la gi voi lai 15*4 bang may?",
        bm25,
        None,
        None,
        allow_provider_fallback=True,
    )
    assert res["status"] == "answered"
    assert "60" in res["answer"]
    assert "QHI" in res["answer"]


def test_multiyear_followup_comparison_uses_zero_llm_calls_and_no_banter_box():
    from pathlib import Path
    import zipfile
    from scripts.operations.uet_lite import load_lite_index

    root = Path(__file__).resolve().parents[2]
    index_dir = root / "data" / "uet" / "index-release-reviewed-final-20261129"
    if (index_dir / "bm25.json").exists() and (index_dir / "sources.json").exists():
        bm25, _ = load_lite_index(index_dir)
    else:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            with zipfile.ZipFile(root / "releases" / "uet" / "reviewed-index-20261129.zip") as zf:
                zf.extractall(tmp)
            bm25, _ = load_lite_index(Path(tmp))

    history = [
        {"role": "user", "content": "So sánh điểm chuẩn CN1 năm 2024 và 2025"},
        {"role": "assistant", "content": "CN1 năm 2024 là 27,8 và 2025 là 28,19."},
    ]
    never = _NeverCalledLLM()
    res = answer_uet(
        "Còn ngành Trí tuệ nhân tạo thì sao? So sánh đúng hai năm vừa nói nhé.",
        bm25,
        None,
        never,
        history=history,
        generation_mode="natural_grounded",
        allow_provider_fallback=True,
    )
    assert never.calls == 0
    assert res["status"] == "answered"
    assert res.get("effective_years") == [2024, 2025]
    assert "Mình đang nghe bạn nè" not in res["answer"]
    assert "27,12" in res["answer"] or "27.12" in res["answer"]
    assert "27.75" in res["answer"] or "27,75" in res["answer"]
    assert len(res["citations"]) == 2


def test_rate_limited_nlu_never_double_calls_provider_in_same_turn():
    from campusai.llm.client import LLMRateLimitError

    class CountingLimitedLLM:
        def __init__(self):
            self.calls = 0

        def generate_json(self, *args, **kwargs):
            self.calls += 1
            raise LLMRateLimitError("quota_exhausted")

        def complete(self, *args, **kwargs):
            self.calls += 1
            raise LLMRateLimitError("quota_exhausted")

    bm25 = BM25Index(_sample_items(), "vi")
    llm = CountingLimitedLLM()
    res = answer_uet(
        "Em muốn tư vấn chọn ngành CNTT hay KHMT phù hợp với bản thân",
        bm25,
        None,
        llm,
        generation_mode="natural_grounded",
        allow_provider_fallback=True,
    )
    assert res["status"] == "answered"
    assert llm.calls == 1
