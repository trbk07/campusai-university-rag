# UET public runtime boundary

## Current parity boundary — 10 December 2026

The current Dockerfile selects the expanded quality-recovery index, and recent
public browser receipts report that same snapshot. The public response does
not bind backend code, runtime configuration, model or image digest. The
November account, security and restart measurements below describe that
historical deployment. See the [closeout audit](UET_CLOSEOUT_AUDIT.md) for the
remaining runtime receipts.

Candidate `ccbfc4e` has a CI-tested OCI archive. The downloaded archive passed
local verification against the same runtime and container records. The public
readiness response still gave no backend commit or image digest in the most
recent read-only check, and the public JavaScript matched `ebbaa4e` on 10 December.
[Current tested OCI](evidence/uet-closeout-20261210/tested-lite-oci-ccbfc4e.json) ·
[Earlier `5e6c200` receipt](evidence/uet-closeout-20261210/tested-lite-oci.json).

### Compare the candidate and deployment

- Use `runtime_identity` from the `uet-lite-runtime` CI artifact and the
  `CAMPUSAI_UET_RUNTIME_IDENTITY` line from the same backend deployment's
  operator logs. Match the Git SHA, verified index, generation mode,
  configured provider/model and source/configuration fingerprints. Match the
  actual provider model from authoritative request observations during native
  acceptance. The operator log and CI startup receipt do not include secrets.
- Record the registry OCI digest from the tested Lite image and the digest
  selected by the Render deployment. The CI container ID identifies the local
  image configuration, while Render's Git-backed build creates a separate
  artifact. The generic release workflow builds the default Dockerfile. An
  approved image-backed Render release can select the immutable Lite digest
  directly. Record the previous deploy and image for rollback before switching
  an existing service, since a source change triggers a deployment.
  [Render image deployment](https://render.com/docs/deploying-an-image) ·
  [Render source changes](https://render.com/changelog/change-your-services-backing-repo-or-image-in-the-render-dashboard).
- Compare all three static asset hashes and the API origin with the approved
  output of `scripts/release/build_uet_frontend.mjs`. Record the Vercel deployment
  identifier and Git SHA from the control plane. For an image-backed backend
  without `RENDER_GIT_COMMIT`, reconcile the source SHA through the image build's
  provenance and matching runtime fingerprints.

[Local identity and frontend artifact](evidence/uet-closeout-20261209/offline-release-identity.json).

To upload a candidate for CI while holding production, include both
`[skip render]` and `[skip vercel]` in the commit message. The former uses
Render's skip phrase. The latter is evaluated by the ignored build step in
`vercel.json`. Use a separate authorized promotion of the accepted candidate.
[Render deploy controls](https://render.com/docs/deploys#skipping-an-auto-deploy) ·
[Vercel ignored build step](https://vercel.com/docs/project-configuration/vercel-json#ignorecommand).

After CI passes, an operator can dispatch **UET Lite actual runtime** with
`retain_oci` on the approved commit. Download `uet-lite-tested-oci` and the
companion `oci-receipt.json` from `uet-lite-runtime`. CI validates the archive
manifest and layer hashes and compares its configuration digest to the tested
container's image ID. For an authorized image-backed release, publish the
retained archive with digest preservation and compare the registry's returned
manifest digest to `oci_manifest_digest` before selecting that digest on Render.
The workflow itself only produces GitHub Actions artifacts.

### Current comparison and release recovery

The December 10 HTTPS fetch matched the candidate HTML and CSS byte for byte.
The served JavaScript matched the tracked bytes at `ebbaa4e` and differed
from `ccbfc4e`. The match identifies a file, with the Vercel deployment
identity still unverified.
[Static asset comparison](evidence/uet-closeout-20261210/current-frontend-parity.json).

The tracked `render.yaml` uses a Git-backed build. Before any authorized
switch to an image-backed build, record the current successful Render deploy
ID, its source and commit, the backing-source settings, and the immediately
previous Vercel production deployment ID and frontend hashes. Keep the previous
working backend and frontend pair together, including the frontend's API
origin. A source switch itself triggers a Render deployment. An image-backed
rollback requires the registry to still serve the exact old digest. Render
Free exposes the two most recent prior deploys for rollback, and Vercel Hobby
Instant Rollback applies to the immediately previous production deployment.
Capture the actual eligible IDs before promotion. The historical release tag
remains a source reference.
[Render source changes](https://render.com/changelog/change-your-services-backing-repo-or-image-in-the-render-dashboard) ·
[Render rollback](https://render.com/docs/rollbacks) ·
[Render Free](https://render.com/docs/free) ·
[Vercel Instant Rollback](https://vercel.com/docs/instant-rollback).

If the backend URL changes, reverse traffic at the frontend to the retained
deployment and verify that its old API origin is still available. If the URL
stays fixed, restore the former backend deployment and frontend deployment as
a pair if their contracts differ. Check the live deploy IDs, backend identity,
three static hashes, CORS, readiness and approved smoke results after recovery.
Preserve the existing RemoteKV counter state throughout. The rollback IDs,
registry artifact availability and hosted recovery have yet to be verified
for this release.

Both retained Lite archives (`5e6c200` and `ccbfc4e`) were read back from
disk. Their archive, manifest and configuration digests match the CI receipts.
The embedded BM25 index and source registry also match, along with six
selected files checked against their respective Git blobs. Both image
configurations declare the expected public server entry point and non-root
UID. Docker's local engine was unavailable for a fresh restart. The older
image is a local fallback reference. The actual prior production deployment
and its eligible rollback target still need control-plane evidence.
[Retained archive integrity](evidence/uet-closeout-20261210/retained-oci-fallback-integrity.json).

## Verified Live Stream B (`H1–H3`) Staging Receipt - 30 November 2026 (Asia/Bangkok)

All `H1–H3` prerequisites are verified live at `$0` (zero billing/credit card, commit `1c3e6427`):

- **Vercel Hobby Frontend:** `https://uet-admissions.vercel.app` (preview `https://uet-admissions-iwkasqnad-trbk07.vercel.app`, Standard Vercel Authentication enabled on Previews; Password Protection disabled).
- **Render Free Backend (`uet-lite-bm25` + `natural_grounded`):** `https://campusai-uet-admissions-api.onrender.com` (`srv-dc6in35g1s2s73cn58tg`, `dep-dc6j4sou01pc73cihevg`, `512 MB` / `0.15 CPU`, Singapore, deploy `30.8s` / boot `16s`, live restart `~8s`, warm `/ready` `p50 = 235.96 ms` / `max = 310.0 ms`).
- **Upstash Redis Free (`RemoteKVQuotaStore`):** `campusai-uet-quota` (`ap-southeast-1`, `https://hardy-teal-229374.upstash.io`, strictly `daily_quota_counter` + `circuit_breaker_state`, `0` PII/IP): `admission:daily_count = 5` survived Render restart (`5 -> 5`) and incremented `5 -> 6` post-restart.
- **Security Audit ([audit.json](evidence/uet-staging-security/audit.json) & [h3-live-receipt.json](evidence/uet-staging-security/h3-live-receipt.json)):** `11/11 PASS` (`401` staging token lock, `404` non-public routes, `403` bad CORS, strict `413` `>16 KiB`, strict `400` `>1500` chars/schema, `429 client_rate` + `Retry-After: 60` anti-XFF-spoof), desktop `1440x900` & mobile `390x844` drawer/focus verified, `0` cookies/storage/cross-tab bleed, `0` LLM calls spent.

## Selected $0 Hosting Architecture & Stream B Prep - 30 November 2026 (Asia/Bangkok)

### 1. Official Policy Verification: Always Free VM + SQLite vs Free PaaS + External KV

| Option | Official Verified Terms (Nov 2026) | Card / Billing Risk | Suitability & Decision |
| :--- | :--- | :--- | :--- |
| **GCP Always Free (`e2-micro`)** | 1 `e2-micro` (1 GB RAM, 0.25 vCPU shared), 30 GB standard HDD, US-only (`us-west1`/`us-central1`/`us-east1`), **1 GiB/mo North America egress** | **Card + Active Billing Account required**; overages are billed automatically | **Rejected** — violates zero-billing/no-card-risk guardrail |
| **OCI Always Free (`E2.1.Micro` / `A1.Flex`)** | `E2.1.Micro`: 1 GB RAM AMD; `A1.Flex`: ARM up to 2 OCPU/12 GB Free Tier pool (`Out of Host Capacity` common); 30-day $300 trial on signup; manual Linux/Nginx/DuckDNS domain needed for TLS | **Card + phone SMS required** (`~$1` temp hold; prepaid/virtual cards rejected); no billing without PAYG upgrade | **Secondary Fallback** — viable only if owner already holds an allocated OCI VM (`E2.1.Micro` fits Track B + SQLite) |
| **Fly.io / HF Spaces Docker** | Fly.io cardless is 7-day $1 trial only; HF Spaces Docker compute requires paid PRO/Team plan | Card or Paid subscription required | **Rejected** |
| **Render Free Web Service (`Track B`)** | **512 MB RAM**, **750 free instance-hours/mo**, **500 build pipeline min/mo**, sleeps after 15 min idle (~1 min wake-up); fits `uet-lite-bm25` (`40.3 MB` RSS / `28.4 MB` cgroup peak) | **No credit card required**; auto-suspends on limit breach with zero charges | **SELECTED Primary Backend** (`render.yaml` + `Dockerfile.lite`) |
| **Upstash Redis Free (`H2` Store)** | **250–256 MB**, **500,000 commands/mo**, **10 GB/mo**, strong single-region consistency, native HTTPS REST `EVAL` API | **No credit card required** | **SELECTED Primary QuotaStore** (vs Cloudflare KV's 1,000 writes/day + eventual consistency) |
| **Vercel Hobby** | **100 GB/mo** transfer, **100 deploys/day**, **Free Standard Deployment Protection (Vercel Auth)** for preview staging lock; `vercel.json` ready | **No credit card required** (strictly non-commercial) | **SELECTED Primary Frontend** (**Cloudflare Pages Free** unlimited static bandwidth + CF Access as secondary backup) |

### 2. Stream B Local Implementation & P0 Hardening Verified (Zero AI Core Changes)

- **Container & Index Parity (`Dockerfile.lite`, `.dockerignore`, `render.yaml`):** Builds Python `3.12-slim` with `CAMPUSAI_UET_RETRIEVAL_PROFILE=uet-lite-bm25`, `CAMPUSAI_UET_GENERATION_MODE=natural_grounded`, `CAMPUSAI_REQUIRE_REMOTE_KV=true`, verifies SHA-256 of `releases/uet/reviewed-index-20261129.zip`, unpacks strictly `bm25.json` + `sources.json` (`~336 KB`) read-only into `/app/index` (`chmod 555`/`444`), excludes `5.8 MB` `dense.json`, and keeps UID `10001:10001` CI compatibility intact.
- **Mandatory RemoteKV on Ephemeral Hosts (`quota_store.py`, `factory.py`, `uet_public.py`):** When `RENDER=true` or `CAMPUSAI_REQUIRE_REMOTE_KV=true`, `build_quota_store_from_env`, `create_llm`, and `build_public_application` **fail closed at startup** (`QuotaStoreUnavailable`) if `QUOTA_STORE_URL` or `QUOTA_STORE_TOKEN` is missing—never silently falling back to ephemeral `SQLiteQuotaStore`.
- **PaaS Proxy, Anti-Spoofing & End-to-End Staging Auth (`uet_ingress.py`, `render.yaml`, `admissions.js`):** Supports `PORT`/`RENDER_EXTERNAL_HOSTNAME`/env-var configuration, verified private/CGNAT proxy CIDRs (blocking `/0` and wide public CIDRs), Render Cloudflare edge header `CF-Connecting-IP` (available across all Cloudflare plans, unlike Enterprise-only `True-Client-IP`) + right-to-left hop peeling immune to `X-Forwarded-For` spoofing, Render internal `/health` probes, optional constant-time `X-Staging-Token` `401` enforcement, and in-memory tab-only staging unlock prompt in `admissions.js` (`0` secrets in bundle/storage; production unaffected).
- **Cold-Start UX, Security Verifier & KV Budget (`admissions.js`, `audit_uet_staging_security.py`, `measure_kv_command_budget.py`):**
  - Bounded `GET /ready` wake-up polling on cold start (`502`/`503` only, stops on `401`/`403`, never auto-retries `POST /api/query`).
  - `audit_uet_staging_security.py` runs payload boundary probes (`413` `>16 KiB`, `400/422` invalid schema/`>1500` chars) strictly before rate-limit bursts, **never treats `429` as PASS for payload validation**, and **never hardcodes `provider_calls=0`** (reports instrumented delta vs `blackbox_pre_inference_only`).
  - Measured Upstash command budget (`measure_kv_command_budget.py`, `RemoteKVQuotaStore` + loopback HTTP-KV + mocked Gemini transport): `3` `EVAL` on cold boot, `7` `EVAL` per 0-repair query, `13` `EVAL` per 1-repair query, `1` `EVAL` per `429` deny -> projected **`73,890` billed `EVAL` commands/month (`14.78%`** of Upstash Free `500,000/mo` at `300 RPD`, 20% repairs, 30 cold boots; even internal static `redis.call` upper bound `218,370/mo < 500,000`).

---

## Verified Lite runtime and hosting checkpoint - 30 November 2026 (Asia/Bangkok)

Selected intended launch profile: **Track B (`uet-lite-bm25`)**, explicitly preapproved by the owner's Final Execution Directives while no suitable free Track A VM is allocated. Hybrid remains available for rollback and remains the default unless the explicit Lite environment profile is set.

Exact context candidate `a75670a4d344d091075f27c81f7b77140d30f184` passes four test jobs plus package/container (CI46289864399), and Lite Linux runtime (46289864120): startup0.471022128s, process current/peak RSS40,275,968 bytes, charged cgroup peak28,442,624 bytes, nonroot/read-only under512MiB/one CPU, no dense/GPU packages/modules. Provider-free startup/readiness only; not inference memory or real-host cold start. [Current and historical receipts](evidence/uet-lite-runtime/README.md).

Two separate-process tests prove persistence of existing SQLite application/provider counters, HMAC identity, cooldown and unfinished-call charging without inference. [Tests](../tests/unit/test_quota_store_restart.py), [JUnit](evidence/uet-v33-ci-repair-20261129/quota-process-restart.xml). Verify actual host allocation before implementing RemoteKV. Migration must cover all three guards, and is not implemented/connected. An external store must perform atomic check-and-increment, never a client GET/increment/SET race. Upstash REST supports EVAL/transactions; WATCH is unsupported. EVAL and commands inside it consume command budget: predeclare command cost before connecting ([official REST API](https://upstash.com/docs/redis/features/restapi), [official billing](https://upstash.com/docs/redis/overall/billing)). No remote request/resource creation.

No owner backend or remote quota-store connection is available in the execution environment. Public policy review is separate from actual account, billing and restart verification. [Sanitized preflight](evidence/uet-v33-ci-repair-20261129/hosting-policy-preflight.json).

| Candidate | Current official public policy checked | Still unverified for this project |
| --- | --- | --- |
| [Render Free](https://render.com/docs/free) | 750 instance-hours/workspace/month; sleeps after 15 idle minutes; documented wake-up about one minute; filesystem changes lost at restart/redeploy/spin-down; no free persistent disk | Owner account/eligible allocation, RAM/CPU allocation, actual cold start, outbound API allowance and safe no-billing configuration |
| [Koyeb Free](https://www.koyeb.com/docs/reference/instances) | One free instance/organization, 512MB, 0.1 vCPU, 2GB SSD; no volumes; sleeps after one idle hour; Frankfurt/Washington only; vendor limits intended use to hobby/testing | Owner account/no-card eligibility and real latency at 0.1 vCPU; the one-CPU CI measurement is not equivalent |
| [Upstash Redis Free](https://upstash.com/pricing/redis) | $0, 250MB, 10GB bandwidth and 500K commands per month; adding a card upgrades to pay-as-you-go | Actual owner database/limits, auto-upgrade settings, command budget per request and application restart durability; monthly commands are not a daily entitlement |
| [Vercel Hobby](https://vercel.com/docs/plans/hobby) | Official free plan; included first 100GB fast data transfer and 1M CDN requests; 100 deployments/day | Owner account eligibility, current usage and actual staging access protection |
| [Cloudflare Pages Free](https://developers.cloudflare.com/pages/platform/limits/) | 500 builds/month, one concurrent build, 20-minute timeout, 20,000 files/site and 25MiB/asset; Functions have separate Workers quotas | Owner account connection, actual static deployment and security/header behavior |

Upstash [documents persistent writes to memory and block storage](https://upstash.com/docs/redis/features/durability), but the free tier lacks paid multi-instance redundancy. Vendor documentation is not proof that this application's counter survives redeployment. No cloud resource, account, payment method, plan or trial was created or changed.

**Durable quota implementation (`H2`) vs live host verification (`H1`/`H3`):** `src/campusai/llm/quota_store.py` now separates `QuotaStore` into `SQLiteQuotaStore` (default) and `RemoteKVQuotaStore` (Upstash-compatible atomic HTTP REST Lua `EVAL` reading `QUOTA_STORE_URL` / `QUOTA_STORE_TOKEN`), storing strictly `daily_quota_counter` and `circuit_breaker_state` with zero chat, raw IPs, or PII, and failing closed (`QuotaStoreUnavailable` -> HTTP 503) when unavailable or misconfigured. Local SQLite and loopback HTTP-KV multi-process restart durability, thread contention, and fail-closed outage tests pass in `tests/unit/test_quota_store.py` and `tests/unit/test_quota_store_restart.py`. No owner backend or external KV allocation is connected yet (`H1` / `H3` remain open); do not deploy an ephemeral host without verifying live `H1`/`H3.2` restart persistence. `held-out40` remains closed.

Status: bounded production entrypoint and static build verified locally; **no public deployment**. See [plan.md](../plan.md) and [release report](UET_FINAL_REPORT.md). The existing `compose.uet.yaml` remains a private development container and must not be exposed as a public API. `compose.uet.public.yaml` is a separate candidate configuration, pending deployed safety and quality gates.

`build_public_application` in `scripts/operations/uet_public.py` returns `(wsgi_application, close)` for a separately provisioned production WSGI server. It wraps the existing fixed-primary UET application; it does not change the model, prompt, corpus, retrieval or validator. The caller must provide an existing durable state directory, exact backend Host, exact HTTPS frontend origin, trusted TLS-proxy IP and explicit daily query cap. It validates ingress configuration before model/provider construction. No socket, credential or cloud resource is created.

`DurableQueryAdmission` stores atomic reservations in `uet-query-admission.sqlite3`, alongside a 32-byte local HMAC identity key. Preserve both across restart/redeployment. Raw IP addresses, questions, history, answers and provider credentials are not stored. Pseudonymous counter rows are pruned after their UTC day and rolling minute have elapsed. Missing identity keys beside existing counters fail closed. Policy changes keep all usage; stale workers fail closed. Admission-storage errors return 503 before inference.

Defaults are at most 12 AI queries/minute/client (max 15) and 15/minute globally matching Gemini Free Tier (`configs/free_llm.yaml`); explicit daily cap has no default. Valid zero-LLM queries (cache hits, conversational meta, and direct verified lookups) bypass AI quota via an isolated fast-path anti-flood guard (60/minute/client). These are application ceilings, not proof of provider entitlement. The mandatory release preflight must verify current owner Free Tier entitlement and choose lower ceilings/daily budget, accounting for other clients sharing that quota. Existing durable provider quota/circuit files are preserved and continue to enforce their own profile; public counters do not reset or replace them. Application UTC-day limits and provider-day accounting are separate, conservative controls. A downstream error still consumes the application reservation. Anonymous direct clients remain allowed within caps; CORS is not authentication.

The backend socket must be reachable only from the configured TLS proxy. The proxy must preserve the configured Host, overwrite `X-Forwarded-For` with exactly one client IP, and set `X-Forwarded-Proto` itself to its actual scheme. Never append caller-supplied forwarding headers. A direct connection from any other peer is rejected even if forwarding headers look valid. Multi-hop/proxy chains require explicit verification; they are not automatically trusted.

Only the exact configured HTTPS frontend origin receives CORS permission, without credentials. Preflight permits only POST with Content-Type. The core UET adapter still denies uploads, deletion, admin/private paths and unrecognized fields. Private loopback health/readiness checks on port 8000 bypass query counters; public queries never bypass them. 429 responses retain a positive Retry-After and are readable by the permitted frontend.

Offline tests cover atomic parallel admission, persistent daily use, failed-attempt charging, rolling-minute behavior across midnight, backward wall-clock movement, policy changes, storage errors, spoofed proxy/Host/scheme/origin rejection, exact CORS, private health under exhausted budget and integration with the actual read-only UET adapter. Fixtures make zero provider calls. [JUnit](evidence/uet-validation-20261129/public-admission.xml).

## Bounded server and container candidate

Install the locked `server` extra to use `python -m scripts.operations.serve_uet_public`. The entrypoint requires absolute `--index` and `--state-root`, exact `--host`, `--origin`, `--trusted-proxy` and explicit `--daily-limit`. Optional minute ceilings cannot exceed the admission policy. Default bind is loopback port 8000; a private container may bind `0.0.0.0` behind a loopback-only published port and verified proxy. This does not create TLS or a firewall.

Pinned Waitress 3.0.2 uses one process, four transport threads, one admitted query slot, 32 connections/backlog, 8KiB header/16KiB body caps, 20-second idle channels and no traceback exposure or forwarded-header rewriting. The application handles forwarding validation from the actual socket peer. Concurrent query contention returns 429 without charging admission; private health remains responsive. Downstream errors are charged. SIGTERM closes the application and restores the prior handler. Use one replica only; process-local concurrency is not a distributed lock.

Startup verifies offline pinned assets and encodes a local readiness string before provider construction and before the server binds. Failure aborts startup. An actual-index/BGE-M3 diagnostic measured 10.503 seconds and sampled 2,414,022,656 bytes peak/ready Windows working set. The provider constructor was replaced with a fixture; zero provider calls, query requests or listening sockets were created. This is one Windows measurement, not Linux/container capacity or inference latency. [Raw receipt](evidence/uet-production-20261129/startup.json).

The public compose candidate mounts reviewed index and pinned model cache read-only, uses a read-only nonroot root filesystem with temporary `/tmp`, drops capabilities and preserves the named `campusai-uet_uet-state` volume. Its 2CPU/6GiB limits are configuration ceilings, not free-host entitlement or measured Linux requirements. Set `CAMPUSAI_UET_INDEX_DIR`, `CAMPUSAI_UET_MODEL_DIR`, `CAMPUSAI_PUBLIC_HOST`, `CAMPUSAI_PUBLIC_ORIGIN`, `CAMPUSAI_TRUSTED_PROXY`, explicit `CAMPUSAI_PUBLIC_DAILY_LIMIT` and server-only `GEMINI_API_KEY` in a protected host environment. A generic managed ingress is not eligible until its actual peer/header behavior satisfies this contract.

Before migration, copy existing provider quota/circuit state into the persistent state root without resetting counters; preserve admission database and HMAC key when they already exist. Verify permissions and restart persistence on the actual host. Keep the compose project/volume identity stable; never use volume deletion to recover quota. Check configuration with `docker compose -f compose.uet.public.yaml config --quiet` only after setting real, verified values. Open ingress only after acceptance; do not deploy this candidate merely because configuration parses.

A separate actual-index Linux diagnostic now passes in the existing CPU image: 11.925821511 seconds, sampled peak/ready process RSS 2,195,468,288 bytes, no OOM under 2 CPU/6 GiB. Docker confirms nonroot/read-only/no-network isolation and disabled healthcheck; provider construction is patched and no HTTP server is started. Fresh process follows weight downloads that warm the host page cache; cgroup charged-memory peak 865,271,808 bytes is not minimum host RAM. This does not establish cold-host startup, inference memory, HTTP health or eligible deployment capacity. [Raw Linux evidence and caveats](evidence/uet-linux-startup-20261129/accepted/README.md).

## Vercel static frontend candidate

`node scripts/release/build_uet_frontend.mjs` requires `CAMPUSAI_API_ORIGIN` to be the exact canonical HTTPS backend origin. It builds existing HTML/CSS/JS to `dist`; `--api-origin` and `--output` are explicit local alternatives. Output must be a new directory inside the checkout, including after existing symlink resolution. The builder refuses an existing output or sibling manifest and includes exactly three UI files, without credentials, model/index data or generated answers. The sibling `.build.json` retains source/output hashes and explicitly records `deployed:false` and `inference_verified:false`.

`vercel.json` selects that build/output and security/no-store headers. HTML CSP limits connections to the configured origin; the frontend uses omitted credentials/no-store requests to that backend's `/ready` and `/api/query`. There are no API rewrites and the fixed model remains server-side. Configure the backend with the actual stable Vercel origin; preview origins are not silently allowed. The source bundle now includes the UET entrypoints/configuration/build files and runtime docs. Fixture builds in CI are labelled nondeployed and use `.invalid` origins.

## Verified scope and remaining gates

Final local checks: 50 focused passes/1 Windows symlink skip; 3,519 full offline passes/1 skip in 35.92 seconds; 34/34 actual-Chrome fixture checks with screenshot/video/HTTP trace; JS syntax checks passed. All six `ff2b7546` CI jobs PASS, including Linux/Windows tests, static build and container/public Compose fixtures; per-case JUnit artifacts required authentication and were not independently downloaded. [CI receipt](evidence/uet-production-20261129/ci.json). A separate actual-Chrome check now passes 17/17 against the built static frontend and a different loopback HTTPS origin, forwarding through a TLS fixture proxy into actual Waitress/public ingress/UET adapter. It confirms readiness, CORS preflight, displayed source/error states, cookie omission and exposed Retry-After. Provider/encoder remain fixtures; test-browser certificate validation was bypassed for an ephemeral self-signed loopback certificate. This does not prove public TLS or real inference. [HTTPS/CORS evidence](evidence/uet-static-https-20261129/receipt.json). [Phase receipt](evidence/uet-production-20261129/receipt.json).

Remaining gates: authenticated owner hosting; current provider entitlement/reliability; final answer/retrieval acceptance; actual deployed-host cold start/resources and persistent state; TLS/firewall/proxy behavior; and external desktop/mobile HTTPS inference through the static frontend. Do not expose the private wsgiref development server or declare public security PASS from these local tests.

## Safe provider feedback follow-up - 29 November 2026

For the subsequent complete-site hosting request and current allocation blockers, see the [hosting follow-up](#complete-public-site-follow-up---29-november-2026). The earlier runtime and fixture measurements remain unchanged.

The UET adapter preserves legacy HTTP/error values and adds only the existing classifier's allowlisted `error_code` and optional positive `retry_after_seconds`. An actual provider/circuit retry hint reaches `Retry-After`; rate limiting retains the prior 60-second fallback only without a valid hint. Quota/circuit state is never reset; failed admitted requests are still charged. Error messages, URLs, credentials, raw bodies and internal traces remain private.

Vietnamese UI distinguishes overload and provider timeout, preserves source-validation 502/quota 429/generic 503 states and never automatically resends a failure. This is post-dev generic fix 1/2; no generation, schema, validator, retrieval, corpus, model or dependency change. No new inference score, public deployment or provider-recovery claim follows. 49 focused tests, 47 actual-Chrome fixture checks and 3,544 full offline passes/1 Windows symlink skip support this limited scope. Earlier production/static measurements above remain historical. [Follow-up evidence and limitations](evidence/uet-provider-feedback-20261129/README.md).

## Complete public site follow-up - 29 November 2026

The owner requests a complete public admissions chatbot comparable in use to SEAS, with actual inference and no newly paid infrastructure. A static preview or registered origin does not meet that request. The existing UI, fixed provider, pinned BGE-M3 and durable state requirements remain the deployment target.

One Sites project was registered during the initial frontend investigation. Its retained native state is private (`custom`), with zero saved versions and `current_live_url: null`. No source was pushed, archive saved or version deployed. The identity is preserved in the local ignored manifest and the [sanitized receipt](evidence/uet-release-blockers-20261129/hosting-followup.json); reuse it if appropriate instead of creating another project. There is no public website URL to deliver from this registration.

| Option | Verified boundary | Deployment decision |
| --- | --- | --- |
| Sites | The installed workflow supports static UI and Workers with 128 MB per isolate. | Frontend capability exists; the unchanged Python/Torch/BGE-M3 backend cannot run there. No inactive preview published. |
| Vercel Hobby | [Official plan](https://vercel.com/docs/plans/hobby) permits free personal noncommercial hosting; the integration is not connected. | No authenticated deployment. Existing Vercel configuration retained; no Pro trial or duplicate suggestion. |
| Render Free | [Compute plans](https://render.com/docs/compute-plans) list 512 MB memory. | Does not fit the current measured process; no service or paid upgrade. |
| Hugging Face Spaces | [Spaces documentation](https://huggingface.co/docs/hub/en/spaces-overview) now requires a paid plan to create ordinary Gradio/Docker compute Spaces, even though CPU Basic has no hourly charge. Static Spaces remain free. | Do not promise an unconditionally free Docker deployment or activate a paid plan. The limited ZeroGPU exception is not the current service. |
| OCI Always Free A1 | [Official resources](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) list a 2 OCPU/12 GB monthly equivalent, subject to allocation. [Signup](https://docs.oracle.com/en-us/iaas/Content/GSG/Tasks/signingup_topic-Sign_Up_for_Free_Oracle_Cloud_Promotion.htm) can require owner email/phone/card verification and a temporary verification hold. | Candidate only: no allocated VM, authenticated access, exact-stack ARM validation or deployed persistence/ingress evidence. No trial compute provisioned. |

These observations reuse this follow-up's completed official-policy checks; terms and availability are not perpetual guarantees. Process checks found no Vercel/Hugging Face token or Vercel/HF/OCI/Docker executable. This describes current tool access, not all accounts the owner might have elsewhere. No eligible backend allocation is accessible through the environment.

Two independent prerequisites remain. The owner must complete any required hosting-account verification and connect an actually allocated, eligible free backend. Separately, qualification readiness is NOT MET (2/7 complete responses); retrieval variants, generic trials and fresh buffer are exhausted. Additional quality work needs an explicitly bounded owner-approved revision of budget/protocol, with existing locks preserved. The latest website request does not waive quality/security gates. No model substitution, notebook server, personal tunnel, provider call, quota reset, payment or account upgrade was used. Overall status remains `LOCAL_MVP` / `BLOCKED_HOSTING`, not DONE.
