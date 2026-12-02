"""Semantic LLM-first turn understanding, emotional nuance, and multi-intent planning."""
from __future__ import annotations

import json
import re
import unicodedata

from campusai.llm.client import LLMError, LLMRateLimitError, LLMResponseError
from campusai.rag.uet_intent import extract_corpus_programmes

AVAILABLE_VISUAL_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("campus_xuanthuy", "Xuan Thuy main campus (144 Xuan Thuy, E3/G2 buildings, student welcome days)"),
    ("campus_hoalac", "Hoa Lac campus (VNU-UET Hoa Lac green campus, orientation, student activities)"),
    ("clubs_events", "Student clubs and events (AI Club, Design & Creativity Club, Robotics Club, Freshman Welcome)"),
    ("career_events", "Career events (UET Job Fair, company connections, internships)"),
    ("labs_research", "Research labs & competitions (CVPR AI research, multi-robot warehouse lab, NASA Space Apps, semiconductors)"),
    ("faculty_fit", "Faculty of Information Technology - FIT (CN1 IT, CN8 CS, CN12 AI, CN14 IS, CN15 Networks, CN20 Data Science)"),
    ("faculty_fet", "Faculty of Electronics & Telecommunications - FET (CN2 Computer Eng, CN9 Electronics-Telecom, chips/semiconductors)"),
    ("faculty_fema", "Faculty of Engineering Mechanics & Automation - FEMA (CN4, CN6 Mechatronics, CN11 Control/Automation, CN17 Robotics)"),
    ("faculty_fepn", "Faculty of Engineering Physics & Nanotechnology - FEPN (CN3 Engineering Physics, materials, semiconductors)"),
    ("faculty_sae", "Space & Aerospace Engineering Institute - SAE (CN7 Aerospace Engineering)"),
    ("faculty_biotech", "Biotechnology & AI-integrated Bioengineering (CN21)"),
    ("leadership_faculty", "University leadership (Rector, Vice-Rectors, University Council, Deans), professors, lecturers & staff (overview text)"),
    ("dormitory", "Dormitory life & overview (My Dinh / student housing overview; note no live room price)"),
)

_NLU_SCHEMA = {
    "type": "object",
    "properties": {
        "intent_mode": {
            "type": "string",
            "enum": ["banter", "admissions", "explore", "mixed", "clarify", "outside_factual"],
        },
        "tone": {
            "type": "string",
            "enum": ["neutral", "playful", "praise_tease", "worried_stressed", "complaint_correction", "casual"],
        },
        "language": {"type": "string", "enum": ["vi", "en"]},
        "conversational_reply": {"type": "string"},
        "admissions_query": {"type": "string"},
        "explore_query": {"type": "string"},
        "visual_categories": {
            "type": "array",
            "items": {"type": "string"},
        },
        "resolved_programmes": {
            "type": "array",
            "items": {"type": "string"},
        },
        "resolved_years": {
            "type": "array",
            "items": {"type": "integer"},
        },
        "admissions_sub_queries": {
            "type": "array",
            "items": {"type": "string"},
        },
        "temporal_mode": {
            "type": "string",
            "enum": ["single_year", "multi_year", "year_range", "latest_available", "unspecified"],
        },
    },
    "required": [
        "intent_mode",
        "tone",
        "language",
        "conversational_reply",
        "admissions_query",
        "explore_query",
        "visual_categories",
        "resolved_programmes",
        "resolved_years",
    ],
    "additionalProperties": False,
}

_SIMPLE_SOCIAL_TOKENS = frozenset({
    "hi", "hi ad", "hi ban", "hi bot", "hello", "hello ad", "hello ban", "hello bot",
    "hey", "alo", "chao", "xin chao", "chao ban", "chao ad", "chao bot",
    "cam on", "cam on ban", "cam on ad", "cam on nha", "cam on nhe", "thanks", "thank you", "tks", "ty",
    "bye", "bye bye", "tam biet", "goodbye", "see you", "ok", "oke", "okie", "okay", "vang", "um", "uhm",
})

_CONVERSATIONAL_NUANCE_HINT_RE = re.compile(
    r"[!?]{2,}|[\U0001F300-\U0001FAFF]|"
    r"\b(?:haha|hehe|hihi|kaka|lol|lmao|bro|bestie|oi doi|troi oi|xiu|troll|dua|gian|khoc|buon|lo qua|"
    r"stress|ap luc|met|khen|thiet ha|that khong|ua|khoan|nham|sua|giup|ke|hoc gi|ra sao|the nao|vui khong|"
    r"khuon vien|clb|cau lac bo|phong thi nghiem|phong nghien cuu|trung tam|lab|ky tuc xa|ktx|anh|hinh|tien|san|nhan tien|"
    r"(?:it|thap|nho|be|nhieu|cao|lon)(?:\s+[a-z0-9]+){0,3}\s+nhat|co nganh nao|nganh nao|"
    r"hieu truong|ban giam hieu|hoi dong truong|thay co|giang vien|can bo|lanh dao|co cau)\b",
    re.I,
)


def _fold_simple(text: str) -> str:
    norm = unicodedata.normalize("NFD", str(text or "").casefold()).replace("đ", "d")
    stripped = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return " ".join(re.findall(r"[^\W_]+", stripped))


def can_use_semantic_nlu(llm) -> bool:
    """Return True when the attached client supports both semantic JSON planning and prose."""
    return (
        llm is not None
        and callable(getattr(llm, "generate_json", None))
        and callable(getattr(llm, "complete", None))
    )


def should_skip_nlu_fast_path(question: str, *, history: list | None = None, is_direct_candidate: bool = False) -> bool:
    """Skip extra LLM NLU only for trivial minimal greetings or plain single-fact tabular lookups."""
    folded = _fold_simple(question)
    if not folded:
        return True
    if folded in _SIMPLE_SOCIAL_TOKENS and not history:
        return True
    if is_direct_candidate:
        words = folded.split()
        # Any turn with humor, emotion, exploration nuance, slang, or multi-clause phrasing uses full semantic NLU.
        if (
            len(words) <= 13
            and not _CONVERSATIONAL_NUANCE_HINT_RE.search(folded)
            and not re.search(r"[\U0001F300-\U0001FAFF]", question)
            and question.count(",") == 0
            and question.count("?") <= 1
        ):
            return True
    return False


def _sanitize_bridge_text(text: str) -> str:
    """Ensure conversational bridges never inject fake [E#] markers, citation chips, or URLs."""
    cleaned = re.sub(r"\[E?\d+\]", "", str(text or "")).strip()
    cleaned = re.sub(r"https?://\S+", "", cleaned).strip()
    return cleaned


def understand_turn_with_llm(
    question: str,
    *,
    history: list | None = None,
    selected_year: int | None = None,
    items: list[dict] | None = None,
    llm,
) -> dict | None:
    """Use LLM semantic reasoning over conversation history instead of brittle regex/keyword rules."""
    if not can_use_semantic_nlu(llm):
        return None

    programmes = extract_corpus_programmes(items)
    prog_str = ", ".join(f"{code}: {name}" for code, name in programmes[:24])
    vis_str = "; ".join(f"{cid}: {desc}" for cid, desc in AVAILABLE_VISUAL_CATEGORIES)

    dialogue = []
    for turn in (history or [])[-6:]:
        if isinstance(turn, dict) and turn.get("role") in {"user", "assistant"}:
            content = str(turn.get("content") or "").strip()
            if content:
                dialogue.append({"role": turn["role"], "content": content[:360]})

    system_prompt = (
        "You are the semantic NLU and conversational planner for CampusAI — VNU-UET (Truong Dai hoc Cong nghe - DHQGHN).\n"
        "Analyze the user's message holistically in full conversation context (recent_dialogue + current message + selected_year).\n"
        "Understand slang, unaccented Vietnamese, abbreviations, typos, English, sarcasm, jokes, compliments, teasing, frustration/complaints, corrections, indirect hints, and emoji.\n\n"
        "Mode rules:\n"
        "- 'banter': pure casual chat, jokes, praise, teasing, emotional venting/stress, everyday conversation -> write a warm, witty, emotionally attuned ChatGPT-like 'conversational_reply' matching the user's pronouns/language. Do NOT force admissions back into casual chat or add boilerplate prompts.\n"
        "- 'outside_factual': ONLY when the ENTIRE message asks factual data outside VNU-UET undergraduate admissions/campus (other universities like HUST/FTU/NEU, master/PhD, part-time, exact KTX monthly room price, external world trivia/weather/code tasks) and contains NO VNU-UET undergraduate request. If ANY part of the message also asks valid VNU-UET undergraduate admissions or campus info, NEVER use 'outside_factual' — use 'mixed' and put the valid UET query into 'admissions_query' (or 'explore_query') while noting the out-of-scope limit briefly in 'conversational_reply'.\n"
        "- 'admissions': user asks factual VNU-UET undergraduate admissions info (cutoffs 2020-2026, tuition 2026-2027, quotas, entry thresholds, THPT/HSA/SAT/IELTS rules, scholarships, enrolment docs, contact, 2027 HSA plan). Rewrite a crisp self-contained 'admissions_query' resolving pronouns/typos/corrections/history WITHOUT repeating previous bot answers! Leave 'explore_query' empty unless they ALSO ask about learning experience/campus/clubs. Leave 'conversational_reply' empty for dry queries, or write a brief 1-2 sentence warm bridge for emotional/joking phrasing (NEVER put numbers/URLs/[1] markers in conversational_reply!).\n"
        "- Multi-intent 'admissions_sub_queries': when the user asks 2-4 DISTINCT factual admissions questions in one message (e.g. school code + tuition + scholarship eligibility, or enrolment docs + deadline + hotline), split them into self-contained 'admissions_sub_queries' preserving shared year/programme constraints on EVERY sub-query. Leave 'admissions_sub_queries' empty ([]) for single questions or direct 2-year/2-major comparisons so the comparator handles them atomically.\n"
        "- 'temporal_mode': set 'year_range' for explicit year ranges (e.g. 2022-2025), 'multi_year' for multi-year comparisons or 'các năm gần đây', 'latest_available' when asking for latest/current rules without a year, 'single_year' for one year, or 'unspecified'.\n"
        "- 'explore': user wants to learn about, discover, or see photos of VNU-UET: university leadership (Rector/Hieu truong, Vice-Rectors/Ban Giam hieu, University Council), lecturers/professors/staff (thay co, can bo, giang vien), organizational structure, faculties, majors (what a major studies, curriculum vibe, career prospects), clubs, research labs/centers (phong thi nghiem, lab, vien nghien cuu), campuses (Xuan Thuy/Hoa Lac), events, Job Fair, dorm overview, or student life. Set 'explore_query' clearly, leave 'admissions_query' empty (unless also asking cutoff/tuition/quota!), and set 'visual_categories' to ['leadership_faculty'] for leadership/staff/lecturers or matching visual categories for campus/labs/clubs/faculties!\n"
        "- 'mixed': user combines multiple distinct needs in one message — e.g. joking/complaining/chatting + a concrete admissions metric (cutoff/tuition/quota/rules) AND/OR exploring campus/clubs/major. Populate 'conversational_reply' (warm 1-2 sentence reaction to joke/emotion/compliment, zero numbers) + 'admissions_query' (or 'admissions_sub_queries' if 2-4 distinct factual admissions parts) + 'explore_query' & 'visual_categories' (ONLY if faculty/major overview/labs/clubs/campus fits).\n"
        "- 'clarify': ONLY when intent or crucial slot cannot be inferred even from recent_dialogue + selected_year. Write a brief friendly question in 'conversational_reply' WITHOUT re-asking slots user already provided.\n\n"
        "Strict rules:\n"
        "- NEVER invent cutoffs, tuition, quotas, deadlines, URLs, or [1]/[E1] markers inside conversational_reply.\n"
        "- Match user's language ('en' for English, 'vi' for Vietnamese).\n"
        f"- Official VNU-UET programmes: {prog_str}\n"
        f"- Valid visual_categories IDs: {vis_str}\n"
        "- Only include visual_categories when visual photos genuinely enrich the answer (school/faculty/major exploration, campus, clubs, labs, events, student life). Leave visual_categories=[] for pure numeric queries, pure banter, or errors."
    )

    payload = {
        "selected_year": selected_year,
        "recent_dialogue": dialogue,
        "current_message": question,
    }

    try:
        plan = llm.generate_json(
            system_prompt + "\n" + json.dumps(payload, ensure_ascii=False),
            schema=_NLU_SCHEMA,
            generationConfig={"temperature": 0.35, "maxOutputTokens": 640},
        )
    except TypeError:
        # Support test stubs whose generate_json signature accepts only (prompt, *, schema)
        plan = llm.generate_json(
            system_prompt + "\n" + json.dumps(payload, ensure_ascii=False),
            schema=_NLU_SCHEMA,
        )
    except (LLMError, LLMRateLimitError, LLMResponseError, ValueError):
        return None

    if not isinstance(plan, dict):
        return None
    valid_modes = {"banter", "admissions", "explore", "mixed", "clarify", "outside_factual"}
    mode = str(plan.get("intent_mode") or "").strip()
    if mode not in valid_modes:
        return None

    valid_cats = {cid for cid, _ in AVAILABLE_VISUAL_CATEGORIES}
    valid_tmodes = {"single_year", "multi_year", "year_range", "latest_available", "unspecified"}
    raw_vis = plan.get("visual_categories")
    raw_progs = plan.get("resolved_programmes")
    raw_years = plan.get("resolved_years")
    raw_subqs = plan.get("admissions_sub_queries")
    lang = str(plan.get("language") or "").strip().lower()
    tone = str(plan.get("tone") or "neutral").strip().lower()
    if tone not in {"neutral", "playful", "praise_tease", "worried_stressed", "complaint_correction", "casual"}:
        tone = "neutral"
    tmode = str(plan.get("temporal_mode") or "unspecified").strip().lower()
    if tmode not in valid_tmodes:
        tmode = "unspecified"

    sub_queries: list[str] = []
    seen_sq: set[str] = set()
    for sq in (raw_subqs if isinstance(raw_subqs, list) else []):
        cleaned_sq = _sanitize_bridge_text(str(sq or ""))
        key_sq = _fold_simple(cleaned_sq)
        if cleaned_sq and key_sq and key_sq not in seen_sq:
            seen_sq.add(key_sq)
            sub_queries.append(cleaned_sq)
            if len(sub_queries) >= 4:
                break

    plan["intent_mode"] = mode
    plan["tone"] = tone
    plan["language"] = "en" if lang == "en" else "vi"
    plan["temporal_mode"] = tmode
    plan["visual_categories"] = [
        str(c) for c in (raw_vis if isinstance(raw_vis, list) else []) if str(c) in valid_cats
    ]
    plan["resolved_programmes"] = [
        str(p).upper() for p in (raw_progs if isinstance(raw_progs, list) else []) if re.fullmatch(r"CN\d+[A-Z0-9]*", str(p), re.I)
    ]
    plan["resolved_years"] = [
        int(y) for y in (raw_years if isinstance(raw_years, list) else []) if isinstance(y, int) and 2000 <= y <= 2099
    ]
    plan["admissions_sub_queries"] = sub_queries
    plan["conversational_reply"] = _sanitize_bridge_text(plan.get("conversational_reply", ""))
    plan["admissions_query"] = str(plan.get("admissions_query") or "").strip()
    plan["explore_query"] = str(plan.get("explore_query") or "").strip()
    return plan
