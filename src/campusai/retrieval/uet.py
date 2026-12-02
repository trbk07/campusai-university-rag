"""Retrieve reviewed evidence within the requested admissions season."""

from difflib import SequenceMatcher
import re

from campusai.rag.uet_intent import extract_corpus_programmes, fold_text
from .fusion import reciprocal_rank_fusion


_PROGRAMME_CODE = re.compile(r"\bCN\d+\b", re.IGNORECASE | re.ASCII)
_BROAD_WITH_SPECIFIC_RE = re.compile(
    r"\b(?:chia\s+lam\s+may\s+muc|may\s+muc|cac\s+nganh|tat\s+ca(?:\s+cac)?\s+nganh|"
    r"danh\s+sach\s+nganh|bao\s+nhieu\s+nganh|which\s+(?:undergraduate\s+)?programmes?|"
    r"what\s+(?:undergraduate\s+)?programmes?|all\s+programmes?|tuition\s+tiers?)\b"
)
_TOPIC_QUERY_PREFIX_RE = re.compile(
    r"^(?:hoc\s+phi|hoc\s+bong|lien\s+he|diem\s+chuan|nguong\s+dau\s+vao|nhap\s+hoc|"
    r"dang\s+ky|danh\s+sach\s+nganh|phuong\s+thuc\s+xet\s+tuyen|ky\s+thi\s+hsa)\s+"
)


def programme_codes(text, topic):
    # Explicit programme identifiers apply across topics except partial-list
    # scholarships queries and HSG/direct-admission methods queries where corpus
    # tables use "Tất cả các ngành" or subject names rather than CN# codes.
    if topic == "scholarships":
        return set()
    if topic == "methods" and re.search(
        r"\b(?:tuyen\s+thang|hoc\s+sinh\s+gioi|hsg|uu\s+tien\s+xet\s+tuyen)\b",
        fold_text(text),
    ):
        return set()
    return {value.upper() for value in _PROGRAMME_CODE.findall(text)}


_NON_PROGRAMME_SPAN_RE = re.compile(
    r"\b(?:cong\s+thong\s+tin|thong\s+tin\s+tuyen\s+sinh|cong\s+tuyen\s+sinh|cong\s+dang\s+ky|trang\s+web)\b"
)


def _augment_codes_with_fuzzy_programmes(query: str, items: list[dict], base_codes: set[str], target_years: set[int]) -> set[str]:
    """Add programme codes matched by exact or near-match name alongside explicit codes."""
    if not base_codes:
        return base_codes
    folded = fold_text(query)
    tokens = folded.split()
    if len(tokens) < 2:
        return base_codes
    year_hint = max(target_years) if target_years else None
    programmes = extract_corpus_programmes(items, year=year_hint)
    augmented = set(base_codes)
    for code, label in programmes:
        up = code.upper()
        if up in augmented:
            continue
        base_label = re.sub(r"\s*\([^)]*\)\s*$", "", label).strip()
        for cand in (label, base_label):
            target = fold_text(cand)
            if not target:
                continue
            if re.search(rf"\b{re.escape(target)}\b", folded):
                augmented.add(up)
                break
            t_len = len(target.split())
            if t_len < 2 or len(tokens) < t_len:
                continue
            matched = False
            for window in range(max(2, t_len - 1), min(len(tokens), t_len + 1) + 1):
                for idx in range(len(tokens) - window + 1):
                    span = " ".join(tokens[idx:idx + window])
                    if _NON_PROGRAMME_SPAN_RE.search(span):
                        continue
                    min_ratio = 0.90 if window < t_len else 0.84
                    if window < t_len and len(span.replace(" ", "")) < len(target.replace(" ", "")) - 2:
                        continue
                    if SequenceMatcher(None, span, target).ratio() >= min_ratio:
                        augmented.add(up)
                        matched = True
                        break
                if matched:
                    break
            if matched:
                break
    return augmented


def _expand_domain_query(query: str) -> str:
    """Append strictly conceptual/terminology Vietnamese admissions synonyms."""
    folded = fold_text(query)
    extras: list[str] = []
    if "ma truong" in folded:
        extras.append("mã cơ sở đào tạo trong tuyển sinh")
    if any(cue in folded for cue in ("nguong dau vao", "diem toi thieu", "diem san", "minimum score", "entry threshold")):
        extras.append("ngưỡng bảo đảm chất lượng đầu vào chi tiết từng ngành")
    if any(cue in folded for cue in ("co so", "dia diem", "hoc o dau")):
        extras.append("địa điểm học")
    if any(cue in folded for cue in ("tuyen thang", "hoc sinh gioi", "hsg")):
        extras.append("xét tuyển thẳng ưu tiên xét tuyển giải học sinh giỏi quốc gia quốc tế điểm cộng điểm thưởng")
    if any(cue in folded for cue in ("ielts", "toefl")):
        extras.append("quy đổi điểm tiếng anh điểm cộng khuyến khích")
    if "sat" in folded:
        extras.append("xét tuyển theo sat thời hạn sử dụng")
    if any(cue in folded for cue in ("bao nhieu nganh", "tat ca bao nhieu", "tuyen tat ca")):
        extras.append("số lượng tuyển sinh danh sách các ngành ngành đào tạo trình độ đại học")
    if not extras:
        return query
    return query + " " + " ".join(extras)


def retrieve_uet(query, bm25, dense, *, year=None, years=None, topic=None, top_k=8):
    items = bm25.items if dense is None else dense.items
    if bm25.items != items:
        raise ValueError("UET indexes were built from different evidence")
    target_years = {int(y) for y in years} if years else ({year} if year is not None else set())
    by_id = {
        item["chunk_id"]: item
        for item in items
        if (item["metadata"]["status"] == "official"
            or ((year is not None or bool(years)) and topic == "hsa_exam"
                and item["metadata"]["topic"] == "hsa_exam"
                and item["metadata"]["status"] == "provisional")
        )
    }
    if not target_years:
        seasons = [item["metadata"]["admission_year"] for item in by_id.values()
                   if topic is None or item["metadata"]["topic"] == topic]
        chosen = max(seasons or [item["metadata"]["admission_year"]
                                 for item in by_id.values()], default=None)
        if chosen is not None:
            target_years = {chosen}
    codes = programme_codes(query, topic)
    if topic == "methods":
        explicit_codes = {value.upper() for value in _PROGRAMME_CODE.findall(query)}
        if explicit_codes:
            year_hint = max(target_years) if target_years else None
            corpus_codes = {c.upper() for c, _ in extract_corpus_programmes(items, year=year_hint)}
            if corpus_codes and (explicit_codes - corpus_codes):
                return []
    folded_query = fold_text(query)
    user_folded_query = _TOPIC_QUERY_PREFIX_RE.sub("", folded_query)
    broad_with_specific = bool(codes and _BROAD_WITH_SPECIFIC_RE.search(user_folded_query))
    eligibility_codes = _augment_codes_with_fuzzy_programmes(query, items, codes, target_years) if codes else codes

    def _is_eligible_item(item: dict) -> bool:
        if item["metadata"]["admission_year"] not in target_years:
            return False
        if eligibility_codes and topic is not None and item["metadata"]["topic"] != topic:
            return False
        if not eligibility_codes:
            return True
        item_codes = programme_codes(item["content"], topic)
        if not item_codes or eligibility_codes.intersection(item_codes):
            return True
        if broad_with_specific:
            item_topic = item["metadata"].get("topic")
            if topic is not None and item_topic == topic:
                return True
            if topic is None and item_topic in {"programmes", "tuition"}:
                return True
        return False

    eligible = {key for key, item in by_id.items() if _is_eligible_item(item)}
    if not eligible:
        return []

    fetch_k = max(top_k * 4, 24) if len(eligible) > top_k else top_k
    expanded_query = _expand_domain_query(query)
    base_bm25 = bm25.search(query, fetch_k, eligible_ids=eligible)
    expanded_bm25 = (
        bm25.search(expanded_query, fetch_k, eligible_ids=eligible)
        if expanded_query != query
        else base_bm25
    )
    lists = [
        base_bm25,
        dense.search(query, fetch_k, eligible_ids=eligible) if dense is not None else [],
    ]
    if expanded_query != query:
        lists.append(expanded_bm25)

    # Topic-aware and cross-topic RRF boosts within the exact eligible pool
    if topic is not None and not eligibility_codes:
        topic_hits = [
            (cid, score) for cid, score in expanded_bm25
            if by_id[cid]["metadata"].get("topic") == topic
        ][:top_k]
        if topic_hits:
            lists.append(topic_hits)
            if topic == "programmes":
                lists.append(topic_hits)
        if topic == "scholarships" and _PROGRAMME_CODE.search(query):
            sch_rows = [
                (cid, score) for cid, score in expanded_bm25
                if by_id[cid]["metadata"].get("topic") == "scholarships"
                and ("tt:" in by_id[cid]["content"].lower() or "cap nhat thong tin" in fold_text(by_id[cid]["content"]))
            ][:top_k]
            if sch_rows:
                lists.append(sch_rows)
        if topic == "programmes" and any(cue in folded_query for cue in ("bao nhieu nganh", "tat ca", "co so", "dia diem")):
            campus_hits = [
                (cid, score) for cid, score in expanded_bm25
                if "dia diem hoc" in fold_text(by_id[cid]["content"])
            ][:2]
            catalogue_count_hits = [
                (cid, score) for cid, score in expanded_bm25
                if "nganh dao tao trinh do dai hoc" in fold_text(by_id[cid]["content"])
            ][:2]
            if campus_hits:
                lists.append(campus_hits)
            if catalogue_count_hits:
                lists.append(catalogue_count_hits)

    if broad_with_specific:
        code_hits = [
            (cid, score) for cid, score in base_bm25
            if eligibility_codes.intersection(programme_codes(by_id[cid]["content"], topic))
        ][:top_k]
        if code_hits:
            lists.append(code_hits)
            lists.append(code_hits)
        if topic in {"programmes", None} and re.search(
            r"\b(?:cac\s+nganh|danh\s+sach\s+nganh|nhung\s+nganh\s+nao|tat\s+ca.*nganh|bao\s+nhieu\s+nganh|"
            r"which\s+(?:undergraduate\s+)?programmes?|what\s+(?:undergraduate\s+)?programmes?|all\s+programmes?|offer)\b",
            user_folded_query,
        ):
            prog_raw = bm25.search("Mã xét tuyển Ngành đào tạo Số lượng tuyển sinh", len(eligible), eligible_ids=eligible)
            prog_list_hits = [
                (cid, sc) for cid, sc in prog_raw
                if by_id[cid]["metadata"].get("topic") == "programmes"
                and re.search(r"mã\s+(?:xét\s+tuyển|tuyển\s+sinh)\s*:", by_id[cid]["content"], re.I)
            ][:top_k]
            if prog_list_hits:
                lists.append(prog_list_hits)
        if topic in {"tuition", None} and re.search(
            r"\b(?:chia\s+lam\s+may\s+muc|may\s+muc|tiers?|hoc\s+phi.*cac\s+nganh|cac\s+nganh.*hoc\s+phi)\b",
            user_folded_query,
        ):
            tuition_raw = bm25.search("Mã tuyển sinh Học phí đồng", len(eligible), eligible_ids=eligible)
            tuition_list_hits = [
                (cid, sc) for cid, sc in tuition_raw
                if by_id[cid]["metadata"].get("topic") == "tuition"
                and "học phí" in by_id[cid]["content"].lower()
                and "mã tuyển sinh" in by_id[cid]["content"].lower()
            ][:top_k]
            if tuition_list_hits:
                lists.append(tuition_list_hits)

    if any(cue in user_folded_query for cue in ("ma truong", "ma co so", "school code")) and topic in {None, "applications"}:
        sc_raw = bm25.search("Mã cơ sở đào tạo trong tuyển sinh", min(len(eligible), max(top_k * 2, 12)), eligible_ids=eligible)
        sc_hits = [
            (cid, sc) for cid, sc in sc_raw
            if by_id[cid]["metadata"].get("topic") == "applications"
            and "mã cơ sở đào tạo" in by_id[cid]["content"].lower()
        ][:3]
        if sc_hits:
            lists.append(sc_hits)
            lists.append(sc_hits)

    # Overview/catalog/list queries benefit from prioritizing structured table & summary rows.
    if not eligibility_codes and re.search(
        r"\b(?:tong\s+hop|tat\s+ca|danh\s+sach|toan\s+bo|cac\s+(?:phuong\s+thuc|muc|loai|khoa|nganh)|"
        r"bang\s+(?:diem|hoc\s+phi)|thong\s+ke|overview|summary|list\s+all)\b",
        user_folded_query,
    ):
        summary_hits = [
            (cid, sc) for cid, sc in expanded_bm25
            if (
                "|" in by_id[cid]["content"]
                or "mã tuyển sinh" in by_id[cid]["content"].lower()
                or "phương thức" in by_id[cid]["content"].lower()
                or "học bổng" in by_id[cid]["content"].lower()
            )
            and (topic is None or by_id[cid]["metadata"].get("topic") == topic)
        ][:top_k]
        if summary_hits:
            lists.append(summary_hits)

    if any(m in user_folded_query for m in ("sat", "hsa")) and any(
        cue in user_folded_query for cue in ("nguong", "diem toi thieu", "diem san", "minimum score", "threshold")
    ):
        thresh_all = [
            (cid, score) for cid, score in bm25.search("Ngưỡng bảo đảm chất lượng đầu vào", len(eligible), eligible_ids=eligible)
            if by_id[cid]["metadata"].get("topic") == "entry_threshold"
        ]
        if thresh_all:
            # Round-robin across distinct threshold values + unified rule header so all tiers appear in top_k
            header_hits = [(cid, sc) for cid, sc in thresh_all if "thống nhất với tất cả" in by_id[cid]["content"].lower()][:1]
            by_tier: dict[str, list[tuple[str, float]]] = {}
            for cid, sc in thresh_all:
                m_val = re.search(r"Ngưỡng đầu vào:\s*([^\s|]+)", by_id[cid]["content"])
                if m_val:
                    by_tier.setdefault(m_val.group(1), []).append((cid, sc))
            diverse: list[tuple[str, float]] = list(header_hits)
            tier_lists = [by_tier[k] for k in sorted(by_tier.keys(), reverse=True)]
            idx_t = 0
            while len(diverse) < max(6, top_k) and any(idx_t < len(tl) for tl in tier_lists):
                for tl in tier_lists:
                    if idx_t < len(tl) and len(diverse) < max(6, top_k):
                        diverse.append(tl[idx_t])
                idx_t += 1
            lists.append(diverse or thresh_all[:max(6, top_k)])

    if "sat" in user_folded_query:
        sat_raw = bm25.search("xét tuyển theo SAT thời hạn sử dụng", min(len(eligible), max(top_k * 2, 16)), eligible_ids=eligible)
        sat_hits = [
            (cid, sc) for cid, sc in sat_raw
            if by_id[cid]["metadata"].get("topic") == "methods"
            and "sat" in fold_text(by_id[cid]["content"])
        ][:3]
        if sat_hits:
            lists.append(sat_hits)
            if "ielts" in user_folded_query or "toefl" in user_folded_query:
                lists.append(sat_hits)

    if ("hsa" in user_folded_query or "danh gia nang luc" in user_folded_query) and any(
        cue in user_folded_query for cue in ("nguong", "diem toi thieu", "diem san", "han", "bao lau", "moi nganh", "tat ca", "minimum score", "threshold")
    ):
        hsa_raw = bm25.search("xét tuyển theo kết quả thi HSA ĐHQGHN", min(len(eligible), max(top_k * 2, 16)), eligible_ids=eligible)
        hsa_hits = [
            (cid, sc) for cid, sc in hsa_raw
            if by_id[cid]["metadata"].get("topic") == "methods"
            and "2.2.2." in by_id[cid]["content"]
        ][:2]
        if hsa_hits:
            lists.append(hsa_hits)
            lists.append(hsa_hits)

    if any(cue in folded_query for cue in ("tuyen thang", "hoc sinh gioi", "hsg")):
        award_hits = [
            (cid, score) for cid, score in expanded_bm25
            if by_id[cid]["metadata"].get("topic") == "methods"
            and any(k in fold_text(by_id[cid]["content"]) for k in ("tuyen thang", "uu tien xet tuyen", "diem cong"))
        ][:max(6, top_k)]
        if not any("5.2." in by_id[cid]["content"] for cid, _ in award_hits):
            cap_raw = bm25.search("5.2. Điểm cộng tổng điểm cộng 10%", min(len(eligible), 8), eligible_ids=eligible)
            cap_hits = [
                (cid, sc) for cid, sc in cap_raw
                if by_id[cid]["metadata"].get("topic") == "methods" and "5.2." in by_id[cid]["content"]
            ][:1]
            award_hits.extend(cap_hits)
        if award_hits:
            lists.append(award_hits)
        if eligibility_codes and topic is None:
            prog_raw = bm25.search(
                "Mã xét tuyển " + " ".join(sorted(eligibility_codes)),
                min(len(eligible), max(top_k, 8)),
                eligible_ids=eligible,
            )
            prog_code_hits = [
                (cid, score) for cid, score in prog_raw
                if by_id[cid]["metadata"].get("topic") == "programmes"
                and eligibility_codes.intersection(programme_codes(by_id[cid]["content"], topic))
            ][:len(eligibility_codes)]
            if prog_code_hits:
                lists.append(prog_code_hits)
                lists.append(prog_code_hits)
                lists.append(prog_code_hits)

    ranking = reciprocal_rank_fusion(lists, top_k=top_k)
    return [by_id[key] for key, _ in ranking]
