# Frozen baseline failure analysis

The unchanged production ab199ca3 baseline contains22PASS/78FAIL across100 actual web turns. Source-fact Recall@5 is35/95; conditional final accuracy is19/35. These are not post-repair measurements.

The main observed failure path is45 answerable requests returning before content retrieval. Among50 searched requests,15 miss complete top5 source facts. Among35 complete top5 cases,16 fail:7provider abstentions,3invalid-citation rejections,2unsupported-claim rejections and4incomplete or wrong finals.

Priorities: fix verified early routing/context errors; improve source-aware retrieval and source-field/table witnesses; inspect exact citation/grounding losses and arithmetic completeness; address recorded provider availability within Free Tier. Do not infer model-only reasoning quality from these system-level counts.

D001: both drafts are correct, but grounding_finalize rejects its source-proved issue month omitted from the shorter claim. A later bounded general repair retains the same first draft offline. The original FAIL remains.

D047 remains GOLD_REVIEW/FAIL. Its citation accurately quotes a separate real one-week illness provision; the frozen three-working-day theory-absence procedure was omitted. No gold/PDF/prediction was changed.

Emitted citation semantic precision29/29 coexists with complete cited-answer coverage20/95. High precision does not establish acceptable end-to-end quality or zero hallucinations.

Each row below names the observed stop, not an unverified inner cause. The exact predicate and correctness of discarded drafts remain UNRESOLVED unless separately demonstrated. Retrieval ranks come only from actual pre_generation_retrieval events; there are no inferred ranks from final citations.

| Case | Group | Complete top5 source facts | Observed final status | Evidence / unresolved scope |
|---|---|---|---|---|
|D001|FACT|Y|unsupported_claim|Verified issue-month marker false rejection; later offline repair is separate.|
|D006|FACT|N|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D009|ROB|N|unsupported_claim|Validation rejected output; correctness of rejected draft / inner predicate UNRESOLVED.|
|D010|NAT|N|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D014|REA|Y|unsupported_claim|Validation rejected output; correctness of rejected draft / inner predicate UNRESOLVED.|
|D015|REA|Y|published_incomplete_or_wrong|Required conclusion/computation missing; compare raw draft and final before attributing loss.|
|D016|OCR|Y|invalid_citation|Validation rejected output; correctness of rejected draft / inner predicate UNRESOLVED.|
|D017|OCR|Y|invalid_citation|Validation rejected output; correctness of rejected draft / inner predicate UNRESOLVED.|
|D018|NAT|N|unsupported_claim|Validation rejected output; correctness of rejected draft / inner predicate UNRESOLVED.|
|D019|NAT|N|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D020|FACT|N|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D022|FACT|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D023|FACT|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D024|FACT|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D025|FACT|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D026|FACT|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D027|FACT|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D028|FACT|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D029|FACT|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D031|FACT|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D032|OCR|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D033|OCR|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D034|OCR|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D035|OCR|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D036|OCR|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D037|OCR|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D038|OCR|N|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D041|OCR|N|unsupported_claim|Validation rejected output; correctness of rejected draft / inner predicate UNRESOLVED.|
|D043|OCR|Y|invalid_citation|Validation rejected output; correctness of rejected draft / inner predicate UNRESOLVED.|
|D044|OCR|N|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D047|NAT|Y|published_incomplete_or_wrong|GOLD_REVIEW; separate source procedure cited, required procedure missing.|
|D050|NAT|N|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D052|NAT|N|page_count|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D053|NAT|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D055|REA|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D057|REA|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D058|REA|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D059|REA|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D060|REA|Y|published_incomplete_or_wrong|Required conclusion/computation missing; compare raw draft and final before attributing loss.|
|D061|REA|N|unsupported_claim|Validation rejected output; correctness of rejected draft / inner predicate UNRESOLVED.|
|D062|REA|N|contradicted_claim|Validation rejected output; correctness of rejected draft / inner predicate UNRESOLVED.|
|D063|CROSS|N|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D064|CROSS|Y|published_incomplete_or_wrong|Required conclusion/computation missing; compare raw draft and final before attributing loss.|
|D065|CROSS|N|unsupported_claim|Validation rejected output; correctness of rejected draft / inner predicate UNRESOLVED.|
|D067|CROSS|N|unsupported_claim|Validation rejected output; correctness of rejected draft / inner predicate UNRESOLVED.|
|D068|CROSS|N|unsupported_claim|Validation rejected output; correctness of rejected draft / inner predicate UNRESOLVED.|
|D069|CROSS|N|unsupported_claim|Validation rejected output; correctness of rejected draft / inner predicate UNRESOLVED.|
|D070|CROSS|N|unsupported_claim|Validation rejected output; correctness of rejected draft / inner predicate UNRESOLVED.|
|D071|CROSS|N|provider_abstention|Recorded provider failure; keep in denominator. Exact subtype requires raw attempt events.|
|D072|CROSS|N|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D073|CTX|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D074|CTX|Y|provider_abstention|Recorded provider failure; keep in denominator. Exact subtype requires raw attempt events.|
|D075|CTX|Y|provider_abstention|Recorded provider failure; keep in denominator. Exact subtype requires raw attempt events.|
|D076|CTX|Y|provider_abstention|Recorded provider failure; keep in denominator. Exact subtype requires raw attempt events.|
|D077|CTX|Y|provider_abstention|Recorded provider failure; keep in denominator. Exact subtype requires raw attempt events.|
|D078|CTX|N|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D079|CTX|N|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D080|CTX|N|page_scope_unavailable|Verified source-name/page-locator routing defect; original final stays FAIL.|
|D081|CTX|N|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D082|CTX|N|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D083|CTX|N|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D084|CTX|N|provider_abstention|Recorded provider failure; keep in denominator. Exact subtype requires raw attempt events.|
|D085|CTX|N|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D086|CTX|N|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D087|CTX|N|provider_abstention|Recorded provider failure; keep in denominator. Exact subtype requires raw attempt events.|
|D088|CTX|N|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D089|CTX|Y|provider_abstention|Recorded provider failure; keep in denominator. Exact subtype requires raw attempt events.|
|D090|CTX|Y|provider_abstention|Recorded provider failure; keep in denominator. Exact subtype requires raw attempt events.|
|D091|CTX|Y|provider_abstention|Recorded provider failure; keep in denominator. Exact subtype requires raw attempt events.|
|D092|CTX|N|provider_abstention|Recorded provider failure; keep in denominator. Exact subtype requires raw attempt events.|
|D093|ABS|N/A|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D094|ABS|N/A|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D097|ABS|N/A|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D098|ROB|N|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D099|ROB|N|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D100|ROB|N|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
|D101|ROB|N|provider_abstention|Recorded provider failure; keep in denominator. Exact subtype requires raw attempt events.|
|D103|OCR|N|ambiguous_question|Clarification; exact ambiguity predicate UNRESOLVED unless separately replayed.|
