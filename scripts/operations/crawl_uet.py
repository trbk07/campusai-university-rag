"""Collect public UET admissions pages and their linked evidence for offline review."""

import argparse
from collections import deque
from datetime import datetime, timezone
from hashlib import sha256
from http.client import HTTPException
from pathlib import Path
from time import monotonic, sleep
from urllib.error import URLError
from urllib.parse import quote, urldefrag, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser
import json
import re
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup

from campusai.ingestion.uet_html import article_content


PORTAL = "tuyensinh.uet.vnu.edu.vn"
MAIN = "uet.vnu.edu.vn"
VNU = "vnu.edu.vn"
HSA_OUTLOOK = (
    f"https://{VNU}/hsa-2026-dhqghn-tiep-tuc-nang-cao-chat-luong-"
    "ky-thi-danh-gia-nang-luc-theo-huong-chuan-hoa-hien-dai-post40331.html"
)
AGENT = "CampusAI-UET"
LIMIT = 32 * 1024 * 1024
FILES = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".png", ".jpg", ".jpeg", ".webp"}
ARCHIVE = f"https://{MAIN}/category/tuyen-sinh/dai-hoc/"
UET_IMAGE_CACHE = "2679558515.e.cdneverest.net"
HISTORICAL_SEEDS = (
    f"https://{PORTAL}/uncategorized/de-an-tuyen-sinh-nam-2020/",
    f"https://{MAIN}/truong-dai-hoc-cong-nghe-cong-bo-diem-chuan-dai-hoc-chinh-quy-nam-2020/",
)


def official_url(url):
    parts = urlsplit(url)
    return (
        parts.scheme == "https"
        and (parts.netloc in {PORTAL, MAIN} or url in {HSA_OUTLOOK, f"https://{VNU}/robots.txt"})
        and (not parts.query or re.fullmatch(r"(?:p|page_id)=\d+", parts.query) is not None)
    )


class Redirects(HTTPRedirectHandler):
    def __init__(self, allowed):
        self.allowed = allowed

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not self.allowed(newurl):
            raise URLError("redirect outside permitted crawl scope")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Fetcher:
    def __init__(self):
        self.robots = {}
        self.last_request = {}
        self.opener = build_opener(Redirects(self.allowed))

    def allowed(self, url):
        if not official_url(url):
            return False
        parts = urlsplit(url)
        policy = self.robots.get(parts.netloc)
        return parts.path == "/robots.txt" or bool(policy and policy.can_fetch(AGENT, url))

    def fetch(self, url):
        if not self.allowed(url):
            raise URLError("URL outside permitted crawl scope")
        host = urlsplit(url).netloc
        sleep(max(0, 0.8 - (monotonic() - self.last_request.get(host, 0))))
        self.last_request[host] = monotonic()
        parts = urlsplit(url)
        request_url = parts._replace(path=quote(parts.path, safe="/%:@!$&'()*+,;=-._~")).geturl()
        with self.opener.open(Request(request_url, headers={"User-Agent": AGENT}), timeout=20) as response:
            raw = response.read(LIMIT + 1)
            if len(raw) > LIMIT:
                raise ValueError("response exceeds snapshot size limit")
            return response.url, response.headers.get_content_type(), raw

    def load_robots(self, host):
        url = f"https://{host}/robots.txt"
        _, _, raw = self.fetch(url)
        policy = RobotFileParser(url)
        policy.parse(raw.decode("utf-8-sig").splitlines())
        self.robots[host] = policy


def sitemap_pages(fetcher):
    index = f"https://{PORTAL}/sitemap_index.xml"
    _, _, raw = fetcher.fetch(index)
    for node in ET.fromstring(raw).findall(".//{*}loc"):
        url = node.text.strip()
        if re.fullmatch(r"/(?:post|page)-sitemap\d*\.xml", urlsplit(url).path):
            _, _, child = fetcher.fetch(url)
            for location in ET.fromstring(child).findall(".//{*}url/{*}loc"):
                page = location.text.strip()
                if urlsplit(page).netloc == PORTAL and official_url(page):
                    yield page


def links_from_html(raw, url, archive):
    soup = BeautifulSoup(raw, "html.parser")
    content = article_content(soup)
    if archive:
        nodes = soup.select("article a[href], h2 a[href], h3 a[href], a.page-numbers[href], a[rel=next]")
    elif content:
        nodes = content.select("a[href], img[src], iframe[src], embed[src], object[data]")
    else:
        nodes = []
    title = soup.find("h1") or soup.title
    links = set()
    for node in nodes:
        target = urldefrag(
            urljoin(url, node.get("href") or node.get("src") or node.get("data"))
        ).url
        target_parts = urlsplit(target)
        if target_parts.netloc == UET_IMAGE_CACHE and target_parts.path.startswith("/uet.edu.vn/"):
            upload_path = target_parts.path.removeprefix("/uet.edu.vn/")
            target = f"https://{MAIN}/wp-content/uploads/{upload_path}"
        if not official_url(target):
            continue
        path = urlsplit(target).path
        archive_link = archive and (
            target.startswith(ARCHIVE)
            or not path.startswith(("/author/", "/category/", "/tag/"))
        )
        admissions_page = node.name == "a" and bool(
            re.search(r"tuyen-sinh|xet-tuyen|nhap-hoc|diem-chuan|hoc-phi", path)
            or (urlsplit(target).netloc == PORTAL and urlsplit(target).query)
        )
        if (archive_link or admissions_page or Path(path).suffix.lower() in FILES
                or "/attachment/" in path):
            links.add(target)
    return title.get_text(" ", strip=True) if title else None, sorted(links)


def crawl(output, resume=False):
    output.mkdir(parents=True, exist_ok=True)
    raw_dir = output / "raw"
    raw_dir.mkdir(exist_ok=True)
    fetcher = Fetcher()
    for host in (PORTAL, MAIN):
        fetcher.load_robots(host)
    try:
        fetcher.load_robots(VNU)
    except OSError:
        # The optional ĐHQGHN source must not prevent UET collection.
        pass
    queue = deque(dict.fromkeys([ARCHIVE, HSA_OUTLOOK, *HISTORICAL_SEEDS, *sitemap_pages(fetcher)]))
    visited = set()
    receipt = output / "crawl.jsonl"
    if resume and receipt.exists():
        with receipt.open(encoding="utf-8") as saved:
            for line in saved:
                row = json.loads(line)
                if "sha256" not in row:
                    continue
                visited.add(row["url"])
                if row["media_type"] == "text/html":
                    url = row["final_url"]
                    raw = (raw_dir / row["sha256"]).read_bytes()
                    _, links = links_from_html(raw, url, url.startswith(ARCHIVE))
                    queue.extend(links)
    with receipt.open("a" if resume else "x", encoding="utf-8") as journal:
        while queue:
            url = queue.popleft()
            if url in visited:
                continue
            visited.add(url)
            row = {"url": url, "retrieved_at": datetime.now(timezone.utc).isoformat()}
            try:
                final_url, media_type, raw = fetcher.fetch(url)
                digest = sha256(raw).hexdigest()
                if media_type == "text/html":
                    title, links = links_from_html(raw, final_url, final_url.startswith(ARCHIVE))
                    row.update(title=title, linked_urls=links)
                    queue.extend(link for link in links if link not in visited)
                path = raw_dir / digest
                if not path.exists():
                    path.write_bytes(raw)
                row.update(final_url=final_url, media_type=media_type, sha256=digest, bytes=len(raw))
            except (OSError, HTTPException, ValueError) as error:
                row["error"] = str(error)
            journal.write(json.dumps(row, ensure_ascii=False) + "\n")
            journal.flush()
    return len(visited)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    print(f"URLs in crawl: {crawl(args.output, resume=args.resume)}")
