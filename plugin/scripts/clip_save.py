#!/usr/bin/env python3
"""Save structured web/X article JSON (from Chrome DevTools MCP) to local Markdown + images."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import re
import struct
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Tuple


USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def load_extracted_json(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8").strip()
    # Handle Chrome DevTools MCP wrapper: "Script ran on page and returned:\n```json\n...\n```"
    m = re.search(r"```json\s*\n(.*?)\n```", raw, re.S)
    if m:
        raw = m.group(1).strip()
    return json.loads(raw)


def slugify(text: str) -> str:
    clean = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", text.strip().lower())
    clean = re.sub(r"-{2,}", "-", clean).strip("-")
    return clean[:64] or f"article-{time.strftime('%Y%m%d-%H%M%S')}"


def upgrade_image_url(url: str) -> str:
    if "pbs.twimg.com/media/" in url:
        parsed = urllib.parse.urlparse(url)
        qs = urllib.parse.parse_qs(parsed.query)
        qs["name"] = ["orig"]
        if "format" not in qs:
            qs["format"] = ["jpg"]
        new_query = urllib.parse.urlencode({k: v[0] for k, v in qs.items()})
        return urllib.parse.urlunparse(parsed._replace(query=new_query))
    return url


def sniff_image(data: bytes) -> Tuple[str, int, int]:
    """Return (ext, width, height) from raw image header bytes."""
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        w, h = struct.unpack(">II", data[16:24])
        return ".png", w, h
    if data[:3] == b"\xff\xd8\xff":
        i = 2
        n = len(data)
        while i < n - 9:
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack(">HH", data[i + 5 : i + 9])
                return ".jpg", w, h
            if marker in (0xD8, 0xD9, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
            else:
                seg_len = struct.unpack(">H", data[i + 2 : i + 4])[0]
                i += 2 + seg_len
        return ".jpg", 0, 0
    if data[:6] in (b"GIF87a", b"GIF89a") and len(data) >= 10:
        w, h = struct.unpack("<HH", data[6:10])
        return ".gif", w, h
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp", 0, 0
    return ".bin", 0, 0


def download_one(idx: int, src: str, img_dir: Path, referer: str) -> dict:
    upgraded = upgrade_image_url(src)
    urls_to_try = [upgraded] if upgraded == src else [upgraded, src]
    last_err = ""
    for candidate in urls_to_try:
        try:
            req = urllib.request.Request(
                candidate,
                headers={"User-Agent": USER_AGENT, "Referer": referer or "https://x.com/"},
            )
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = resp.read()
            ext, w, h = sniff_image(data)
            if ext == ".bin":
                last_err = "Response is not a recognized image format"
                continue
            filename = f"{idx:02d}{ext}"
            out_path = img_dir / filename
            out_path.write_bytes(data)
            return {
                "ok": True,
                "index": idx,
                "src": src,
                "downloadedUrl": candidate,
                "relPath": f"./images/{filename}",
                "path": str(out_path),
                "width": w,
                "height": h,
                "bytes": len(data),
            }
        except Exception as exc:
            last_err = str(exc)
    return {"ok": False, "index": idx, "src": src, "error": last_err}


def clean_lang(raw_lang: str) -> str:
    m = re.search(r"language-([A-Za-z0-9_+-]+)", raw_lang or "")
    return m.group(1) if m else ""


def render_markdown(data: dict, img_map: Dict[str, dict]) -> str:
    title = (data.get("articleTitle") or data.get("documentTitle") or "Untitled").strip()
    author = (data.get("author") or "").strip()
    url = (data.get("url") or "").strip()
    dt = (data.get("datetime") or "").strip()
    pub_date = dt[:10] if len(dt) >= 10 else ""
    saved_at = time.strftime("%Y-%m-%d")

    lines = [
        "---",
        f'title: "{title.replace(chr(34), chr(39))}"',
        f'author: "{author.replace(chr(34), chr(39))}"',
        f'source: "{url}"',
        f'published: "{pub_date}"',
        f'saved_at: "{saved_at}"',
        "---",
        "",
        f"# {title}",
        "",
    ]
    if author:
        lines.append(f"> **Author**: {author}")
    if url:
        lines.append(f"> **Source**: [{url}]({url})")
    if pub_date:
        lines.append(f"> **Published**: {pub_date}")
    if author or url or pub_date:
        lines.append("")

    blocks = data.get("blocks", [])
    prev_was_li = False
    for b in blocks:
        btype = b.get("type", "")
        if prev_was_li and btype != "li":
            lines.append("")
            prev_was_li = False

        if btype == "heading":
            level = max(2, min(6, int(b.get("level", 2))))
            lines.append(f"{'#' * level} {b.get('text', '').strip()}")
            lines.append("")
        elif btype in ("paragraph", "draft-block"):
            text = b.get("text", "").strip()
            if text:
                lines.append(text)
                lines.append("")
        elif btype == "code":
            lang = clean_lang(b.get("lang", ""))
            lines.append(f"```{lang}")
            lines.append(b.get("text", "").rstrip("\n"))
            lines.append("```")
            lines.append("")
        elif btype == "li":
            lines.append(f"- {b.get('text', '').strip()}")
            prev_was_li = True
        elif btype == "quote":
            for qline in b.get("text", "").strip().splitlines():
                lines.append(f"> {qline}")
            lines.append("")
        elif btype == "image":
            src = b.get("src", "")
            alt = b.get("alt", "").strip() or "image"
            info = img_map.get(src)
            if info and info.get("ok"):
                lines.append(f"![{alt}]({info['relPath']})")
            else:
                lines.append(f"![{alt}]({src})")
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        prog="clip-save",
        description="Download original images and build a local Markdown archive from extracted Chrome JSON.",
    )
    parser.add_argument("--input", required=True, help="Path to JSON file saved by Chrome evaluate_script.")
    parser.add_argument("--out-dir", required=True, help="Target parent directory for the saved article folder.")
    parser.add_argument("--slug", help="Optional custom folder/file slug (defaults to slugified title).")
    parser.add_argument("--no-images", action="store_true", help="Skip downloading images and keep remote URLs.")
    args = parser.parse_args()

    in_path = Path(args.input).expanduser().resolve()
    if not in_path.exists():
        print(json.dumps({"ok": False, "error": f"Input JSON not found: {in_path}"}, ensure_ascii=False))
        sys.exit(1)

    data = load_extracted_json(in_path)
    title = data.get("articleTitle") or data.get("documentTitle") or "clipped-article"
    slug = args.slug or slugify(title)

    out_root = Path(args.out_dir).expanduser().resolve() / slug
    img_dir = out_root / "images"
    out_root.mkdir(parents=True, exist_ok=True)

    # Deduplicate image URLs preserving order
    unique_imgs: List[str] = []
    seen = set()
    for b in data.get("blocks", []):
        if b.get("type") == "image":
            src = b.get("src", "")
            if src and src not in seen:
                seen.add(src)
                unique_imgs.append(src)

    img_results: List[dict] = []
    img_map: Dict[str, dict] = {}
    if unique_imgs and not args.no_images:
        img_dir.mkdir(parents=True, exist_ok=True)
        referer = data.get("url", "")
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            futs = [pool.submit(download_one, idx, src, img_dir, referer) for idx, src in enumerate(unique_imgs, 1)]
            for f in futs:
                res = f.result()
                img_results.append(res)
                img_map[res["src"]] = res
        img_results.sort(key=lambda r: r["index"])

    md_text = render_markdown(data, img_map)
    md_path = out_root / f"{slug}.md"
    md_path.write_text(md_text, encoding="utf-8")

    print(
        json.dumps(
            {
                "ok": True,
                "mdPath": str(md_path),
                "outDir": str(out_root),
                "blocks": len(data.get("blocks", [])),
                "imagesDownloaded": sum(1 for r in img_results if r.get("ok")),
                "imagesFailed": sum(1 for r in img_results if not r.get("ok")),
                "images": img_results,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
