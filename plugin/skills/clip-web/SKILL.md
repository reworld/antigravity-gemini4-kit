---
name: clip-web
description: >-
  当用户要求通过 Chrome 把 X 长文、微信公众号或网页文章连同配图保存为本地离线 Markdown 文件时使用。不用于纯文本检索或不需要登录态的简单问答。
---

# Chrome 图文剪藏（clip-web）

用 2 步完成“Chrome 抽取 -> 本地原图下载 + Markdown 生成”，避免每次重写 DOM 遍历脚本。

## 执行步骤

1. **定位或打开目标页**：用 `chrome-devtools` MCP 的 `list_pages` 检查目标 URL 是否已在 Chrome 打开；未打开则调用 `new_page` 并 `wait_for` 等待正文出现。
2. **用内置脚本抽正文与图片**：调用 `chrome-devtools` 的 `evaluate_script`，直接传入 `sourcePath` 与 `filePath`（不把大段 DOM 文本塞进对话）：
   - `sourcePath`: 将 `~/.gemini/config/plugins/gemini4-workflow/scripts/extract_article.js` 展开为当前用户的绝对路径
   - `filePath`: 写入系统临时目录（macOS/Linux 用 `/tmp/clip-extracted.json`，Windows 用 `%TEMP%\clip-extracted.json` 的展开绝对路径）
3. **下载原图并生成图文 Markdown**：运行全局命令 `clip-save`：
   ```bash
   clip-save --input "<上一步的 clip-extracted.json 路径>" --out-dir "<目标目录>"
   ```
   该脚本会自动将 `pbs.twimg.com` 升级为 `name=orig` 原图分辨率、并发下载、校验图片头并生成带 YAML Frontmatter 和相对路径 `./images/` 的 `.md`。
4. **视觉核对**：对返回 JSON 中 `images[].path` 抽查或逐张 `read_file`，确认图片未损坏且与正文顺序一致。
