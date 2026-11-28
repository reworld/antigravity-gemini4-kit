#!/usr/bin/env python3
"""Unified visual preview CLI for Gemini 4 visual verification.

Renders HTML/URL, PDF, Office docs (docx/pptx/xlsx), Markdown, or Mermaid
into PNG files and prints a compact JSON manifest for direct image inspection.
"""

from __future__ import annotations

import argparse
import html as html_lib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import List, Optional, Tuple


CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    shutil.which("google-chrome") or "",
    shutil.which("chromium") or "",
    shutil.which("chrome") or "",
    shutil.which("msedge") or "",
]

SOFFICE_CANDIDATES = [
    shutil.which("soffice") or "",
    shutil.which("libreoffice") or "",
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
]

VIEWPORT_PRESETS = {
    "desktop": (1440, 900),
    "mobile": (390, 844),
    "tablet": (820, 1180),
}


def find_binary(candidates: List[str]) -> Optional[str]:
    for c in candidates:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


def png_dimensions(path: Path) -> Tuple[int, int]:
    try:
        with open(path, "rb") as f:
            header = f.read(24)
        if len(header) >= 24 and header[:8] == b"\x89PNG\r\n\x1a\n":
            w, h = struct.unpack(">II", header[16:24])
            return w, h
    except OSError:
        pass
    return 0, 0


def parse_pages(spec: str) -> List[int]:
    pages = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a_str, b_str = part.split("-", 1)
            a, b = int(a_str), int(b_str)
            if a < 1 or b < a:
                raise ValueError(f"Invalid page range: {part}")
            pages.update(range(a, b + 1))
        else:
            p = int(part)
            if p < 1:
                raise ValueError(f"Invalid page number: {part}")
            pages.add(p)
    result = sorted(pages)
    if not result:
        raise ValueError("Page selection cannot be empty")
    return result


def parse_viewports(spec: str) -> List[Tuple[str, int, int]]:
    items: List[Tuple[str, int, int]] = []
    for raw in spec.split(","):
        token = raw.strip().lower()
        if not token:
            continue
        if token == "both":
            items.append(("desktop", *VIEWPORT_PRESETS["desktop"]))
            items.append(("mobile", *VIEWPORT_PRESETS["mobile"]))
        elif token in VIEWPORT_PRESETS:
            items.append((token, *VIEWPORT_PRESETS[token]))
        elif re.fullmatch(r"\d+x\d+", token):
            w_s, h_s = token.split("x")
            w, h = int(w_s), int(h_s)
            if w < 100 or h < 100 or w > 5000 or h > 16000:
                raise ValueError(f"Viewport out of bounds: {token}")
            items.append((token, w, h))
        else:
            raise ValueError(
                f"Invalid viewport '{token}'. Use desktop, mobile, tablet, both, or WxH (e.g. 1280x800)."
            )
    if not items:
        raise ValueError("At least one viewport is required.")
    return items


def make_out_dir(out_arg: Optional[str], stem: str) -> Path:
    if out_arg:
        out_dir = Path(out_arg).expanduser().resolve()
    else:
        safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem)[:48] or "preview"
        ts = time.strftime("%Y%m%d-%H%M%S")
        out_dir = Path(tempfile.gettempdir()) / "render-preview" / f"{safe_stem}-{ts}"
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir


def fail(message: str, hint: Optional[str] = None, code: int = 1) -> None:
    payload = {"ok": False, "error": message}
    if hint:
        payload["hint"] = hint
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    sys.exit(code)


def render_html_chrome(
    target_url: str,
    viewports: List[Tuple[str, int, int]],
    out_dir: Path,
    wait_ms: int,
    full_page: bool,
) -> Tuple[str, List[dict]]:
    chrome = find_binary(CHROME_CANDIDATES)
    if not chrome:
        fail("Google Chrome / Chromium not found.", "Install Google Chrome or pass a valid browser binary.")

    results = []
    used_cdp = False
    for label, w, h in viewports:
        out_png = out_dir / f"{label}.png"
        if full_page and shutil.which("node"):
            captured = render_full_page_cdp(chrome, target_url, w, h, wait_ms, out_png)
            if captured:
                used_cdp = True
                pw, ph = png_dimensions(out_png)
                results.append(
                    {
                        "path": str(out_png),
                        "viewport": f"{w}x{h} (full-page)",
                        "width": pw,
                        "height": ph,
                        "bytes": out_png.stat().st_size,
                    }
                )
                continue

        cmd = [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            "--no-first-run",
            "--no-default-browser-check",
            f"--window-size={w},{h}",
            f"--virtual-time-budget={wait_ms}",
            f"--screenshot={out_png}",
            target_url,
        ]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60)
        if proc.returncode != 0 or not out_png.exists():
            fail(
                f"Chrome screenshot failed for viewport {label} ({w}x{h}).",
                proc.stderr.strip()[-400:] or "Check that the file path or URL is reachable.",
            )
        pw, ph = png_dimensions(out_png)
        results.append(
            {
                "path": str(out_png),
                "viewport": f"{w}x{h}",
                "width": pw,
                "height": ph,
                "bytes": out_png.stat().st_size,
            }
        )
    return ("chrome-cdp-fullpage" if used_cdp else "chrome-headless"), results


def render_full_page_cdp(
    chrome: str, target_url: str, width: int, height: int, wait_ms: int, out_png: Path
) -> bool:
    """Use built-in Node 24 WebSocket + Chrome headless CDP for exact full-page PNG capture."""
    js = r"""
const { spawn } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');
const [chrome, url, wStr, hStr, waitStr, outPath] = process.argv.slice(1);
const width = Number(wStr), height = Number(hStr), waitMs = Number(waitStr);

async function run() {
  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'rp-chrome-'));
  const proc = spawn(chrome, [
    '--headless=new', '--disable-gpu', '--hide-scrollbars',
    '--no-first-run', '--no-default-browser-check',
    '--remote-debugging-port=0', `--user-data-dir=${userDataDir}`,
    `--window-size=${width},${height}`, 'about:blank'
  ], { stdio: ['ignore', 'ignore', 'pipe'] });

  let wsUrl = null;
  const started = new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('CDP startup timeout')), 15000);
    proc.stderr.on('data', (chunk) => {
      const m = chunk.toString().match(/DevTools listening on (ws:\/\/[^\s]+)/);
      if (m) { clearTimeout(timer); resolve(m[1]); }
    });
    proc.on('exit', (code) => { clearTimeout(timer); reject(new Error(`Chrome exited ${code}`)); });
  });

  try {
    const browserWsUrl = await started;
    const port = new URL(browserWsUrl).port;
    const pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    const target = pages.find(p => p.type === 'page') || pages[0];
    if (!target || !target.webSocketDebuggerUrl) throw new Error('No page target');
    wsUrl = target.webSocketDebuggerUrl;

    const ws = new WebSocket(wsUrl);
    await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
    let id = 0;
    const pending = new Map();
    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.id && pending.has(msg.id)) {
        const { resolve, reject } = pending.get(msg.id);
        pending.delete(msg.id);
        if (msg.error) reject(new Error(msg.error.message));
        else resolve(msg.result);
      }
    };
    const send = (method, params = {}) => new Promise((resolve, reject) => {
      const mid = ++id;
      pending.set(mid, { resolve, reject });
      ws.send(JSON.stringify({ id: mid, method, params }));
    });

    await send('Page.enable');
    await send('Emulation.setDeviceMetricsOverride', {
      width, height, deviceScaleFactor: 2, mobile: width < 500
    });
    await send('Page.navigate', { url });
    await new Promise(r => setTimeout(r, Math.max(waitMs, 800)));

    const metrics = await send('Page.getLayoutMetrics');
    const contentHeight = Math.min(Math.ceil((metrics.cssContentSize || metrics.contentSize).height), 16000);
    await send('Emulation.setDeviceMetricsOverride', {
      width, height: Math.max(height, contentHeight), deviceScaleFactor: 2, mobile: width < 500
    });
    await new Promise(r => setTimeout(r, 200));
    const shot = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true });
    fs.writeFileSync(outPath, Buffer.from(shot.data, 'base64'));
    ws.close();
  } finally {
    try { proc.kill(process.platform === 'win32' ? undefined : 'SIGKILL'); } catch {}
    await new Promise(r => setTimeout(r, 150));
    try { fs.rmSync(userDataDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 60 }); } catch {}
  }
}
run().catch(err => { console.error(err.message); process.exit(1); });
"""
    try:
        proc = subprocess.run(
            ["node", "-e", js, chrome, target_url, str(width), str(height), str(wait_ms), str(out_png)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=45,
        )
        return proc.returncode == 0 and out_png.exists() and out_png.stat().st_size > 0
    except Exception:
        return False


def render_pdf(pdf_path: Path, pages: List[int], dpi: int, out_dir: Path) -> Tuple[str, List[dict]]:
    pdftoppm = shutil.which("pdftoppm")
    files = []
    if pdftoppm:
        for p in pages:
            prefix = out_dir / f"page-{p:03d}"
            proc = subprocess.run(
                [pdftoppm, "-png", "-r", str(dpi), "-f", str(p), "-l", str(p), str(pdf_path), str(prefix)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=60,
            )
            if proc.returncode != 0:
                continue
            matches = sorted(out_dir.glob(f"page-{p:03d}*.png"))
            for m in matches:
                pw, ph = png_dimensions(m)
                files.append({"path": str(m), "page": p, "width": pw, "height": ph, "bytes": m.stat().st_size})
        if files:
            return "pdftoppm", files

    # Native macOS PDFKit via swift (zero extra dependencies)
    swift = shutil.which("swift")
    if swift:
        swift_code = r"""
import Foundation
import PDFKit
import AppKit

let args = CommandLine.arguments
guard args.count >= 5 else { fputs("usage error\n", stderr); exit(2) }
let pdfPath = args[1]
let outDir = args[2]
let dpi = Double(args[3]) ?? 144.0
let pageSpecs = args[4].split(separator: ",").compactMap { Int($0) }

guard let doc = PDFDocument(url: URL(fileURLWithPath: pdfPath)) else {
    fputs("Failed to open PDF\n", stderr); exit(1)
}
let total = doc.pageCount
let scale = CGFloat(dpi / 72.0)
for p in pageSpecs {
    guard p >= 1 && p <= total, let page = doc.page(at: p - 1) else { continue }
    let bounds = page.bounds(for: .mediaBox)
    let w = max(1, Int((bounds.width * scale).rounded()))
    let h = max(1, Int((bounds.height * scale).rounded()))
    guard let rep = NSBitmapImageRep(
        bitmapDataPlanes: nil, pixelsWide: w, pixelsHigh: h,
        bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
        colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0
    ) else { continue }
    NSGraphicsContext.saveGraphicsState()
    guard let ctx = NSGraphicsContext(bitmapImageRep: rep) else { continue }
    NSGraphicsContext.current = ctx
    NSColor.white.setFill()
    NSRect(x: 0, y: 0, width: w, height: h).fill()
    ctx.cgContext.scaleBy(x: scale, y: scale)
    page.draw(with: .mediaBox, to: ctx.cgContext)
    NSGraphicsContext.restoreGraphicsState()
    if let data = rep.representation(using: .png, properties: [:]) {
        let outUrl = URL(fileURLWithPath: outDir).appendingPathComponent(String(format: "page-%03d.png", p))
        try? data.write(to: outUrl)
    }
}
"""
        page_arg = ",".join(str(p) for p in pages)
        proc = subprocess.run(
            [swift, "-", str(pdf_path), str(out_dir), str(dpi), page_arg],
            input=swift_code,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=90,
        )
        if proc.returncode == 0:
            for p in pages:
                candidate = out_dir / f"page-{p:03d}.png"
                if candidate.exists():
                    pw, ph = png_dimensions(candidate)
                    files.append(
                        {"path": str(candidate), "page": p, "width": pw, "height": ph, "bytes": candidate.stat().st_size}
                    )
            if files:
                return "macos-pdfkit", files

    fail(
        "Unable to render PDF.",
        "Install poppler (`brew install poppler` on macOS, `apt install poppler-utils` on Linux, or `winget install oschwartz10612.Poppler` on Windows).",
    )
    return "", []


def render_markdown_to_html(md_path: Path) -> Path:
    text = md_path.read_text(encoding="utf-8", errors="replace")
    escaped = html_lib.escape(text)
    doc_html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<title>{html_lib.escape(md_path.name)}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Helvetica Neue", sans-serif;
         max-width: 860px; margin: 40px auto; padding: 0 28px; color: #1f2328; line-height: 1.65; background: #fff; }}
  pre {{ white-space: pre-wrap; word-break: break-word; font-family: inherit; font-size: 15px; }}
</style>
</head>
<body><pre>{escaped}</pre></body>
</html>"""
    tmp_html = Path(tempfile.mkdtemp(prefix="rp-md-")) / "preview.html"
    tmp_html.write_text(doc_html, encoding="utf-8")
    return tmp_html


def cmd_html(args: argparse.Namespace) -> None:
    target = args.target
    if re.match(r"^https?://", target, re.I) or target.startswith("file://"):
        url = target
        stem = re.sub(r"^https?://", "", target).split("/")[0]
    else:
        p = Path(target).expanduser().resolve()
        if not p.exists():
            fail(f"File not found: {p}")
        url = p.as_uri()
        stem = p.stem

    try:
        viewports = parse_viewports(args.viewport)
    except ValueError as exc:
        fail(str(exc))

    out_dir = make_out_dir(args.out, stem)
    renderer, files = render_html_chrome(url, viewports, out_dir, args.wait_ms, args.full_page)
    print(
        json.dumps(
            {
                "ok": True,
                "mode": "html",
                "source": url,
                "renderer": renderer,
                "outDir": str(out_dir),
                "files": files,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def cmd_pdf(args: argparse.Namespace) -> None:
    pdf_path = Path(args.file).expanduser().resolve()
    if not pdf_path.exists():
        fail(f"PDF not found: {pdf_path}")
    try:
        pages = parse_pages(args.pages)
    except ValueError as exc:
        fail(str(exc))

    out_dir = make_out_dir(args.out, pdf_path.stem)
    renderer, files = render_pdf(pdf_path, pages, args.dpi, out_dir)
    print(
        json.dumps(
            {
                "ok": True,
                "mode": "pdf",
                "source": str(pdf_path),
                "renderer": renderer,
                "outDir": str(out_dir),
                "files": files,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def cmd_doc(args: argparse.Namespace) -> None:
    doc_path = Path(args.file).expanduser().resolve()
    if not doc_path.exists():
        fail(f"Document not found: {doc_path}")

    ext = doc_path.suffix.lower()
    out_dir = make_out_dir(args.out, doc_path.stem)

    if ext == ".pdf":
        args.file = str(doc_path)
        return cmd_pdf(args)

    if ext in {".md", ".markdown", ".txt"}:
        tmp_html = render_markdown_to_html(doc_path)
        viewports = parse_viewports(args.viewport)
        renderer, files = render_html_chrome(tmp_html.as_uri(), viewports, out_dir, 800, True)
        shutil.rmtree(tmp_html.parent, ignore_errors=True)
        print(
            json.dumps(
                {
                    "ok": True,
                    "mode": "doc",
                    "source": str(doc_path),
                    "renderer": f"markdown+{renderer}",
                    "outDir": str(out_dir),
                    "files": files,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return

    if ext in {".docx", ".doc", ".pptx", ".ppt", ".xlsx", ".xls"}:
        soffice = find_binary(SOFFICE_CANDIDATES)
        if soffice:
            tmp_pdf_dir = Path(tempfile.mkdtemp(prefix="rp-lo-"))
            try:
                proc = subprocess.run(
                    [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(tmp_pdf_dir), str(doc_path)],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=90,
                )
                pdf_file = tmp_pdf_dir / f"{doc_path.stem}.pdf"
                if proc.returncode == 0 and pdf_file.exists():
                    pages = parse_pages(args.pages)
                    renderer, files = render_pdf(pdf_file, pages, args.dpi, out_dir)
                    print(
                        json.dumps(
                            {
                                "ok": True,
                                "mode": "doc",
                                "source": str(doc_path),
                                "renderer": f"libreoffice+{renderer}",
                                "outDir": str(out_dir),
                                "files": files,
                            },
                            ensure_ascii=False,
                            indent=2,
                        )
                    )
                    return
            finally:
                shutil.rmtree(tmp_pdf_dir, ignore_errors=True)

        # Fallback: macOS native QuickLook thumbnail (first page / overview)
        ql = shutil.which("qlmanage")
        if ql:
            proc = subprocess.run(
                [ql, "-t", "-s", "1800", "-o", str(out_dir), str(doc_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=45,
            )
            generated = sorted(out_dir.glob("*.png"))
            if proc.returncode == 0 and generated:
                files = []
                for g in generated:
                    pw, ph = png_dimensions(g)
                    files.append({"path": str(g), "page": 1, "width": pw, "height": ph, "bytes": g.stat().st_size})
                print(
                    json.dumps(
                        {
                            "ok": True,
                            "mode": "doc",
                            "source": str(doc_path),
                            "renderer": "macos-qlmanage-preview",
                            "note": "LibreOffice is not installed; generated QuickLook preview image. Install LibreOffice (`brew install --cask libreoffice`) for full multi-page rendering.",
                            "outDir": str(out_dir),
                            "files": files,
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                )
                return

        fail(
            f"No renderer available for {ext}.",
            "Install LibreOffice (`brew install --cask libreoffice` on macOS or `winget install TheDocumentFoundation.LibreOffice` on Windows) for multi-page Office rendering.",
        )

    fail(f"Unsupported document extension: {ext}", "Supported: .pdf, .docx, .pptx, .xlsx, .md")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="render-preview",
        description="Render HTML/URL, PDF, Office docs, or Markdown to PNG for visual inspection.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_html = sub.add_parser("html", help="Render a local HTML file or HTTP(S) URL to PNG.")
    p_html.add_argument("target", help="Local HTML path or http(s):// URL.")
    p_html.add_argument(
        "--viewport",
        default="desktop",
        help="Preset or comma list: desktop, mobile, tablet, both, or WxH (default: desktop).",
    )
    p_html.add_argument("--full-page", action="store_true", help="Capture full scrollable page height.")
    p_html.add_argument("--wait-ms", type=int, default=1200, help="Render settle budget in ms (default: 1200).")
    p_html.add_argument("--out", help="Output directory (default: <system-temp>/render-preview/<name>-<ts>).")
    p_html.set_defaults(func=cmd_html)

    p_pdf = sub.add_parser("pdf", help="Render selected PDF pages to PNG.")
    p_pdf.add_argument("file", help="Path to local PDF file.")
    p_pdf.add_argument("--pages", default="1-5", help="Page range or list, e.g. '1-5' or '1,3,5' (default: 1-5).")
    p_pdf.add_argument("--dpi", type=int, default=144, help="Render DPI (default: 144).")
    p_pdf.add_argument("--out", help="Output directory.")
    p_pdf.set_defaults(func=cmd_pdf)

    p_doc = sub.add_parser("doc", help="Render Office (.docx/.pptx/.xlsx), .pdf, or .md to PNG.")
    p_doc.add_argument("file", help="Path to local document.")
    p_doc.add_argument("--pages", default="1-5", help="Pages to render when converted to PDF (default: 1-5).")
    p_doc.add_argument("--dpi", type=int, default=144, help="Render DPI for PDF/Office (default: 144).")
    p_doc.add_argument("--viewport", default="desktop", help="Viewport for Markdown rendering (default: desktop).")
    p_doc.add_argument("--out", help="Output directory.")
    p_doc.set_defaults(func=cmd_doc)

    return parser


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
