# Safe provider feedback - 29 November 2026

Status: **LOCAL FIXTURE VERIFIED; NOT AN INFERENCE RECOVERY OR FINAL ACCEPTANCE.** This is post-development generic fix **1 of at most 2**, addressing the top observed operational failure and its misleadingly generic display. The stopped cohort, question locks, fixed primary, quota/circuit state and Free Tier constraints remain unchanged.

## Evidence that changed the diagnosis

All five saved native development failures retain `provider_inference_failure.provider_overloaded` in request timings. Each has one attempted provider transport and the original implementing classifier/observer bytes still match the frozen runtime hashes. Original leaves agree exactly with the committed partial summary. [Offline taxonomy audit](native-error-taxonomy.json).

This corrects the earlier interpretation that the records retained no usable cause classification. Raw upstream HTTP status/body were not saved, but the normalized overload classification was saved. Under the unchanged classifier it is consistent with an upstream HTTP 503 overload. This is historical evidence, not an independent wire capture, quota-exhaustion proof or current provider-availability check. Original native results, reviews and denominators remain unchanged; all five failures remain failures. No locked question was resent.

## Localized change

- Reuse `public_provider_failure` to add only an allowlisted `error_code` and optional positive `retry_after_seconds`. Keep existing HTTP status and legacy `error` values for compatibility. Never expose raw exception messages, request URLs, credentials, response bodies or internal traces.
- Forward the provider/circuit's actual positive `Retry-After`. Rate-limit failures retain the existing 60-second fallback only when no valid hint exists. Existing quota, cooldown, no-refund and concurrency rules remain intact.
- Show distinct Vietnamese overload and provider-timeout messages. Continue distinguishing source-validation 502, quota 429 and generic 503. The browser makes one request per submission and does not automatically resend failures.
- Do not alter generation, prompt, answer schema/validator, retrieval, corpus, encoder/model, dependencies or the two saved incomplete answers. This does not consume a retrieval variant. Do not append new-candidate predictions to the stopped cohort.

## Validation

Twelve new regression checks failed on the previous adapter and pass after the change. One initial test callback omitted the optional WSGI argument; that setup mistake and the corrected 12-failure pre-change receipt are both retained. The 49 focused feedback/HTTP/admission checks pass in 0.96 seconds, including redaction, overload/timeout/authentication/unknown codes, actual/fallback retry hints, invalid delays, exact CORS exposure and charging a failed admitted query. [Before](../uet-validation-20261129/provider-feedback-before.xml) | [After](../uet-validation-20261129/provider-feedback-after.xml).

The full offline suite passes **3,544 tests, 1 Windows symlink skip in 101.80 seconds**. Five local tests belong to the owner's unstaged identity-cache work; those two unrelated owner files are excluded from this commit. The previous phase's intermittent Windows TCP-reset failure remains recorded and has no proven root cause; this change does not claim to fix it. [Full JUnit](../uet-validation-20261129/provider-feedback-full.xml).

Actual Chrome passes **47/47** controlled checks. Overload and timeout retain HTTP 503; the overload fixture retains 37-second advice, distinct error copy, readable desktop/mobile presentation and no automatic resend. Both final mobile screenshots were visually inspected. The first 45-check run had a mobile capture framing miss and is retained as intermediate evidence; its logic checks alone are not the final visual acceptance. The second run resets the fixture chat, scrolls the actual browser and asserts the entire error message lies within the chat viewport before capture. No screenshot or video was synthesized or edited.

- [Accepted browser results/trace](uet-provider-feedback-20261129-r2/results.json), [overload mobile](uet-provider-feedback-20261129-r2/overloaded-mobile-fixture.png), [timeout mobile](uet-provider-feedback-20261129-r2/provider_timeout-mobile-fixture.png), [recording metadata](uet-provider-feedback-20261129-r2/recording.json).
- [Intermediate results](uet-provider-feedback-20261129/results.json) and [recording metadata](uet-provider-feedback-20261129/recording.json).
- [Candidate receipt and source hashes](receipt.json).

## Canonical source CI

Source commit `82341854072a9fd1e3c230b08db250aa46a691f0` is pushed to canonical origin. Exact run `46237265439` completed Success on its first attempt, with all six jobs passing: four Linux/Windows test-matrix jobs, package and CPU container/public Compose fixtures. [Run and step receipt](ci.json). Per-case CI artifacts were not independently downloaded. This is not actual-index hosted inference, provider recovery or final answer acceptance. The documentation-only receipt follow-up has separate automatic CI; these claims apply to the tested source commit.

## Reproduction and recordings

```powershell
.venv/Scripts/python.exe -m pytest -q tests/test_uet_provider_feedback.py tests/test_uet_web.py tests/test_uet_http_boundaries.py tests/test_uet_public_admission.py
.venv/Scripts/python.exe -m scripts.evaluation.check_uet_ui --browser 'C:/Program Files/Google/Chrome/Application/chrome.exe' --output <new-local-output-directory>
```

The browser harness uses controlled encoder/provider fixtures and never sends evaluation questions to a provider. To inspect historical causes offline, read the five saved rows' `timings.stage_calls` in `benchmarks/uet/results/native-dev40-20261129/partial28-summary.json`; their source bindings and exact leaf hashes are in the taxonomy audit. Do not rerun inference or reset quota to reproduce this diagnosis.

Both videos remain local and Git-ignored pending review. Each is approximately 15.4 seconds at 5 fps with six-second holds for each new error state; neither is an inference demo. Final review path: `D:\Project\.local_artifacts\uet-provider-feedback-20261129-r2\videos\web-session.mp4`. Intermediate capture: the same path without `-r2`. Keep original screenshots/trace/hashes after eventual authorized video cleanup. Native dev r1-r5 were already reviewed; do not ask the owner to review those again.

Phase cleanup removed both temporary Chrome profiles after evidence/video binding checks. Four phase pytest directories could not be removed because Windows denied exact-target deletion; one ACL read was also denied. No ACLs were modified. They remain local and Git-ignored; no required evidence was deleted. [Cleanup receipt](cleanup.json).

Remaining gates: provider reliability/entitlement, two generation completeness gaps, final freeze/held-out evaluation, eligible free hosting and external HTTPS inference. Keep status **NOT DONE**.
