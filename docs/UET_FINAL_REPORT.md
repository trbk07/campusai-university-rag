# CampusAI UET quality and release report

Status on 29 November 2026: **LOCAL_MVP — acceptance incomplete; no public inference deployment.** This report records current evidence and remaining gates from [plan.md](../plan.md). It does not certify a final release.

| Requirement | Current evidence | Status |
| --- | --- | --- |
| Official, versioned sources | 205 reviewed pilot records; source digests and physical PDF/HTML locations; pinned BGE-M3, 1,024 dimensions | Pilot verified; full coverage incomplete |
| Retrieval | Original diagnostic: 11/11 answerable hits and 1/1 correct absence; separate methods diagnostic: 8/8 required evidence hits at five, including certificate conditions | Diagnostics PASS; 80-turn ablation NOT RUN |
| Native answer quality | Current service selects source excerpts using a structured provider response; complete answer generation, source semantics and short conversation still need acceptance evidence | NOT VERIFIED |
| Final benchmark | Planned 80 development / 40 held-out turns and fact-level separation are not yet frozen | NOT RUN; no final accuracy score |
| Read-only backend | Dedicated UET WSGI app, bounded body/concurrency, source-derived citations, legacy mutation/metrics routes absent | Offline tests PASS; public rate/daily-budget and isolation gates incomplete |
| Responsive UI | Actual browser fixture check: 28/28 checks at 1440/800/390/360px, drawer focus/Escape/backdrop, long text/XSS escaping, source cards, copy/reset, 429/503 and abort | Fixture checks PASS; real inference and short history still incomplete |
| QA | Full offline suite after UI/metadata changes: 3,393 passed in 67.26 seconds; JavaScript syntax, secret scan and diff whitespace checks passed | PASS for that test scope |
| Docker / CI | Commit `52cfe466`: all CI jobs passed, including four OS/Python test jobs, packaging, CPU Docker build/imports and read-only fixture smoke | CI PASS for that commit; real-index deployment NOT VERIFIED |
| Hosting | Owner confirmed no existing account/host; Vercel integration suggested but not connected; no authorised backend tenancy available | BLOCKED_HOSTING |
| Public HTTPS inference, external browser smoke, demo video | No deployed endpoint or corresponding evidence | NOT RUN |

## Source and retrieval evidence

The corpus fingerprint is `fb0ec46ef7abe7fe8fadc1c9c49202aa2effdeb61023c0ccf2e3bc09ba46dca3`. BGE-M3 revision is `5617a9f61b028005a4858fdac845db406aefb181`. Pages 2-3 of the official admissions PDF were visually reviewed for all 12 added table rows. Conversion/bonus scales and certificate limitations remain attached to each row. [Data report](UET_DATA.md) · [Diagnostic protocol and receipts](../benchmarks/uet/README.md)

All measurements in this update used offline data or controlled UI fixtures. No evaluation question was resent to a provider, no held-out answers were inspected, no question lock or quota state was reset, and no score combines predictions from different candidates. Historical evaluation artifacts remain preserved.

## Browser and CI evidence

The UET browser check uses the actual HTML/CSS/JavaScript and WSGI adapter with an explicitly labelled fixture encoder and provider. It makes zero provider calls and cannot establish admissions accuracy or live availability. Its 28 checks passed in installed Chrome after the first packaged Chromium attempt failed during startup. A launcher fix resolves the output/profile path before launching. Both attempts' compact results remain local; only the successful run is reported as PASS.

The welcome view was inspected at 1440x900 against the design layout; a long answer/source view was inspected at 390x844. No horizontal overflow was observed at 360, 390 or 800px. The source date shown is the index build date, explicitly labelled; it does not claim a source publication or synchronization date. Source publication dates remain a corpus metadata gap. UI fixture screenshots must not replace a real inference demo in README.

[Browser results and HTTP trace](evidence/uet-ui-20261129/results.json) · [Desktop welcome](evidence/uet-ui-20261129/desktop-welcome.png) · [Mobile answer fixture](evidence/uet-ui-20261129/mobile-answer-fixture.png) · [Recording metadata](evidence/uet-ui-20261129/recording.json) · [CI run for 52cfe466](https://github.com/trbk07/campusai-university-rag/actions/runs/46212847711)

Actual browser video is local at `.local_artifacts/uet-ui-20261129-r2/videos/web-session.mp4`, excluded from Git. Owner review is pending; do not delete it before explicit confirmation. Reproduce with `python -m scripts.evaluation.check_uet_ui --browser <Chrome executable> --output <new local artifact directory>`.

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
