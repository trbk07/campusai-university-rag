"""Build an offline UET retrieval snapshot from explicitly reviewed HTML blocks."""

import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from campusai.ingestion.uet_html import article_blocks, table_grid
from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.dense_index import DenseIndex
from campusai.retrieval.model_runtime import retrieval_runtime
from scripts.operations.crawl_uet import official_url


def records(sources, raw_dir):
    result = []
    for source in sources:
        digest = source["sha256"]
        url = source["url"]
        if not official_url(url) or not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise ValueError(f"Invalid provenance for {url}")
        raw = (raw_dir / digest).read_bytes()
        if sha256(raw).hexdigest() != digest:
            raise ValueError(f"Snapshot hash mismatch for {url}")
        blocks = article_blocks(raw)
        for selection in source["blocks"]:
            block_number = selection["index"]
            block = blocks[block_number]
            metadata = {
                "canonical_url": url,
                "source_sha256": digest,
                "admission_year": source["year"],
                "status": source["status"],
                "topic": source["topic"],
                "section_id": block.section_id,
                "block_index": block_number,
            }
            if block.rows:
                grid = table_grid(block.rows)
                headers = selection["columns"]
                indexes = selection.get("column_indexes", list(range(len(grid[0]))))
                header_row = selection.get("header_row", 0)
                if headers != [grid[header_row][index].text for index in indexes]:
                    raise ValueError(f"Reviewed headers changed for {url}, block {block_number}")
                for index in selection.get("season_columns", []):
                    if grid[0][index].text != f"Năm {source['year']}":
                        raise ValueError(f"Reviewed season changed for {url}, block {block_number}")
                first_row = header_row + 1
                excluded = set(selection.get("excluded_rows", []))
                rows = [
                    (row_number, " | ".join(
                        f"{label}: {cell.text}" for label, cell in zip(headers, (row[i] for i in indexes))
                        if cell and cell.text
                    ))
                    for row_number, row in enumerate(grid[first_row:], start=first_row)
                    if row_number not in excluded
                ]
            else:
                if block.text != selection["expected_text"] and not block.text.startswith(
                    selection["expected_text"] + " "
                ):
                    raise ValueError(f"Reviewed text changed for {url}, block {block_number}")
                rows = [(None, block.text)]
            for row_number, content in rows:
                if content:
                    result.append({
                        "chunk_id": f"{digest}:{source['year']}:{block_number}:{row_number}",
                        "doc_id": digest,
                        "content": content,
                        "heading_path": list(block.headings),
                        "content_type": "table_row" if row_number is not None else "text",
                        "metadata": {**metadata, "row_index": row_number},
                    })
    if not result or len({row["chunk_id"] for row in result}) != len(result):
        raise ValueError("Expected a nonempty corpus with unique evidence IDs")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("raw_dir", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--model-manifest", type=Path, default=Path("configs/local/dense-manifest.json"))
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    items = records(manifest["sources"], args.raw_dir)
    model_raw = args.model_manifest.read_bytes()
    model = json.loads(model_raw)
    for filename, digest in model["files"].items():
        with (args.model / filename).open("rb") as file:
            if file_digest(file, "sha256").hexdigest() != digest:
                raise ValueError(f"Model hash mismatch for {filename}")
    retrieval_runtime().register_encoder_snapshot(
        model["model"], model["revision"], args.model, sha256(model_raw).hexdigest()
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output.parent) as temporary:
        target = Path(temporary) / "index"
        target.mkdir()
        BM25Index(items, "vi").save(target / "bm25.json")
        dense = DenseIndex(model_name=model["model"], model_revision=model["revision"])
        dense.build(items, corpus_id=manifest["snapshot_id"])
        dense.save(target / "dense.json")
        (target / "sources.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        target.rename(args.output)
    print(f"{len(items)} evidence records, {dense.manifest['embedding_dimension']} embedding dimensions")


if __name__ == "__main__":
    main()
