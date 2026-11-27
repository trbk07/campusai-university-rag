# Source-proved issue-month scope

The saved D001 draft was correct, but the visible-number guard rejected the
month in its document introduction. The repair retains that frozen first draft
offline. **It does not establish a new end-to-end accuracy.** The complete
pre-repair baseline remains [22/100](VDT_BASELINE_20261127.md).

## Verified cause and change

Both native D001 drafts give the correct English programme name. Their supported
claim records contain that name but omit the introductory issue month. The
validated page-one quote includes the original issue date. `grounding_finalize`
nevertheless emits `visible_numbers_not_in_verified_claims` for the month and
returns `unsupported_claim`.

`src/campusai/rag/presentation.py` now masks a repeated issue-month scope only
when one distinct, physically validated citation passage contains one own
issuance parenthesis with one valid whole date, and the question and answer
name the same issue month and year. Different months, years, effective-date
roles, invalid source dates, multiple passages and unrelated numeric claims
remain subject to the existing guards. No model, prompt, provider, PDF, gold or
index was changed. This deliberately does not authorize arbitrary calendar
facts from surrounding documents.

| Verification | Result |
|---|---:|
| Fictional general regressions before repair |3 FAIL /16 PASS|
| Same regressions after repair |19 PASS|
| Saved first-draft replays |38; D001 retained, other37 unchanged|
| Replayed first prompts identical to native prompts |38/38 before and after|
| Live provider calls in replay |0|
| Maintained test scope with writable task temp directory |3328 PASS,38.91s|
| Wheel build and source/UI content verification |PASS|

Regression: `tests/test_source_issue_month_scope.py`. Reproduction uses the
retained `scripts/release/replay_saved_provider.py` with `--first-draft-only`,
the captured pre-generation results and provider payloads, once with the saved
pre-change source and once with current source. Only `case_id=id` is added to
adapt the retained collector format; questions, payloads and contexts are not
changed. Local input hashes, source snapshot and output hashes are retained in
`evaluation/results/vdt-20261127/calendar-scope/`. The replay is a component
diagnostic, not a new prediction, repeat of D001, or benchmark point.

The first local full-suite invocation had373 setup errors because the default
Windows pytest temp directory was inaccessible. It had no assertion failures.
The complete run with an explicit writable task directory passed; both XML
receipts are retained. This environment issue did not change app code.

Publication audit also found that Git's automatic line-ending conversion
changed committed artifact bytes from the original Windows files. Byte-preserving
attributes now restore the original pre-inference SHA-256 pins for source
manifest, question/gold files, audit receipts and published results. These are
line-ending corrections only: source facts, questions, predictions and grades
are unchanged. The [Git-byte receipt](../benchmarks/vdt/results/issue-month-component/git-byte-verification.json)
checks the actual staged blobs, not only working files.

## Actual web checks: both remain FAIL

Two genuinely unasked questions were frozen with offline rubrics before being
sent through the actual Edge web app on the same original UEL/NTU fixture and
candidate. Both selected PDFs were byte-verified through the app. The collector
does not read gold. Neither question nor D001 was retried.

| New question | Expected source fact | Observed final / verified layer | HTTP time |
|---|---|---|---:|
| Degree level and Vietnamese award type |Undergraduate; bachelor|Clarification before retrieval. The local-reference predicate returnsFalse, previous-topic predicate returnsTrue, and no history anchor exists. The exact grammar repair remains OPEN.|0.0179s|
| Discipline code |7340405|Insufficient-evidence refusal. All8 pre-generation chunks and the7607-character packed context omit the required code; four of the actual top5 are from the other university. Alias/ranking predicate remains UNRESOLVED.|10.3239s|

Neither run reaches the repaired date-scope predicate with a supported answer.
They therefore do not verify native generalization of this repair. Their
failures stay in [results.csv](../benchmarks/vdt/results/issue-month-component/results.csv)
and the [identifier-redacted raw trace](../benchmarks/vdt/results/issue-month-component/trace.jsonl.gz).
The [offline replay summary](../benchmarks/vdt/results/issue-month-component/replay-summary.json)
is separate. Do not pool these probes with the100-turn baseline or a different
candidate to create a new score. The evidence points to earlier context and
retrieval failures; it does not justify blaming LLM reasoning.

![Actual context-routing failure](media/vdt-issue-month-context-failure.png)

![Actual discipline-code retrieval failure](media/vdt-issue-month-retrieval-failure.png)

Both actual browser videos include the rendered final and have been decoded
and visually checked:16/16frames,3.200s,398531bytes;68/68frames,13.557s,900793bytes.
They remain local and Git-ignored under `calendar-scope/native/recording-000/videos/`
and `calendar-scope/native-code/recording-000/videos/`. The owner later authorized agent assessment and deletion only when the app
works well. Both probes failed, so that condition is not met and both videos
remain retained; owner viewing is not required for these two videos. Earlier baseline video gaps remain disclosed
in the baseline report.

Baseline source/citation judgments are now published in the baseline report.
Next priorities are ablations and general repairs to local references and source-aware retrieval.
Independent holdout outcomes remain unopened. All acceptance thresholds are
OPEN; no95% claim is made.
