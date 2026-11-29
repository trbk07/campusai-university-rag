# UET admissions data report

The target scope is regular undergraduate admissions from 2020 through 2026, plus provisional 2027 information from relevant authorities. A source becomes eligible for indexing after its original bytes and SHA-256 digest are recorded and its extracted evidence has been reviewed.

Run the crawler with `uv run --extra crawl python -m scripts.operations.crawl_uet data/uet/crawl-YYYYMMDD`. Use a new directory for each snapshot. After a crawl stops, `--resume` can revisit saved pages for links and retry failed URLs. The crawler reads the admissions sitemap, follows the university’s undergraduate admissions section and saves public pages and linked attachments. The local `crawl.jsonl` records source URLs, retrieval times, media types, digests and errors.

## Source inventory

| Coverage | Official source | Ingestion notes |
| --- | --- | --- |
| 2026 programmes, admission methods and tuition | [Updated admissions notice, Decision 659/QĐ-ĐHCN](https://tuyensinh.uet.vnu.edu.vn/wp-content/images/Thong-tin-tuyen-sinh-DHCQ-nam-2026-cap-nhat.pdf) | Preserve programme codes, monetary units, physical pages and the applicable academic year. |
| 2026 amendments | [Updated admissions information](https://tuyensinh.uet.vnu.edu.vn/gioithieu/thong-bao-dieu-chinh-cap-nhat-thong-tin-tuyen-sinh-dai-hoc-2026/) | Associate each amendment with its subject and effective date. Verify scholarship conditions against the applicable notice. |
| 2026 thresholds and HSA score conversion | [Thresholds and score conversion notice](https://tuyensinh.uet.vnu.edu.vn/uncategorized/thong-bao-nguong-bao-dam-chat-luong-dau-vao-va-quy-doi-diem-trong-xet-tuyen-dhcq-nam-2026/) | Preserve score scales, conversion intervals, bonus notes and attached tables. |
| 2026 cutoffs | [Admissions portal notice](https://tuyensinh.uet.vnu.edu.vn/uncategorized/thong-bao-diem-trung-tuyen-dai-hoc-chinh-quy-vao-truong-dai-hoc-cong-nghe-dhqghn-nam-2026/) | Cross-check codes, programme names and scores against the [university announcement](https://uet.vnu.edu.vn/truong-dai-hoc-cong-nghe-dhqghn-cong-bo-diem-chuan-dai-hoc-chinh-quy-nam-2026/). |
| 2026 applications | [Application portal opening](https://uet.vnu.edu.vn/mo-cong-dang-ky-ho-so-xet-tuyen-dai-hoc-chinh-quy-nam-2026/) | Preserve eligibility, deadlines and method-specific steps. |
| 2026 enrolment and supporting documents | [Updated enrolment instructions](https://tuyensinh.uet.vnu.edu.vn/uncategorized/huong-dan-nhap-hoc-va-nop-minh-chung-xet-tuyen-dhcq-nam-2026/) | Review the linked instructions and supporting documents required for each method. |
| 2020 admissions | [Admissions plan](https://tuyensinh.uet.vnu.edu.vn/uncategorized/de-an-tuyen-sinh-nam-2020/) · [Selection methods](https://tuyensinh.uet.vnu.edu.vn/tin-tuyen-sinh/phuong-thuc-tuyen-sinh-va-nguyen-tac-xet-tuyen-dh-chinh-quy-nam-2020-2/) · [Cutoff announcement](https://uet.vnu.edu.vn/truong-dai-hoc-cong-nghe-cong-bo-diem-chuan-dai-hoc-chinh-quy-nam-2020/) | Preserve programme groups, eligibility, certificate validity and national high school exam cutoffs. |
| 2021 admissions | [Admissions plan](https://tuyensinh.uet.vnu.edu.vn/tra-cuu/de-an-tuyen-sinh-nam-2021/) | Identify the admissions year for each historical reference separately. |
| 2022 admissions | [Admissions plan](https://tuyensinh.uet.vnu.edu.vn/tra-cuu/de-an-tuyen-sinh-nam-2022/) | Keep tuition tied to the programme and academic year. Its historical table supports checks of separate 2020 and 2021 cutoffs. |
| 2024 admissions | [Admissions plan](https://tuyensinh.uet.vnu.edu.vn/wp-content/images/QHI_De-an-TS-DHCQ-nam-2024.pdf) | Preserve the distinction between admissions quotas and enrolment counts. |
| Provisional 2027 HSA | [VNU outlook from the 31 July 2026 conference](https://vnu.edu.vn/hsa-2026-dhqghn-tiep-tuc-nang-cao-chat-luong-ky-thi-danh-gia-nang-luc-theo-huong-chuan-hoa-hien-dai-post40331.html) | VNU describes the 2027 exam as undergoing research and consultation. The source covers the HSA exam. |

Use the year stated in the document to determine applicability. The admissions portal banner also displays 2026 on older pages. An enrolment deposit and programme tuition answer different questions and require separate metadata. The 28 November 2026 review found no UET-specific plan for the 2027 admissions cycle. Tuition for academic year 2026–2027 in the 2026 plan belongs to the 2026 admissions cycle.

## Snapshot and extraction checks

The 28 November 2026 snapshot records 711 URLs across two crawl passes. It contains 702 successful responses, including 492 HTML pages, 34 PDFs, 2 Word files and 174 images. Nine URLs returned 404. The SHA-256 of `data/uet/crawl-20261128/crawl.jsonl` is `cebd9226b117f80f4cce38a017dc8f9f9dc13ef098e94787c872351ec0522aa3`. These counts measure collection. Admissions coverage depends on the reviewed year, topic and extraction quality.

- Decision 659/QĐ-ĐHCN has native text on all 11 physical pages. Visual review of section 10.2 confirmed that the merged cell on physical page 10 assigns VND 44,000,000 to rows 1–15 and the merged cell on page 11 assigns VND 38,000,000 to rows 16–20. The builder checks the PDF digest, header, ordered programme codes and merged layout. Every resulting row carries its physical page and the academic year 2026–2027. SHA-256 `f60cf76391aa687b61eb89f6c535a681f422e43007a7ad7e5c4f6d79daf4634b`.
- The 2026 cutoff table has 20 programme rows and six columns. The review checked CN4 and its cutoff of 26.13 after expanding the merged programme-group cells. SHA-256 `3b45607a46d62f59958d914f0c1c3018e3884812064dff2981983b4d906f1487`.
- The 2020 plan and cutoff announcement are preserved in HTML. Their SHA-256 values are `6b4cbe5f322d4d310820fb6eab9c86afbe58e41fe8943181d18f06868156eaa7` and `726cc468ac4f562300248e7bd68071117d142f285c4110c50a42be83797093a2`. The pinned review file `configs/uet_review/2020-cutoff.json` contains all 11 checked rows, including minimum English scores where stated. The build checks both attachment digests. [Standard programme table](https://uet.vnu.edu.vn/wp-content/uploads/2020/10/cats-1.jpg) · [High-quality programme table](https://uet.vnu.edu.vn/wp-content/uploads/2020/10/Dc-1.jpg)
- Table 2 in the 2022 plan has 17 columns after expanding merged cells. The review checked the 2020 and 2021 national high school exam labels and the CN1 row. SHA-256 `d6363dfc7181c3e6d9cb02bd57011a9d0129250f4e8a1e58ab1d76154ad795fe`.
- The original VNU HSA outlook has SHA-256 `adb44958a132fe2c2b35d603ec98112c255f576f26f647468068ac306e022687`. Its reviewed summary and provisional status are in `data/uet/review/2027-hsa-outlook.json`.

## Offline retrieval pilot

The pinned manifest selects cutoff evidence for 2020–2026 and two excerpts on the provisional 2027 HSA outlook. It identifies reviewed HTML locations and image-table transcriptions. The 2021 records project the national high school exam column from Table 2 of the 2022 plan. The CN1 record contains the 2021 cutoff of 28.75.

```powershell
uv run --extra crawl --extra feasibility python -m scripts.operations.build_uet_index configs/uet_index_pilot.json data/uet/crawl-20261128/raw data/uet/index-pilot-methods --model models/bge-m3/5617a9f61b028005a4858fdac845db406aefb181
```

The local build produced 205 records and 1,024-dimensional BGE-M3 vectors. Its corpus hash is `fb0ec46ef7abe7fe8fadc1c9c49202aa2effdeb61023c0ccf2e3bc09ba46dca3`. The pilot includes 121 cutoff records, 21 entry-threshold records, 20 tuition records, 20 programme quota records, 15 admissions-method records, five enrolment records, one application record and two provisional HSA records. The 2020 CN8 record retains the minimum English exam score of 4 and cites the original image.

The programme rows on pages 5–6 of Decision 659/QĐ-ĐHCN sum to 4,020 places. The methods overview, HSA conditions and SAT conditions retain their respective physical pages. Offline retrieval found the CN12 quota of 320 and the HSA eligibility excerpt within the top five for their respective topics.

Visual review on 29 November 2026 checked all four subject-combination rows on physical page 2, five English-score conversion rows and three certificate bonus rows on physical page 3 against rendered source pages. The subject table preserves the source's nonconsecutive printed ordinals (1, 2, 4, 6); A02 applies only to Agricultural Technology and Biotechnology. Each certificate row includes the distinction between conversion on a 10-point scale and bonus points on a 30-point scale, the applicable combinations/HSA conditions, four required skills, two-year validity from the exam date and exclusion of online certificates. The builder rejects changed headers, row counts, missing cells, section boundaries and PDF digests. Local review images are retained at `data/uet/review/admissions-2026-page-2.png` and `admissions-2026-page-3.png`.

Eight additional development questions retrieved every required row and its accompanying certificate conditions within the top five (8/8). The original diagnostic on the same 205-record snapshot retained all 11 answerable hits and the expected insufficient-evidence result (1/1). Both runs used the pinned real encoder and made zero provider calls. These separate diagnostics are not the planned 80-turn ablation or a native answer-accuracy score. [Methods receipt](../benchmarks/uet/results/methods-diagnostic.json) · [Regression receipt](../benchmarks/uet/results/retrieval-certificates-diagnostic.json)

Offline checks with the pinned model retrieved the 2026 CN4 entry threshold, the Studenthub submission deadline and the UET application portal within the top three for their respective topics. The 2027 threshold query returned no records. Provisional 2027 evidence is eligible only for the HSA topic.

The tuition check retrieved CN1 and CN12 in the top three for their respective queries, with VND 44,000,000 on page 10 and VND 38,000,000 on page 11. A tuition query scoped to the 2027 admissions cycle returned no records.

The offline development diagnostic returned every required evidence row in the top five for 11 of 11 answerable turns and returned insufficient evidence on the 2027 tuition turn. The run used the serving retrieval path and made zero provider calls. [Diagnostic and reproduction command](../benchmarks/uet/README.md) · [Per-turn receipt](../evaluation/results/uet-pilot/retrieval-diagnostic.json)

The application announcement gives two different closing years in its body. The index includes only the portal address, pending independent confirmation of the deadline. The release corpus still needs broader reviewed coverage for programmes, admissions methods, tuition and procedures. [University announcement](https://uet.vnu.edu.vn/mo-cong-dang-ky-ho-so-xet-tuyen-dai-hoc-chinh-quy-nam-2026/) · [Admissions portal announcement](https://tuyensinh.uet.vnu.edu.vn/ket-qua-xet-tuyen/dang-ky-xet-tuyen/thong-bao-thoi-gian-mo-cong-dang-ky-ho-so-xet-tuyen-dhcq-nam-2026/)

## Amended-source candidate — 29 November

The [official amendment announcement](https://tuyensinh.uet.vnu.edu.vn/gioithieu/thong-bao-dieu-chinh-cap-nhat-thong-tin-tuyen-sinh-dai-hoc-2026/) explicitly adjusts programme names/codes and embeds the [full amended admissions PDF](https://tuyensinh.uet.vnu.edu.vn/wp-content/images/Thong-tin-tuyen-sinh-DHCQ-nam-2026-dieu-chinh.pdf). Its 12-page PDF has SHA-256 `270351834dee2949312dd7faaf33e4e7de6d84cd756b5282e3948ac4c28757f9`. `configs/uet_index_release.json` is a source candidate, not a frozen or accepted final release. The builder validates the saved announcement hash, reviewed headings, embedded replacement URL, both PDF hashes and absence of the superseded PDF from active selections. The original pilot and its native browser evidence remain historical artifacts.

The isolated candidate contains **237 records**: 121 cutoff, 21 threshold, 21 tuition, 23 programmes, 20 methods, 20 scholarships, five enrolment, three applications, one contact and two provisional HSA excerpts. BGE-M3 revision and dimensions are unchanged; all vectors were encoded anew. Corpus fingerprint: `cd7224621a05f8530a47ffadb4c571eb9a054ebcb2e66825fdbd8bbd36f1309f`. All 150 records outside the replaced PDF compare exactly with the historical pilot. Five programme rows changed (CN5, CN6, CN7, CN9, CN19); tuition programme names also reflect the amendment while amounts remain the same. Historical cutoff rows were not renamed.

Visual review covered amended physical pages 2–3 and 5–12 for the selected tables/sections. The 20 programme rows sum to 4,020 places. Added sections preserve the 15-point source-pool requirement with its 2026 applicability and exemptions, bonus caps, programme allocation rules, preference ordering, fees, selection principles and study locations. Unresolved application dates remain quarantined. National/provincial award bonus subsections are deferred until cross-page conditions can be represented completely; direct-entry conditions and the subject table on page 9 are included.

Scholarship rows from the [official programme list](https://tuyensinh.uet.vnu.edu.vn/ban-nen-biet/thong-tin-ve-cac-nganh-dao-tao-duoc-ap-dung-chinh-sach-hoc-bong-theo-nghi-dinh-so-179-2026-nd-cp/) retain list-membership context and its source block coordinates. The amendment's separate statement preserves “có cơ hội được xem xét” and “Nhà trường sẽ thông báo cụ thể sau.” List membership does not establish a guaranteed award, amount or individual entitlement. Contact details retain the announcement's full contact block.

```powershell
.venv/Scripts/python.exe -m scripts.operations.build_uet_index configs/uet_index_release.json data/uet/crawl-20261128/raw data/uet/index-release-20261129 --model models/bge-m3/5617a9f61b028005a4858fdac845db406aefb181
.venv/Scripts/python.exe -m scripts.evaluation.check_uet_retrieval data/uet/index-release-20261129 benchmarks/uet/release_source_diagnostic.json benchmarks/uet/results/release-source-diagnostic.json
```

Use a new output directory for a rebuild; existing snapshots are not overwritten. The adapted development diagnostic updates PDF evidence identities and verifies every gold span against the new records before ranking. It found all required evidence for 19/19 answerable turns and correct corpus absence for 1/1, with zero provider requests. This source regression is not the 80-turn ablation or answer accuracy. [Source audit and image digests](evidence/uet-source-20261129/receipt.json) · [Diagnostic receipt](../benchmarks/uet/results/release-source-diagnostic.json)

## Complete cross-page conditions — 29 November

The latest source candidate has **242 records** and corpus fingerprint `f6a4aa2deb00b8946d5e5ab4058dc75c40c8dff5cada1bbc9e6b58566012b87d`. It adds national/provincial award bonus sections together with the page-10 same-subject highest-achievement restriction; the provincial section retains award age, 2026 graduation, all-three-year academic results and subject matching. Four starred programme rows retain the pilot-programme footnote from physical page 6. Each combined record stores exact page-specific fragments. A support quote must fit within one original fragment; it cannot cross an invented page join. Citation cards display each fragment with its own physical-page link, and copying includes all those links.

Three additional reviewed sections cover UET's QHI admissions code, general applicant eligibility and the university's admissions commitments. Earlier 237-record evidence remains present. Only four existing content strings change to attach programme footnotes; document metadata is now attached to all evidence records, so the corpus fingerprint changes. Historical source snapshots remain preserved.

The source catalog covers 15 documents. Eleven saved official HTML pages declare `article:published_time`; the manifest retains the original declaration and the UI labels it as a date stated by the source. Admission year still comes from document applicability, not publication year. The PDF, two cutoff images and VNU HSA outlook have no verified publication date here. No date is inferred for them. The two images retain their announcement retrieval dates separately; an image retrieval timestamp is not invented. Source titles, document types, authority and PDF page count are recorded.

```powershell
.venv/Scripts/python.exe -m scripts.operations.build_uet_index configs/uet_index_release.json data/uet/crawl-20261128/raw data/uet/index-release-reviewed-final-20261129 --model models/bge-m3/5617a9f61b028005a4858fdac845db406aefb181
.venv/Scripts/python.exe -m scripts.evaluation.check_uet_retrieval data/uet/index-release-reviewed-final-20261129 benchmarks/uet/release_source_diagnostic.json benchmarks/uet/results/reviewed-source-diagnostic.json
```

For a compatible prior index, `--previous-index <path/to/dense.json>` reuses the existing DenseIndex content/model/revision verification. The final 242-record snapshot reused all vectors from the immediately preceding verified build after the snapshot label changed; no embedding content changed. Offline source regression remains 19/19 answerable and 1/1 absence, zero provider calls. Remaining gaps include historical methods/tuition/procedures and unresolved application opening dates. [Fragment/source audit](evidence/uet-conditions-20261129/source-audit.json) · [Current retrieval receipt](../benchmarks/uet/results/reviewed-source-diagnostic.json)
