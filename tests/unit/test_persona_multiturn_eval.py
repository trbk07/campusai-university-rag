import json
from io import BytesIO
from pathlib import Path
from wsgiref.util import setup_testing_defaults

import pytest

from campusai.llm.client import LLMRateLimitError, LLMResponse
from campusai.rag.uet_answer import answer_uet
from campusai.retrieval.bm25_index import BM25Index
from campusai.uet_web import make_uet_wsgi_app
from scripts.operations.uet_lite import load_lite_index

ROOT = Path(__file__).resolve().parents[2]
INDEX_DIR = ROOT / "data" / "uet" / "index-release-reviewed-final-20261129"
RELEASE_ARCHIVE = ROOT / "releases" / "uet" / "reviewed-index-20261129.zip"


@pytest.fixture(scope="module")
def real_bm25_and_manifest(tmp_path_factory):
    if (INDEX_DIR / "bm25.json").exists() and (INDEX_DIR / "sources.json").exists():
        return load_lite_index(INDEX_DIR)
    import zipfile
    tmp_dir = tmp_path_factory.mktemp("uet_lite_index")
    with zipfile.ZipFile(RELEASE_ARCHIVE) as zf:
        zf.extractall(tmp_dir)
    return load_lite_index(tmp_dir)


class _PersonaSimulatorLLM:
    """Tracks exact provider calls while simulating realistic NLU + generation."""

    def __init__(self, *, rate_limited: bool = False):
        self.rate_limited = rate_limited
        self.json_calls = 0
        self.complete_calls = 0

    @property
    def total_calls(self) -> int:
        return self.json_calls + self.complete_calls

    def generate_json(self, prompt, *, schema, **kwargs):
        self.json_calls += 1
        if self.rate_limited:
            err = LLMRateLimitError("quota_exhausted")
            err.retry_after_seconds = 30
            raise err
        if "intent_mode" in str(schema):
            if "nấu phở" in prompt.lower() or "pho" in prompt.lower():
                return {
                    "intent_mode": "general_knowledge",
                    "tone": "playful",
                    "language": "vi",
                    "conversational_reply": "Phở bò chuẩn vị cần xương ống bò ninh kỹ với gừng hành nướng, hoa hồi, quế, thảo quả và bánh phở mềm. Hôm nào thi xong vào UET nhớ ghé quanh khu Xuân Thủy làm một bát nhé!",
                    "admissions_query": "",
                    "explore_query": "",
                    "visual_categories": [],
                    "resolved_programmes": [],
                    "resolved_years": [],
                }
            if "áp lực" in prompt.lower() or "sợ rớt" in prompt.lower():
                return {
                    "intent_mode": "banter",
                    "tone": "worried_stressed",
                    "language": "vi",
                    "conversational_reply": "Mình hiểu cảm giác áp lực lúc ôn thi mà—hít thở sâu một nhịp, chia nhỏ mục tiêu từng ngày rồi mình cùng gỡ rối từng bước nha.",
                    "admissions_query": "",
                    "explore_query": "",
                    "visual_categories": [],
                    "resolved_programmes": [],
                    "resolved_years": [],
                }
            if "sợ toán" in prompt.lower():
                return {
                    "intent_mode": "career_advisory",
                    "tone": "worried_stressed",
                    "language": "vi",
                    "career_query": "thích máy tính nhưng sợ toán, chọn ngành phù hợp ở UET",
                    "conversational_reply": "",
                    "admissions_query": "",
                    "explore_query": "",
                    "visual_categories": [],
                    "resolved_programmes": [],
                    "resolved_years": [],
                }
            if "code" in prompt.lower() and "hoc phi cn8" in prompt.lower():
                return {
                    "intent_mode": "mixed",
                    "tone": "casual",
                    "language": "vi",
                    "conversational_reply": "Mình không viết code hộ bài tập được nha, nhưng phần tra cứu UET thì xử lý ngay cho bạn:",
                    "admissions_query": "",
                    "admissions_sub_queries": [
                        "Mã trường UET là gì?",
                        "Học phí ngành CN8 năm 2026 là bao nhiêu?",
                    ],
                    "explore_query": "",
                    "visual_categories": [],
                    "resolved_programmes": ["CN8"],
                    "resolved_years": [2026],
                }
            return {
                "intent_mode": "admissions",
                "tone": "neutral",
                "language": "vi",
                "conversational_reply": "",
                "admissions_query": prompt.split('"current_message":')[-1].strip().strip('"}'),
                "explore_query": "",
                "visual_categories": [],
                "resolved_programmes": [],
                "resolved_years": [],
            }
        return {
            "status": "insufficient_evidence",
            "answer_vi": "Thông tin này chưa có đầy đủ trong dữ liệu hiện tại.",
            "cited_evidence_ids": [],
            "missing_scope_note": "",
        }

    def complete(self, prompt, **kwargs):
        self.complete_calls += 1
        if self.rate_limited:
            err = LLMRateLimitError("quota_exhausted")
            err.retry_after_seconds = 30
            raise err
        return LLMResponse(
            "Nếu bạn thích máy tính nhưng ngại toán nặng, có thể cân nhắc các hướng thiên về ứng dụng phần mềm, hệ thống thông tin hoặc thiết kế sản phẩm số và củng cố dần toán rời rạc, xác suất.",
            {},
            1.0,
        )


def _wsgi_query(app, question: str, *, history=None, year=None):
    env = {}
    setup_testing_defaults(env)
    payload = {"question": question}
    if history is not None:
        payload["history"] = history
    if year is not None:
        payload["year"] = year
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    env["REQUEST_METHOD"] = "POST"
    env["PATH_INFO"] = "/api/query"
    env["CONTENT_TYPE"] = "application/json"
    env["CONTENT_LENGTH"] = str(len(body))
    env["wsgi.input"] = BytesIO(body)
    status_holder = []

    def start_response(status, headers):
        status_holder.append(status)

    chunks = app(env, start_response)
    data = json.loads(b"".join(chunks).decode("utf-8"))
    return status_holder[0], data


def test_persona_workload_efficiency_and_quality(real_bm25_and_manifest):
    bm25, manifest = real_bm25_and_manifest
    llm = _PersonaSimulatorLLM()
    app = make_uet_wsgi_app(bm25, None, llm, manifest=manifest)

    turns = [
        ("hello ad", None, 0),
        ("Điểm chuẩn CN1 năm 2025 bao nhiêu?", None, 0),
        ("Học phí CN8 năm 2026 là bao nhiêu?", None, 0),
        ("Em muốn hỏi nấu phở bò cần những gì?", None, 1),
        ("Em áp lực ôn thi quá, sợ rớt đại học mất thôi", None, 1),
        ("Em thích máy tính nhưng hơi sợ toán thì nên học ngành nào?", None, 2),
        ("cho hoi ma truong uet, hoc phi cn8 2026 voi lai code ho t bai quicksort dc ko?", None, 1),
        ("Ai là tác giả tạo ra chatbot này vậy?", None, 0),
    ]

    zero_llm_turns = 0
    for q, hist, max_expected_calls in turns:
        before = llm.total_calls
        status, data = _wsgi_query(app, q, history=hist)
        used = llm.total_calls - before
        assert status.startswith("200"), f"Failed on {q!r}: {status} {data}"
        assert data.get("status") == "answered", f"Unexpected status on {q!r}: {data}"
        assert used <= max_expected_calls, f"Too many calls ({used} > {max_expected_calls}) on {q!r}"
        if used == 0:
            zero_llm_turns += 1

    # Cache hit on repeat query must use 0 calls
    before = llm.total_calls
    status, cached = _wsgi_query(app, "Em muốn hỏi nấu phở bò cần những gì?")
    assert status.startswith("200")
    assert cached.get("cache_hit") is True
    assert llm.total_calls == before

    avg_calls = llm.total_calls / len(turns)
    assert zero_llm_turns >= 4
    assert avg_calls <= 0.8


def test_degraded_rate_limited_mode_stays_helpful_across_personas(real_bm25_and_manifest):
    bm25, _manifest = real_bm25_and_manifest
    limited_llm = _PersonaSimulatorLLM(rate_limited=True)

    # 1. Direct lookup still works with 0 LLM calls
    r1 = answer_uet("Điểm chuẩn CN1 năm 2025", bm25, None, limited_llm, allow_provider_fallback=True)
    assert r1["status"] == "answered"
    assert r1["citations"]

    # 2. Simple arithmetic in degraded banter works with 0 LLM calls
    from campusai.rag.uet_answer import _deterministic_banter
    assert "100" in _deterministic_banter("25 * 4 = mấy?")

    # 3. Stressed user in degraded mode gets empathetic response, not raw error
    r3 = answer_uet("Em stress và áp lực ôn thi quá", bm25, None, limited_llm, allow_provider_fallback=True)
    assert r3["status"] == "answered"
    assert any(w in r3["answer"].lower() for w in ("hít thở", "lắng nghe", "áp lực"))

    # 4. Career advisory in degraded mode gives honest notice without crashing
    r4 = answer_uet("Em thích lập trình thì học ngành nào?", bm25, None, limited_llm, allow_provider_fallback=True)
    assert r4["status"] == "answered"
    assert r4.get("degraded_fallback") is True


def test_multiturn_tuition_topic_stays_on_tuition_when_major_follows(real_bm25_and_manifest):
    bm25, manifest = real_bm25_and_manifest
    llm = _PersonaSimulatorLLM()
    app = make_uet_wsgi_app(bm25, None, llm, manifest=manifest)

    history = [
        {"role": "user", "content": "Học phí UET năm học 2026-2027 thế nào?"},
        {"role": "assistant", "content": "Học phí năm học 2026-2027 dao động tùy nhóm ngành."},
    ]
    status, data = _wsgi_query(app, "Ngành CN8 thì sao?", history=history)
    assert status.startswith("200")
    assert data["status"] == "answered"
    assert data.get("topic") == "tuition"
    assert data.get("citations")

