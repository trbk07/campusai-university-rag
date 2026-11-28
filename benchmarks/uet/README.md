# UET retrieval development diagnostic

This 12-turn diagnostic exercises the serving retrieval path against the 170-record UET pilot. Eleven turns expect a specific reviewed passage or row and one checks abstention when the snapshot lacks 2027 tuition. The cases were authored and checked against the same pilot sources. Use them for development regression checks. The planned 80-turn development bank and 40-turn held-out set are still pending.

```powershell
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
uv run --no-sync python -m scripts.evaluation.check_uet_retrieval data/uet/index-pilot-tuition benchmarks/uet/retrieval_diagnostic.json evaluation/results/uet-pilot/retrieval-diagnostic.json
```

The runner verifies each required span and its year and topic, then checks that all required rows appear in the top five. The receipt records the bank digest, index fingerprint, encoder revision and retrieved IDs. The pilot retrieved all required evidence for 11 of 11 answerable turns and returned insufficient evidence on the remaining turn. The run made zero provider calls and measured retrieval only.

Before any browser or provider evaluation, check the retained lock registry and journals under the protocol in the roadmap. [Evaluation roadmap](../../plan.md) · [Offline receipt](../../evaluation/results/uet-pilot/retrieval-diagnostic.json)
