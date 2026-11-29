"""Load the frozen lexical index without a dense encoder or index rebuild."""
from hashlib import sha256
from pathlib import Path

import yaml

from campusai.retrieval.bm25_index import BM25Index


def load_lite_index(index, *, config=None):
    config = Path(config) if config else Path(__file__).resolve().parents[2] / "configs/uet_lite_bm25.yaml"
    manifest = yaml.safe_load(config.read_text(encoding="utf-8"))
    if manifest["deployment_profile"] != "uet-lite-bm25":
        raise ValueError("invalid_lite_profile")
    index = Path(index)
    for name, key in (("bm25.json", "bm25_sha256"), ("sources.json", "sources_sha256")):
        if sha256((index / name).read_bytes()).hexdigest() != manifest[key]:
            raise ValueError("frozen_lite_index_changed")
    bm25 = BM25Index.load(index / "bm25.json")
    if len(bm25.items) != manifest["item_count"]:
        raise ValueError("frozen_lite_item_count_changed")
    return bm25, manifest
