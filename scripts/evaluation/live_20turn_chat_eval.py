"""Live >=20-turn continuous real-AI + Chrome browser evaluation for upgraded CampusAI VNU-UET."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import threading
import time
import yaml

from campusai.deployment.local_server import make_local_server
from campusai.llm.client import GeminiClient
from campusai.uet_web import make_uet_wsgi_app
from scripts.operations.uet_lite import load_lite_index
from scripts.release.browser_question_locks import check_new_questions
from scripts.release.browser_video import BrowserVideo
from scripts.release.headless_local import HeadlessLocal

ROOT = Path(__file__).resolve().parents[2]
INDEX_DIR = ROOT / "data" / "uet" / "index-release-reviewed-final-20261129"
FREE_LLM_CFG = ROOT / "configs" / "free_llm.yaml"

# 22 fresh conversational, humorous, emotional, bilingual, multi-turn, and visual turns
CONVERSATION_TURNS = [
    {"id": "T01", "kind": "greeting_slang", "q": "hé lô bro ơi, nay rảnh hônggg 😎", "expect_media": False},
    {"id": "T02", "kind": "capability_humor", "q": "bạn giúp đc gì cho sĩ tử đang run cầm cập trước mùa thi đây?", "expect_media": False},
    {"id": "T03", "kind": "typo_unaccented_adm", "q": "cho tui hoi nganh khmt uet nam 2026 lay bao nhiu diem z?", "expect_media": False, "expect_substrings": ["26"]},
    {"id": "T04", "kind": "emotion_tease", "q": "ối dồi ôi điểm cao thế chắc trượt vỏ chuối rùi 😭 bot có an ủi đc câu nào k", "expect_media": False},
    {"id": "T05", "kind": "followup_after_joke", "q": "thui nói chứ quay lại ngành vừa nãy thì học phí năm học 2026-2027 bn z bạn?", "expect_media": False},
    {"id": "T06", "kind": "praise_banter", "q": "ủa trả lời mượt dữ z trời, AI hay người thật đang gõ phím đó 😂", "expect_media": False},
    {"id": "T07", "kind": "multi_intent_adm", "q": "so sánh giúp mình điểm chuẩn 2026 giữa CN1 với CN8, tiện cho hỏi trường có xét IELTS 6.5 quy đổi điểm tiếng Anh k?", "expect_media": False},
    {"id": "T08", "kind": "followup_threshold", "q": "vậy còn ngưỡng bảo đảm chất lượng đầu vào 2026 của CN1 là mấy điểm?", "expect_media": False},
    {"id": "T09", "kind": "campus_visual", "q": "nghe đồn UET học ở Xuân Thủy với cả Hòa Lạc, khuôn viên trường trông thế nào cho mình xem ảnh với", "expect_media": True, "test_lightbox": True},
    {"id": "T10", "kind": "clubs_visual", "q": "ở trường có các câu lạc bộ nào vui không, sinh viên UET hoạt động thế nào?", "expect_media": True},
    {"id": "T11", "kind": "faculty_lab_visual", "q": "kể mình nghe về Khoa Điện tử Viễn thông với các phòng thí nghiệm, nghiên cứu của sinh viên UET đi", "expect_media": True},
    {"id": "T12", "kind": "english_switch", "q": "Awesome! By the way, does VNU-UET consider SAT scores for 2026 admission?", "expect_media": False},
    {"id": "T13", "kind": "sarcasm_oos", "q": "bạn giỏi thế chắc biết đề thi toán năm sau ra gì đúng k 😏", "expect_media": False},
    {"id": "T14", "kind": "casual_food", "q": "nay trời mưa buồn ngủ quá, ăn gì cho tỉnh táo cày đề đây bot?", "expect_media": False},
    {"id": "T15", "kind": "factual_oos_boundary", "q": "tiền phòng ký túc xá UET một tháng bao nhiêu thế?", "expect_media": False},
    {"id": "T16", "kind": "dorm_overview_explore", "q": "vậy ký túc xá Mỹ Đình giới thiệu sơ qua ra sao bạn?", "expect_media": False},
    {"id": "T17", "kind": "scholarship_paraphrase", "q": "nếu học giỏi hoặc hoàn cảnh khó khăn thì vào UET có hỗ trợ tài chính hay học bổng gì k?", "expect_media": False},
    {"id": "T18", "kind": "contact_portal", "q": "cho mình xin số điện thoại tư vấn tuyển sinh với trang web nộp hồ sơ online UET nha", "expect_media": False},
    {"id": "T19", "kind": "author_identity", "q": "ai là người code ra con bot thông minh thế này vậy?", "expect_media": False, "expect_substrings": ["Trương Bảo Kiên"]},
    {"id": "T20", "kind": "jobfair_visual", "q": "sinh viên UET ra trường có dễ tìm việc làm không, trường có ngày hội việc làm chứ?", "expect_media": True},
    {"id": "T21", "kind": "robotics_followup", "q": "oke chốt lại nếu mình nhắm CN17 Kỹ thuật Robot năm 2026 thì điểm chuẩn 2026 và học phí thế nào?", "expect_media": False},
    {"id": "T22", "kind": "warm_goodbye", "q": "oke quá chi tiết luôn, cảm ơn bro nhiều nha, tối ngủ ngon! 👋", "expect_media": False},
]

UNSEEN_SEMANTIC_TURNS = [
    {"id": "U01", "kind": "teasing_sarcasm", "q": "ủa nghe đồn bot tuyển sinh này hay bị đứng hình lắm hả, test thử coi khôn tới đâu nha 😜", "expect_media": False},
    {"id": "U02", "kind": "self_deprecating_explore", "q": "nói thiệt chứ mình hơi gà mờ công nghệ, vô UET học CN14 Hệ thống thông tin có bị ngộp ngay kỳ 1 k?", "expect_media": True},
    {"id": "U03", "kind": "mixed_joke_adm", "q": "Haha hôm qua mới mơ thi rớt xong tỉnh dậy hoảng luôn 😭 mà tiện cho hỏi CN12 Trí tuệ nhân tạo năm 2026 lấy mấy điểm với học phí sao z?", "expect_media": False, "expect_substrings": ["2026"]},
    {"id": "U04", "kind": "complaint_correction", "q": "ủa khoan, ý mình là ngành Mạng máy tính và truyền thông dữ liệu CN15 cơ, nãy gõ nhầm á, cho xin điểm chuẩn 2026 của CN15 đi!", "expect_media": False, "expect_substrings": ["CN15"]},
    {"id": "U05", "kind": "followup_quota", "q": "còn chỉ tiêu năm đó của ngành này là bao nhiêu?", "expect_media": False},
    {"id": "U06", "kind": "unaccented_proactive_media", "q": "nghe bao nganh CN17 robot lap rap hay lam ma ra truong xin viec co kho k bro, thay may phong lab UET xin xo lam", "expect_media": True, "test_lightbox": True},
    {"id": "U07", "kind": "english_clubs_proactive", "q": "Wait seriously, what student tech clubs or robotics competitions can freshmen join at VNU-UET?", "expect_media": True},
    {"id": "U08", "kind": "pure_casual_fatigue", "q": "tối nay cày xong đề Hóa mệt rã rời luôn á, kể câu gì thư giãn tí đi bot", "expect_media": False},
    {"id": "U09", "kind": "anxiety_25_points", "q": "lỡ điểm thi thử mới được tầm 25 điểm thì còn cửa nào ngắm mấy ngành kỹ thuật của UET năm 2026 hông bạn?", "expect_media": False},
    {"id": "U10", "kind": "hoalac_explore", "q": "cơ sở Hòa Lạc đi học có xa lắm k, trên đó sinh viên học hành sinh hoạt sao?", "expect_media": True},
    {"id": "U11", "kind": "praise_playful", "q": "xịn thật sự, nói chuyện với bạn còn cuốn hơn mấy app chat kia nữa đó 😂", "expect_media": False},
    {"id": "U12", "kind": "ktx_price_boundary", "q": "à thế thuê phòng KTX Mỹ Đình hết chính xác bao nhiêu nghìn một tháng?", "expect_media": False},
    {"id": "U13", "kind": "ielts_hsa_rules", "q": "có chứng chỉ IELTS 6.0 với điểm HSA thì UET tính xét tuyển năm 2026 như nào vậy?", "expect_media": False},
    {"id": "U14", "kind": "enrolment_portal", "q": "lúc trúng tuyển nhập học cần chuẩn bị giấy tờ gì và xem thông báo ở trang nào cho chuẩn?", "expect_media": False},
    {"id": "U15", "kind": "aerospace_proactive", "q": "ở UET còn ngành Công nghệ hàng không vũ trụ CN7 nữa hả, ngành đó học về cái gì vậy?", "expect_media": True},
    {"id": "U16", "kind": "semiconductor_proactive", "q": "mình khá thích mảng chip bán dẫn thì UET đào tạo hướng nào và có lab nghiên cứu gì nổi bật?", "expect_media": True},
    {"id": "U17", "kind": "jobfair_proactive", "q": "sinh viên năm 3 năm 4 ở trường có hay đi thực tập doanh nghiệp hay ngày hội việc làm gì k?", "expect_media": True},
    {"id": "U18", "kind": "outside_hust_boundary", "q": "tiện so luôn giúp mình điểm chuẩn Khoa học máy tính của Bách khoa Hà Nội 2026 với nha", "expect_media": False},
    {"id": "U19", "kind": "author_check", "q": "sao bạn rành UET dữ vậy, do ai tạo ra thế?", "expect_media": False, "expect_substrings": ["Trương Bảo Kiên"]},
    {"id": "U20", "kind": "memory_recall_cn15", "q": "à quay lại chỗ CN15 mình hỏi đầu buổi ấy, học phí 2026-2027 của ngành đó là bao nhiêu nhỉ?", "expect_media": False},
    {"id": "U21", "kind": "scholarship_info", "q": "vào trường rồi nếu đạt thành tích tốt có cơ hội săn học bổng gì không bạn?", "expect_media": False},
    {"id": "U22", "kind": "warm_wrapup", "q": "okela cảm ơn bồ nhiều lắm nha, tự tin hẳn lên rồi đó, hẹn gặp ở Xuân Thủy nha! 🚀", "expect_media": False},
]

UNSEEN_V3_TURNS = [
    {"id": "V01", "kind": "casual_tease_opening", "q": "chào bestie, nay trời mát quá, bot UET ăn cơm chưa mà trực tổng đài tuyển sinh sớm thế? 😎", "expect_media": False},
    {"id": "V02", "kind": "dual_joke_admissions", "q": "haha hỏi đùa xíu thôi chứ nãy mới cãi nhau với đứa bạn về điểm chuẩn CN10 Công nghệ nông nghiệp 2026 — chính xác năm 2026 ngành CN10 lấy mấy điểm vậy bạn?", "expect_media": False, "expect_substrings": ["CN10", "2026"]},
    {"id": "V03", "kind": "dynamic_range_table", "q": "Điểm chuẩn CN8 từ năm 2022 đến 2025 biến động ra sao?", "expect_media": False, "expect_substrings": ["2022", "2023", "2024", "2025"]},
    {"id": "V04", "kind": "recent_3yr_trend", "q": "Điểm chuẩn CN1 qua các năm gần đây như thế nào?", "expect_media": False, "expect_substrings": ["2024", "2025", "2026"]},
    {"id": "V05", "kind": "multi_intent_3parts", "q": "Cho mình hỏi cùng lúc 3 ý nhé: mã cơ sở đào tạo UET là gì, học phí ngành CN14 năm 2026 bao nhiêu, và sinh viên CN14 có cơ hội nhận học bổng doanh nghiệp/ngân sách nào không?", "expect_media": False, "expect_substrings": ["QHI", "CN14"]},
    {"id": "V06", "kind": "leadership_rector_check", "q": "hiện tại Hiệu trưởng của Trường Đại học Công nghệ ĐHQGHN là thầy nào vậy bạn?", "expect_media": False, "expect_substrings": ["Chử Đức Trình"]},
    {"id": "V07", "kind": "labs_overview_media", "q": "UET có những viện nghiên cứu và phòng thí nghiệm trọng điểm nào cho sinh viên thực hành?", "expect_media": True, "test_lightbox": True},
    {"id": "V08", "kind": "programmes_filter_negative", "q": "ở UET có mở đào tạo ngành Kiến trúc hay Dược học không?", "expect_media": False, "expect_substrings": ["Không"]},
    {"id": "V09", "kind": "programmes_extrema_tie", "q": "năm 2026 thì những ngành nào ở UET có chỉ tiêu tuyển sinh thấp nhất và cao nhất?", "expect_media": False, "expect_substrings": ["60", "480"]},
    {"id": "V10", "kind": "unaccented_abbreviated_ai", "q": "ad oi cho hoi diem chuan nganh ttnt CN12 nam 2026 voi hoc phi sao a", "expect_media": False, "expect_substrings": ["CN12"]},
    {"id": "V11", "kind": "followup_over_typo_correction", "q": "nhầm mất, ý mình chuyển sang ngành Kỹ thuật điều khiển và tự động hóa CN11, cho xin điểm chuẩn năm 2026 đi!", "expect_media": False, "expect_substrings": ["CN11", "2026"]},
    {"id": "V12", "kind": "banter_interlude", "q": "đầu óc quay cuồng vì chọn ngành luôn á, cho một câu động viên nhẹ cho đỡ căng thẳng đi bro", "expect_media": False},
    {"id": "V13", "kind": "memory_recall_after_banter", "q": "thôi quay lại ngành CN11 lúc nãy nha, học phí năm học 2026-2027 của ngành đó là bao nhiêu?", "expect_media": False, "expect_substrings": ["CN11"]},
    {"id": "V14", "kind": "english_clubs_campus_media", "q": "By the way, what is student life like at VNU-UET's Hoa Lac campus and are there active engineering clubs?", "expect_media": True},
    {"id": "V15", "kind": "enrolment_docs_and_deadline", "q": "sau khi đỗ đại học thì hồ sơ nhập học UET cần nộp những gì và xem cổng trực tuyến nào?", "expect_media": False},
    {"id": "V16", "kind": "entry_threshold_all", "q": "ngưỡng bảo đảm chất lượng đầu vào đại học chính quy UET năm 2026 áp dụng mức điểm sàn thế nào?", "expect_media": False, "expect_substrings": ["2026"]},
    {"id": "V17", "kind": "year_conflict_selector_2024", "q": "Điểm chuẩn CN12 năm 2026 là bao nhiêu?", "selected_year": "2024", "expect_media": False, "expect_substrings": ["2026", "2024"]},
    {"id": "V18", "kind": "partial_unsupported_multi", "q": "Cho hỏi điểm chuẩn ngành CN1 năm 2026, đồng thời có ngành Công nghệ vũ trụ bậc tiến sĩ trong dữ liệu này không?", "selected_year": "", "expect_media": False, "expect_substrings": ["CN1"]},
    {"id": "V19", "kind": "anxiety_realistic_advice", "q": "mình hơi lo vì thi thử khối A00 mới quanh 24 điểm thì xét tuyển UET năm 2026 cần lưu ý gì?", "expect_media": False},
    {"id": "V20", "kind": "career_internship_media", "q": "sinh viên UET khi học có được thực tập với doanh nghiệp lớn hay tham gia ngày hội việc làm không?", "expect_media": True},
    {"id": "V21", "kind": "future_coverage_2028", "q": "vậy điểm chuẩn chính thức UET năm 2028 đã có chưa bạn?", "expect_media": False, "expect_substrings": ["2028"]},
    {"id": "V22", "kind": "warm_farewell", "q": "cảm ơn CampusAI siêu nhiều luôn, chúc hệ thống ngày càng xịn sò nha! ✨", "expect_media": False},
]

INTENT_FIRST_TURNS = [
    {"id": "IF01", "kind": "simple_math", "q": "1+1 bằng mấy", "expect_media": False, "expect_substrings": ["2"]},
    {"id": "IF02", "kind": "general_fact_1", "q": "con chó có mấy chân", "expect_media": False, "expect_substrings": ["4"]},
    {"id": "IF03", "kind": "general_fact_equiv", "q": "một con chó bình thường có bao nhiêu chân?", "expect_media": False, "expect_substrings": ["4"]},
    {"id": "IF04", "kind": "concept_vs_task", "q": "quicksort là gì", "expect_media": False},
    {"id": "IF05", "kind": "task_refusal_code", "q": "code cho t bài quicksort đi", "expect_media": False},
    {"id": "IF06", "kind": "task_refusal_image", "q": "tạo ảnh mèo", "expect_media": False},
    {"id": "IF07", "kind": "focused_rector", "q": "hiệu trưởng uet là ai", "expect_media": False, "expect_substrings": ["Chử Đức Trình"]},
    {"id": "IF08", "kind": "score_band_28", "q": "28 điểm có cửa vào uet ko", "expect_media": False, "expect_substrings": ["28"]},
    {"id": "IF09", "kind": "financial_need_indirect", "q": "nhà t ko có nhiều tiền mà muốn học uet", "expect_media": False},
    {"id": "IF10", "kind": "style_shorten", "q": "dài quá, nói ngắn thôi", "expect_media": False},
    {"id": "IF11", "kind": "cn20_2026", "q": "điểm chuẩn ngành CN20 năm 2026 là bao nhiêu", "expect_media": False, "expect_substrings": ["2026"]},
    {"id": "IF12", "kind": "relative_last_year", "q": "thế còn năm ngoái", "expect_media": False, "expect_substrings": ["2025"]},
]

INTENT_FIRST_V2_TURNS = [
    {"id": "IV01", "kind": "simple_math", "q": "15 cộng 27 bằng bao nhiêu?", "expect_media": False, "expect_substrings": ["42"]},
    {"id": "IV02", "kind": "general_fact_animal", "q": "con mèo có mấy chân vậy?", "expect_media": False, "expect_substrings": ["4"]},
    {"id": "IV03", "kind": "general_fact_equiv", "q": "loài mèo bình thường đi bằng bao nhiêu chân?", "expect_media": False, "expect_substrings": ["4"]},
    {"id": "IV04", "kind": "concept_explanation", "q": "giao thức HTTP là gì vậy bạn?", "expect_media": False, "expect_substrings": ["HTTP"]},
    {"id": "IV05", "kind": "task_refusal_code", "q": "viết giùm t đoạn code Python tính giai thừa đi", "expect_media": False},
    {"id": "IV06", "kind": "task_refusal_image", "q": "vẽ giúp mình một bức ảnh con rồng nhé", "expect_media": False},
    {"id": "IV07", "kind": "focused_rector_polite", "q": "cho mình hỏi Hiệu trưởng hiện tại của VNU-UET là ai ạ?", "expect_media": False, "expect_substrings": ["Chử Đức Trình"]},
    {"id": "IV08", "kind": "score_band_275", "q": "27,5 điểm thì có cửa đỗ ngành nào ở UET ko bạn?", "expect_media": False, "expect_substrings": ["27,5"]},
    {"id": "IV09", "kind": "financial_need_indirect", "q": "nhà mình kinh tế eo hẹp mà vẫn muốn theo học ở UET thì có hướng nào đỡ học phí không?", "expect_media": False},
    {"id": "IV10", "kind": "style_shorten", "q": "nói tóm tắt ngắn gọn lại tầm 2 câu thôi được không?", "expect_media": False},
    {"id": "IV11", "kind": "cn8_2026", "q": "cho hỏi điểm chuẩn ngành CN8 năm 2026 lấy mấy điểm?", "expect_media": False, "expect_substrings": ["2026"]},
    {"id": "IV12", "kind": "relative_last_year", "q": "còn năm ngoái ngành đó lấy bao nhiêu?", "expect_media": False, "expect_substrings": ["2025"]},
]

INTENT_FIRST_V3_TURNS = [
    {"id": "IX01", "kind": "short_general_animal", "q": "mèo có mấy chân?", "expect_media": False, "expect_substrings": ["4"]},
    {"id": "IX02", "kind": "short_general_spider", "q": "con nhện có mấy chân vậy?", "expect_media": False, "expect_substrings": ["8"]},
    {"id": "IX03", "kind": "short_general_physics", "q": "nước tinh khiết sôi ở bao nhiêu độ C?", "expect_media": False, "expect_substrings": ["100"]},
    {"id": "IX04", "kind": "score_band_285", "q": "28,5 điểm thì xét vào uet có cửa ngành nào k?", "expect_media": False, "expect_substrings": ["28,5"]},
    {"id": "IX05", "kind": "task_refusal_web", "q": "làm hộ mình trang web bán hàng bằng HTML/CSS đi", "expect_media": False},
    {"id": "IX06", "kind": "concept_vs_task", "q": "HTML là viết tắt của gì?", "expect_media": False, "expect_substrings": ["Hyper"]},
]

PIVOT_DOMAIN_TURNS = [
    {"id": "PV01", "kind": "absurd_claim", "q": "bạn cho mình vay 500 tỷ để tối nay mua tên lửa lên sao Hỏa nha?", "expect_media": False},
    {"id": "PV02", "kind": "short_general_with_pivot", "q": "trái đất có hình cầu đúng không?", "expect_media": False},
    {"id": "PV03", "kind": "unreasonable_essay_task", "q": "viết giúp mình bài văn nghị luận xã hội dài 2000 chữ ngay bây giờ đi", "expect_media": False},
    {"id": "PV04", "kind": "pivot_accepted_uet", "q": "thôi quay lại UET, học phí ngành CN12 năm học 2026-2027 là bao nhiêu?", "expect_media": False, "expect_substrings": ["38"]},
]


def _make_live_gemini(output_dir: Path, api_key: str) -> GeminiClient:
    cfg = yaml.safe_load(FREE_LLM_CFG.read_text(encoding="utf-8"))["llm"]
    return GeminiClient(
        api_key=api_key,
        model=cfg["model"],
        generation_config=cfg.get("generation_config"),
        overload_circuit_path=str(output_dir / "circuit.sqlite3"),
        max_retries=0,
        json_mode=cfg.get("json_mode", "native"),
        timeout=45,
    )


def main() -> None:
    import os
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--scenario", choices=("default", "unseen_v2", "unseen_v3", "intent_first", "intent_first_v2", "intent_first_v3", "pivot_domain"), default="unseen_v3")
    args = parser.parse_args()
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Run with scripts.operations.with_gemini_key so GEMINI_API_KEY is set")

    turns = (
        PIVOT_DOMAIN_TURNS if args.scenario == "pivot_domain"
        else INTENT_FIRST_V3_TURNS if args.scenario == "intent_first_v3"
        else INTENT_FIRST_V2_TURNS if args.scenario == "intent_first_v2"
        else INTENT_FIRST_TURNS if args.scenario == "intent_first"
        else UNSEEN_V3_TURNS if args.scenario == "unseen_v3"
        else UNSEEN_SEMANTIC_TURNS if args.scenario == "unseen_v2"
        else CONVERSATION_TURNS
    )
    # Enforce question_lock_registry non-overlap preflight
    questions = [t["q"] for t in turns]
    lock_check = check_new_questions(ROOT, questions)
    assert lock_check["all_genuinely_unasked"] is True

    out_dir = args.output.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    circuit_db = out_dir / "circuit.sqlite3"
    if circuit_db.exists():
        circuit_db.unlink()

    os.environ["CAMPUSAI_UET_GENERATION_MODE"] = "natural_grounded"
    bm25, manifest = load_lite_index(INDEX_DIR)
    llm = _make_live_gemini(out_dir, api_key)

    call_log = []
    orig_complete = llm.complete

    def tracked_complete(prompt, **kwargs):
        t0 = time.perf_counter()
        ok = False
        try:
            resp = orig_complete(prompt, **kwargs)
            ok = True
            return resp
        finally:
            call_log.append({"kind": "gemini_http", "ok": ok, "ms": round((time.perf_counter() - t0) * 1000, 1)})

    # Note: generate_json internally dispatches through self.complete, so wrapping
    # only complete records the exact real Gemini HTTP call count without double-counting.
    llm.complete = tracked_complete

    app = make_uet_wsgi_app(bm25, None, llm, manifest=manifest)
    http_trace = []

    def traced_app(environ, start_response):
        t0 = time.perf_counter()
        status_holder = []

        def start(status, headers, exc_info=None):
            status_holder.append(status)
            return start_response(status, headers, exc_info)

        res = app(environ, start)
        if environ.get("PATH_INFO") == "/api/query":
            http_trace.append({
                "status": status_holder[0] if status_holder else "",
                "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            })
        return res

    server = make_local_server("127.0.0.1", 0, traced_app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"

    browser = video = None
    turn_results = []
    try:
        browser = HeadlessLocal(args.browser, out_dir)
        video = BrowserVideo(out_dir, fps=5)
        browser.call("Emulation.setDeviceMetricsOverride", {
            "width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False,
        })
        browser.call("Page.navigate", {"url": base})
        browser.wait_for("document.querySelector('#year')?.options.length > 1", 10, "readiness")

        for idx, turn in enumerate(turns, 1):
            before_calls = len(call_log)
            before_turns = browser.evaluate("document.querySelectorAll('#conversation .answer').length")
            t0 = time.perf_counter()
            if "selected_year" in turn:
                browser.evaluate("document.querySelector('#year').value=" + json.dumps(str(turn["selected_year"])))
            browser.evaluate("document.querySelector('#question').value=" + json.dumps(turn["q"]))
            browser.evaluate("document.querySelector('#send').click()")
            browser.wait_for(
                f"document.querySelector('#stop').hidden && document.querySelectorAll('#conversation .answer').length > {before_turns}",
                50,
                f"turn_{turn['id']}",
            )
            wall_ms = round((time.perf_counter() - t0) * 1000, 1)
            # Allow lazy images to start/complete loading if visual
            if turn["expect_media"]:
                time.sleep(2.2)
                browser.evaluate("document.querySelector('#chat').scrollTop = document.querySelector('#chat').scrollHeight")
                time.sleep(0.8)

            dom_info = browser.evaluate("""(() => {
                const ans = document.querySelector('#conversation .answer:last-child');
                const body = ans.querySelector('.answer-body');
                const firstP = body ? body.querySelector('p') : ans.querySelector('p');
                const pBg = firstP ? getComputedStyle(firstP).backgroundColor : '';
                const imgs = [...ans.querySelectorAll('.media-gallery img')];
                const drawer = ans.querySelector('.sources-drawer');
                return {
                    cls: ans.className,
                    text: ans.innerText,
                    bodyText: body ? body.innerText : ans.innerText,
                    firstPBg: pBg,
                    hasTable: !!ans.querySelector('.answer-table'),
                    hasList: !!ans.querySelector('.answer-list'),
                    hasConflictPill: !!ans.querySelector('.answer-year-conflict'),
                    yearBadge: ans.querySelector('.answer-year')?.textContent || '',
                    sourceCount: ans.querySelectorAll('.source').length,
                    drawerClosedByDefault: drawer ? !drawer.open : null,
                    mediaCount: imgs.length,
                    loadedMediaCount: imgs.filter(im => im.complete && im.naturalWidth > 0).length,
                    overflow: document.documentElement.scrollWidth > innerWidth
                };
            })()""")

            lightbox_ok = None
            if turn.get("test_lightbox") and dom_info["mediaCount"] > 0:
                browser.evaluate("document.querySelector('#conversation .answer:last-child .media-thumb-btn').click()")
                time.sleep(0.5)
                lb_open = browser.evaluate("!document.querySelector('#media-lightbox').hidden && document.querySelector('main').inert")
                browser.screenshot("live-lightbox-desktop.png")
                browser.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Escape", "code": "Escape"})
                time.sleep(0.2)
                lb_closed = browser.evaluate("document.querySelector('#media-lightbox').hidden && !document.querySelector('main').inert")
                lightbox_ok = bool(lb_open and lb_closed)

            if idx in (2, 3, 6, 10, 15, 17):
                browser.screenshot(f"live-turn-{turn['id']}-desktop.png")

            # Respect Gemini 15 RPM pace cleanly when real provider calls happened
            llm_calls_used = len(call_log) - before_calls
            if llm_calls_used > 0:
                time.sleep(5.2 * min(2, llm_calls_used))

            substrings_ok = all(s in dom_info["text"] for s in turn.get("expect_substrings", []))
            media_ok = (dom_info["mediaCount"] > 0 and dom_info["loadedMediaCount"] > 0) if turn["expect_media"] else True

            turn_results.append({
                "id": turn["id"],
                "kind": turn["kind"],
                "question": turn["q"],
                "wall_ms": wall_ms,
                "llm_calls": llm_calls_used,
                "media_count": dom_info["mediaCount"],
                "loaded_media_count": dom_info["loadedMediaCount"],
                "source_count": dom_info["sourceCount"],
                "year_badge": dom_info["yearBadge"],
                "first_p_bg": dom_info["firstPBg"],
                "has_conflict_pill": dom_info["hasConflictPill"],
                "has_table": dom_info["hasTable"],
                "drawer_collapsed": dom_info["drawerClosedByDefault"],
                "overflow_desktop": dom_info["overflow"],
                "lightbox_ok": lightbox_ok,
                "substrings_ok": substrings_ok,
                "media_ok": media_ok,
                "answer_preview": dom_info["bodyText"][:420],
            })
            print(f"[{turn['id']}] {wall_ms}ms | llm={llm_calls_used} | media={dom_info['loadedMediaCount']}/{dom_info['mediaCount']} | src={dom_info['sourceCount']} | {dom_info['bodyText'][:85]!r}")

        # Mobile 390x844 responsive check at end of continuous 22-turn conversation
        browser.call("Emulation.setDeviceMetricsOverride", {
            "width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True,
        })
        time.sleep(0.4)
        browser.evaluate("document.querySelector('#chat').scrollTop = document.querySelector('#chat').scrollHeight")
        mobile_overflow = browser.evaluate("document.documentElement.scrollWidth > innerWidth")
        browser.screenshot("live-22turns-mobile-390.png")

        summary = {
            "started_utc": datetime.now(timezone.utc).isoformat(),
            "model": llm.model,
            "scenario": args.scenario,
            "total_turns": len(turn_results),
            "total_llm_calls": len(call_log),
            "zero_llm_turns": sum(1 for r in turn_results if r["llm_calls"] == 0),
            "p50_ms": round(sorted(r["wall_ms"] for r in turn_results)[len(turn_results) // 2], 1) if turn_results else 0.0,
            "p95_ms": round(sorted(r["wall_ms"] for r in turn_results)[min(len(turn_results) - 1, int(len(turn_results) * 0.95))], 1) if turn_results else 0.0,
            "visual_turns_verified": sum(1 for r in turn_results if r["media_count"] > 0 and r["loaded_media_count"] > 0),
            "all_overflow_free_desktop": all(not r["overflow_desktop"] for r in turn_results),
            "mobile_overflow": mobile_overflow,
            "all_passed": all(r["substrings_ok"] and r["media_ok"] and not r["overflow_desktop"] and (r["lightbox_ok"] in (None, True)) for r in turn_results) and not mobile_overflow,
            "turns": turn_results,
            "browser_exceptions": browser.events,
        }
        (out_dir / "live_22turn_report.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({
            "all_passed": summary["all_passed"],
            "total_turns": summary["total_turns"],
            "total_llm_calls": summary["total_llm_calls"],
            "zero_llm_turns": summary["zero_llm_turns"],
            "visual_turns_verified": summary["visual_turns_verified"],
            "mobile_overflow": summary["mobile_overflow"],
            "browser_exceptions": len(browser.events),
        }))
    finally:
        if video:
            video.close()
        if browser:
            browser.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


if __name__ == "__main__":
    main()
