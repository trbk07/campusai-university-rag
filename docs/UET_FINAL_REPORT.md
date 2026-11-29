# CampusAI UET quality and release report

Status on 29 November 2026: **LOCAL_MVP — acceptance incomplete; no public inference deployment.** This report records current evidence and remaining gates from [plan.md](../plan.md). It does not certify a final release.

| Requirement | Current evidence | Status |
| --- | --- | --- |
| Official, versioned sources | Preserved pilot; latest 242-record source candidate with exact cross-page conditions, document catalog and 11 source-declared publication dates | Source regression verified; historical coverage incomplete |
| Retrieval | Frozen-bank 80-turn ablation: strict Recall@5 BM25 62/70, dense 61/70, hybrid 63/70; serving packing 64/70 | Development ablation measured; evidence-loss remediation and final recall gate incomplete |
| Native answer quality | Concise Vietnamese generation with literal support quotes and server-owned citations; a four-turn actual-browser probe produced three supported answers and one corpus-absence response | Functional smoke verified; final accuracy NOT VERIFIED |
| Final benchmark | Frozen 80 development / 40 held-out turns, fact-family/whole-conversation separation; 35 critical and 21 version-sensitive held-out turns | Bank frozen; native baseline/final NOT RUN; no final accuracy score |
| Read-only backend | Dedicated UET WSGI app, bounded body/concurrency, source-derived citations, legacy mutation/metrics routes absent | Offline tests PASS; public rate/daily-budget and isolation gates incomplete |
| Responsive UI | 32/32 fixture checks include separate page links, copied multi-page URLs and source dates; earlier native follow-up retained | Local functional evidence; public/mobile native acceptance incomplete |
| QA | Bank/ablation tree: 3,432 offline tests passed in 61.35 seconds; 36 focused assembly/scoring checks passed; secret scan passed | PASS for that test scope |
| Docker / CI | `dd20f8eb`: all six CI jobs passed, including four OS/Python test jobs, packaging and CPU Docker smoke | CI PASS for that commit; real-index deployment NOT VERIFIED |
| Hosting | Owner confirmed no existing account/host; Vercel integration suggested but not connected; no authorised backend tenancy available | BLOCKED_HOSTING |
| Public HTTPS inference, external browser smoke, demo video | No deployed endpoint or corresponding evidence | NOT RUN |

## Source and retrieval evidence

The 80/40 bank is now frozen before predictions, with fact-family and complete-conversation separation, source hashes/exact spans, corpus-absence rationale and native cohort preselection. The held-out questions include 35 critical and 21 year/version-sensitive turns. Same-agent authoring/source review/scoring is disclosed; owner or independent spot-check has not occurred, and this is not blind qualification. Twelve dev turns are offline-only to avoid reusing native facts/intents or standalone paraphrases of selected follow-up conversations. [Bank protocol](../benchmarks/uet/README.md) · [Commitment](../benchmarks/uet/bank_commitment.json)

Offline A/B/C retrieval was measured on all 80 development turns with real pinned BGE-M3. The common top-ten pool and reviewed union judgments give hybrid strict Recall@5 **63/70 (90.0%)**, versus BM25 **62/70** and dense **61/70**. Actual serving top-eight packing is complete on **64/70** answerable turns. Ten absence/scope turns do not inflate recall or become answer-accuracy passes. The seven top-five misses expose topic filtering and missing shared threshold conditions, plus one scholarship ranking miss. No runtime remediation or native bank call has occurred. These results do not pass the final test or semantic citation gates. The local reranker configuration was unavailable and is explicitly NOT RUN. [Ablation protocol/table](../benchmarks/uet/README.md#frozen-bank-retrieval-ablation--29-november-2026) · [Raw ranks](../benchmarks/uet/results/ablation/raw-rankings.json) · [Judgments](../benchmarks/uet/results/ablation/qrels.json) · [Scores](../benchmarks/uet/results/ablation/scores.json)

The corpus fingerprint is `fb0ec46ef7abe7fe8fadc1c9c49202aa2effdeb61023c0ccf2e3bc09ba46dca3`. BGE-M3 revision is `5617a9f61b028005a4858fdac845db406aefb181`. Pages 2-3 of the official admissions PDF were visually reviewed for all 12 added table rows. Conversion/bonus scales and certificate limitations remain attached to each row. [Data report](UET_DATA.md) · [Diagnostic protocol and receipts](../benchmarks/uet/README.md)

Retrieval diagnostics and UI fixtures used no provider. The separate native browser probe below made three real generation requests and one retrieval-only absence request. No attempted evaluation question was resent, no held-out answers were inspected, no question lock or quota state was reset, and no score combines predictions from different candidates. Historical evaluation artifacts remain preserved.

## Amended-source candidate

The source review found a material version gap before benchmark freeze: UET's amendment changes five programme rows relative to the pilot. A separate 237-record candidate now uses the full amended PDF and official scholarship/contact articles. The builder verifies the replacement relationship, source digests and section boundaries. All 150 records outside the replaced PDF remain identical; historical cutoffs and pilot indexes are preserved. Scholarship opportunities retain their conditional wording. Conflicting application dates and incomplete award-bonus subsections remain excluded. [Review and reproduction](UET_DATA.md#amended-source-candidate--29-november) · [Audit receipt](evidence/uet-source-20261129/receipt.json)

Corpus fingerprint: `cd7224621a05f8530a47ffadb4c571eb9a054ebcb2e66825fdbd8bbd36f1309f`. Real BGE-M3, its revision and 1,024 dimensions remain fixed; all vectors were regenerated. Existing development questions were checked offline against updated source IDs: strict evidence hits 19/19 answerable, correct absence 1/1. These are same-candidate retrieval results, with no provider requests, question-lock changes or answer-accuracy claim. Scholarship/contact topic hints also prevent a joint tuition/scholarship request from being restricted to tuition alone. [Retrieval receipt](../benchmarks/uet/results/release-source-diagnostic.json)

The current-tree regression passed 3,408 tests in 77.75 seconds. New negative controls reject changed amendment links/digests, an active superseded source, shifted section boundaries and altered HTML policy context. Earlier `fbc4ab02` CI completed successfully across all six jobs. The native video below remains evidence for the earlier pilot, not for this source candidate. No new browser/inference test was run in this source phase.

## Cross-page condition and citation verification

The latest source candidate contains 242 records, corpus fingerprint `f6a4aa2deb00b8946d5e5ab4058dc75c40c8dff5cada1bbc9e6b58566012b87d`. Two award-bonus records preserve page-9 eligibility/amounts together with the page-10 highest-achievement-only note. Four programme records preserve the pilot footnote on physical page 6. Exact fragments retain their own page coordinates, and quotes crossing a page join are rejected. Source cards and copied text include links for all fragments. A 15-document catalog adds verified retrieval provenance, titles and 11 source-declared publication dates; unverified dates stay null. General applicant eligibility, QHI and admissions commitments were also added. [Source audit](evidence/uet-conditions-20261129/source-audit.json) · [Data/reproduction](UET_DATA.md#complete-cross-page-conditions--29-november)

The 242-record candidate independently retained 19/19 answerable evidence hits and 1/1 correct corpus absence on the existing development source regression, with zero provider calls. The full offline suite passed 3,411 tests in 92.29 seconds; focused source/generation tests after the final build passed 17/17. These checks do not measure semantic answer accuracy on the added facts. [Retrieval receipt](../benchmarks/uet/results/reviewed-source-diagnostic.json)

An actual local Chrome session with controlled fixtures passed 32/32 UI checks, including physical-page links, escaped fragment text, distinct source dates, copied links and responsive/error states. The first startup failed before HTTP requests because the sandboxed Chrome GPU process could not start. The approved elevated local rerun succeeded; both receipts are retained. Its 2.20-second video is a fast automated regression, not an inference demo. Local video `.local_artifacts/uet-ui-fragments-20261129-r2/videos/web-session.mp4`, SHA-256 `963486322e3599a338693269a4bfb668d321c9365da69bb7ed7fae50a4269b3a`, remains pending owner review. No new evaluation question was sent, and question locks were unchanged. [Checks/trace](evidence/uet-conditions-20261129/ui-results.json) · [Startup failure](evidence/uet-conditions-20261129/ui-startup-failure.json) · [Recording](evidence/uet-conditions-20261129/recording.json) · [Desktop source card](evidence/uet-conditions-20261129/desktop-answer-fixture.png) · [Mobile fixture](evidence/uet-conditions-20261129/mobile-answer-fixture.png)

## Browser and CI evidence

The UET browser check uses the actual HTML/CSS/JavaScript and WSGI adapter with an explicitly labelled fixture encoder and provider. It makes zero provider calls and cannot establish admissions accuracy or live availability. Its 28 checks passed in installed Chrome after the first packaged Chromium attempt failed during startup. A launcher fix resolves the output/profile path before launching. Both attempts' compact results remain local; only the successful run is reported as PASS.

The welcome view was inspected at 1440x900 against the design layout; a long answer/source view was inspected at 390x844. No horizontal overflow was observed at 360, 390 or 800px. The source date shown is the index build date, explicitly labelled; it does not claim a source publication or synchronization date. Source publication dates remain a corpus metadata gap. UI fixture screenshots must not replace a real inference demo in README.

[Browser results and HTTP trace](evidence/uet-ui-20261129/results.json) · [Desktop welcome](evidence/uet-ui-20261129/desktop-welcome.png) · [Mobile answer fixture](evidence/uet-ui-20261129/mobile-answer-fixture.png) · [Recording metadata](evidence/uet-ui-20261129/recording.json) · [CI run for 52cfe466](https://github.com/trbk07/campusai-university-rag/actions/runs/46212847711)

Actual fixture browser video is local at `.local_artifacts/uet-ui-20261129-r2/videos/web-session.mp4`, excluded from Git. On 29 November the owner confirmed review and reported that its approximately 2.3-second duration was too fast and that the visible responses did not demonstrate useful answers. This is valid feedback: the recording checks UI states with a controlled fixture and is not an inference demo. The original video remains retained with its evidence bindings. Subsequent native recordings must allow time to read answers and sources. Reproduce the fixture check with `python -m scripts.evaluation.check_uet_ui --browser <Chrome executable> --output <new local artifact directory>`.

## Native browser development probe

The actual UET UI, read-only WSGI application, 205-record index, pinned BGE-M3 and existing Gemini `gemini-3.5-flash-lite` profile ran together on localhost. Four new functional turns were preselected and checked against the canonical registry and 110 retained journals before the first run. A setup-only attempt failed because `.env` did not contain the Gemini variable; it sent no question. The successful run used the existing ignored credential through `with_gemini_key`, without changing the model, quota paths, retry setting or provider account. Reservations were durably written before browser submission and appended to the canonical lock registry, including the retrieval-only absence turn.

| Turn | Observed result | Source check | Total seconds |
| --- | --- | --- | ---: |
| CN13 tuition, academic year 2026–2027 | VND 44,000,000; Energy Engineering; correct programme/year | Decision 659, physical page 10, row 10 | 20.749 |
| “Còn CN15 thì sao ạ?” | Preserved tuition/year; switched programme to Computer Networks and Data Communications; VND 44,000,000 | Same PDF, page 10, row 12 | 1.613 |
| Online IELTS accepted for conversion? | Stated that online English certificates are not accepted | Same PDF, page 3; certificate condition retained in the cited excerpt | 1.688 |
| Official 2028 tuition? | Insufficient verified evidence; no invented amount or citation | Corpus has no 2028 tuition; this does not assert global nonpublication | 0.003 |

The same implementing agent reviewed the saved responses against the reviewed source rows. These four functional observations are not an independent accuracy score, the 80-turn dev baseline or the final 40-turn test. No claims of broad supported-paraphrase acceptance, semantic citation precision or stability follow from this small probe. No HTTP/provider error or browser exception was observed in the four collected turns. The first query includes lazy encoder startup; later requests were warm. No latency SLA is met by this evidence alone.

The new answer path generates short claim text with exact support quotes, validates request-local IDs and quote fidelity, rejects unquoted numeric/code markers and model-provided URLs/citation numbers, and derives source coordinates on the server. Numeric claims must bind to one source record. Packing preserves complete rows and their conditions within 8,000 content characters. These are negative controls, not semantic entailment or completeness proofs: wrong polarity, units, associations and missing qualifications still require the acceptance rubric. Unrecognized topic wording reaches authorized retrieval. Short context uses bounded user turns only; assistant text is never evidence, and explicit user year/topic/code switches take priority. Public abuse controls and complete grounding evaluation remain incomplete.

The actual native recording lasts **114.79 seconds**, with 1,148 encoded/decoded frames at 10 fps and no recording error. Each answer remains visible for 12 seconds, and each expanded source for eight seconds. Video SHA-256: `8c9e0282d41a7af48cc5544fc4b6ed0a0a47ad86345e2df0ad6d19e054d9bff3`. The owner confirmed review and explicitly requested deletion on 29 November 2026. The MP4 at `.local_artifacts/uet-native-20261129-r2/videos/web-session.mp4` was deleted after its SHA-256 was verified. Screenshots, response/HTTP trace, local frame manifest and compact recording metadata remain. No question needs to be resent to view or assess this evidence. The native recording is localhost development evidence, not a public deployment or a full demo of every P0 function. Its desktop viewport is 1440x1000. The real-encoder process working set was sampled once at approximately 2.46 GB; this is neither a peak-RSS measurement nor a hosting capacity test.

[Saved responses, runtime hashes and HTTP trace](evidence/uet-native-20261129/results.json) · [Recording metadata](evidence/uet-native-20261129/recording.json) · [Follow-up screenshot](evidence/uet-native-20261129/turn-2-answer.png) · [Certificate source screenshot](evidence/uet-native-20261129/turn-3-source.png)

The separate post-integration fixture regression again passed 28/28 checks without a provider call. [Updated fixture receipt](evidence/uet-ui-generation-20261129/results.json). Its local video remains retained pending owner review. A focused lock-persistence regression additionally passed 5/5 tests, checking that completed, failed and interrupted reservations remain locked, writes are idempotent, and historical score/lock data is preserved.

## Hosting preflight

Vercel Hobby is intended for personal, noncommercial projects. Deployment requires an authenticated owner account and a backend endpoint; a static page alone does not satisfy the release gate. [Vercel Hobby documentation](https://vercel.com/docs/plans/hobby)

Hugging Face documents CPU Basic as 2 vCPU / 16 GB with no hourly charge, but currently requires a paid plan to create a compute Space, including Docker. It is therefore not an approved zero-cost provisioning route for this owner. Its default disk is ephemeral, which would also require resolving durable quota accounting. [Spaces overview](https://huggingface.co/docs/hub/spaces-overview) · [Docker persistence](https://huggingface.co/docs/hub/spaces-sdks-docker#data-persistence)

OCI documents Always Free A1 eligibility equivalent to 2 OCPU / 12 GB for an Always Free tenancy, subject to capacity and idle-instance reclamation. No tenancy, account verification, usable capacity, ARM dependency compatibility, measured memory or TLS endpoint has been demonstrated. No account was upgraded, payment submitted or resource purchased. [OCI Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)

The SEAS reference supports separating frontend/backend configuration and preloading model assets. CampusAI retains its existing Python runtime and vanilla UI. No SEAS branding or application code was copied. The public SEAS demo could not be opened during this check. [Pinned SEAS README](https://github.com/minhnguyent546/seas/blob/4229dc7c2e6301f88154587a5cd506d85cc3091e/README.md)

## Remaining release work

1. Complete and freeze the UET development/test bank with reviewed facts and source coverage; run the planned offline ablation and permitted native evaluation without reusing attempted questions.
2. Complete grounded answers, short user context, UI and public abuse controls; verify through the actual browser with local video, screenshots and traces.
3. Connect owner hosting, verify a free backend allocation, complete Docker/CI and deploy the accepted candidate to Vercel plus HTTPS backend; verify real external inference before release.

Rollback remains available through historical commits and separate index directories. The legacy rollback reference is `4eba88241c7fe4d2742d1c84d472ec0a3c59786c`. No final candidate, release tag or deployed digest is claimed.
