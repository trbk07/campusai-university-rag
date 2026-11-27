# Separate retrieval topics from output directives

The saved discipline-code failure exposed two separate upstream issues: unresolved source identity and retrieval contamination by an output-only instruction. This phase repairs the latter. Source alias resolution remains OPEN.

The new `src/campusai/rag/query_presentation.py` helper projects only bounded output-format fragments after an explicit question. It retains later source conditions, additional questions, quoted text, ambiguous language and history. `src/campusai/rag/service.py` uses that view only for retrieval. Generation still receives the full question. An opt-in observation records both views; no frontend, model, provider, prompt template, PDF, gold or index changed. No new code comments were added.

Regressions: `tests/test_retrieval_output_instructions.py`. Expanded before:3FAIL/11PASS. Final focused46PASS; maintained3360PASS in34.83s. Wheel/source/UI verificationPASS, including the new module. All100 saved baseline retrieval-query values remain unchanged; a saved failing probe loses its unrelated course-code output phrase. This offline replay is not a new answer or accuracy point.

One genuinely unasked engineer-duration question was frozen with an offline rubric and submitted once through the actual Edge app. Result:PASS,4.5years, complete rank1 source, correct physical4citation,3.575s. Both original PDFs were byte-verified through the app. Actual trace confirms the output directive is omitted from the retrieval topic but fully present in the generation prompt. Neither the earlier failure nor any locked question was resent.

![Actual native answer](media/vdt-query-topic-projection.png)

[Results](../benchmarks/vdt/results/query-topic-projection/results.csv), [raw trace](../benchmarks/vdt/results/query-topic-projection/trace.jsonl.gz), [verification](../benchmarks/vdt/results/query-topic-projection/verification.json). Local before-source copy, tests, source pin, rubric, journal and full evidence: `evaluation/results/vdt-20261127/retrieval-diagnosis/`.

Actual video:33/33 decodable frames,6.538s,611641bytes, final answer visually verified. Video remains local and Git-ignored at `native/recording-000/videos/web-session.mp4`; previous failure videos remain retained. This successful diagnostic does not prove overall app quality.

The earlier BM25 component experiments remain diagnostic: full query/both PDFs gives source-field rank22; filename-labelled single PDF alone gives6; first question alone/both gives6; both changes together give2. They are counterfactual lexical experiments, not native hybrid recovery or ablation accuracy. Source selection cannot be declared fixed from them, and an arbitrary filename must not establish institutional identity. Earlier routing still sees the full question and needs its own role-aware verification.

Frozen baseline remains22/100 answers,35/95 strict source-factRecall5,19/35 conditional final accuracy. Independent holdout, MRR/nDCG, full ablations and new full accuracy remain unmeasured.95% acceptance is OPEN.
