# Real-index Linux container startup - 29 November 2026

Status: **ISOLATED LINUX STARTUP SUBGATE PASS; PUBLIC RELEASE NOT DONE.**

The isolated `UET real-index Linux startup` workflow transports the existing frozen 242-record index without rebuilding or querying it. It explicitly verifies/downloads the existing pinned BGE-M3 assets, then uses the unchanged startup measurement helper inside the existing CPU image with network disabled, two CPUs and a 6 GiB ceiling. Provider construction is patched; no admissions question, held-out query or inference API call is made.

[Local preflight](preflight.json) verifies the canonical repository is public, the standard free runner policy, exact bank-bound archive extraction and all three embedded Python blocks. This historical preparation receipt remains unchanged; actual Linux execution is now verified in the accepted follow-up below. No extra cache, paid runner, image publication or large action artifact is added. Compact receipts are emitted in the job log.

[Transport and binding manifest](../../../releases/uet/README.md) | [Workflow](../../../.github/workflows/uet-linux-startup.yml) | [Root roadmap](../../../plan.md).

Remaining gates include free-host access/entitlement, deployed persistence/TLS/ingress, provider reliability and final quality/held-out qualification. A successful diagnostic cannot qualify a public host or live inference demo. No browser session/video is created by this startup-only diagnostic.

## First run and diagnostic correction

Source `af0bea96`, run `46239086437` and job `141271587940` completed Success and loaded the actual encoder/index. Raw markers are retained under [first-attempt](first-attempt/README.md). Startup was 13.394506556 seconds, sampled process RSS 2,196,480,000 bytes; cgroup charged-memory peak 865,091,584 bytes under the 6 GiB ceiling, with zero OOM events. OS page cache was warm after downloading weights, so these quantities do not establish minimum host RAM or cold-cache host capacity.

The inherited image HEALTHCHECK still made three failed loopback HTTP probes because this is a no-server diagnostic. The helper did not open a listening socket, but the wrapper's broad no-HTTP-socket wording was inaccurate. This first result is intermediate, not clean resource isolation or HTTP-health acceptance. The diagnostic-only follow-up disables HEALTHCHECK, captures its actual Docker configuration and preserves this original evidence. No production image/model/index/retrieval/generation change, no generic application-fix allowance consumed, and no question was resent. The follow-up is justified by a measured harness defect, not an expired observation.

## Accepted follow-up

Source `7f8673b7`, startup run `46239502092` and job `141272871811` completed Success. All three raw log markers were extracted once and independently checked against the committed manifest and actual Docker configuration. The exact pinned encoder/index started in 11.925821511 seconds; sampled peak/ready process RSS was 2,195,468,288 bytes, resource maximum RSS 2,195,144,704 bytes and cgroup charged-memory peak 865,271,808 bytes. The 2 CPU/6 GiB container exited 0 with no OOM; HEALTHCHECK is explicitly disabled (`Test: ["NONE"]`), no failed health-probe state, no network, nonroot and read-only root/index/model mounts. [Accepted raw evidence and accounting caveats](accepted/README.md).

This is a fresh-process, warm-host-page-cache diagnostic, not a minimum-RAM, cold-host-cache, public-health, inference-latency or deployment-capacity claim. The raw helper retains historical Windows-oriented limits wording; actual Linux RSS/resource/cgroup values are reported separately. Main source CI `46239502065` passed all six matrix/package/container jobs. No production application change, additional generic fix, provider/question request, held-out query or browser recording was made. Preparation and the contaminated first result remain retained rather than overwritten.
