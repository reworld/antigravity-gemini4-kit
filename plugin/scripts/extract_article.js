async () => {
  // Scroll gently to trigger lazy-loaded images (X Articles, WeChat, blogs)
  const maxScroll = Math.max(document.body.scrollHeight, document.documentElement.scrollHeight);
  for (let y = 0; y <= maxScroll; y += 700) {
    window.scrollTo(0, y);
    await new Promise(r => setTimeout(r, 200));
  }
  window.scrollTo(0, 0);
  await new Promise(r => setTimeout(r, 250));

  const xReadView = document.querySelector('[data-testid="twitterArticleReadView"]');
  const wechat = document.querySelector('#js_content');
  const root = xReadView || wechat || document.querySelector('article') || document.querySelector('main') || document.body;

  const titleEl =
    document.querySelector('[data-testid="twitter-article-title"]') ||
    document.querySelector('#activity-name') ||
    root.querySelector('h1') ||
    document.querySelector('h1');
  const authorEl =
    document.querySelector('#js_name') ||
    document.querySelector('meta[name="author"]') ||
    document.querySelector('[data-testid="User-Name"]');
  const timeEl = document.querySelector('article time') || document.querySelector('time');

  const isUsefulImg = (src, img) => {
    if (!src || src.startsWith('data:')) return false;
    if (/profile_images|emoji|avatar|favicon/i.test(src)) return false;
    const rect = img.getBoundingClientRect();
    if (rect.width > 0 && rect.width < 60 && rect.height > 0 && rect.height < 60) return false;
    return true;
  };

  const blocks = [];
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
  let node;
  while ((node = walker.nextNode())) {
    const tag = node.tagName;
    if (node.closest('pre') && tag !== 'PRE') continue;
    if (node.closest('nav, footer, aside, script, style, noscript')) continue;

    if (tag === 'PRE') {
      const codeEl = node.querySelector('code');
      const lang = codeEl ? (codeEl.className || '') : '';
      const text = node.innerText.replace(/\n+$/, '');
      if (text) blocks.push({ type: 'code', lang, text });
    } else if (tag === 'IMG') {
      const src = node.getAttribute('data-src') || node.currentSrc || node.src || '';
      if (isUsefulImg(src, node)) {
        blocks.push({
          type: 'image',
          src,
          alt: (node.alt || '').trim(),
          w: node.naturalWidth || 0,
          h: node.naturalHeight || 0,
        });
      }
    } else if (/^H[1-6]$/.test(tag)) {
      const text = node.innerText.trim();
      if (text) blocks.push({ type: 'heading', level: Number(tag[1]), text });
    } else if (tag === 'LI') {
      const text = node.innerText.trim();
      if (text) blocks.push({ type: 'li', text });
    } else if (tag === 'BLOCKQUOTE') {
      const text = node.innerText.trim();
      if (text) blocks.push({ type: 'quote', text });
    } else if (tag === 'P' || (tag === 'DIV' && node.getAttribute('data-block') === 'true')) {
      if (node.querySelector('pre, h1, h2, h3, h4, li, blockquote, p')) continue;
      const text = node.innerText.trim();
      if (text) blocks.push({ type: 'paragraph', text });
    }
  }

  let author = '';
  if (authorEl) {
    author = authorEl.tagName === 'META'
      ? (authorEl.getAttribute('content') || '').trim()
      : authorEl.innerText.replace(/\s+/g, ' ').trim();
  }

  return {
    url: location.href,
    documentTitle: document.title,
    articleTitle: titleEl ? titleEl.innerText.trim() : document.title,
    author,
    datetime: timeEl ? (timeEl.getAttribute('datetime') || timeEl.innerText.trim()) : '',
    extractor: xReadView ? 'x-article' : (wechat ? 'wechat' : 'generic'),
    blocksCount: blocks.length,
    blocks,
  };
}
