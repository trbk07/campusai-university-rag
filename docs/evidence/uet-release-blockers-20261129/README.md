# Release-prerequisite and saved-generation audit - 29 November 2026

Status: **NOT DONE; generation recovery, Free Tier entitlement, quality acceptance and hosting remain unverified.** This phase changes no production source, prompt, validator, ranking, corpus, model or dependency. The tested source remains `82341854` (all six CI jobs verified in the preceding phase). It consumes none of the one remaining post-development generic fix allowance.

## Authenticated model metadata

Exactly one authenticated `GET /v1beta/models/gemini-3.5-flash-lite` returned HTTP 200. It reports version `3.5-flash-lite-07-2026`, supports `generateContent`, and exposes model limits. The existing ignored credential was used in an HTTP header, with redirects disabled; neither credential value nor fingerprint was retained. No `generateContent` request or question payload was sent, and no quota/circuit state was reset. [Metadata observation and protected evaluation hashes](model-metadata.json).

The official [Models API reference](https://aistudio.google.com/api-reference/models) defines this GET as model information, not generation. This result establishes authenticated metadata reachability only: it does not establish provider recovery, owner Free Tier generation entitlement, remaining quota, billing tier or answer quality. Do not use the model token limits as application or provider quota entitlement. Historical overloaded attempts remain failures and locked; their raw upstream status/body was not retained.

## Saved development generation contract

Four previously collected development rows were replayed through the unchanged `_validate_claims` using their exact saved drafts and packed input. No retriever, generator, provider or held-out query ran. Network and evidence-collection entrypoints were patched to fail if invoked. Replayed validation results match the original saved validation outcomes. [Bound packet, source hashes, exact inputs, spans and outcomes](offline-generation-audit.json).

| Saved row | Unchanged validator | Existing semantic verdict | Diagnostic |
| --- | --- | --- | --- |
| SAT validity/applicability | Accepts | FAIL | Per-programme threshold is present even in the model-selected exact quote, but omitted from delivered claims. |
| Certificate-bonus applicability | Accepts | FAIL | Conversion alternative is in the selected quote; certificate restrictions are complete in packed input. Delivered claims omit both. |
| CN10 programme | Rejects | FAIL | A numeric claim merges two source IDs. Required quota/pilot facts are also missing from packing, so claim splitting alone cannot complete the answer. |
| CN7 programme | Accepts | PASS with UX defect | Requested facts are present; the model's true missing-information flag adds an unnecessary footer. |

The saved prompts already explicitly request material restrictions, exceptions, score scales and certificate validity. Exact quotes and supported numbers do not establish semantic completeness. These are targeted known-defect diagnostics by the same implementing agent, not independent evaluation, four fresh predictions, or a new accuracy denominator. Original source/review/result artifacts remain unchanged. The diagnostic spans are development-only audit evidence and are not loaded by production code.

Decision: preserve the tested candidate and guards. Do not spend the last generic fix on duplicate instructions, per-question keyword checks, weakening validation or injecting verbatim source answers. Any later generation change still needs a concrete general mechanism and permitted native evidence; this audit does not show that such a change works. All four retrieval variants remain exhausted, and no suffix may be pooled with stopped dev40.

To reproduce validation offline from the retained packet:

```python
import json
from pathlib import Path
from campusai.rag.uet_answer import _validate_claims
from campusai.llm.client import LLMResponseError

packet = json.loads(Path(
    "docs/evidence/uet-release-blockers-20261129/offline-generation-audit.json"
).read_text(encoding="utf-8"))
for row in packet["replay_rows"]:
    by_id = {int(key): value for key, value in row["by_id"].items()}
    try:
        result = _validate_claims(row["raw_draft"], by_id)
        assert row["replayed_validation"]["status"] == "accepted"
        assert json.loads(json.dumps(result)) == row["replayed_validation"]["claims"]
    except LLMResponseError as error:
        assert row["replayed_validation"]["status"] == "rejected"
        assert str(error) == row["replayed_validation"]["reason"]
```

Do not repeat the authenticated metadata request just to reproduce this read-only report. Never resend locked questions or use held-out examples to tune a candidate.

## Deployment access and stop rules

Plugin discovery confirms that a Vercel integration is available but not installed/connected. It was already suggested on 29 November; the suggestion was not repeated. Render and Railway integrations were also found unconnected, which does not prove eligible free resources. Current process capability checks find no Vercel, Docker or OCI CLI, no Vercel token and no Hugging Face token. These booleans do not enumerate browser accounts or prove that no account exists elsewhere. No eligible authenticated backend allocation has been verified. [Integration/access observation](deployment-access.json).

The roadmap requires actual pinned BGE-M3, durable admission/provider state, trusted HTTPS ingress and measured Linux capacity; a static page or ephemeral notebook/tunnel cannot satisfy it. No service/account/resource was provisioned, billing was not enabled and permissions were not broadened. Follow root plan section 8.1: do not start an extra infrastructure/model sprint to bypass unavailable free hosting.

Remaining prerequisites: owner-authorized connected hosting and eligible free backend capacity; current Free Tier generation entitlement/reliability; a justified bounded generation improvement and final candidate qualification; frozen held-out evaluation; deployed safety/external desktop-mobile HTTPS inference. Keep final release status NOT DONE. No new browser session or video was generated by this HTTP-metadata/offline phase. Existing recording review/retention states remain unchanged.
