# CampusAI final acceptance audit

**Status: NOT_MET.** The historical v1.0.0 delivery remains valid for its frozen candidate and cohort. The current serving candidate is `ccbfc4ebcdce44af2e2764c17f7097f51776e95e`. Prior receipts identify their own candidates. The held-out cohorts and journals remain unchanged. The production reports describe exploratory runs, and the new candidate is pending independent acceptance.

## Master Plan v3.3 evidence

| Requirement | Historical evidence | Current closeout |
|---|---|---|
| T1.1–T1.4, original contract, ledger, profile and index baseline | The [v3.0 contract](UET_CONTRACT_v3_0.md), [ledger](../benchmarks/uet/recovery/ledger.json), and [lock audit](evidence/uet-v33-ci-repair-20261129/final-accounting-integrity.json) are retained. The contract and both frozen result directories are identical to their versions at the existing `v1.0.0` tag. | DONE for historical preservation. Current artifact reconciliation and new candidate binding remain PARTIAL. |
| T2.1–T2.4, Lite package, imports, resources and evidence recall | [Original Lite measurements](evidence/uet-lite-runtime/local-metrics.json) and [Dev80 scores](../benchmarks/uet/results/uet-lite-bm25/dev80_scores.json). T2.5 does not apply to the selected Lite profile. | PARTIAL. The pending code retains 68/70 confirmed Dev80 source-witness recall at 5 on the expanded index. The [committed runtime job](https://github.com/trbk07/campusai-university-rag/actions/runs/48232520396) booted that index under 512 MiB offline. Current image and production inference RSS still require their own receipts. |
| T3.1–T3.4, active graph, academic periods, context and clarification | [Call graph](evidence/uet-quality-recovery-20261129/call-graph.md) and [context experiment](evidence/uet-v33-ci-repair-20261129/context-experiment.json). | NOT_MET. The current route can lose the programme, year and kind of metric after revisions. The admissions-only production run retained two `style_adjust_unverified` responses for score and preference revisions. |
| T4.1–T4.5, natural generation, exact grounding and bounded repair | Schema, guarded generation and both modes remain in the [answer pipeline](../src/campusai/rag/uet_answer.py). Prior control results are in [replay evidence](evidence/uet-v33-g3-replay-20261130/offline-replay.json). | PARTIAL. A production answer was withheld with `502 answer_validation_failed` on a comparison for which the official cutoff was available. This proves the failure boundary, not the precise rejected draft or the need to weaken the guard. |
| T5.1–T5.3, five-way replay and full regression | Original [G3 replay](evidence/uet-v33-g3-replay-20261130/offline-replay.json). | PARTIAL. Candidate-specific offline and CI evidence must be bound after the current fixes. Historical guard controls and CI do not measure live answer quality. |
| T6.1–T6.3, frozen accounting, development and Readiness R | [Readiness R](evidence/uet-v33-readiness-20261130/scorecard.json) passed on its own candidate. The original ledger records 60/60 development turns, 3/3 technical groups and 2/2 generation configurations consumed. | BLOCKED for a fresh closeout native cohort until scope, free entitlement, and budget are confirmed. Earlier time-limited cohorts are retained as separate evidence. |
| H1.1–H1.2, verified free accounts and limits | Historical Render Free, Vercel Hobby and Upstash free receipts in [public runtime](UET_PUBLIC_RUNTIME.md). | PARTIAL. Current account tier, available quota, and limits need authenticated read-only evidence. The public endpoint alone cannot prove them. |
| H2.1–H2.2, quota atomicity and restart durability | [Quota and restart tests](../tests/unit/test_quota_store_restart.py) and [historical real-host receipt](evidence/uet-staging-security/h3-live-receipt.json). | PARTIAL. Local tests and the November remote counter transition are candidate-specific. Current key-state persistence and cache/session isolation need separate acceptance evidence. |
| H3.1–H3.3, staging protection, runtime metrics and security | Historical H3 receipt above plus [November public audit](evidence/uet-public-smoke-20261130/security-audit.json). | BLOCKED for authenticated cold start, inference RSS/peak and restart proof. Previous measurement recorded deploy/restart and a warm readiness request, not a cold start from idle sleep and warm inference RSS. Current production security and UI parity are PARTIAL. |
| T7.1–T7.3, freeze and independent evaluation | [Frozen held-out40 report](../benchmarks/uet/results/final/report.md) is NOT_MET, 34/40 accuracy and 31/35 cited answer coverage. The separate authorized [post-T7 final report](../benchmarks/uet/results/post_t7_final/report.md) passed all six historical gates on `9b18296b`. | NOT_MET for the current candidate. Preserve both. Use a fresh, predeclared independent cohort only after the development and budget gates. |
| T8.1–T8.4, public release, smoke, receipt and tag | Historical `v1.0.0` tag and [public smoke](evidence/uet-public-smoke-20261130/smoke-summary.json). | PARTIAL. Browser runs establish public answers and bind the frontend JS to `ebbaa4e`, and identify the 323-record snapshot. Backend SHA, image digest, prompt/guard and model settings still have no matching current deployment receipt. A new launch remains gated. |
| P1.1–P1.3, direct lookup and intent | Post-release implementation and [intent/answer checks](../tests/test_uet_optimization.py). | PARTIAL. Exact lookup is useful for unambiguous questions; misses in HSA and admissions intent remain in current web evidence. |
| P2.1–P2.3, context, revisions and multi-intent | [Prior recovery notes](../plan.md#production-conversation-follow-up-triage-2026-12-09). | NOT_MET. The two production cohorts contain lost score context, missed comparisons, unsupported advising and unanswered segments. |
| P3.1–P3.3, quota, caching and error state | The quota change begins at `872b194` and changes provider routing and retry, RemoteKV/cache, NLU and direct answer selection. | PARTIAL. A historical matched tuition question fell from one provider request to zero with equivalent output. The controlled three-version replay confirms that the candidate repairs contextual cache reuse while retaining two valid zero-call paths. Overall provider savings and live conversational quality remain unmeasured on this candidate. |
| P4.1–P4.3, presentation and UI | Historical live and fixture captures were retained. | PARTIAL. The local candidate preserves multiplication operators, citation links and clipboard text. Isolated Chrome also verified 25-chat history, keyboard table scrolling at 390 × 844 and simulated quota recovery. Public parity remains open. |
| Later checkbox groups in plan sections 6–11, and sections 12–16 | The plan records implementation, historical browser evaluations, local corpus views and UI diagnostics for those versions. | PARTIAL. Map each to current checks rather than transferring historic passes. The live admission regression outweighs green offline results for current acceptance. |
| Closeout deliverables and VDT score | Existing README, final report, checkpoint, runtime notes, historical ledger and rollback tag remain available. [VDT protocol](VDT_EVALUATION_PLAN.md) describes a different historical multi-university cohort. | NOT_MET. No defensible 9.3/10 current score. Update current documents only when mapped to candidate-bound receipts. |

## Expanded post-release acceptance benchmark

The owner expanded the latest unrun closeout draft to **200 turns**. The
historical held-out40, the locked production cohort, and the original 40-turn
draft and its receipts remain preserved. The expanded draft carries forward
the 40 unattempted turns and adds 160 new ones. It contains 80 standalone
questions and 30 four-turn conversations, with 160 source-required turns,
20 scope and capability boundary turns and 20 conversational turns.

Coverage includes selection and eligibility, published versus provisional
years, cutoff and tie-breaks, HSA/SAT/English conversion, fees and financing,
registration, evidence submission, corrections, topic switches, concision
and unsupported actions. Some scenarios share source facts by design.
Report results by scoring group, fact family, standalone versus follow-up,
and complete conversation. Treat the conversation or fact family as a
cluster when quantifying uncertainty. Do not treat the 200 turns as
independent random samples from production traffic.

| Gate | Threshold for the 200-turn profile |
|---|---:|
| End-to-end accuracy | At least 180/200 |
| Strict evidence Recall@5 | At least 144/160 source-required |
| Complete cited-answer coverage | At least 144/160 source-required |
| Semantic citation precision | At least 95% of emitted citations |
| False rejection | At most 16/160 source-required |
| Critical misinformation | Zero |

Freeze the independently reviewed draft, scoring protocol and candidate
before any authorized submission. If the verified free allowance supports
only segments, the proposed manifest commits to five blocks of 40 with 16
standalone questions, six intact four-turn conversations and 32 source-required
turns per block, with a common frozen
candidate and scoring protocol. Keep all planned turns in their denominators.
Stop on quota or provider limits. The blocks are an execution option within
verified limits and carry no authorization to send. The historical
development comparisons and public smoke retain their distinct purposes.

The offline preflight verified all 200 prompts against the exact tested
OCI and canonical registry plus 168 retained journals. It found no exact
normalized lock overlaps. The questions and provisional gold are separate
local files. The same author drafted both, so independent review remains
pending. Neither the browser nor the provider was called.
[Draft commitments](evidence/uet-closeout-20261210/independent200-draft.json) ·
[Offline verification](evidence/uet-closeout-20261210/independent200-offline-verified.json).

## Current evidence and budget

- Public exploratory cohorts, retained outside the repository, scored 6 PASS / 28 PARTIAL / 16 FAIL across 50 varied prompts and 1 PASS / 4 FAIL / 15 BLOCKED across 20 planned admissions-only cases. The second cohort stopped with a provider-limit message in the displayed answer while the HTTP payload lacked a degraded flag. Do not replay any reserved prompt or read these results as current formal benchmark scores.
- The browser receipts identify corpus `uet-expanded-official-20261205-html-a33de836b201`. `Dockerfile.lite` now selects `quality-recovery` by default. The November `v1.0.0` receipt describes its older 242-record bundle. The registry manifest, index bytes, serving prompt/model/config, Git SHA and running image digest must be reconciled directly before a new release.
- The previous native scopes applied to specific cohorts and are kept separate. No new provider request, public deployment, or paid resource was used for this audit or the offline fix. Preserve the original registry/journals, frozen result directories, historical tags and local browser evidence. The canonical local checkout was not available to Git for this audit; use the accessible `main` checkout for code and preserve the canonical data.

### Current verification of later plan sections

| Plan scope | Current evidence and remaining gate |
|---|---|
| §§6–8, post-launch fixes, dialogue, media and semantic planning | Local conversation, media and observation tests are in the CI suite. The December public explorations still show response-quality misses. Model-led personalization, empathetic and humorous turns, and usable source-backed media on the current public version remain PARTIAL. |
| §§9–11, temporal scope, parallel intents, answer presentation and policy | The candidate's four local Chrome admissions turns cover revised scores and priority, while separate Chrome fixtures cover Markdown, history and responsiveness. Current comparative and multi-intent coverage across live generation remains PARTIAL. |
| §§12–15, final freeze, style grounding, cache and career advice | The candidate OCI is pinned. Controlled WSGI replay confirms the contextual cache repair. Current native three-way dialogue comparison and independent advice quality remain BLOCKED on the approved scope and free-provider evidence. |
| §16, reviewed source expansion and release | The 323-record index is bound to both retained OCI archives. Development recall remains 68/70 confirmed witness turns. Current strict independent recall, deployed citation behavior and frontend/backend parity remain NOT_MET. |

The frozen contract and historical outcome directories match the `v1.0.0`
tag. The candidate-serving source, configuration, Dockerfile and platform
configuration paths match `ccbfc4e` in the checked-out `main`. The current
session has no connected Render, Vercel, Upstash or Gemini account dashboard
credentials for independent verification. The local defensive ingress, quota
and restart suite passed 33 tests, and a separate local public server run
passed 12. The first combined test process hit a Windows Waitress socket
teardown exception. The isolated reruns passed, and current production
security remains unverified by these offline checks.

The loopback Waitress test fixture now closes its sockets on the server's
select-loop thread. The previous teardown closed them concurrently with a
blocking select on Windows. After the fixture change, all twelve transport
tests passed eight consecutive runs, and the combined defensive suite passed
45/45. The application server and its deployed behavior are outside this
test-only change.

## First bounded offline fix

The HSA parser recognized a score after `HSA` or explicit `/150` but missed questions that introduced the table and season before stating the score. The production answer then used the provider and treated a season as the score. The development change accepts a single score followed by an explicit A00/30 conversion, with ambiguity and mixed-method controls, and leaves the verified lookup and citation source unchanged.

The 323-record packaged corpus gives 94 → 25.02 and 113 → 28.00 from the official table with no provider call. 132 is outside the published table and is not extrapolated. A request for 2027 does not reuse the 2026 table. These offline probes do not qualify conversational generation or the public deployment.

The Windows Python 3.14 regression suite completed with 3,888 passed, 18 skipped
and one Waitress teardown warning on the localhost-enabled rerun. The first
run failed eight fixture tests because the sandbox denies loopback sockets.
The [offline receipt](evidence/uet-closeout-20261209/offline-hsa-receipt.json)
binds the local source and corpus hashes to the observed results.

## Cutoff comparison and preference follow-ups

The public admissions-only diagnostic established a cutoff score and an
entry threshold, then failed to apply them after the applicant supplied or
revised a final score. Offline inspection confirmed separate routing bugs:
the threshold cue discarded the explicitly requested cutoff, the revision
resolver required the year and score in the same preceding message, and the
30-point scale could be counted as an extra score. The candidate keeps both
requested metrics and resolves an unambiguous recent comparison from user
turns. Existing citation and generation guards remain in use. It does not
carry figures across a conflicting programme, unrelated topic, ambiguous
numeric choices, or a raw 150-point scale.

On the same four reserved development turns with the real 323-record corpus,
the committed base passed **0/4** and the working candidate passed **4/4**
offline with generation disabled and the saved user history held fixed. The
candidate combines the published scores, applies the preference rule only at
the applicable boundary, and avoids promising admission. This comparison
does not exercise provider generation. The current local full regression
completed with **3,890 passed, 18 skipped**. [Cutoff and CI receipt](evidence/uet-closeout-20261209/offline-cutoff-receipt.json).

GitHub reports [all six jobs passing for committed main](https://github.com/trbk07/campusai-university-rag/actions/runs/48233206152)
and [the previous serving source's Lite job passing](https://github.com/trbk07/campusai-university-rag/actions/runs/48232520396).
Neither run covers the local changes. A read-only production check returned
healthy readiness and the expected corpus. The first health request took
18.05 s, then readiness took 0.301 s. No idle sleep or actual inference was
observed in that check, and the responses still do not bind the backend SHA
or image digest.

## Tuition period and personal savings follow-ups

The mixed wording in the saved production development conversation exposed
separate failures. An intake date phrase turned the initial fee question into
an enrolment request. The short form of a programme exclusion reached raw
code extraction. The annual-versus-semester follow-up had no scoped path, and
the monthly estimate discarded every question containing a monetary amount.

The local candidate treats intake timing as a fee qualifier when no separate
enrolment request remains, applies the same exclusion to retrieval and
programme scope, and rebuilds the fee from a single consistent official annual
row. It accepts one explicitly labelled amount already set aside when the
applicant asks to split the remainder, keeps clear savings context across
follow-ups, and does not interpret that estimate as the school's payment
schedule. Explicit changes to programme, year or topic block prior fee reuse.

The provider-disabled comparison on the same three reserved development
turns and the same 323-record index changed from **0/3 to 3/3**. One real
indexed amount, VND 44 million for CN2 over the academic year, yields VND
4 million per month after subtracting the user's VND 8 million and dividing
by nine. The complete local suite at this source is **3,892 passed, 18
skipped**. Neither this comparison nor the suite measures live conversational
generation or changes production. [Tuition receipt](evidence/uet-closeout-20261209/offline-tuition-receipt.json).

## Provider overload and composite delivery

The admissions browser run recorded a fallback-looking answer with HTTP 200
and no degraded marker. The offline reproduction confirmed that both
multi-part result assemblers dropped that marker and any retry hint, so the
browser rendered a normal success and the exact answer cache could retain it.
The planner also reduced provider failures to a string, dropping the retry
delay. The sub-query executor checked `quota`, whereas the production Gemini
client exposes `quota_governor`.

The candidate preserves the original provider exception internally and
returns only its safe classification and retry delay. It propagates that
metadata through composite results, keeps those results out of the cache,
and stops further generation in a governed turn after a definitive rate or
authentication failure. Verified local sub-answers still run. The UI uses the
existing absolute retry countdown for degraded responses and preserves the
deadline on reload.

Three focused regressions fail on committed main and pass on the candidate.
The full local suite is **3,895 passed, 18 skipped**. In actual isolated
Chrome on loopback, a simulated 12-second provider delay preserved the
sourced tuition answer, synchronized the note, button and status, survived
reload, and offered a manual retry in the same turn. All five browser checks,
the static fixture build, and the local secret scan passed. The Docker engine
was unavailable for a current local image run. This evidence uses a provider
fixture and does not establish native quota savings, production security,
container performance, or deployed parity.
[Provider and browser receipt](evidence/uet-closeout-20261209/offline-provider-receipt.json).

## Arithmetic rendering and development retrieval

The deployed inline formatter accepted spaces adjacent to opening and closing
emphasis delimiters, interpreting two multiplication operators as italic
markup. The current delimiter check keeps those operators in text. Invoking
the committed formatter reproduced the missing characters and the candidate
preserved them. Actual Chrome on the local WSGI app passed 52 checks covering
formatting, copy with sources, responsive navigation and transport errors.
A separate controlled run passed 10 checks covering persistence of 25 chats,
focus and horizontal table scrolling at 390 × 844, and a synchronized
countdown with same-turn retry. The full local suite at this source passed
3,954 tests with 18 skipped.

Applied the frozen development lexical ranking protocol to committed main and
the candidate with the same 323-record index. All 80 top-five rankings were
identical. Of the 70 answerable turns, 68 had all reviewed source-witness units
in the top five. The upper bound is 69 because one incomplete turn includes an
unjudged witness. This exceeds the 63/70 development retrieval threshold in both
runs. The ten absence controls are excluded from that threshold. Generation,
native latency and final acceptance were outside these measurements.
[Local UI and retrieval receipt](evidence/uet-closeout-20261209/offline-ui-retrieval-receipt.json).

## Release identity preflight

The Lite CI startup runner and backend operator log now derive an identical
identity from the verified index, startup mode and loaded source/configuration
files. A focused local test exercised both paths with the real 323-record
bundle and a disabled provider. The readiness JSON keeps its original shape.
The production-origin frontend build recorded hashes for HTML, CSS and JS.
GitHub confirms remote main remains `ebbaa4e870af33eb1fd5ed9e4495b4446504c1b2`.
The full Windows suite passed 3,955 tests with 18 skipped. One existing
Waitress loopback fixture emitted `WinError 10038` while closing its socket.

GitHub Actions verified candidate `5e6c200` in the [full CI matrix](https://github.com/trbk07/campusai-university-rag/actions/runs/48324881037)
and in [a repeatable Lite OCI export](https://github.com/trbk07/campusai-university-rag/actions/runs/48497199237).
The SHA-256 of the exact OCI manifest, the tested container configuration,
index and runtime fingerprints are recorded in the
[CI release artifact receipt](evidence/uet-closeout-20261210/tested-lite-oci.json).
The one-CPU, 512 MiB Linux fixture reached readiness in 0.444 s, with 48,947,200
bytes process peak RSS. It used a disabled provider. Host sleep/wake latency,
inference RAM and public deployment parity remain open. The public frontend's
JS still matches `ebbaa4e`, and public backend readiness reports the expected
corpus. Readiness gives no evidence for the backend commit or running digest.
The [runtime runbook](UET_PUBLIC_RUNTIME.md#compare-the-candidate-and-deployment)
describes registry, deployment and rollback verification.

The README reports the `post_upgrade_40` result as an automated response check.
The historical local runner checked expected/excluded text and citation
presence. Its outputs contain no ranked evidence or claim-level citation
judgments sufficient to support the former README recall and precision claims.
The frozen historical reports and raw outcomes remain available.

## Three-version offline comparison

Ran the same frozen development draft replay and controlled WSGI checks on
`d50423e` before quota changes, `dc9eafe` after them, and candidate `5e6c200`.
Each used the same development draft inputs and the WSGI checks used the same
323-record corpus and scripted provider. The historical development replay
preserved 32/32 reviewed valid drafts and blocked 6/6 negative controls at all
three commits, with identical per-case results. Eight provider-failure records
remain outside the validator denominator of 47. This gives no evidence of a
validator regression on the saved inputs.

All six WSGI expectations passed before the quota change and in the candidate.
Only four passed on `dc9eafe`. It reused a context-specific reply in two other
fictional contexts and avoided two fixture invocations as a result. The
candidate retained the standalone exact answer cache and the sourced tuition
lookup with zero fixture calls on those paths. This confirms one concrete
mechanism behind lost context and quantifies its call-count trade-off in the
fixture. Latency, native tokens and overall Gemini savings remain open.
[Offline comparison receipt](evidence/uet-closeout-20261210/offline-routing-g3-comparison.json).

## Native observability preflight

The existing runner's observer could mistake a multi-line semantic instruction
for the JSON payload and prevent the planner call from reaching the provider.
Its trace also missed transport calls made inside sub-query worker threads.
Both failures reproduced on the old harness with offline fixtures. Semantic
plans and grounded drafts now have separate trace entries. Completed worker
calls contribute to the request's observed attempts. Pending worker tasks
mark the count incomplete and stop a cohort, as do observed provider quota
or authentication errors even when a sourced fallback returns HTTP 200.
Token receipts retain the denominator of missing provider measurements.

These changes are confined to evaluation tooling. The functional runner now
verifies the BM25 index, sources and active Lite manifest before preparing an
attempt. A read-only CLI preflight reproduced all three hashes from the tested
OCI archive. It checked one synthetic control question against the canonical
registry and 168 journals, leaving the registry unchanged and creating no new
journal. The older T7 runner and its frozen protocol retain their historical
index. The dry run did not contact Gemini or exercise a held-out cohort.
[Lite harness preflight receipt](evidence/uet-closeout-20261210/lite-native-preflight.json).

## Paired development preflight and deterministic results

Two four-turn development conversations and their rubric were committed by
digest before collecting any answers. Read-only preflight found no exact
overlap across the canonical registry, 168 journals and 232 digests from
recent local evidence. These questions are for comparison and repair. The
independent acceptance set retains separate conversations and fact families.
[Development commitment](evidence/uet-closeout-20261210/paired-dev-commitment.json).

The admissions conversation ran on the candidate with the provider disabled.
The result was one pass, two partials and one failure. The score above the
published cutoff correctly kept the reference programme and treated the
preference rule as a tie-break. Three matched controls isolated the other
behaviors. Removing the formatting instruction removed an irrelevant scope
refusal. Expanding the unaccented shorthand restored programme carryover and
the preference comparison. Asking for the cutoff alone returned the correct
number, while adding the tie-break activated the priority formatter and
omitted the cutoff. These are deterministic product findings; the result says
nothing about how the model would respond. The open conversation was not sent.
[Deterministic observations](evidence/uet-closeout-20261210/paired-dev-offline-admissions.json).

### Repairs to the offline admissions paths

The splitter now treats narrowly recognized formatting and citation fragments
as presentation constraints. A paired cutoff and threshold lookup retains the
explicit `respectively` order and each fact's source. The score revision path
recognizes a labelled abbreviated preference rank and separates an explicit
score scale from non-score units across sentence boundaries. The verified
priority formatter includes the matching cutoff when both facts are requested.

All four development turns satisfied their existing rubric through local WSGI
with the provider disabled. Three generalization tests failed on `5e6c200` and
passed on the repair. Dev80 retained 68/70 confirmed evidence recall at 5 and
the G3 draft replay retained 32/32 valid drafts and blocked 6/6 negative
controls. These results cover the local paths. The serving code has changed
since the previous Lite build, so its OCI receipt remains bound to `5e6c200`.
Fresh native acceptance and production parity remain open.
[Repair regression receipt](evidence/uet-closeout-20261210/admission-paths-regression.json).

Full [GitHub Actions CI](https://github.com/trbk07/campusai-university-rag/actions/runs/48501487390) passed.
GitHub Actions also built and tested a new Lite OCI for `ccbfc4e`, and the local
archive independently matches the CI receipt. The 512 MiB Linux fixture
reached readiness in 0.486 s, with 49,090,560 bytes process peak RSS. Four
development turns also passed through the matching local WSGI and Chrome
interface with the provider disabled. The rendered citation links on the
first answer point to the separate threshold and cutoff notices. The video
was retained locally and all ten encoded frames decoded successfully.
Production deployment and native acceptance are still open.
[New OCI and browser receipt](evidence/uet-closeout-20261210/tested-lite-oci-ccbfc4e.json).

## Native and public acceptance proposal

The following allocation requires separate owner approval and current free-tier
headroom before sending questions. The admissions-only exploratory cohort and
each prior allocation retain their existing scope.

1. Run eight agreed development turns in the same order on each of the three
   frozen versions (pre-quota, committed main and candidate). Use two four-turn
   conversations covering grounded follow-ups and open conversational judgment.
   Reserve up to 24 submitted turns and report each outcome, tool/provider
   attempt, token use, route and latency. Freeze the comparison rubric before
   collection. Stop on verified service limits. Count errors and timeouts in
   their denominators and keep each version's receipt separate.
2. If the candidate clears development, freeze its execution identity before
   the [expanded 200-turn evaluation](#expanded-post-release-acceptance-benchmark).
   Keep its fact families and conversations separate from development.
   Archive timestamped question and gold commitments before generation, obtain
   independent review, and apply the gates specified for the expanded profile.
   Any candidate change after collection requires a fresh, separately approved
   cohort.
3. Before public promotion, bind the Git SHA, image digest, frontend asset hash,
   corpus and index hashes, model, prompt, config and guard fingerprints to the
   deployed candidate. Verify current account tiers and remaining budget in their
   dashboards. Capture the provider counters before and after named runs, and
   obtain actual host metrics for wake from sleep, warmed queries and peak memory.
   Keep the deployment ID and rollback digest in the receipt. Reserve four fresh
   smoke turns after promotion, within the approved allowance, for answer,
   citation navigation, contextual follow-up and a valid out-of-scope response.

### Independent bank drafting progress

The current candidate has a draft of 40 fresh turns in ten conversations:
32 questions requiring official evidence, four boundary turns and four
conversational turns. The same author drafted the questions and rubric. Exact
digest preflight found no overlap in the canonical registry, 168 journals or
240 recent question digests. The question bytes, offline rubric and review
protocol have separate commitments. They remain outside serving and require
independent review before finalizing the bank. No browser query or reservation
was made. [Draft commitment and preflight](evidence/uet-closeout-20261210/independent40-draft-preflight.json).

The read-only `scripts.evaluation.preflight_uet_independent40` command verifies
the local draft bytes, the ten contiguous conversations, the current canonical
registry and retained journals, and the OCI archive against its CI measurement
and identity receipt. The verified archive and 168 retained journals reproduced
the binding on December 10, with zero exact question overlaps. The output
contains identity and aggregate counts only. It does not open the gold, reserve
a turn, or authorize collection. Independent review and real application
acceptance remain open.
[Offline receipt](evidence/uet-closeout-20261210/independent40-offline-verified.json).

### Candidate quota and restart evidence

Eight focused offline tests passed with the current serving sources. The
local Upstash-compatible HTTP fixture admitted exactly three out of eight
concurrent requests, retained counters and cooldown after restarting the
application client and fixture server, and exercised fail-closed behavior.
The command-budget probe recorded 7 EVAL requests for one simulated provider
call, 13 for two, and 1 for admission denial. Under the historical assumptions
of 9,000 monthly queries, 20% with repair, 30 cold boots, and one billed command
per EVAL request, that projects 73,890 commands before additional traffic.
The fixture uses SQLite and a stubbed provider. Current Upstash billing and
usage, hosted restart durability and native inference remain unverified.
The local offline suite used the CI test directory and passed 3,912 tests with
16 skips. [Quota and test receipt](evidence/uet-closeout-20261210/local-quota-preflight.json).

The proposed 40-turn rubric now has an offline aggregation layer that reuses
the shared metrics. Fixtures exercise fixed denominators for unsent and failed
turns, missing retrieval traces, semantic citation review, exact thresholds and
critical misinformation. Its output reports numerical checks only. A score
requires an independently reviewed cohort and provenance for the observations
being graded.
[Gate arithmetic](../scripts/evaluation/uet_independent40_gates.py).

## HSA table efficiency

The public benchmark observed incomplete HSA comparisons and missing
percentiles. Inspection established that the packaged official rows already
contain the `Thứ hạng (%)` field. The reader recognized a shorter label and
dropped the value. The direct answer path could also return only the first
score, or send an endpoint question into model-led routing despite having
the table. The fix reads verified records dynamically, keeps both cited rows
in the response, and computes the difference with decimal arithmetic.

On four newly written offline development probes against the same packaged
index, the pre-change code met 0/4 expected outcomes and attempted four fixture
provider calls. The updated code met 4/4 with zero calls. A verified tuition
control stayed correct at zero calls, and a 2027 comparison with no table
continued to abstain. The regressions also exercise the WSGI zero-cost entry
point, which executes before AI admission. No live provider signal or
production throughput was measured in this experiment. General conversation,
advising and mixed requests keep the existing routing and provider settings.

The code-derived admission boundary is 300 daily AI-path requests in the
Render blueprint, with 450 provider attempts in the Gemini governor. Verified
zero-cost requests have a separate rate guard and can bypass AI admission.
Actual active deployment values and the Gemini project's remaining quota
require control-plane evidence. This patch leaves both limits unchanged.

The local UET observer previously retained only the last completed
`collect_uet_evidence` result. Concurrent sub-queries could overwrite each
other's evidence lists. The observer now preserves each list in its original
rank order and records monotonic start/end timestamps for retrieval and
generation. The older summary field remains available for archived tools.
Keep per-sub-query results distinct in review. A turn served by a
deterministic lookup can have no ranked retrieval capture, so report its
source selection separately and leave strict Recall@5 unverified for that
turn. Fifteen focused observer, summary and acceptance tests passed.
[Observation code](../scripts/evaluation/uet_native_observation.py).

The native observer also counts provider-reported model versions separately
from the configured model and reports how many attempts omitted that field.
The fixture verified one reported version and one transport failure with no
version. Failed or incomplete observations cannot establish model parity.

The native browser collector now rejects stale conversation history before
the request reaches the provider. It checks that a reset clears history and
prior-turn metadata, and that a follow-up includes the latest previously
accepted user message from the same session. It allows the browser to drop
older history for size limits. An offline check of twelve archived G3
development requests matched the expected session in all ten starts and both
follow-ups. Nineteen focused tests passed. This check covers browser request
isolation and does not score the model's use of context.
