from pathlib import Path
import pytest

from campusai.rag.uet_answer import answer_uet
from scripts.operations.uet_lite import load_lite_index

ROOT = Path(__file__).resolve().parents[2]
EXPANDED_DIR = ROOT / "data" / "uet" / "index-expanded-20261205"
EXPANDED_CFG = ROOT / "configs" / "uet_expanded_bm25.yaml"


@pytest.fixture(scope="module")
def expanded_bm25():
    if not (EXPANDED_DIR / "bm25.json").exists() or not EXPANDED_CFG.exists():
        pytest.skip("Expanded index not built")
    bm25, _ = load_lite_index(EXPANDED_DIR, config=EXPANDED_CFG)
    return bm25


@pytest.mark.parametrize(
    ("query", "expected_snippet"),
    [
        ("bot có người yêu chưa, làm ny t đi", "mối tình"),
        ("bot này có phải chạy bằng cơm không đấy?", "Python"),
        ("hôm nay trời lạnh quá, bot ăn gì chưa?", "no pin"),
        ("cảm ơn nha bro, đỉnh của chóp!", "mát lòng"),
    ],
)
def test_playful_banter_teases_back_naturally(expanded_bm25, query, expected_snippet):
    res = answer_uet(query, expanded_bm25, None, None, generation_mode="natural_grounded", allow_provider_fallback=True)
    assert res["status"] == "answered"
    assert expected_snippet in res["answer"]


def test_teasing_plus_admissions_answers_both_without_outside_scope_boilerplate(expanded_bm25):
    res = answer_uet(
        "trông bot hơi ngáo ngáo nhưng thôi kệ, hỏi điểm chuẩn CN1 2025",
        expanded_bm25,
        None,
        None,
        generation_mode="natural_grounded",
        allow_provider_fallback=True,
    )
    assert res["status"] == "answered"
    assert "ngoài phạm vi" not in res["answer"].lower()
    assert "28.19" in res["answer"] or "28,19" in res["answer"]
    assert res["citations"]


def test_financial_hardship_plus_tuition_waiver_never_triggers_outside_scope(expanded_bm25):
    res = answer_uet(
        "nhà em hoàn cảnh khó khăn, có được miễn giảm học phí không ạ?",
        expanded_bm25,
        None,
        None,
        generation_mode="natural_grounded",
        allow_provider_fallback=True,
    )
    assert res["status"] == "answered"
    assert "ngoài phạm vi" not in res["answer"].lower()
    assert "Miễn 100%" in res["answer"]
    assert res["citations"]


def test_teencode_ktx_and_mixed_math_work_cleanly(expanded_bm25):
    r_ktx = answer_uet(
        "ktx hoa lac dk o dau",
        expanded_bm25,
        None,
        None,
        generation_mode="natural_grounded",
        allow_provider_fallback=True,
    )
    assert r_ktx["status"] == "answered"
    assert r_ktx["topic"] == "dormitory"
    assert "Hòa Lạc" in r_ktx["answer"]

    r_mix = answer_uet(
        "mã trường uet là gì, điểm chuẩn Bách Khoa bao nhiêu, tiện thể 18*5 bằng mấy?",
        expanded_bm25,
        None,
        None,
        generation_mode="natural_grounded",
        allow_provider_fallback=True,
    )
    assert r_mix["status"] == "answered"
    assert "90" in r_mix["answer"]
    assert "QHI" in r_mix["answer"]
