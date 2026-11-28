#!/usr/bin/env python3
"""Gateway-type homepage generator (test-site).

Reads sources.json, fetches RSS feeds at build time, and renders index.html.
Design rule: the gateway holds only card metadata (title / date / image / link /
platform tag). Content itself lives on each platform.
If a feed cannot be fetched, the last successful result in feeds_cache.json
is used so the page never breaks.
"""
import html
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
SOURCES = BASE / "sources.json"
CACHE = BASE / "feeds_cache.json"
OUT = BASE / "index.html"

NS = {"content": "http://purl.org/rss/1.0/modules/content/"}


def fetch_feed(url: str) -> list[dict]:
    req = urllib.request.Request(url, headers={"User-Agent": "gateway-build/1.0"})
    with urllib.request.urlopen(req, timeout=25) as r:
        data = r.read()
    root = ET.fromstring(data)
    items = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub = (item.findtext("pubDate") or "").strip()
        body = item.findtext("content:encoded", namespaces=NS) or item.findtext("description") or ""
        if not title or not link:
            continue
        try:
            dt = parsedate_to_datetime(pub)
        except Exception:
            dt = None
        thumb = None
        m = re.search(r'<img[^>]+src="(https?://[^"]+)"', body)
        if m and "feedburner" not in m.group(1):
            thumb = m.group(1)
        items.append({
            "title": title,
            "url": link,
            "date": dt.strftime("%Y.%m.%d") if dt else "",
            "sort": dt.timestamp() if dt else 0,
            "image": thumb,
        })
    items.sort(key=lambda x: x["sort"], reverse=True)
    return items


def localize_image(url: str) -> str:
    """Download a remote card image (e.g. a YouTube thumbnail) into assets/
    so the page is self-contained. Falls back to the remote URL on failure."""
    m = re.search(r"i\.ytimg\.com/vi/([\w-]{6,})/", url)
    if not m:
        return url
    dest = BASE / "assets" / f"thumb-{m.group(1)}.jpg"
    if not dest.exists():
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "gateway-build/1.0"})
            with urllib.request.urlopen(req, timeout=25) as r:
                dest.write_bytes(r.read())
        except Exception as e:
            print(f"WARN: thumbnail download failed ({url}): {e}", file=sys.stderr)
            return url
    # Wrap in a self-contained SVG (see make_svg_wrappers.py for why).
    svg = BASE / "assets" / f"thumb-{m.group(1)}.svg"
    if not svg.exists():
        import base64
        from PIL import Image
        im = Image.open(dest)
        w, h = im.size
        b64 = base64.b64encode(dest.read_bytes()).decode()
        svg.write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}"><image width="{w}" height="{h}" '
            f'href="data:image/jpeg;base64,{b64}"/></svg>\n', encoding="utf-8")
    return f"./assets/{svg.name}"


def load_cards(cfg: dict) -> tuple[list[dict], list[dict], str]:
    """Returns (latest_cards, manual_cards, generated_note)."""
    cache = {}
    if CACHE.exists():
        try:
            cache = json.loads(CACHE.read_text(encoding="utf-8"))
        except Exception:
            cache = {}
    latest: list[dict] = []
    used_cache = False
    for feed in cfg.get("feeds", []):
        key = feed["url"]
        try:
            items = fetch_feed(key)
            for it in items:
                it["platform"] = feed["platform"]
            cache[key] = items
            latest.extend(items[: feed.get("latest_count", 3)])
        except Exception as e:
            print(f"WARN: feed fetch failed ({key}): {e}", file=sys.stderr)
            if key in cache:
                items = cache[key]
                for it in items:
                    it["platform"] = feed["platform"]
                latest.extend(items[: feed.get("latest_count", 3)])
                used_cache = True
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    manual = cfg.get("manual_cards", [])
    for c in manual:
        if c.get("image"):
            c["image"] = localize_image(c["image"])
    note = "フィードはキャッシュから表示しています" if used_cache else ""
    return latest, manual, note


def esc(s: str) -> str:
    return html.escape(s or "", quote=True)


def card_html(c: dict) -> str:
    if c.get("image"):
        media = f'<div class="card-media"><img src="{esc(c["image"])}" alt="" loading="lazy"></div>'
    else:
        media = f'<div class="card-media card-media--fallback"><span>{esc(c["platform"])}</span></div>'
    date = f'<span class="card-date">{esc(c["date"])}</span>' if c.get("date") else ""
    return f"""<a class="card" href="{esc(c['url'])}" target="_blank" rel="noopener">
      {media}
      <div class="card-body">
        <div class="card-meta"><span class="tag">{esc(c['platform'])}</span>{date}</div>
        <h3 class="card-title">{esc(c['title'])}</h3>
        <span class="card-arrow">読む →</span>
      </div>
    </a>"""


def movie_html(c: dict) -> str:
    return f"""<div class="movie-card">
      <a class="movie-media" href="{esc(c['url'])}" target="_blank" rel="noopener">
        <img src="{esc(c.get('image',''))}" alt="" loading="lazy">
        <span class="movie-play">▶</span>
      </a>
      <div class="movie-body">
        <div class="card-meta"><span class="tag tag--dark">{esc(c['platform'])}</span></div>
        <h3>{esc(c['title'])}</h3>
        <p>{esc(c.get('note',''))}</p>
        <a class="btn btn--light" href="{esc(c['url'])}" target="_blank" rel="noopener">YouTubeで見る</a>
      </div>
    </div>"""


def platform_html(p: dict) -> str:
    inner = f"""<div class="card-meta"><span class="tag">{esc(p['name'])}</span><span class="card-date">{esc(p['status'])}</span></div>
      <p>{esc(p['desc'])}</p>"""
    if p.get("url"):
        return f'<a class="platform-card" href="{esc(p["url"])}" target="_blank" rel="noopener">{inner}<span class="card-arrow">開く →</span></a>'
    return f'<div class="platform-card platform-card--soon">{inner}<span class="card-arrow card-arrow--muted">準備中</span></div>'


def main() -> None:
    cfg = json.loads(SOURCES.read_text(encoding="utf-8"))
    site = cfg["site"]
    latest, manual, note = load_cards(cfg)
    movies = [c for c in manual if c["platform"] == "YouTube"]
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    latest_html = "\n      ".join(card_html(c) for c in latest) or "<p>記事を取得できませんでした。</p>"
    movie_section = ""
    if movies:
        movie_section = f"""
  <section class="section">
    <div class="section-head"><span class="section-label">MOVIE</span><h2>動画</h2></div>
    {movie_html(movies[0])}
  </section>"""
    platforms_html = "\n      ".join(platform_html(p) for p in cfg.get("platforms", []))
    cache_note = f'<p class="cache-note">{esc(note)}</p>' if note else ""

    page = f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>{esc(site['name'])}｜{esc(site['hero_jp'])}</title>
<meta name="description" content="{esc(site['hero_lead'])}">
<link rel="icon" href="./assets/favicon.svg">
<link rel="stylesheet" href="./style.css">
</head>
<body>
<header class="site-header">
  <a class="brand" href="#top"><img src="./assets/mark.svg" alt=""><span>{esc(site['name'])}</span><span class="test-badge">{esc(site['test_label'])}</span></a>
  <nav class="site-nav">
    <a href="#about">About</a><a href="#latest">Latest</a><a href="#platforms">Platforms</a><a href="#about-test">この試作について</a>
  </nav>
</header>

<section class="hero" id="top">
  <div class="hero-inner">
    <p class="hero-label">GATEWAY</p>
    <h1 class="hero-en">{esc(site['hero_en'])}</h1>
    <p class="hero-jp">{esc(site['hero_jp'])}</p>
    <p class="hero-lead">{esc(site['hero_lead'])}</p>
    <div class="hero-actions">
      <a class="btn btn--accent" href="https://waku-take-a.blogspot.com/" target="_blank" rel="noopener">ブログを読む</a>
      <a class="btn btn--ghost" href="{esc(site['github_url'])}" target="_blank" rel="noopener">GitHub</a>
    </div>
  </div>
</section>

<main>
  <section class="section" id="about">
    <div class="section-head"><span class="section-label">ABOUT</span><h2>この入口について</h2></div>
    <div class="about-grid">
      <div class="about-text">
        <p>GitHub アカウント <strong>WAKU-TAKE-A</strong> の活動への入口です。ImageJ プラグイン（IJToolsUsingOpenCV など）の開発を中心に、試したことや調べたことをブログと動画に残しています。</p>
        <p>コンテンツの置き場所は各プラットフォームで、このページはその「玄関」です。新しい記事や動画は、カードの形でここに並びます。</p>
      </div>
      <figure class="about-fig"><img src="./assets/icon.svg" alt="アイコンイラスト"></figure>
    </div>
  </section>

  <section class="section" id="latest">
    <div class="section-head"><span class="section-label">LATEST</span><h2>最新の記事</h2></div>
    <div class="card-grid">
      {latest_html}
    </div>
    {cache_note}
  </section>
  {movie_section}

  <section class="section" id="platforms">
    <div class="section-head"><span class="section-label">PLATFORMS</span><h2>置き場所の一覧</h2></div>
    <div class="platform-grid">
      {platforms_html}
    </div>
  </section>

  <section class="section" id="about-test">
    <div class="info-card">
      <span class="section-label section-label--light">ABOUT THIS TEST</span>
      <h2>このページは「玄関型ホームページ」の試作です</h2>
      <p>本文や動画は外部プラットフォームに置き、このページは入口に徹する形を試しています。最新の記事カードは、生成時にブログのフィードから自動で作られます。note と stand.fm は、準備ができたらカードの枠に差し込むだけです。</p>
      <p class="info-meta">生成日: {generated} ／ このページは検索エンジンに載せない設定（noindex）です。</p>
    </div>
  </section>
</main>

<section class="closing">
  <div class="hero-inner">
    <p class="hero-jp">新しい記事は、ブログで。</p>
    <a class="btn btn--accent" href="https://waku-take-a.blogspot.com/" target="_blank" rel="noopener">ブログを読む</a>
  </div>
</section>

<footer class="site-footer">
  <div class="footer-inner">
    <span>© 2026 {esc(site['name'])}</span>
    <nav><a href="#about">About</a><a href="#latest">Latest</a><a href="#platforms">Platforms</a></nav>
  </div>
</footer>
</body>
</html>
"""
    OUT.write_text(page, encoding="utf-8")
    print(f"wrote {OUT} (latest={len(latest)}, movies={len(movies)})")


if __name__ == "__main__":
    main()
