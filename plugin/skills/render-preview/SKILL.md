---
name: render-preview
description: >-
  Use when rendering web pages, local HTML, PDFs, Office docs (docx/pptx/xlsx), or Markdown into PNGs for direct visual inspection of layout or clipping. Not for interactive browser flows.
---

# Visual Preview Inspection (`render-preview`)

Use the global `render-preview` CLI to render deliverables into PNG screenshots, then open the generated PNGs with `read_file` for direct visual verification.

## Common Commands

```bash
# 1. Local HTML or live URL (supports desktop / mobile / tablet / both / WxH)
render-preview html ./demo.html --viewport both --full-page
render-preview html http://127.0.0.1:5173 --viewport desktop --wait-ms 2000

# 2. Selected PDF pages (defaults to 1-5 to avoid flooding context)
render-preview pdf ./report.pdf --pages 1-3 --dpi 144

# 3. Office documents or Markdown
render-preview doc ./report.docx --pages 1-5
render-preview doc ./notes.md --viewport desktop
```

## Verification Loop

1. Run `render-preview` and read `files[].path` from its compact JSON output.
2. Inspect each PNG via `read_file` for clipped text, overlapping elements, unbalanced margins, contrast issues, or broken spacing.
3. Fix any defects and re-render only the affected views before delivering.
