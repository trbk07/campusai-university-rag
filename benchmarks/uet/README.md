# UET retrieval development diagnostic

This 12-turn diagnostic exercises the serving retrieval path against the 170-record UET pilot. Eleven turns expect a specific reviewed passage or row and one checks abstention when the snapshot lacks 2027 tuition. The cases were authored and checked against the same pilot sources. Use them for development regression checks. The planned 80-turn development bank and 40-turn held-out set are still pending.

```powershell
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
uv run --no-sync python -m scripts.evaluation.check_uet_retrieval data/uet/index-pilot-tuition benchmarks/uet/retrieval_diagnostic.json evaluation/results/uet-pilot/retrieval-diagnostic.json
```

The runner verifies each required span and its year and topic, then checks that all required rows appear in the top five. The receipt records the bank digest, index fingerprint, encoder revision and retrieved IDs. The pilot retrieved all required evidence for 11 of 11 answerable turns and returned insufficient evidence on the remaining turn. The run made zero provider calls and measured retrieval only.

Before any browser or provider evaluation, check the retained lock registry and journals under the protocol in the roadmap. [Evaluation roadmap](../../plan.md) · [Offline receipt](../../evaluation/results/uet-pilot/retrieval-diagnostic.json)

## Certificate and subject-combination diagnostic

`methods_diagnostic.json` contains eight additional development questions reviewed against physical pages 2-3 of Decision 659/QD-DHCN. Certificate gold includes the applicable row and its four-skill, validity and online-exam conditions. On the 205-record snapshot, strict evidence Recall@5 was 8/8. The original diagnostic on that same snapshot remained 11/11 answerable turns and 1/1 insufficient-evidence turn. Neither run called a provider. They are separate development diagnostics, not final evaluation or an aggregate accuracy score.

```powershell
uv run --no-sync python -m scripts.evaluation.check_uet_retrieval data/uet/index-pilot-methods benchmarks/uet/methods_diagnostic.json benchmarks/uet/results/methods-diagnostic.json
```

The 29 November reproduction used the rebuilt directory `data/uet/index-pilot-certificates`; its corpus fingerprint equals the existing `index-pilot-methods` snapshot. Compact receipts retain the corpus and bank digests and retrieved IDs. [Methods receipt](results/methods-diagnostic.json) · [Regression receipt](results/retrieval-certificates-diagnostic.json)

## Amended-source regression

`release_source_diagnostic.json` adapts these 20 existing development turns to the amended PDF identities. It does not add held-out questions or resend any question to a provider. The 237-record source candidate retrieved every required span for 19/19 answerable turns and the expected absence for 1/1. All predictions in this receipt use the same candidate. No score is combined with historical candidates. This diagnostic does not measure answer accuracy or complete the 80-turn ablation. [Receipt](results/release-source-diagnostic.json) · [Source review and reproduction](../../docs/UET_DATA.md#amended-source-candidate--29-november)

The later 239-record conditions candidate and 242-record reviewed-source candidate each independently retained 19/19 answerable evidence hits and 1/1 absence on the same offline development cases. Their separate receipts bind their corpus fingerprints; no predictions are pooled. [239-record receipt](results/conditions-source-diagnostic.json) · [242-record receipt](results/reviewed-source-diagnostic.json). The questions do not cover all newly added award/eligibility facts and do not replace the planned bank or native evaluation.
