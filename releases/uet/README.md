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

## December 8 quality-recovery candidate

This lexical release preserves the expanded base and adds a reviewed
HSA table, its formula, and the priority note from the 2026 cutoff announcement.
The archive contains the lexical index, its source registry, and a manifest
that binds both files. Dockerfile.lite selects this release by default.
Use the Docker build argument UET_LITE_INDEX_VARIANT=frozen to build the
previous corpus for rollback or to reproduce the frozen benchmark.

To use the candidate with the existing local server, extract the archive into
a new directory and set CAMPUSAI_UET_RETRIEVAL_PROFILE to uet-lite-bm25 and
CAMPUSAI_UET_LITE_MANIFEST to the extracted manifest.yaml. Pass the extraction
directory as the index argument to python -m scripts.operations.serve_uet.
Use the existing approved provider configuration when testing generated
answers. The loader rejects file hashes or item counts that do not match the
selected manifest.

To rebuild against the same reviewed sources, run
python -m scripts.operations.build_uet_lexical_overlay with the expanded index,
configs/uet_expanded_bm25.yaml as its base config,
configs/uet_hsa_conversion_review.json as the review, and the SHA-addressed
official HTML snapshots referenced by the review. The overlay script requires a
new output directory and verifies the input before adding records.
