# Run CampusAI UET locally

Status: **LOCAL_MVP, NOT DONE**. This guide covers the read-only UET undergraduate admissions application. Provider reliability, final answer-quality gates and public HTTPS deployment remain open in the root [roadmap](../../plan.md) and [release report](../UET_FINAL_REPORT.md). A local server or successful dependency installation does not establish those gates.

## Install the locked dependencies

Use a fresh checkout of the canonical repository and keep its `uv.lock` unchanged. Use Python 3.12 for the complete model/OCR environment, matching the existing Docker base. The locked RapidOCR wheel requires Python below 3.13; the isolated Windows Python 3.14.6 check failed dependency validation, so it is not a supported full-OCR setup. An immutable source export and fresh Windows Python 3.12.13 environment passed locked installation, all 136 packages' compatibility checks, isolated imports and 3,533 offline tests with 7 prerequisite skips. This used uv 0.11.28; it was not a clean OS and did not install encoder/OCR assets or call inference. Six OCR asset/Arial-dependent checks and one local symlink check were skipped. [Receipts, prior failures and exact scope](../evidence/uet-clean-install-20261129/README.md). Core CI also covers other Python/OS combinations; that does not establish the complete model/OCR environment on every platform. Allow space for dependencies and the separately installed 2,293,331,623-byte pinned encoder snapshot.

From the repository root in PowerShell:

```powershell
uv sync --frozen --python 3.12 --extra dev --extra feasibility --extra ocr --extra server
```

The extra `server` installs pinned Waitress for the production entrypoint. `dev` and `ocr` are included here to match the repository QA environment; OCR is an offline ingestion capability, not a public upload route. Dependency installation may download packages. `--offline` works only when every required locked artifact is already cached. The container uses the existing official CPU-wheel installer; do not substitute the local Windows environment for Linux resource evidence.

## Restore the reviewed index

Use the exact committed snapshot rather than rebuilding or changing retrieval for a smoke test. The transport contains the three frozen index files for the 242-record candidate and does not include credentials, model weights or runtime state.

```powershell
$archive = 'releases/uet/reviewed-index-20261129.zip'
$manifest = Get-Content 'releases/uet/reviewed-index-20261129.manifest.json' -Raw | ConvertFrom-Json
$indexDir = 'data/uet/index-release-reviewed-final-20261129'
if (Test-Path -LiteralPath $indexDir) { throw 'Keep the existing index; choose a new empty destination.' }
if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant() -ne $manifest.archive_sha256) {
    throw 'Index archive checksum mismatch.'
}
Expand-Archive -LiteralPath $archive -DestinationPath $indexDir
foreach ($file in $manifest.files_sha256.PSObject.Properties) {
    $actual = (Get-FileHash -LiteralPath (Join-Path $indexDir $file.Name) -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -ne $file.Value) { throw "Index file checksum mismatch: $($file.Name)" }
}
```

An existing reviewed index can be retained after the same checksum comparison. Do not overwrite a prior snapshot. The [transport manifest](../../releases/uet/README.md) binds the model, revision, corpus and file hashes; the [data guide](../UET_DATA.md) explains reviewed ingestion and rebuilds for administrators. A rebuilt candidate needs separate evaluation and cannot replace the frozen artifact silently.

## Install the exact encoder assets

Choose an explicit absolute model-cache path and use it for setup and serving:

```powershell
$env:CAMPUSAI_MODEL_CACHE = Join-Path $PWD.Path 'models'
uv run --no-sync python -m scripts.operations.setup_encoder --model-cache "$env:CAMPUSAI_MODEL_CACHE"
```

This explicit setup downloads the checksum-pinned BAAI/bge-m3 revision `5617a9f61b028005a4858fdac845db406aefb181`. It verifies every expected size/digest and keeps corrupt existing files for inspection. It does not call the answer provider. If the exact snapshot is already available, add `--source-dir` with its directory to copy and verify those files without a model download. Do not replace the encoder, bypass checksums or present a hash encoder as BGE-M3.

The current startup checks verify a real encoder/index, with distinct Windows and isolated Linux receipts in the release report. They do not measure a complete clean-machine setup, inference peak memory or free-host capacity.

## Configure the existing provider safely

The UET service uses `configs/free_llm.yaml`: fixed `gemini-3.5-flash-lite`, 60-second timeout, zero retries and one in-flight provider request. Its configured request ceiling is an application guard, not proof of the owner's active provider quota. Verify the existing project's Free Tier eligibility and current limits before generation; do not enable Billing, upgrade, change projects/models or reset counters to bypass a failure.

For an existing installation, stop its processes and preserve the quota/circuit databases referenced by that profile before moving to another checkout. Preserve existing public admission/HMAC state too when applicable; use the migration procedure in the [public runtime contract](../UET_PUBLIC_RUNTIME.md). Do not start a second checkout with the same key and empty usage state. Keep credentials private and outside Git, screenshots, command history and support logs.

Provide `GEMINI_API_KEY` through your local secret manager/process environment. The `serve_uet` entrypoint does not automatically load `.env`. Alternatively, the existing `scripts.operations.with_gemini_key` wrapper reads an owner-supplied ignored `configs/key.yaml` without echoing its value; an explicit key name selects the intended existing credential. Never use a different key/project to evade quota or evaluation locks.

## Start only the UET loopback application

With the existing credential in the process environment and the correct original quota/circuit state preserved:

```powershell
uv run --no-sync python -m scripts.operations.serve_uet data/uet/index-release-reviewed-final-20261129 --port 8000
```

For the existing ignored key-file method, use this alternative instead:

```powershell
uv run --no-sync python -m scripts.operations.with_gemini_key scripts.operations.serve_uet data/uet/index-release-reviewed-final-20261129 --port 8000
```

Open `http://127.0.0.1:8000`. This entrypoint binds loopback and serves the UET chat/citations path. Stop the server with Ctrl+C; closing a browser tab does not stop it. Do not expose the development socket to the Internet or interpret readiness as a successful inference. Questions and retrieved context are sent to the configured third-party provider for generation; local retrieval does not make generation offline.

All previously attempted evaluation questions remain locked, including errors and interrupted attempts. Starting a server is not authorization to resend them. Follow [AGENTS.md](../../AGENTS.md), retained journals and the roadmap before any permitted fresh evaluation; preserve browser video/screenshots/traces and all failures. Current native development collection remains stopped under its service-error rule.

## Offline checks and production boundary

```powershell
uv run --no-sync python -m pytest -q tests
uv run --no-sync python -m scripts.dev.secret_scan
uv run --no-sync python -m scripts.operations.serve_uet --help
uv run --no-sync python -m scripts.operations.serve_uet_public --help
```

Keep real provider credentials out of the test environment. Core/offline tests and `--help` do not establish answer accuracy. The isolated-install results and any dependency/environment failures belong in the release report, not a fabricated installation PASS.

Production requires the separate bounded Waitress entrypoint, durable state, exact trusted-proxy/Host/origin policy, measured resources and verified TLS/firewall/entitlement. Follow [UET_PUBLIC_RUNTIME.md](../UET_PUBLIC_RUNTIME.md). No authenticated eligible Vercel/backend deployment or public inference URL is available yet. Do not deploy the private server, an ephemeral notebook or a personal tunnel as the public demo.

## Retained legacy tools

`start-campusai.cmd` and `scripts.operations.local` launch the historical arbitrary-PDF application. They are not the UET launch commands. Legacy upload/delete, academic routing, multi-project fallback and OCR-worker instructions do not apply to the UET public surface. Their previous operational guide remains in Git history at `4eba88241c7fe4d2742d1c84d472ec0a3c59786c:docs/operations/local-install.md`; keep historical evidence and existing user state intact. Source and model/OCR attribution remain in [local-third-party.md](local-third-party.md).
