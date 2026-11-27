# Local free-provider setup

Keep the existing Gemini configuration and six credentials. Add only these values to the Git-ignored root `.env`, then restart the local app:

```dotenv
GROQ_API_KEY=your_free_plan_key
OPENROUTER_API_KEY=your_free_model_key
```

Do not place keys in source, frontend, screenshots, reports or chat. The owner confirmed both accounts will remain on free plans without automatic payments. Groq has no request-level zero-price switch: the account must remain Free Plan without payment upgrade. OpenRouter requests lock the model and provider prices to zero. There is no paid fallback. `CAMPUSAI_MULTI_PROVIDER=false` restores the original Gemini client; without optional keys the original Gemini setup remains usable. `true` permits a Gemini-only router integration check.

The factory automatically enables `SmartAIRouter` when either optional key is present. It keeps the selected Gemini model and its existing project health/quota database. Fast short text prefers Groq20B; complex/long evidence prefers Gemini; text fallback uses Groq120B and finally OpenRouter. The selection uses task complexity, capability, conservative local quota headroom, cooldown and measured latency. These are routing heuristics, not a measured claim of universal best quality. Binary PDF scopes stay on the existing verified Gemini protocol; this change does not add a new image-upload feature.

Verified26November2026:

| Service | Model | Free-tier baseline |
|---|---|---|
| Groq fast | `openai/gpt-oss-20b` |30RPM,1000RPD,8000TPM,200000TPD|
| Groq quality text | `openai/gpt-oss-120b` |Same published limits|
| Gemini |Existing `gemini-3.5-flash-lite` |Existing configured quota and independent-project pool retained; exact remote remaining allowance unknown|
| OpenRouter backup |`nvidia/nemotron-3.5-super-vl:free` |20RPM and conservative50requests/day shared account budget; failed attempts count|

Sources: [Groq models](https://console.groq.com/docs/models), [Groq free limits and headers](https://console.groq.com/docs/rate-limits), [Groq billing](https://console.groq.com/docs/billing-faqs), [Gemini project quotas](https://ai.google.dev/gemini-api/docs/rate-limits), [OpenRouter public model catalog](https://openrouter.ai/api/v1/models), [OpenRouter free variants](https://openrouter.ai/docs/guides/routing/model-variants/free), [OpenRouter zero-price filtering](https://openrouter.ai/docs/guides/routing/provider-selection#max-price). Actual account entitlements may differ; provider error/remaining headers take precedence over local estimates. No credit purchase is required or attempted.

Quota is durable under `CAMPUSAI_STATE_ROOT/data/operations/multi-provider.sqlite3`. Groq models conservatively share one organization/account allowance; OpenRouter free models share the account allowance. Changing a key does not clear that budget. Gemini's six existing credentials remain explicitly attested independent projects, with their old per-project cooldown and shared admission retained. Router mode disables nested Gemini HTTP/key failover: one request visits each eligible provider at most once. No hedged parallel requests or same-provider retry loop. One global in-flight lease, bounded waiting, durable circuit breaker and Retry-After protect workers and restarts. External applications/machines using the same account are not visible in local counters.

The entire evidence/context is preserved. Requests too large for the conservative Groq token reservation are skipped rather than truncated. Output is bounded; no network tokenizer request is added. Successful responses use a bounded process-local5minute cache with prompt/schema/system/options/provider-policy identity and single-flight duplicate suppression. Existing validated RAG caching stays in place. Streaming switches provider only through the router; raw drafts remain server-side and cancellation stops fallback/caching.

Current validation: [integration report](../evaluation/multi-provider-20261126/report.md). The owner supplied both optional keys. Authenticated metadata and short real inference succeeded for Groq and OpenRouter. The forced OpenRouter web RAG check failed before a draft; it is not a proven reliable replacement for Gemini. The backend now sends an application User-Agent and protocol-appropriate Accept header. Account registration was not performed by this agent; the external-browser controller had no available Edge session.
