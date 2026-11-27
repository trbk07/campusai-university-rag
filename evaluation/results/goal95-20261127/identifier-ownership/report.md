# Identifier ownership and release check

Video cleanup: the owner delegated assessment. After the improved capture and UI responsiveness check passed, original MP4s were deleted; screenshots, traces, recording metadata, hashes and a compact actual-session GIF in README remain. See `delegated-video-review.json`. Earlier video paths below are historical and no longer resolve.

The validator previously accepted a literal process-header code as the identifier of a requested form, because the code itself appeared in a supported claim. The new `identifier_ownership.py` checks the requested form/code relationship in both its displayed citation and the original same-claim source. A code belonging to a different form cannot be borrowed. No document name, institution, page or identifier prefix is hardcoded.

Regression:4PASS/2FAIL before,6PASS after (`before.xml`, `after.xml`). The original saved critical failure is now rejected offline specifically as `identifier_owner_not_supported`; no question was resent and no provider was called (`saved-replay.json`). The missing correct form-code retrieval remains unresolved; rejection prevents unsupported attribution and is not counted as a correct benchmark answer.

Full maintained/historical suite: **3254PASS/0FAIL** (`suite.xml`). Actual Edge upload and normal-router Gemini check on a new synthetic notice returns the complete correct form identifier and page1 citation,2.022seconds. This1/1 functional check does not establish app-wide accuracy or95%.

![Actual web answer](native/answer.png)

Video capture now targets15FPS, handles viewport-size changes on a stable canvas, and verifies actual decodable frame counts before claiming completeness. Codec regressions include a deliberately truncated clip. The actual recording has126/126 decodable frames,10.59 measured captures/second. UI animation-frame p95 is16.7ms across489 observations, with0 browser exceptions during upload, animated typing and response. These observations support responsiveness in this local check; they do not prove every workflow/device is smooth. Recording metadata and UI frame timings are retained.

The owner delegated video quality review and cleanup. Video lifecycle decisions are recorded separately; screenshots, traces, source PDF, hashes and recording metadata remain. Source/code identifiers and expected values in this report are evaluation-only data, never production inference rules.

No new full accuracy measurement: earlier15/24=62.5% belongs to an older Gemini candidate. Current full accuracy and independent95% remain NOT VERIFIED. This release push is explicitly requested by the owner and does not signify that the overall goal is achieved.
