# One fresh native functional observation

Status: **one supported response; final gates unverified**. This is a single preselected buffer development turn, not a new test cohort, paired A/B score, stopped-dev continuation or provider-stability qualification. See the consolidated [release report](../../UET_FINAL_REPORT.md).

The owner reported that the existing Default Gemini Project has Free Tier access for the fixed Gemini 3.5 Flash-Lite model: 15 RPM, 250,000 input TPM and 500 RPD; no Billing setup, verification or upgrade request. Displayed usage was 3/15 RPM, 4.93K/250K TPM and 0/500 RPD, without a supplied time window. This is an owner report, not independent dashboard authentication. The original [entitlement record](../uet-release-blockers-20261129/owner-entitlement.json) remains byte-identical to its preselection binding; a [verbatim addendum](../uet-release-blockers-20261129/owner-entitlement-addendum.json) repairs only console-corrupted Vietnamese transcription. No counters were reset.

The [preselection](preselection.json) was recorded before prediction. The collector then checked all locks again immediately before sending the question. Its historical `NOT_STARTED` field is not the terminal result. The [terminal trace](results.json) remains `COLLECTED_NOT_SCORED`; the separate [same-agent semantic review](semantic-review.json) verifies this requested fact offline against the cached, checksum-bound original PDF.

> UET năm 2026 có tổ chức sơ tuyển trước xét tuyển không?

Delivered answer: **Năm 2026, Trường Đại học Công nghệ không tổ chức sơ tuyển. [1]** The sole emitted citation points to the amended official 2026 PDF, section 5.1, physical page 7; its selected quote is “Trường ĐHCN không tổ chức sơ tuyển;”. The delivered negation, year and citation are supported. No claim is made about other required facts or the unresolved SAT/certificate completeness failures.

| Measured stage | Seconds |
| --- | ---: |
| Browser request total | 69.407 |
| Routing/retrieval | 60.175 |
| Dense stage within retrieval | 60.165 |
| Generation | 9.228 |
| Actual provider transport | 9.203 |

There was exactly one provider attempt, one HTTP-200 answer, zero retries and zero fallbacks. Reported token use was 1,910 prompt / 91 output / 2,001 total. The first-query dense stage is consistent with encoder initialization, but does not isolate import, page-cache and encoding costs. Existing production transport preloads the encoder before bind/readiness; this measurement does not establish its counterfactual warm latency, p50/p95, inference memory or a latency gate. API `serviceTier: standard` is not proof of the account billing tier. The harness's raw `entitlement_verified: false` remains unchanged; the owner report is separate evidence.

The [append-only audit](lock-audit.json) verifies all 122 older journals unchanged and reconstructs the exact old canonical registry bytes after removing only the new question lock. The attempted question is now locked with one retained attempt. Seven eligible preselected buffer turns remain. Stopped dev40 stays at 28/40, no held-out request ran, and no new retrieval variant or generic application fix was used. No further live request is implied by this report.

![Actual answer and expanded official source](turn-1-source.png)

## Reviewed video cleanup and audit files

The actual browser session is **98.3 seconds**, 983 frames at 10 FPS, with 12-second answer and 8-second expanded-source holds. It includes the actual wait and has not been edited to hide failures or latency:

`D:\Project\.local_artifacts\uet-provider-recovery-20261129\videos\web-session.mp4`

The owner explicitly confirmed review and requested deletion on 29 November 2026. The exact MP4 was deleted after verifying its SHA-256 and 8,218,425-byte size; the path above is historical and no longer exists. [Owner authorization and cleanup receipt](owner-review.json) supersedes the pending-review state in the immutable original recording/results metadata. Other videos were not deleted. [Recording metadata/hash](recording.json), [HTTP trace](http-trace.json), [answer screenshot](turn-1-answer.png) and [welcome screenshot](welcome.png) remain independently retained. This is loopback desktop inference, not a public HTTPS/mobile deployment or the full release demo.

[Receipt](receipt.json) binds source/runtime manifests, raw/public result hashes and removed opaque `thoughtSignature`/`responseId` field paths. Original raw results and per-frame recording metadata remain local. No credentials, MP4 or browser profile are published. Unrelated pre-existing owner identity changes are excluded from staging; this observation is not a clean-tree final candidate.
