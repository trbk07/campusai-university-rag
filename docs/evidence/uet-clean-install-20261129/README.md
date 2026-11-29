# Isolated Windows installation check

An immutable Git source export of `e8b62cf7eecfed2e8859814ead4477fd2f744b11` and a fresh Python 3.12.13 virtual environment passed the documented full dependency installation and offline verification on 29 November 2026. The [UET guide](../../operations/local-install.md) now uses that Python line and the `server` extra. This was an existing Windows host with a reusable uv cache, not a clean OS, clone authentication test, model installation, inference or deployed-host qualification.

| Environment / attempt | Observed result |
| --- | --- |
| Python 3.14 offline frozen install | Failed in 0.508 seconds: required locked torch wheel absent from cache |
| Python 3.14 online frozen install | Killed at its actual 240-second subprocess deadline while dependencies downloaded; retained |
| Python 3.14 bounded install resume | Installed 136 packages in 85.963 seconds; unchanged lock; added documented `server` extra |
| Python 3.14 verification | Compatibility FAIL: locked RapidOCR requires Python below 3.13; import process exceeded 120 seconds; 3,532 tests PASS / 1 FAIL / 7 SKIP in 86.83 seconds |
| Python 3.12.13 fresh environment | Frozen install PASS in 101.303 seconds; all 136 packages compatible; isolated imports PASS in 122.723 seconds; three entrypoint help commands PASS |
| Python 3.12.13 offline suite | **3,533 PASS / 0 FAIL / 7 SKIP**, 3,540 cases, pytest reports 58.45 seconds |
| Documented index restore | PASS: exact three frozen files/checksums, 242 records; no reindexing or retrieval request |

The Python 3.12 line matches the existing Docker base. It changes no application source, locked dependency version, embedding/provider model or retrieval configuration, and consumes no additional post-dev generic fix. The isolated torch reports `2.14.0+cpu`; the original workspace environment is not reused. Imports verify the source and virtual environment are isolated and user site packages disabled. No model object was constructed by the import probe.

The failed Python 3.14 test is the existing oversized-request socket test, which raised WinError10054 instead of yielding the expected HTTP rejection. Its root cause remains unproven. A passing Python 3.12 run in another environment is not a transport fix or evidence that the intermittent reset cannot recur. Six skips require pinned OCR assets/Windows Arial absent from this export; one skip requires local Windows symlink permission. No OCR asset capability or complete extraction gate is claimed. Five unrelated untracked owner tests are not in the immutable source export, explaining its case count difference from the prior root suite.

## Reproduction and retained evidence

Source archive SHA-256: `46f8afdb9a49ee30d043c362e101d42cc209d7b1a4efe0b59bde5b50b9ae0d6f`, 22,452,602 bytes. Recreate with `git archive --format=zip e8b62cf7eecfed2e8859814ead4477fd2f744b11`. Preserve `uv.lock`, use a new directory/fresh virtual environment and the existing documented dependency sources:

```powershell
uv sync --frozen --python 3.12 --extra dev --extra feasibility --extra ocr --extra server
uv pip check
uv run --no-sync python -m scripts.operations.setup_encoder --help
uv run --no-sync python -m scripts.operations.serve_uet --help
uv run --no-sync python -m scripts.operations.serve_uet_public --help
uv run --no-sync python -m pytest -q tests
```

Credentials and inherited CampusAI settings were removed for these checks. Only dependency installation had network permission; verification used offline package/model settings, no model download, provider call, question or held-out request. Do not use a second checkout with empty provider accounting state for inference; follow the guide's migration warning.

- [Terminal Python 3.12 receipt](python312.json) and [both test summaries, skipped cases and retained failure](test-summary.json).
- Earlier [offline failure](install.json), [online deadline](online-install.json), [bounded resume](resumed-install.json) and [Python 3.14 verification](verification.json), retained without selecting only PASS outcomes.
- [Import/dependency output](selected-output.json), [all raw-log bindings](log-manifest.json), exact [import probe](probe.py) and [tested index-restore script](guide-index.ps1)/[receipt](index-restore.json).
- [Provenance/redaction receipt](receipt.json): raw JUnit/logs/receipts remain local under `.local_artifacts/uet-clean-install-20261129/`; public summaries remove machine hostname and private absolute paths. Duplicate source/virtual environments may be removed after bindings are checked; no historical baseline artifacts are removed.

These results close a bounded installation/documentation task. They do not establish final answer quality, provider stability, public TLS, eligible free hosting or DONE. See the consolidated [release report](../../UET_FINAL_REPORT.md).
