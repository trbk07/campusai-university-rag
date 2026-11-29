# Real-index Linux container startup - 29 November 2026

Status: **PREPARED; ACTUAL LINUX STARTUP PENDING. NOT DONE.**

The isolated `UET real-index Linux startup` workflow transports the existing frozen 242-record index without rebuilding or querying it. It explicitly verifies/downloads the existing pinned BGE-M3 assets, then uses the unchanged startup measurement helper inside the existing CPU image with network disabled, two CPUs and a 6 GiB ceiling. Provider construction is patched; no admissions question, held-out query or inference API call is made.

[Local preflight](preflight.json) verifies the canonical repository is public, the standard free runner policy, exact bank-bound archive extraction and all three embedded Python blocks. This does not prove Linux execution; retain PENDING until the actual workflow completes and its raw JSON is inspected. No extra cache, paid runner, image publication or large action artifact is added. Compact receipts are emitted in the job log.

[Transport and binding manifest](../../../releases/uet/README.md) | [Workflow](../../../.github/workflows/uet-linux-startup.yml) | [Root roadmap](../../../plan.md).

Remaining gates include free-host access/entitlement, deployed persistence/TLS/ingress, provider reliability and final quality/held-out qualification. A successful diagnostic cannot qualify a public host or live inference demo. No browser session/video is created by this startup-only diagnostic.
