# Real-index Linux container startup - 29 November 2026

Status: **FIRST RUN INTERMEDIATE; CLEAN HARNESS FOLLOW-UP PENDING. NOT DONE.**

The isolated `UET real-index Linux startup` workflow transports the existing frozen 242-record index without rebuilding or querying it. It explicitly verifies/downloads the existing pinned BGE-M3 assets, then uses the unchanged startup measurement helper inside the existing CPU image with network disabled, two CPUs and a 6 GiB ceiling. Provider construction is patched; no admissions question, held-out query or inference API call is made.

[Local preflight](preflight.json) verifies the canonical repository is public, the standard free runner policy, exact bank-bound archive extraction and all three embedded Python blocks. This does not prove Linux execution; retain PENDING until the actual workflow completes and its raw JSON is inspected. No extra cache, paid runner, image publication or large action artifact is added. Compact receipts are emitted in the job log.

[Transport and binding manifest](../../../releases/uet/README.md) | [Workflow](../../../.github/workflows/uet-linux-startup.yml) | [Root roadmap](../../../plan.md).

Remaining gates include free-host access/entitlement, deployed persistence/TLS/ingress, provider reliability and final quality/held-out qualification. A successful diagnostic cannot qualify a public host or live inference demo. No browser session/video is created by this startup-only diagnostic.

## First run and diagnostic correction

Source `af0bea96`, run `46239086437` and job `141271587940` completed Success and loaded the actual encoder/index. Raw markers are retained under [first-attempt](first-attempt/README.md). Startup was 13.394506556 seconds, sampled process RSS 2,196,480,000 bytes; cgroup charged-memory peak 865,091,584 bytes under the 6 GiB ceiling, with zero OOM events. OS page cache was warm after downloading weights, so these quantities do not establish minimum host RAM or cold-cache host capacity.

The inherited image HEALTHCHECK still made three failed loopback HTTP probes because this is a no-server diagnostic. The helper did not open a listening socket, but the wrapper's broad no-HTTP-socket wording was inaccurate. This first result is intermediate, not clean resource isolation or HTTP-health acceptance. The diagnostic-only follow-up disables HEALTHCHECK, captures its actual Docker configuration and preserves this original evidence. No production image/model/index/retrieval/generation change, no generic application-fix allowance consumed, and no question was resent. The follow-up is justified by a measured harness defect, not an expired observation.
