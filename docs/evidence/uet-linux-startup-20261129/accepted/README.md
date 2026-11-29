# Accepted isolated Linux startup measurement

Source `7f8673b76a69cf9d1007e479ce7bbb580e24b308`; [workflow run 46239502092](https://github.com/trbk07/campusai-university-rag/actions/runs/46239502092), [job 141272871811](https://github.com/trbk07/campusai-university-rag/actions/runs/46239502092/job/141272871811). Both completed Success. The three adjacent raw marker JSON files were extracted once from the authenticated job log, then read back and checked against the committed transport manifest. No terminal run was restarted.

## Measured result

| Quantity | Observed value |
| --- | ---: |
| Encoder/index startup | 11.925821511 seconds |
| Baseline process RSS | 299,020,288 bytes |
| Sampled peak/ready process RSS | 2,195,468,288 bytes |
| Process maximum RSS (resource API) | 2,195,144,704 bytes |
| Cgroup charged-memory peak | 865,271,808 bytes |
| Memory ceiling | 6,442,450,944 bytes (6 GiB) |
| CPU ceiling | 2 CPUs |
| OOM / OOM-kill events | 0 / 0 |
| Admissions / provider generation requests | 0 / 0 |

The actual BAAI/bge-m3 encoder revision `5617a9f61b028005a4858fdac845db406aefb181` loaded on CPU with the exact bank-bound 242-record index. Archive, corpus, model, revision and per-file hashes match the committed manifest. The container exited 0, with no OOM kill, UID/GID `10001:10001`, no network, read-only root/index/model mounts, dropped capabilities and no-new-privileges. `/output` was writable only for diagnostic receipts. Docker reports healthcheck `Test: ["NONE"]` and no health-probe state; the first attempt's inherited HTTP probes are absent.

## Interpretation and limits

This accepts one isolated actual-index Linux container startup subgate. A fresh process was measured after the asset downloads warmed the host page cache: this is **not a cold-host-cache measurement**. Process RSS includes resident mapped/shared pages, while cgroup charged-memory accounting can charge those pages elsewhere; the lower cgroup peak is not a host RAM requirement. Retain both without selecting the smaller quantity for free-host sizing. Neither a minimum memory requirement nor inference peak memory is established.

The unchanged cross-platform helper retains a Windows-oriented `measurement.limits` string in its raw receipt. The actual `platform` is Linux; the report uses Linux psutil process RSS, resource maximum RSS and the separately captured cgroup values. Small differences between sampled and resource maxima are retained as observed, not normalized.

The provider constructor was patched by the existing measurement helper. `sockets_opened: 0` describes its no-listener code path, not a packet capture; Docker network mode and disabled healthcheck are verified separately. No HTTP server, provider generation, browser, question, held-out evaluation or new retrieval variant ran. Public health/readiness, host entitlement, deployed persistence/TLS/proxy, provider reliability and final answer accuracy remain unverified. The production image and application source were not changed by this harness correction; it consumes no additional generic application fix.

[Exact CI observation](ci.json) | [Six-job source CI](main-ci.json) | [Raw startup](startup.json) | [Docker inspect](container-inspect.json) | [Index binding](index-binding.json) | [First attempt retained](../first-attempt/README.md).
