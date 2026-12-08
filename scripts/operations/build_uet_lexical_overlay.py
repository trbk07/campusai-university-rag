"""Append reviewed HTML selections to a verified lexical index in a new directory."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml

from campusai.retrieval.bm25_index import BM25Index
from .build_uet_index import apply_source_metadata, records
from .uet_lite import load_lite_index


def build_overlay(base, base_config, review, raw_dir, output):
    index, base_manifest = load_lite_index(base, config=base_config)
    sources = json.loads((base / "sources.json").read_text(encoding="utf-8"))
    selection_bytes = review.read_bytes()
    selections = json.loads(selection_bytes)["sources"]
    extra = records(selections, raw_dir)
    if any(item["doc_id"] not in sources.get("source_metadata", {}) for item in extra):
        raise ValueError("Overlay selections require reviewed source metadata in the base index")
    apply_source_metadata(extra, sources["source_metadata"])
    items = [*index.items, *extra]
    if len({item["chunk_id"] for item in items}) != len(items):
        raise ValueError("Overlay contains an existing evidence ID")

    review_hash = hashlib.sha256(selection_bytes).hexdigest()
    corpus_id = f"{base_manifest['corpus_id']}-html-{review_hash[:12]}"
    sources["snapshot_id"] = corpus_id
    sources.setdefault("sources", []).extend(selections)
    sources["overlay_review_sha256"] = review_hash
    corpus_payload = "\n".join(json.dumps(item, ensure_ascii=False, sort_keys=True) for item in items)
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as staging:
        target = Path(staging) / "index"
        target.mkdir()
        BM25Index(items, index.language).save(target / "bm25.json")
        (target / "sources.json").write_text(json.dumps(sources, ensure_ascii=False, indent=2), encoding="utf-8")
        manifest = {
            "deployment_profile": "uet-lite-bm25",
            "base_corpus_id": base_manifest["corpus_id"],
            "corpus_id": corpus_id,
            "item_count": len(items),
            "added_item_count": len(extra),
            "bm25_sha256": hashlib.sha256((target / "bm25.json").read_bytes()).hexdigest(),
            "sources_sha256": hashlib.sha256((target / "sources.json").read_bytes()).hexdigest(),
            "corpus_hash": hashlib.sha256(corpus_payload.encode("utf-8")).hexdigest(),
            "review_sha256": review_hash,
        }
        (target / "manifest.yaml").write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
        target.rename(output)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "base-config", "review", "raw-dir", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build_overlay(args.base, args.base_config, args.review, args.raw_dir, args.output)))
