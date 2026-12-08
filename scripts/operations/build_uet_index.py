"""Build a UET retrieval snapshot from reviewed HTML and image tables."""

import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import pdfplumber
from bs4 import BeautifulSoup

from campusai.ingestion.uet_html import article_blocks, table_grid
from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.dense_index import DenseIndex
from campusai.retrieval.model_runtime import retrieval_runtime
from scripts.operations.crawl_uet import official_url


IMAGE_COLUMNS = {
    "admission_code": "Mã xét tuyển",
    "program_or_group": "Ngành/nhóm ngành",
    "cutoff": "Điểm trúng tuyển",
    "score_scale": "Thang điểm",
    "min_english_exam_score": "Điểm thi tiếng Anh tối thiểu",
}


def verify_supersessions(manifest, raw_dir, attachments_dir):
    """Check the reviewed replacement relationship without changing old snapshots."""
    for review in manifest.get("supersessions", []):
        announcement = review["announcement"]
        raw = (raw_dir / announcement["sha256"]).read_bytes()
        if (not official_url(announcement["url"])
                or sha256(raw).hexdigest() != announcement["sha256"]):
            raise ValueError("Supersession announcement provenance mismatch")
        blocks = article_blocks(raw)
        for selection in announcement["blocks"]:
            if blocks[selection["index"]].text != selection["expected_text"]:
                raise ValueError("Supersession announcement text changed")
        soup = BeautifulSoup(raw, "html.parser")
        links = {node.get(attribute) for tag, attribute in
                 (("a", "href"), ("object", "data"), ("iframe", "src"), ("embed", "src"))
                 for node in soup.find_all(tag)}
        replacement = review["replacement"]
        if replacement["url"] not in links:
            raise ValueError("Replacement PDF is not linked by the announcement")
        for source in (review["previous"], replacement):
            if (not official_url(source["url"])
                    or sha256((attachments_dir / source["file"]).read_bytes()).hexdigest()
                    != source["sha256"]):
                raise ValueError("Supersession PDF provenance mismatch")
        active = [source for key in ("reviewed_admissions_pdfs", "reviewed_tuition_tables")
                  for source in manifest.get(key, [])]
        if (any(source["sha256"] == review["previous"]["sha256"] for source in active)
                or not any(source["sha256"] == replacement["sha256"] for source in active)):
            raise ValueError("Superseded PDF remains active or replacement is absent")


def reviewed_excerpt(text, selection, page):
    start = selection["start"]
    if text.count(start) != 1:
        raise ValueError(f"Reviewed section start changed on page {page}")
    remainder = text.split(start, 1)[1]
    if "end" in selection:
        end = selection["end"]
        if remainder.count(end) != 1:
            raise ValueError(f"Reviewed section end changed on page {page}")
        excerpt = remainder.split(end, 1)[0]
    else:
        if not text.endswith(selection["end_of_page"]):
            raise ValueError(f"Reviewed page ending changed on page {page}")
        excerpt = remainder
    if not excerpt.strip():
        raise ValueError(f"Empty reviewed section on page {page}")
    return (start + excerpt).strip()


def apply_source_metadata(items, catalog):
    """Attach reviewed document metadata without overwriting evidence scope."""
    if not catalog:
        return
    for item in items:
        metadata = item["metadata"]
        source = catalog[metadata["source_sha256"]]
        if source["canonical_url"] != (metadata.get("attachment_url") or metadata["canonical_url"]):
            raise ValueError("Document metadata URL does not match the evidence source")
        for name in ("published_at", "retrieved_at", "publication_status", "authority", "document_type", "page_count"):
            if name in source:
                metadata[name] = source[name]
        metadata["source_title"] = source.get("title")


def admissions_records(source, attachments_dir):
    path = attachments_dir / source["file"]
    digest = source["sha256"]
    if not official_url(source["url"]) or sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError("Admissions PDF provenance mismatch")
    items = []

    def append(page, topic, label, content, row=None, fragments=None):
        item = {
            "chunk_id": f"{digest}:{topic}:{page}:{label}:{row}",
            "doc_id": digest,
            "page": page,
            "content_type": "table_row" if row is not None else "text",
            "heading_path": [label],
            "content": content,
            "metadata": {
                "canonical_url": source["url"],
                "source_sha256": digest,
                "admission_year": source["year"],
                "status": "official",
                "topic": topic,
                "row_index": row,
            },
        }
        if fragments:
            item["fragments"] = fragments
            item["content"] = "\n\n".join(fragment["content"] for fragment in fragments)
        items.append(item)

    with pdfplumber.open(path) as pdf:
        total = 0
        programme_count = 0
        for page in source["programme_pages"]:
            headers = ["TT", "Mã xét tuyển", "Tên ngành xét tuyển", "Mã ngành1",
                       "Tên nhóm ngành2", "Số lượng tuyển sinh", "Phương thức tuyển sinh"]
            table, = [
                table for table in pdf.pages[page - 1].extract_tables()
                if [" ".join((cell or "").split()) for cell in table[0]] == headers
            ]
            for ordinal, code, programme, major, group, places, _ in table[1:]:
                programme_count += 1
                if int(ordinal.rstrip(".")) != programme_count or not re.fullmatch(r"CN\d+", code):
                    raise ValueError(f"Programme layout changed on page {page}")
                total += int(places)
                content = " | ".join((
                    f"Mã xét tuyển: {code}",
                    f"Tên ngành xét tuyển: {' '.join(programme.split())}",
                    f"Mã ngành: {major}",
                    f"Nhóm ngành: {' '.join(group.split())}",
                    f"Số lượng tuyển sinh: {places}",
                ))
                fragments = [{"page": page, "content": content}]
                for note in source.get("programme_footnotes", []):
                    if note["marker"] in programme:
                        note_page = note["page"]
                        text = " ".join(pdf.pages[note_page - 1].extract_text().split())
                        fragments.append({"page": note_page,
                                          "content": reviewed_excerpt(text, note, note_page)})
                append(page, "programmes", "4. Số lượng tuyển sinh", content, programme_count,
                       fragments if len(fragments) > 1 else None)
        if (programme_count, total) != (source["programme_count"], source["total_places"]):
            raise ValueError("Admissions programme totals changed")
        for section in source["methods"]:
            page = section["page"]
            text = " ".join(pdf.pages[page - 1].extract_text().split())
            start, end = section["start"], section["end"]
            _, separator, remainder = text.partition(start)
            excerpt, closing, _ = remainder.partition(end)
            if not separator or not closing or not excerpt.strip():
                raise ValueError(f"Admissions method boundary changed on page {page}")
            append(page, "methods", start, (start + excerpt).strip())
        for section in source.get("sections", []):
            page = section["page"]
            text = " ".join(pdf.pages[page - 1].extract_text().split())
            content = reviewed_excerpt(text, section, page)
            fragments = [{"page": page, "content": content}]
            for continuation in section.get("continuations", []):
                next_page = continuation["page"]
                next_text = " ".join(pdf.pages[next_page - 1].extract_text().split())
                fragments.append({"page": next_page,
                                  "content": reviewed_excerpt(next_text, continuation, next_page)})
            append(page, section["topic"], section["start"], content,
                   fragments=fragments if len(fragments) > 1 else None)
        for selection in source.get("method_tables", []):
            page = selection["page"]
            headers = selection["headers"]
            page_data = pdf.pages[page - 1]
            tables = [
                table for table in page_data.extract_tables()
                if [[" ".join((cell or "").split()) for cell in row]
                    for row in table[:len(headers)]] == headers
            ]
            if len(tables) != 1:
                raise ValueError(f"Reviewed method table header changed on page {page}")
            rows = tables[0][len(headers):]
            if len(rows) != selection["row_count"]:
                raise ValueError(f"Reviewed method table row count changed on page {page}")
            context = []
            for start, end in selection.get("context_ranges", []):
                _, separator, remainder = " ".join(page_data.extract_text().split()).partition(start)
                excerpt, closing, _ = remainder.partition(end)
                if not separator or not closing or not excerpt.strip():
                    raise ValueError(f"Reviewed method context changed on page {page}")
                context.append((start + excerpt).strip())
            for ordinal, row in enumerate(rows, start=1):
                if any(not cell for cell in row):
                    raise ValueError(f"Incomplete method row on page {page}")
                fields = [f"{label}: {' '.join(value.split())}"
                          for label, value in zip(selection["columns"], row, strict=True)]
                append(page, "methods", selection["label"], " | ".join([*fields, *context]), ordinal)
    return items


def tuition_records(source, attachments_dir):
    path = attachments_dir / source["file"]
    url = source["url"]
    digest = source["sha256"]
    if not official_url(url) or sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError("Tuition source provenance mismatch")
    items = []
    academic_year = source["academic_year"]
    with pdfplumber.open(path) as pdf:
        for group in source["groups"]:
            page = group["page"]
            headers = ["STT", "Mã tuyển sinh", "Ngành/chương trình", f"Học phí năm học {academic_year}"]
            tables = [
                table for table in pdf.pages[page - 1].extract_tables()
                if [" ".join((cell or "").split()) for cell in table[0]] == headers
            ]
            if len(tables) != 1:
                raise ValueError(f"Expected one reviewed tuition table on page {page}")
            rows = tables[0][1:]
            if ([row[1] for row in rows] != group["codes"]
                    or [row[3] for row in rows] != [group["amount"], *([None] * (len(rows) - 1))]):
                raise ValueError(f"Reviewed merged tuition layout changed on page {page}")
            for ordinal, code, programme, _ in rows:
                items.append({
                    "chunk_id": f"{digest}:tuition:{page}:{ordinal}",
                    "doc_id": digest,
                    "page": page,
                    "content_type": "table_row",
                    "heading_path": ["10.2. Học phí"],
                    "content": (
                        f"Mã tuyển sinh: {code} | Ngành/chương trình: {' '.join(programme.split())}"
                        f" | Học phí năm học {academic_year}: {group['amount']} đồng"
                    ),
                    "metadata": {
                        "canonical_url": url,
                        "source_sha256": digest,
                        "admission_year": source["year"],
                        "academic_year": academic_year,
                        "status": "official",
                        "topic": "tuition",
                        "row_index": int(ordinal),
                    },
                })
    return items


def image_table_records(review_path, attachment_dir, raw_dir, expected_hash):
    review_raw = review_path.read_bytes()
    if sha256(review_raw).hexdigest() != expected_hash:
        raise ValueError("Reviewed transcription hash mismatch")
    source = json.loads(review_raw)
    url = source["canonical_url"]
    page_hash = source["page_sha256"]
    if not official_url(url) or not re.fullmatch(r"[a-f0-9]{64}", page_hash):
        raise ValueError("Invalid image table provenance")
    if sha256((raw_dir / page_hash).read_bytes()).hexdigest() != page_hash:
        raise ValueError("Image table announcement hash mismatch")
    result = []
    for table in source["tables"]:
        image_url = table["source_url"]
        if not official_url(image_url):
            raise ValueError("Invalid image source URL")
        filename = image_url.rsplit("/", 1)[-1]
        image_hash = table["sha256"]
        if sha256((attachment_dir / f"{source['admission_year']}-cutoff-{filename}").read_bytes()).hexdigest() != image_hash:
            raise ValueError(f"Image hash mismatch for {image_url}")
        headers = [IMAGE_COLUMNS[key] for key in table["columns"]]
        for row_number, row in enumerate(table["rows"], start=1):
            fields = " | ".join(f"{label}: {value}" for label, value in zip(headers, row, strict=True))
            result.append({
                "chunk_id": f"{image_hash}:{source['admission_year']}:{row_number}",
                "doc_id": page_hash,
                "content": f"Phương thức: {source['method']} | {fields}",
                "content_type": "table_row",
                "heading_path": [f"Điểm chuẩn UET năm {source['admission_year']}"],
                "metadata": {
                    "canonical_url": url,
                    "attachment_url": image_url,
                    "source_sha256": image_hash,
                    "announcement_sha256": page_hash,
                    "review_sha256": expected_hash,
                    "admission_year": source["admission_year"],
                    "status": source["status"],
                    "topic": "cutoff",
                    "row_index": row_number,
                },
            })
    return result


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
            context = []
            for reference in selection.get("context_blocks", []):
                text = blocks[reference["index"]].text
                if text != reference["expected_text"]:
                    raise ValueError(f"Reviewed HTML context changed for {url}")
                context.append(text)
            metadata = {
                "canonical_url": url,
                "source_sha256": digest,
                "admission_year": source["year"],
                "status": source["status"],
                "topic": source["topic"],
                "section_id": block.section_id,
                "block_index": block_number,
            }
            if context:
                metadata["context_block_indexes"] = [ref["index"] for ref in selection["context_blocks"]]
            if block.rows:
                grid = table_grid(block.rows)
                headers = selection["columns"]
                groups = selection.get("column_groups")
                if groups is None:
                    groups = [selection.get("column_indexes", list(range(len(grid[0]))))]
                header_row = selection.get("header_row", 0)
                for indexes in groups:
                    if headers != [grid[header_row][index].text for index in indexes]:
                        raise ValueError(f"Reviewed headers changed for {url}, block {block_number}")
                for index in selection.get("season_columns", []):
                    if grid[0][index].text != f"Năm {source['year']}":
                        raise ValueError(f"Reviewed season changed for {url}, block {block_number}")
                first_row = header_row + 1
                excluded = set(selection.get("excluded_rows", []))
                rows = [
                    (row_number, group_number if len(groups) > 1 else None, " | ".join(
                        f"{label}: {cell.text}" for label, cell in zip(headers, (row[i] for i in indexes))
                        if cell and cell.text
                    ))
                    for row_number, row in enumerate(grid[first_row:], start=first_row)
                    if row_number not in excluded
                    for group_number, indexes in enumerate(groups)
                ]
            else:
                if block.text != selection["expected_text"] and not block.text.startswith(
                    selection["expected_text"] + " "
                ):
                    raise ValueError(f"Reviewed text changed for {url}, block {block_number}")
                rows = [(None, None, block.text)]
            for row_number, group_number, content in rows:
                if content:
                    content = " | ".join([content, *context])
                    chunk_id = f"{digest}:{source['year']}:{block_number}:{row_number}"
                    row_metadata = {**metadata, "row_index": row_number}
                    if group_number is not None:
                        chunk_id += f":{group_number}"
                        row_metadata["column_group"] = group_number
                    result.append({
                        "chunk_id": chunk_id,
                        "doc_id": digest,
                        "content": content,
                        "heading_path": list(block.headings),
                        "content_type": "table_row" if row_number is not None else "text",
                        "metadata": row_metadata,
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
    parser.add_argument("--previous-index", type=Path, help="Reuse compatible vectors through DenseIndex's existing verified cache")
    parser.add_argument("--review-dir", type=Path, default=Path("configs/uet_review"))
    parser.add_argument("--attachments-dir", type=Path, default=Path("data/uet/raw"))
    parser.add_argument("--model-manifest", type=Path, default=Path("configs/local/dense-manifest.json"))
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    verify_supersessions(manifest, args.raw_dir, args.attachments_dir)
    items = records(manifest["sources"], args.raw_dir)
    for review in manifest.get("reviewed_image_tables", []):
        items.extend(image_table_records(
            args.review_dir / review["file"], args.attachments_dir, args.raw_dir, review["sha256"]
        ))
    for source in manifest.get("reviewed_tuition_tables", []):
        items.extend(tuition_records(source, args.attachments_dir))
    for source in manifest.get("reviewed_admissions_pdfs", []):
        items.extend(admissions_records(source, args.attachments_dir))
    apply_source_metadata(items, manifest.get("source_metadata"))
    if len({item["chunk_id"] for item in items}) != len(items):
        raise ValueError("Duplicate evidence IDs")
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
        previous = (DenseIndex.load(args.previous_index, expected_model_name=model["model"],
                                   expected_model_revision=model["revision"])
                    if args.previous_index else None)
        dense.build(items, corpus_id=manifest["snapshot_id"], previous=previous)
        dense.save(target / "dense.json")
        (target / "sources.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        target.rename(args.output)
    print(f"{len(items)} evidence records, {dense.manifest['embedding_dimension']} embedding dimensions")


if __name__ == "__main__":
    main()
