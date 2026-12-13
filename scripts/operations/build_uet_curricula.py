"""Generate the packaged curricula evidence from retained official HTML pages."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup


def extract_curriculum(raw: bytes) -> tuple[str, dict]:
    page = BeautifulSoup(raw, "html.parser")
    url = page.select_one('link[rel="canonical"]')["href"]
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname not in {"fet.uet.vnu.edu.vn", "uet.vnu.edu.vn"}:
        raise ValueError("An official UET canonical URL is required")
    title = page.h1.get_text(" ", strip=True)
    cohort = re.search(r"áp dụng từ khóa QH-(20\d{2})", title, re.I)
    code = re.search(r"Mã số ngành đào tạo:\s*(\d{7})\b", page.get_text(" ", strip=True))
    if not title.startswith("Chương trình đào tạo ngành") or not cohort or not code:
        raise ValueError(f"Missing programme identity or applicable cohort: {url}")
    course_tables = [
        table for table in page.find_all("table")
        if any("Mã học phần" in row.get_text(" ", strip=True) and "Số tín chỉ" in row.get_text(" ", strip=True)
               for row in table.find_all("tr")[:2])
    ]
    if len(course_tables) != 1:
        raise ValueError(f"Expected one curriculum table: {url}")
    courses, tracks = {}, []
    for row in course_tables[0].find_all("tr"):
        cells = row.find_all(["td", "th"], recursive=False)
        if len(cells) < 4:
            continue
        course_code = cells[1].get_text(" ", strip=True)
        names = [" ".join(label.split()) for label in cells[2].stripped_strings]
        if len(names) == 1 and names[0].startswith("Định hướng "):
            tracks.append(names[0].removeprefix("Định hướng "))
        if not re.fullmatch(r"[A-Z]{2,5}\.[A-Z]{2,5}\d{4}", course_code):
            continue
        if not names:
            raise ValueError(f"Missing name for {course_code}")
        prior = courses.setdefault(course_code, names)
        if prior != names:
            raise ValueError(f"Conflicting names for {course_code}")
    if not courses:
        raise ValueError(f"Empty curriculum: {url}")
    return code[1], {
        "url": url, "title": title, "from_cohort": int(cohort[1]),
        "source_sha256": sha256(raw).hexdigest(), "tracks": tracks, "courses": courses,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("sources", type=Path, nargs="+")
    args = parser.parse_args()
    records = {}
    for path in args.sources:
        code, record = extract_curriculum(path.read_bytes())
        records.setdefault(code, []).append(record)
    for editions in records.values():
        editions.sort(key=lambda edition: edition["from_cohort"])
        if len({item["from_cohort"] for item in editions}) != len(editions):
            raise ValueError("Duplicate curriculum for the same programme and cohort")
    args.output.write_text(json.dumps(records, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
