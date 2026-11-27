# Local coordinated field references

A standalone question can name two fields and then refer to them as "hai muc nay". The old context resolver requested clarification before retrieval. The repair recognizes a bounded, explicit coordination of two distinct fields. Missing antecedents, deictic field names, duplicate fields and mismatched counts still need context. Source validation and grounding remain unchanged.

Changed production file: `src/campusai/rag/context.py`. Regression: `tests/test_local_coordinated_fields.py`. Fictional regressions3FAIL/6PASS before ->9PASS after; focused58PASS; maintained3345PASS in42.02s. An initial deictic false acceptance was caught and corrected before candidate verification. Initial local temp-directory setup errors are retained separately.

Offline replay leaves the resolution values of all100 saved baseline turns unchanged. The earlier fresh degree/award question now resolves locally, but was not resent; its original FAIL remains. No gold, PDF, model, provider, prompt or index was changed. No new code comments were added.

A genuinely unasked question about regular teaching weekdays and hours was frozen with an offline rubric, then submitted once through the actual Edge app with both original PDFs selected and byte-verified. Result: PASS, weekdays Monday through Saturday and06:00-20:00, correct original physical-page5 citation, complete rank1 witness,4.737s HTTP latency. The raw draft and final agree. This is one development diagnostic, not a new100-turn accuracy or independent acceptance result.

![Actual final web answer](media/vdt-local-coordinated-fields.png)

Public [result](../benchmarks/vdt/results/local-coordinated-fields/results.csv), [trace](../benchmarks/vdt/results/local-coordinated-fields/trace.jsonl.gz) and [verification](../benchmarks/vdt/results/local-coordinated-fields/verification.json). Local source pin, preflight, tests and journal: `evaluation/results/vdt-20261127/local-coordinated-fields/`.

The actual video contains the final answer:39/39 decodable frames,7.781s,740681bytes; final screenshot/frame visually inspected. It remains local and Git-ignored at `native/recording-000/videos/web-session.mp4`. Earlier failure videos remain retained. A successful diagnostic does not establish that the entire app meets its quality goal.

The measured frozen baseline is still22/100 answers,35/95 strict source-factRecall5 and19/35 conditional final accuracy. Full post-fix measurement, independent holdout, ablations and remaining retrieval/grounding/completeness repairs remain OPEN.
