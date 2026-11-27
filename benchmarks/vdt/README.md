# CampusAI VDT benchmark

**Preparation only. No benchmark accuracy has been measured.**

The planned bank contains 160 questions: 100 development and 60 independent
holdout questions, separated by university and original PDF. Questions, gold
answers, source evidence and results will be published after verification.
Currently **20 development proposals** have separate question/gold files with
literal source-span bindings; visual review is pending and D013 is explicitly
flagged in [gold review](gold_review.json). These are not a frozen 160-question
benchmark. No VDT questions have been sent to a model.

See the [evaluation protocol](../../docs/VDT_EVALUATION_PLAN.md) for the order of
work, acceptance thresholds, fixed denominators, question locks, video retention
and retrieval/grounding ablations. The [source manifest](source_manifest.json)
pins four downloaded original PDFs by SHA-256, from UEL, NTU, TLU and UEB.
The NTU and TLU files are scanned documents with no native text layer. Original
PDFs remain unchanged and local. Gold answers/evidence and group labels must
never be application inference inputs.

The native evidence entries contain physical page, character offsets and hashes
of the exact source span under the specified PyMuPDF version. They can be
reconstructed from the pinned PDF without storing long source quotations.
The [seed](development.seed.json) is an unfinished authoring artifact; the
collector must read only the separate questions file for inference.

Download and verify sources:

```powershell
.venv\Scripts\python.exe -m scripts.evaluation.download_sources --manifest benchmarks/vdt/source_manifest.json --directory .local_artifacts/vdt-20261127/sources --receipt .local_artifacts/vdt-20261127/download-check.json
```

Reproduce the current draft into a fresh output prefix without overwriting it:

```powershell
.venv\Scripts\python.exe -m scripts.evaluation.build_native_bank --seed benchmarks/vdt/development.seed.json --manifest benchmarks/vdt/source_manifest.json --sources .local_artifacts/vdt-20261127/sources --output-prefix .tmp/vdt-draft/development
```
