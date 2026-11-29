# Frozen reviewed UET index transport

`reviewed-index-20261129.zip` contains exactly `bm25.json`, `dense.json` and
`sources.json` from the 242-record reviewed candidate. Every uncompressed byte
matches `benchmarks/uet/bank_commitment.json`. The adjacent manifest binds the
ZIP, file sizes, hashes, corpus, source hosts and actual BGE-M3 identity.

This is distribution of the existing snapshot, not a rebuilt index, a fifth
retrieval variant, a new evaluation candidate or generated admissions answers.
The records are from the reviewed public official UET/VNU sources. A preflight
checked the payload for credential patterns and absolute local paths. Model
weights, credentials, private student data, gold answers and evaluation outputs
are absent. ZIP entry times and permissions are deterministic.

The isolated `UET real-index Linux startup` workflow verifies this binding,
builds the existing CPU image, explicitly downloads checksum-pinned public
encoder assets and measures one startup with network disabled. It runs only on
the canonical public repository's standard Ubuntu runner, when its workflow or
transport changes or on manual dispatch. It adds no action cache, model upload,
container registry publication, account provisioning or paid runner.

The workload uses two CPUs, a 6 GiB memory ceiling, an unprivileged UID, read-only
root/index/model mounts and no external sockets during measurement. The existing
startup helper patches provider construction; no admissions question is sent.
Compact JSON evidence is retained in the job log, without uploading weights or
large artifacts. Linux startup evidence alone cannot qualify public hosting,
Free Tier inference entitlement, answer accuracy, TLS or the final release.
