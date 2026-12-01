"""Build and live-verify the curated official VNU-UET visual media & campus overview catalogs.

Reads official VNU-UET pages (`uet.vnu.edu.vn`, `tuyensinh.uet.vnu.edu.vn`) and
downloaded official crawl snapshots, verifies every candidate image live over
HTTPS (HTTP 200, image/* MIME type, minimum resolution >= 480x280, non-logo/
non-placeholder), extracts grounded factual overview excerpts with exact source
URLs, and writes:
  - configs/uet_media_catalog.json
  - configs/uet_campus_overview.json
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import quote, urljoin, urlsplit
import urllib.request

from bs4 import BeautifulSoup
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CONFIGS = ROOT / "configs"
CRAWL_JSONL = ROOT / "data" / "uet" / "crawl-20261128" / "crawl.jsonl"
CRAWL_RAW = ROOT / "data" / "uet" / "crawl-20261128" / "raw"
HEADERS = {"User-Agent": "CampusAI-UET-MediaVerifier/1.0"}

WP_SEARCH_SEEDS = [
    ("clubs_events", ["Câu lạc bộ Trí tuệ nhân tạo", "Tự hào sinh viên Trường Đại học Công nghệ"]),
    ("campus_hoalac", ["UET Xanh – Hòa Lạc", "Ngày hội nhập học K70"]),
]

DIRECT_OFFICIAL_PAGES = [
    ("campus_hoalac", "https://uet.vnu.edu.vn/cung-uet-den-hoa-lac-mang-theo-nhung-ky-uc-mo-ra-mot-hanh-trinh-moi/", ["hoa lac", "co so hoa lac", "khuon vien", "nhap hoc", "tan sinh vien", "dai hoc quoc gia"]),
    ("campus_hoalac", "https://uet.vnu.edu.vn/uet-xanh-hoa-lac-2026-gieo-mam-xanh-kien-tao-tuong-lai/", ["hoa lac", "uet xanh", "khuon vien", "sinh vien", "co so vat chat"]),
    ("campus_xuanthuy", "https://uet.vnu.edu.vn/truong-dai-hoc-cong-nghe-dai-hoc-quoc-gia-ha-noi-san-sang-chao-don-tan-sinh-vien-k70-tai-ngay-hoi-nhap-hoc/", ["xuan thuy", "e3", "g2", "nhap hoc", "khuon vien", "co so vat chat"]),
    ("campus_xuanthuy", "https://uet.vnu.edu.vn/ngay-hoi-nhap-hoc-k70-uet-chao-don-tan-sinh-vien-bang-nhung-doi-moi-dot-pha/", ["xuan thuy", "e3", "g2", "nhap hoc", "co so vat chat", "khuon vien"]),
    ("clubs_events", "https://uet.vnu.edu.vn/chao-tan-sinh-vien-k71-truong-dai-hoc-cong-nghe-ngay-hoi-gan-ket-hoa-nhap-va-chia-se/", ["chao tan", "clb", "cau lac bo", "doi song sinh vien", "su kien", "doan hoi"]),
    ("clubs_events", "https://uet.vnu.edu.vn/le-ra-mat-cau-lac-bo-tri-tue-nhan-tao-cau-lac-bo-thiet-ke-va-sang-tao/", ["clb", "cau lac bo", "ai", "tri tue nhan tao", "thiet ke sang tao", "sinh vien"]),
    ("clubs_events", "https://uet.vnu.edu.vn/gap-nhau-o-clb-robotics-cung-tao-nen-senseable-va-chinh-phuc-vietfuture-awards-2026/", ["clb", "cau lac bo", "robotics", "sinh vien", "nghien cuu", "robot"]),
    ("clubs_events", "https://uet.vnu.edu.vn/tu-hao-sinh-vien-truong-dai-hoc-cong-nghe-2025-ngay-hoi-gan-ket-sang-tao-khat-vong/", ["clb", "cau lac bo", "doi song sinh vien", "su kien", "ngay hoi"]),
    ("career_events", "https://uet.vnu.edu.vn/ngay-hoi-viec-lam-cua-truong-dai-hoc-cong-nghe-thu-hut-hang-nghin-luot-sinh-vien-voi-gan-3-500-co-hoi-viec-lam-thuc-tap/", ["job fair", "ngay hoi viec lam", "doanh nghiep", "co hoi viec lam", "su kien"]),
    ("labs_research", "https://uet.vnu.edu.vn/sinh-vien-uet-ghi-dau-an-voi-nghien-cuu-ai-da-phuong-thuc-tu-giai-nhat-nghien-cuu-khoa-hoc-den-cong-bo-tai-hoi-thao-quoc-te-cvpr-2026/", ["lab", "phong thi nghiem", "ai", "tri tue nhan tao", "nghien cuu khoa hoc", "cvpr"]),
    ("labs_research", "https://uet.vnu.edu.vn/sinh-vien-uet-phat-trien-mo-hinh-da-robot-huong-toi-tu-dong-hoa-kho-hang-thong-minh/", ["robot", "lab", "phong thi nghiem", "tu dong hoa", "co dien tu", "fema", "cn6", "cn11", "cn17"]),
    ("labs_research", "https://uet.vnu.edu.vn/sinh-vien-truong-dai-hoc-cong-nghe-chinh-phuc-nasa-space-apps-challenge-2026-bang-du-an-tim-diem-ha-canh-tren-mat-trang/", ["khdl", "khoa hoc du lieu", "ai", "hang khong vu tru", "sinh vien", "cuoc thi", "lab"]),
    ("faculty_fet", "https://uet.vnu.edu.vn/khoa-dien-tu-vien-thong-30-nam-ben-bi-kien-tao-nen-tang-vung-buoc-chinh-phuc-nhung-dinh-cao-moi/", ["khoa dien tu vien thong", "fet", "dtvt", "vi mach", "ban dan", "cn2", "cn9", "ky thuat may tinh"]),
    ("faculty_fet", "https://uet.vnu.edu.vn/hoi-nghi-xuc-tien-dau-tu-nam-2023-day-manh-nguon-luc-dau-tu-trong-linh-vuc-cong-nghe-cong-nghiep-ban-dan/", ["ban dan", "vi mach", "fet", "fepn", "phong thi nghiem", "lab", "vat ly ky thuat", "cn3"]),
    ("faculty_fit", "https://uet.vnu.edu.vn/vtv1-kham-pha-nganh-khoa-hoc-may-tinh-tai-truong-dai-hoc-cong-nghe-dhqghn/", ["khoa cntt", "fit", "cn1", "cn8", "khoa hoc may tinh", "cong nghe thong tin"]),
    ("faculty_fit", "https://uet.vnu.edu.vn/vi-sao-nen-chon-hoc-nganh-khoa-hoc-du-lieu-tai-truong-dai-hoc-cong-nghe/", ["khoa hoc du lieu", "khdl", "cn20", "du lieu", "fit"]),
    ("faculty_sae", "https://uet.vnu.edu.vn/viet-nam-co-vien-cong-nghe-hang-khong-vu-tru-sae/", ["hang khong vu tru", "sae", "vien cong nghe hang khong vu tru", "cn7"]),
    ("faculty_biotech", "https://uet.vnu.edu.vn/lan-dau-tien-uet-dao-tao-cong-nghe-sinh-hoc-ket-hop-voi-ai-va-khoa-hoc-du-lieu/", ["cong nghe sinh hoc", "cn21", "ai", "khoa hoc du lieu"]),
    ("dormitory", "https://tuyensinh.uet.vnu.edu.vn/tu-van-tuyen-sinh/612/", ["ktx", "ky tuc xa", "my dinh", "noi tru", "doi song sinh vien"]),
    ("faculty_fit", "https://tuyensinh.uet.vnu.edu.vn/nganh-theo-khoa/khoa-cong-nghe-thong-tin/gioi-thieu-khoa-cong-nghe-thong-tin/", ["khoa cntt", "fit", "cong nghe thong tin"]),
    ("faculty_fet", "https://tuyensinh.uet.vnu.edu.vn/nganh-theo-khoa/khoa-dien-tu-vien-thong/gioi-thieu-khoa-dien-tu-vien-thong/", ["khoa dien tu vien thong", "fet", "dtvt"]),
    ("faculty_fema", "https://tuyensinh.uet.vnu.edu.vn/nganh-theo-khoa/khoa-co-hoc-tu-dong-hoa/gioi-thieu-ve-khoa-co-hoc-ky-thuat-va-tu-dong-hoa/", ["fema", "co hoc ky thuat", "tu dong hoa", "co dien tu", "robot"]),
    ("faculty_fepn", "https://tuyensinh.uet.vnu.edu.vn/uncategorized/gioi-thieu-ve-khoa-vat-ly-ky-thuat-va-cong-nghe-nano/", ["fepn", "vat ly ky thuat", "cong nghe nano", "cn3"]),
    ("faculty_sae", "https://tuyensinh.uet.vnu.edu.vn/nganh-theo-khoa/vien-cong-nghe-hang-khong-vu-tru/gioi-thieu-ve-vien-cong-nghe-hang-khong-vu-tru/", ["sae", "hang khong vu tru", "cn7"]),
]

BAD_IMG_PATTERNS = (
    "cropped-uet", "logo", "icon", "emoji", "svg", "avatar", "spinner",
    "wp-includes", "favicon", "getarticleimage", "thong-bao", "rectangle-",
    "group-", "layer_", "banner-web", "banner.png", "van-ban-phap-luat",
    "thu-tuc-nhap-hoc", "flag", "placeholder", "-150x", "-100x", "300x",
)

ALLOWED_IMG_HOSTS = {
    "uet.vnu.edu.vn",
    "tuyensinh.uet.vnu.edu.vn",
    "fit.uet.vnu.edu.vn",
    "fet.uet.vnu.edu.vn",
    "fema.uet.vnu.edu.vn",
    "vnu.edu.vn",
    "www.vnu.edu.vn",
    "2679558515.e.cdneverest.net",
    "2489013871.e.cdneverest.net",
}


def _load_crawl_cache() -> dict[str, Path]:
    cache: dict[str, Path] = {}
    if not CRAWL_JSONL.exists():
        return cache
    for line in CRAWL_JSONL.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        url = (row.get("url") or "").strip()
        sha = row.get("sha256")
        if url and sha:
            p = CRAWL_RAW / str(sha)
            if p.exists():
                cache[url.rstrip("/")] = p
    return cache


def _fetch_bytes(url: str, timeout: int = 6) -> tuple[bytes, str, str]:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        ctype = (resp.headers.get("Content-Type") or "").lower()
        return resp.read(), ctype, resp.geturl()


def _verify_image(item: tuple[int, str, list[str], str, str, str]) -> dict | None:
    page_idx, category, extra_kw, page_url, page_title, img_tuple = item
    img_url, raw_cap = img_tuple
    clean_url = img_url.split("?", 1)[0].strip()
    if clean_url.startswith("http://"):
        clean_url = "https://" + clean_url[len("http://"):]
    host = urlsplit(clean_url).netloc.lower()
    if host not in ALLOWED_IMG_HOSTS or any(bad in clean_url.lower() for bad in BAD_IMG_PATTERNS):
        return None
    try:
        raw, ctype, final_url = _fetch_bytes(clean_url, timeout=7)
    except Exception:
        return None
    if not ctype.startswith("image/") or "svg" in ctype or len(raw) < 12_000:
        return None
    arr = np.frombuffer(raw, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        return None
    h, w = img.shape[:2]
    if w < 480 or h < 280 or (w / max(h, 1)) > 3.2 or (h / max(w, 1)) > 2.2:
        return None
    caption = raw_cap if raw_cap and len(raw_cap) > 12 else page_title
    return {
        "page_idx": page_idx,
        "category": category,
        "title": page_title,
        "caption": caption[:220],
        "image_url": final_url if final_url.startswith("https://") else clean_url,
        "source_url": page_url,
        "source_title": page_title,
        "keywords": sorted({*extra_kw, category}),
        "width": int(w),
        "height": int(h),
        "sha256": sha256(raw).hexdigest()[:16],
    }


def _extract_article_data(url: str, crawl_cache: dict[str, Path]) -> tuple[str, list[str], list[tuple[str, str]]]:
    html = ""
    cached_path = crawl_cache.get(url.rstrip("/"))
    if cached_path is not None:
        html = cached_path.read_text(encoding="utf-8", errors="ignore")
    else:
        try:
            raw, ctype, _ = _fetch_bytes(url, timeout=7)
            if "html" in ctype:
                html = raw.decode("utf-8", errors="ignore")
        except Exception:
            return "", [], []
    if not html:
        return "", [], []
    soup = BeautifulSoup(html, "html.parser")
    h1 = soup.find("h1")
    title = (h1.get_text(" ", strip=True) if h1 else "") or (
        soup.title.string.strip() if soup.title and soup.title.string else ""
    )
    container = (
        soup.find("article")
        or soup.find(class_=re.compile(r"entry-content|post-content|td-post-content|elementor-widget-theme-post-content"))
        or soup.find("main")
        or soup
    )
    paras = []
    for p in container.find_all(["p", "li"]):
        txt = " ".join(p.get_text(" ", strip=True).split())
        if len(txt) >= 40 and not txt.lower().startswith(("xem thêm", "chia sẻ", "bình luận")):
            paras.append(txt)
        if len(paras) >= 5:
            break
    imgs = []
    seen = set()
    og = soup.find("meta", attrs={"property": "og:image"})
    if og and og.get("content"):
        og_u = urljoin(url, og["content"])
        seen.add(og_u)
        imgs.append((og_u, title))
    for img in container.find_all("img"):
        src = img.get("data-src") or img.get("data-lazy-src") or img.get("src") or ""
        if not src or src.startswith("data:"):
            continue
        full = urljoin(url, src)
        if full in seen:
            continue
        seen.add(full)
        fig = img.find_parent("figure")
        cap = ""
        if fig:
            fc = fig.find("figcaption")
            if fc:
                cap = " ".join(fc.get_text(" ", strip=True).split())
        alt = " ".join((img.get("alt") or "").split())
        imgs.append((full, cap or alt or title))
    return title, paras, imgs[:5]


def main() -> None:
    crawl_cache = _load_crawl_cache()
    discovered = list(DIRECT_OFFICIAL_PAGES)
    seen_urls = {u.rstrip("/") for _, u, _ in discovered}
    for cat, queries in WP_SEARCH_SEEDS:
        for q in queries:
            api = f"https://uet.vnu.edu.vn/wp-json/wp/v2/posts?search={quote(q)}&per_page=3"
            try:
                raw, _, _ = _fetch_bytes(api, timeout=6)
                for post in json.loads(raw.decode("utf-8")):
                    link = (post.get("link") or "").strip()
                    if link and link.rstrip("/") not in seen_urls:
                        seen_urls.add(link.rstrip("/"))
                        discovered.append((cat, link, [q.lower()]))
            except Exception:
                continue

    overview_items = []
    image_tasks = []

    with ThreadPoolExecutor(max_workers=8) as pool:
        future_map = {
            pool.submit(_extract_article_data, page_url, crawl_cache): (idx, category, page_url, extra_kw)
            for idx, (category, page_url, extra_kw) in enumerate(discovered, 1)
        }
        for fut in as_completed(future_map):
            idx, category, page_url, extra_kw = future_map[fut]
            title, paras, cand_imgs = fut.result()
            if not title:
                continue
            low_t = title.casefold()
            if any(skip in low_t for skip in ("nhà giáo việt nam", "thương binh", "thời khóa biểu", "trả khen thưởng", "asean trong thế giới", "tết yêu thương")):
                continue
            if paras:
                overview_items.append({
                    "id": f"uet-overview-{idx:03d}",
                    "category": category,
                    "title": title,
                    "source_url": page_url,
                    "keywords": sorted({*extra_kw, category}),
                    "summary": " ".join(paras[:3])[:1100],
                })
            for img_pair in cand_imgs:
                image_tasks.append((idx, category, extra_kw, page_url, title, img_pair))

    verified_raw = []
    with ThreadPoolExecutor(max_workers=10) as pool:
        for res in pool.map(_verify_image, image_tasks):
            if res is not None:
                verified_raw.append(res)

    media_items = []
    seen_hashes = set()
    seen_img_urls = set()
    per_page: dict[int, int] = {}
    for row in sorted(verified_raw, key=lambda x: x["page_idx"]):
        if per_page.get(row["page_idx"], 0) >= 4:
            continue
        if row["sha256"] in seen_hashes or row["image_url"] in seen_img_urls:
            continue
        seen_hashes.add(row["sha256"])
        seen_img_urls.add(row["image_url"])
        per_page[row["page_idx"]] = per_page.get(row["page_idx"], 0) + 1
        media_items.append({
            "id": f"uet-img-{len(media_items) + 1:03d}",
            "category": row["category"],
            "title": row["title"],
            "caption": row["caption"],
            "image_url": row["image_url"],
            "source_url": row["source_url"],
            "source_title": row["source_title"],
            "keywords": row["keywords"],
            "width": row["width"],
            "height": row["height"],
        })

    overview_items.sort(key=lambda x: x["id"])
    CONFIGS.mkdir(parents=True, exist_ok=True)
    pkg_data = ROOT / "src" / "campusai" / "rag" / "data"
    pkg_data.mkdir(parents=True, exist_ok=True)
    media_text = json.dumps({"version": "1.0", "items": media_items}, ensure_ascii=False, indent=2) + "\n"
    overview_text = json.dumps({"version": "1.0", "items": overview_items}, ensure_ascii=False, indent=2) + "\n"
    media_out = CONFIGS / "uet_media_catalog.json"
    overview_out = CONFIGS / "uet_campus_overview.json"
    media_out.write_text(media_text, encoding="utf-8")
    overview_out.write_text(overview_text, encoding="utf-8")
    (pkg_data / "uet_media_catalog.json").write_text(media_text, encoding="utf-8")
    (pkg_data / "uet_campus_overview.json").write_text(overview_text, encoding="utf-8")
    print(f"Verified media items: {len(media_items)} -> {media_out}")
    print(f"Verified overview items: {len(overview_items)} -> {overview_out}")


if __name__ == "__main__":
    main()
