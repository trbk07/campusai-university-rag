# CampusAI improvement release

Improves source-grounded answers, OCR/table and numeric reasoning, institution/context routing, citation validation, and free-provider routing across Gemini, Groq and OpenRouter. Keeps local single-user operation and existing Gemini credentials. Adds regressions and removes generated evaluation/build/browser artifacts from the repository footprint.

Validation:3,254 maintained and historical regressions pass. A real Edge upload/chat check returns the correct form identifier and page1 citation. Header/code ownership checks block the saved process-code/form-code misattribution. Duration calculations preserve exact products and minimum scope. Optional-provider credentials authenticate; both short provider inference checks succeed. OpenRouter's earlier full-RAG transport failure remains unresolved.

The staged clean snapshot passes3,248 tests;6 OCR tests are explicitly skipped because the pinned local OCR assets are not included in Git. Their corresponding tests pass in the configured local environment. Wheel build succeeds with the current identifier guard and no credential files.

Accuracy is **not95% verified**. The latest full frozen cohort was15/24=62.5% on an earlier Gemini candidate. New functional checks use different documents and candidates and are not pooled into a replacement accuracy. Independent holdout quality remains unverified.

Configure optional free accounts with `GROQ_API_KEY` and `OPENROUTER_API_KEY` in the ignored backend `.env`; see [provider setup](MULTI_PROVIDER.md). Groq requires an account that remains Free Plan; OpenRouter is restricted to a pinned free model and zero-price routes. No paid fallback is configured.

Historical evidence archives, runtime data, keys and videos remain local. Compact audit and necessary regression fixtures are retained. The owner explicitly requested this cleanup/commit/push; the overall95% goal remains open. Roadmap: [plan.md](../plan.md).
