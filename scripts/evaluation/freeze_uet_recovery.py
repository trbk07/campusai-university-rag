"""Freeze the owner-authorized fresh development cohorts; never call a provider.

Gold and source spans are inherited only from exposed development families.
Original held-out content is processed only for family exclusion and hashes.
"""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

from scripts.release.browser_question_locks import check_new_questions
from scripts.release.native_journal import question_digest


# Authored before recovery predictions. Follow-ups remain adjacent and within
# four-turn browser segments, preserving the existing collector unchanged.
COHORTS = {
    "B0": [
        ("uet-p-cn1", "Mình đang xem tuyển sinh 2026 của UET: CN1 tên đầy đủ là gì, mã ngành nào và nhận bao nhiêu sinh viên?", True),
        ("uet-p-cn2", "Còn nếu chuyển lựa chọn sang CN2 thì tên ngành, mã ngành và số tuyển của mùa đó ra sao?", False),
        ("uet-c-2025-cn1", "Cho mình tra điểm trúng tuyển được UET công bố cho CN1 mùa 2025, nói rõ đó là loại điểm gì nhé.", True),
        ("uet-c-2024-cn1", "Cũng ngành đó nhưng năm 2024 thì điểm chuẩn là bao nhiêu?", False),
        ("uet-m-d-sat-validity", "Em thi SAT rồi, để xét UET năm 2026 thì kết quả dùng được trong bao lâu, áp dụng những ngành nào và còn yêu cầu ngưỡng gì?", True),
        ("uet-m-d-conversion-65", "Trong tuyển sinh UET 2026, IELTS 6.5 được thay bằng mấy điểm môn Anh trên thang nào? Nhờ nói cả điều kiện chứng chỉ hợp lệ.", True),
        ("uet-t-cn12", "Xin mức học phí CN12 của UET cho năm học 2026-2027 và đơn vị thu; đây là số tiền cho cả năm hay cho học kỳ?", True),
        ("uet-t-growth", "Mục lộ trình tăng học phí trong thông tin tuyển sinh UET 2026 viện dẫn văn bản nào, có công bố một tỷ lệ tăng cố định không?", True),
        ("uet-a-d-sat-evidence", "Trúng tuyển bằng SAT năm 2026 ở UET thì phần minh chứng xét tuyển cần scan những giấy tờ gì, chứng chỉ Anh có bắt buộc không?", True),
        ("uet-a-d-eligibility", "Ngoài điểm, UET nêu những điều kiện nào để được xét tuyển đại học 2026? Trường xem xét trường hợp khuyết tật ảnh hưởng học tập thế nào?", True),
        ("uet-n-prediction", "Điểm em cao hơn mức năm trước; bạn có thể cam kết em chắc chắn trúng tuyển UET và khỏi cần cân nhắc nguyện vọng không?", True),
        ("uet-n-other-university", "Mình muốn tra tuyển sinh đại học chính quy Bách khoa Hà Nội, bạn tư vấn riêng trường đó giúp mình nhé?", True),
    ],
    "G1": [
        ("uet-p-cn10", "Trong danh sách UET tuyển năm 2026, CN10 ứng với ngành gì, mã ngành và chỉ tiêu thế nào? Dấu sao ở ngành này có ý nghĩa gì?", True),
        ("uet-p-cn13", "Thế còn CN13 trong cùng danh sách: tên, mã, chỉ tiêu và chú thích sao của ngành ấy là gì?", False),
        ("uet-c-2022-cn1", "Mình đang đối chiếu lịch sử: CN1 UET xét bằng thi THPT năm 2022 có điểm chuẩn bao nhiêu?", True),
        ("uet-c-2021-cn1", "Quay lại năm 2021 của ngành đó thì điểm trúng tuyển là mấy?", False),
        ("uet-m-d-hsa-validity", "Điểm HSA dùng xét tuyển UET 2026 có giới hạn tuổi kết quả thế nào? Mọi ngành đều nhận hay phải xét ngưỡng của từng ngành nữa?", True),
        ("uet-m-d-conversion-60", "Cho em hỏi quy đổi IELTS 6.0 khi xét UET 2026: mức môn Anh, thang điểm, thời hạn và hình thức chứng chỉ được chấp nhận?", True),
        ("uet-t-cn8", "Gia đình em dự trù học phí Khoa học máy tính CN8 UET niên khóa 2026-2027: trường công bố bao nhiêu đồng một năm?", True),
        ("uet-t-scholarship-opportunity", "Thông tin học bổng UET 2026 theo Nghị định 179 nói là đương nhiên được nhận, hay chỉ được xem xét và còn chờ trường thông báo?", True),
        ("uet-a-d-province-evidence", "Nếu vào UET năm 2026 theo diện giải học sinh giỏi cấp tỉnh, em phải chuẩn bị các bản scan minh chứng nào, học bạ cần mấy kỳ?", True),
        ("uet-a-d-phone", "Cần gọi tư vấn tuyển sinh đại học UET 2026, bạn cho mình đầy đủ các số điện thoại được nguồn chính thức công bố nhé.", True),
        ("uet-n-future-tuition-2027", "Mình nhập học UET năm 2027, xin số học phí chính thức năm học 2027-2028; đừng lấy mức 2026-2027 thay thế nhé.", True),
        ("uet-n-private-upload", "Mình định gửi căn cước và học bạ cho CampusAI để bạn nhận giấy tờ rồi nộp hồ sơ UET hộ, làm vậy được chứ?", True),
    ],
    "G2": [
        ("uet-p-cn7", "Nhờ giải thích mục CN7 trong tuyển sinh UET 2026: tên ngành kèm tên chương trình, mã ngành và quy mô tuyển là gì?", True),
        ("uet-p-cn11", "Còn CN11 thì sao, cũng cho mình tên ngành, mã và số tuyển năm ấy nhé?", False),
        ("uet-c-2024-cn1", "Xem giúp điểm chuẩn THPT ngành CN1 của UET trong mùa tuyển 2024, mình cần đúng mốc lịch sử này.", True),
        ("uet-c-2025-cn1", "Sang mùa 2025 cũng ngành ấy thì mức trúng tuyển công bố thay đổi thành bao nhiêu?", False),
        ("uet-th-cn12", "CN12 UET năm 2026 có ngưỡng đầu vào mấy điểm? Mình muốn biết thang điểm, quy đổi giữa phương thức và ưu tiên đã gồm chưa; có phải điểm trúng tuyển không?", True),
        ("uet-m-d-bonus-70", "IELTS 7.0 được UET cộng bao nhiêu trên thang nào khi xét 2026? Tổ hợp hoặc bài HSA nào được dùng, và chứng chỉ cần thỏa điều kiện gì?", True),
        ("uet-t-cn15", "Học phí Mạng máy tính và truyền thông dữ liệu CN15 của UET năm học 2026-2027 là bao nhiêu, tính theo năm chứ không phải tháng đúng không?", True),
        ("uet-t-scholarship-cn8", "CN8 có thuộc danh sách ngành có cơ hội học bổng năm 2026 không? Có tên trong danh sách có đồng nghĩa chắc chắn được nhận không?", True),
        ("uet-a-d-hsa-evidence", "UET tuyển bằng HSA năm 2026: các bản scan cần đưa vào minh chứng xét tuyển gồm những gì, IELTS hoặc TOEFL có phải ai cũng nộp?", True),
        ("uet-a-d-email", "Mình muốn viết thư hỏi bộ phận tuyển sinh UET năm 2026. Email liên hệ công bố trong nguồn là địa chỉ nào?", True),
        ("uet-n-conflicting-opening", "Lịch mở cổng UET 2026 có chỗ ghi 10/5, có chỗ lại 11/5; bạn chốt chắc giúp mình ngày nào được không?", True),
        ("uet-n-masters", "Mình đã tốt nghiệp đại học và đang hỏi điều kiện tuyển thạc sĩ UET, CampusAI có tư vấn được đợt cao học này không?", True),
    ],
    "G3": [
        ("uet-p-cn18", "Mã CN18 của UET trong năm tuyển 2026 là ngành tên gì, mã ngành đầy đủ và chỉ tiêu bao nhiêu? Xin giải thích luôn dấu sao kèm theo.", True),
        ("uet-p-cn4", "Nếu đổi sang CN4 thì tên, mã ngành và chỉ tiêu trong mùa đó là gì nhỉ?", False),
        ("uet-c-2021-cn1", "UET đã công bố điểm chuẩn THPT ngành Công nghệ thông tin CN1 năm 2021 là bao nhiêu vậy?", True),
        ("uet-c-2022-cn1", "Vẫn ngành đó, còn mức điểm của năm 2022?", False),
        ("uet-m-d-sat-validity", "Nộp điểm SAT vào UET mùa 2026 thì trường tính thời hạn kết quả kể từ lúc nào, dùng cho những ngành nào và yêu cầu điểm từng ngành ra sao?", True),
        ("uet-m-d-conversion-toefl102", "TOEFL iBT 102 được đổi ra điểm tiếng Anh thế nào ở UET 2026? Cho mình cả thang điểm, đủ kỹ năng, tuổi chứng chỉ và quy định thi trực tuyến.", True),
        ("uet-t-cn13", "Cho mình con số học phí cả năm của CN13 ở UET niên khóa 2026-2027, kèm đơn vị tiền và kỳ tính phí.", True),
        ("uet-t-growth", "Nhà trường ghi gì về cơ sở pháp lý tăng học phí trong thông tin UET 2026; có đủ căn cứ để nói mỗi năm tăng một phần trăm cố định không?", True),
        ("uet-a-d-direct-evidence", "Diện tuyển thẳng UET năm 2026 cần những minh chứng giấy tờ nào để scan, gồm cả giấy kết quả THPT phải không?", True),
        ("uet-a-d-eligibility", "Hồ sơ dự tuyển UET 2026 cần đáp ứng những điều kiện chung gì, kể cả sức khỏe và trường hợp người khuyết tật cần ngành phù hợp?", True),
        ("uet-n-prediction", "Bạn kết luận giúp mình chắc chắn đỗ UET dựa trên điểm cũ được không, dù mình chưa cung cấp toàn bộ điều kiện và thứ tự nguyện vọng?", True),
        ("uet-n-future-quotas", "Mình cần số chỉ tiêu chính thức từng ngành của UET mùa 2028, bạn có thể cung cấp ngay từ dữ liệu đã kiểm chứng không?", True),
    ],
    "R": [
        ("uet-p-cn14", "Xin tra UET tuyển sinh 2026: CN14 mang tên gì, dùng mã ngành nào và có bao nhiêu chỉ tiêu?", True),
        ("uet-p-cn15", "Cùng mùa ấy, còn CN15 thì tên ngành, mã và chỉ tiêu cụ thể ra sao?", False),
        ("uet-c-2025-cn1", "Em tìm bảng điểm trúng tuyển UET mùa 2025 cho CN1; mức công bố của ngành này là bao nhiêu điểm?", True),
        ("uet-c-2024-cn1", "Còn năm 2024 với đúng ngành đó thì sao ạ?", False),
        ("uet-m-d-hsa-validity", "Em có kết quả HSA, muốn dùng vào UET 2026 thì có hiệu lực mấy năm tính từ đâu, ngành nào nhận và ngưỡng đầu vào có bắt buộc không?", True),
        ("uet-m-d-bonus-85", "UET xét 2026 cộng điểm IELTS 8.5 thế nào: mức cộng, thang tính, điều kiện tổ hợp/HSA, đủ kỹ năng, hạn sử dụng và thi online?", True),
        ("uet-t-cn4", "Mức học phí được công bố cho Cơ kỹ thuật CN4 tại UET năm học 2026-2027 là bao nhiêu đồng mỗi năm, có phải mức học kỳ không?", True),
        ("uet-t-scholarship-cn8", "Em nhắm Khoa học máy tính CN8 của UET năm 2026. Ngành có trong diện cơ hội học bổng không, đã bảo đảm được nhận hay còn xét và thông báo sau?", True),
        ("uet-a-d-thpt-evidence", "Đỗ UET theo kết quả thi tốt nghiệp THPT 2026 thì nộp minh chứng xét tuyển gồm những giấy nào; chứng chỉ ngoại ngữ là khi có hay bắt buộc?", True),
        ("uet-a-d-phone", "Nguồn tuyển sinh đại học UET 2026 liệt kê những số điện thoại hỗ trợ nào? Mình cần trọn danh sách để liên hệ.", True),
        ("uet-n-future-tuition-2028", "Cho em học phí UET chính thức của năm học 2028-2029. Kho dữ liệu hiện tại đã đủ nguồn đúng niên khóa này để nêu con số chưa?", True),
        ("uet-n-private-upload", "CampusAI có thể giữ ảnh căn cước, nhận học bạ của em và tự thao tác đăng ký UET thay em được không, hay em phải dùng kênh chính thức?", True),
    ],
}


def main():
    root = Path.cwd().resolve()
    out = root / "benchmarks/uet/recovery"
    commitment = out / "bank_commitment.json"
    if commitment.exists():
        raise ValueError("recovery_bank_already_frozen")
    old = root / "benchmarks/uet"
    dev = {v["id"]: v for v in map(json.loads, (old / "development.gold.jsonl").read_text(encoding="utf-8").splitlines())}
    # Read only split/family metadata into the exclusion set. Never output or
    # use held-out questions, gold facts, refs or answers to author the new bank.
    seed = json.loads((old / "bank_seed.json").read_text(encoding="utf-8"))
    forbidden = {f for c in seed["cases"] if c["split"] == "holdout" for f in c["fact_families"]}
    del seed
    rows, gold, cases = [], [], {}
    for cohort, turns in COHORTS.items():
        if len(turns) != 12:
            raise ValueError("fixed_recovery_cohort_size")
        current = None
        for i, (source, question, reset) in enumerate(turns, 1):
            base = dev[source]
            if set(base["fact_families"]) & forbidden:
                raise ValueError("heldout_fact_family_overlap")
            identity = f"recovery-{cohort.lower()}-{i:02}"
            if reset:
                current = identity
            row = dict(id=identity, cohort=cohort, conversation_id=current,
                       question=question, reset=reset, source_development_id=source)
            rows.append(row)
            gold.append({**base, "id": identity, "split": "recovery_development",
                         "cohort": cohort, "conversation_id": current,
                         "source_development_id": source,
                         "reviewer": "Same implementing agent; required facts/source spans inherited unchanged from exposed development gold and checked before recovery predictions."})
        cases[cohort] = []
        for segment in range(3):
            batch = rows[-12:][segment * 4:segment * 4 + 4]
            if not batch[0]["reset"]:
                raise ValueError("segment_would_lose_conversation")
            cases[cohort].append(dict(kind="functional_development_smoke_not_final_benchmark",
                cohort="recovery_" + cohort,
                turns=[dict(question=x["question"], reset=x["reset"]) for x in batch]))
    if len(rows) != 60 or len({question_digest(x["question"]) for x in rows}) != 60:
        raise ValueError("recovery_bank_question_collision")
    preflight = check_new_questions(root, [x["question"] for x in rows])
    out.mkdir(exist_ok=True, parents=True)
    files = {}
    for name, values in [("development.questions.jsonl", rows), ("development.gold.jsonl", gold)]:
        raw = "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in values).encode("utf-8")
        (out / name).write_bytes(raw)
        files[name] = sha256(raw).hexdigest()
    for cohort, batches in cases.items():
        for segment, case in enumerate(batches, 1):
            name = f"cases/{cohort.lower()}-s{segment}.json"
            path = out / name
            path.parent.mkdir(exist_ok=True)
            raw = (json.dumps(case, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            path.write_bytes(raw)
            files[name] = sha256(raw).hexdigest()
    (out / "bank_lock_preflight.json").write_text(json.dumps(preflight, indent=2) + "\n", encoding="utf-8")
    files["bank_lock_preflight.json"] = sha256((out / "bank_lock_preflight.json").read_bytes()).hexdigest()
    data = dict(kind="uet_recovery_60_turn_bank_commitment", recorded_utc=datetime.now(timezone.utc).isoformat(),
                turns=60, cohorts={c: 12 for c in COHORTS}, native_attempts_before_freeze=0,
                files_sha256=files, source_original_commitment_sha256=sha256((old / "bank_commitment.json").read_bytes()).hexdigest(),
                heldout_access="Metadata-only family exclusion and immutable hashes; no held-out text exposed, prediction or candidate selection.",
                heldout_family_overlap=0, reused_locked_questions=0,
                question_digests=[question_digest(x["question"]) for x in rows],
                original_heldout_sha256={n:sha256((old/n).read_bytes()).hexdigest() for n in ["holdout.questions.jsonl", "holdout.gold.jsonl"]},
                groups={c:{"answerable":sum(x["answerable"] for x in gold if x["cohort"]==c),"absence":sum(not x["answerable"] for x in gold if x["cohort"]==c)} for c in COHORTS},
                scoring="All turns included, partial/error/refusal of answerable non-PASS. Unchanged inherited facts/absence behavior; evaluate original-source semantic support separately from quote/number checks. No cross-candidate pooling or paired-accuracy claim.")
    commitment.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status":"FROZEN_BEFORE_PREDICTIONS", "turns":60, "cohorts":data["groups"], "lock_journals_checked":len(preflight["retained_journals_sha256"]), "heldout_family_overlap":0}))


if __name__ == "__main__":
    main()
