---
name: render-preview
description: >-
  当需要把网页、本地 HTML 页面、PDF、Word/PPT/Excel 或 Markdown 渲染成 PNG 截图以便直接看图验收排版、对齐与截断问题时使用。不用于需要多步交互点击的浏览器流程。
---

# 视觉预览自检（render-preview）

使用全局命令 `render-preview` 将待验收产物渲染为 PNG，随后用 `read_file` 打开输出的 PNG 路径直接肉眼核验。

## 常用命令

```bash
# 1. 本地 HTML 或预览 URL（支持 desktop / mobile / tablet / both / WxH）
render-preview html ./demo.html --viewport both --full-page
render-preview html http://127.0.0.1:5173 --viewport desktop --wait-ms 2000

# 2. PDF 指定页码渲染（默认 1-5 页，防刷屏）
render-preview pdf ./report.pdf --pages 1-3 --dpi 144

# 3. Office 文档或 Markdown
render-preview doc ./report.docx --pages 1-5
render-preview doc ./notes.md --viewport desktop
```

## 验收闭环

1. 运行 `render-preview`，读取返回的 JSON `files[].path`。
2. 调用 `read_file` 查看生成的 PNG，重点排查文字截断、元素重叠、边距失衡、对比度与空白异常。
3. 发现问题立即修复并只重渲染受影响页面，确认无误后再交付。
