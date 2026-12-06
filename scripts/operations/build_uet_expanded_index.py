"""Build the expanded UET BM25 index preserving all 242 frozen reviewed records."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import yaml

from campusai.retrieval.bm25_index import BM25Index

ROOT = Path(__file__).resolve().parents[2]
FROZEN_INDEX = ROOT / "data" / "uet" / "index-release-reviewed-final-20261129"
EXPANDED_RECORDS = ROOT / "data" / "uet" / "expanded_records_20261205.jsonl"
OUT_DIR = ROOT / "data" / "uet" / "index-expanded-20261205"
OUT_CONFIG = ROOT / "configs" / "uet_expanded_bm25.yaml"
SOURCE_REGISTRY = ROOT / "data" / "uet" / "source_registry_20261205.json"


def main() -> None:
    frozen_bm25 = BM25Index.load(FROZEN_INDEX / "bm25.json")
    frozen_items = list(frozen_bm25.items)
    frozen_sources = json.loads((FROZEN_INDEX / "sources.json").read_text(encoding="utf-8"))

    extra_items = [
        json.loads(line)
        for line in EXPANDED_RECORDS.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    seen_ids = {item["chunk_id"] for item in frozen_items}
    merged_items = list(frozen_items)
    for item in extra_items:
        if item["chunk_id"] not in seen_ids:
            merged_items.append(item)
            seen_ids.add(item["chunk_id"])

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    bm25 = BM25Index(merged_items, "vi")
    bm25.save(OUT_DIR / "bm25.json")

    merged_sources = dict(frozen_sources)
    sources_list = list(frozen_sources.get("sources") or [])
    seen_urls = {src.get("canonical_url") for src in sources_list if isinstance(src, dict) and src.get("canonical_url")}
    registry_entries = []
    for item in extra_items:
        meta = item["metadata"]
        url = meta["canonical_url"]
        registry_entries.append({
            "chunk_id": item["chunk_id"],
            "canonical_url": url,
            "source_title": meta.get("source_title", ""),
            "topic": meta.get("topic", ""),
            "admission_year": meta.get("admission_year"),
            "status": meta.get("status", "official"),
            "authority": meta.get("authority", "VNU-UET"),
        })
        if url not in seen_urls:
            sources_list.append({
                "canonical_url": url,
                "source_title": meta.get("source_title", ""),
                "admission_year": meta.get("admission_year"),
                "status": meta.get("status", "official"),
                "authority": meta.get("authority", "VNU-UET"),
                "document_type": meta.get("document_type", "html"),
            })
            seen_urls.add(url)
    merged_sources["sources"] = sources_list
    merged_sources["snapshot_id"] = "uet-expanded-official-20261205"

    (OUT_DIR / "sources.json").write_text(
        json.dumps(merged_sources, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    bm25_sha = hashlib.sha256((OUT_DIR / "bm25.json").read_bytes()).hexdigest()
    sources_sha = hashlib.sha256((OUT_DIR / "sources.json").read_bytes()).hexdigest()
    corpus_sha = hashlib.sha256(
        "\n".join(json.dumps(i, ensure_ascii=False, sort_keys=True) for i in merged_items).encode("utf-8")
    ).hexdigest()

    manifest = {
        "deployment_profile": "uet-lite-bm25",
        "corpus_id": "uet-expanded-official-20261205",
        "base_corpus_id": "uet-release-reviewed-source-candidate-20261129",
        "item_count": len(merged_items),
        "frozen_item_count": len(frozen_items),
        "added_item_count": len(merged_items) - len(frozen_items),
        "bm25_sha256": bm25_sha,
        "sources_sha256": sources_sha,
        "corpus_hash": corpus_sha,
        "created_at": "2026-12-05T16:05:00Z",
    }
    OUT_CONFIG.write_text(yaml.safe_dump(manifest, allow_unicode=True, sort_keys=False), encoding="utf-8")
    SOURCE_REGISTRY.write_text(
        json.dumps({"corpus_id": manifest["corpus_id"], "added_records": registry_entries}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Built expanded index: {len(merged_items)} items ({len(frozen_items)} frozen + {len(merged_items) - len(frozen_items)} new)")


if __name__ == "__main__":
    main()
