#!/usr/bin/env python3
"""Personal entrance (home_v2 trial) generator.

Reads sources.json, fetches GitHub repo data + Blogger RSS at build time,
renders index.html inside this folder only. The existing site is never touched.
On fetch failure the last good data in feeds_cache.json is used.
Promotion plan (not done by this script): move generated files to the repo
root and change site.old_site_url in sources.json to ./wiki.html .
"""
import html, json, re, sys, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
SOURCES, CACHE, OUT = BASE / "sources.json", BASE / "feeds_cache.json", BASE / "index.html"
NS = {"content": "http://purl.org/rss/1.0/modules/content/", "media": "http://search.yahoo.com/mrss/"}

def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "home-v2-build/1.0", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8"))

def image_size(url):
    """(width, height) of a remote image from its header bytes, or None."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            data = r.read(65536)
    except Exception:
        return None
    try:
        if data[:6] in (b"GIF87a", b"GIF89a"):
            return (int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little"))
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            return (int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big"))
        if data[:2] == b"\xff\xd8":  # JPEG: scan for SOF0/SOF2
            i = 2
            while i + 9 < len(data):
                if data[i] != 0xFF:
                    i += 1; continue
                marker = data[i + 1]
                if marker in (0xC0, 0xC1, 0xC2):
                    h = int.from_bytes(data[i + 5:i + 7], "big")
                    w = int.from_bytes(data[i + 7:i + 9], "big")
                    return (w, h)
                seg = int.from_bytes(data[i + 2:i + 4], "big")
                if seg < 2: break
                i += 2 + seg
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP" and data[12:16] == b"VP8X":
            return (int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1)
    except Exception:
        return None
    return None

def fetch_feed(url):
    req = urllib.request.Request(url, headers={"User-Agent": "home-v2-build/1.0"})
    with urllib.request.urlopen(req, timeout=25) as r:
        data = r.read()
    root = ET.fromstring(data); items = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub = (item.findtext("pubDate") or "").strip()
        body = item.findtext("content:encoded", namespaces=NS) or item.findtext("description") or ""
        if not title or not link: continue
        try: dt = parsedate_to_datetime(pub)
        except Exception: dt = None
        thumb = None
        m = re.search(r'<img[^>]+src="(https?://[^"]+)"', body)
        if m and "feedburner" not in m.group(1):
            cand = m.group(1)
            wh = image_size(cand)
            # First body image stays the rule, but tiny or banner-shaped
            # images (e.g. 88x31 link banners) are rejected: the card
            # would upscale them ~4x into a blurry crop.
            if wh and wh[0] >= 400 and 1.2 <= wh[0] / max(1, wh[1]) <= 2.5:
                thumb = cand
        if not thumb:
            mt = item.find("media:thumbnail", NS)
            if mt is not None and mt.get("url"):
                # Blogger gives a 72px thumbnail; the same URL serves larger sizes.
                thumb = mt.get("url").replace("/s72-c/", "/s800/")
        iw = ih = 0
        if thumb:
            wh = image_size(thumb)
            if wh: iw, ih = wh
        items.append({"title": title, "url": link, "date": dt.strftime("%Y.%m.%d") if dt else "",
                      "sort": dt.timestamp() if dt else 0, "image": thumb, "iw": iw, "ih": ih})
    items.sort(key=lambda x: x["sort"], reverse=True)
    return items

def fetch_popular(home_url):
    req = urllib.request.Request(home_url, headers={"User-Agent": "home-v2-build/1.0"})
    with urllib.request.urlopen(req, timeout=25) as r:
        h = r.read().decode("utf-8", errors="replace")
    idx = h.find("PopularPosts1")
    if idx < 0: idx = h.find("widget PopularPosts")
    if idx < 0: return []
    seg = h[idx:idx + 15000]
    out = []
    for href, txt in re.findall(r"href=['\"](https://[^'\"]+/20\d\d/[^'\"]+)['\"][^>]*>([^<]{2,120})</a>", seg):
        t = html.unescape(txt).strip()
        if t and href not in [o["url"] for o in out]:
            out.append({"title": t, "url": href})
    return out

def esc(s): return html.escape(s or "", quote=True)

def main():
    cfg = json.loads(SOURCES.read_text(encoding="utf-8"))
    site = cfg["site"]
    # Support files (style, caution page, images) live in common/ so that
    # only index.html needs to sit next to the old site's pages.
    if site.get("blog_fallback_image") and not site["blog_fallback_image"].startswith(("http", "common/")):
        site["blog_fallback_image"] = "common/" + site["blog_fallback_image"]
    cache = {}
    if CACHE.exists():
        try: cache = json.loads(CACHE.read_text(encoding="utf-8"))
        except Exception: cache = {}
    used_cache = False

    projects = []
    for p in cfg.get("projects", []):
        repo = p["repo"]; key = f"repo:{repo}"
        try:
            d = get_json(f"https://api.github.com/repos/WAKU-TAKE-A/{repo}")
            info = {"name": d["name"], "url": d["html_url"], "desc": d.get("description") or p["desc"],
                    "lang": d.get("language") or "", "stars": d.get("stargazers_count", 0),
                    "updated": (d.get("pushed_at") or d.get("updated_at") or "")[:10]}
            cache[key] = info
        except Exception as e:
            print(f"WARN: repo fetch failed ({repo}): {e}", file=sys.stderr)
            info = cache.get(key) or {"name": repo, "url": f"https://github.com/WAKU-TAKE-A/{repo}",
                    "desc": p["desc"], "lang": "", "stars": "", "updated": ""}
            used_cache = True
        info["featured"] = bool(p.get("featured"))
        info["icon"] = p.get("icon", "")
        info["bg"] = ("common/" + p["bg"]) if p.get("bg") else ""
        projects.append(info)

    latest = []
    popular = []
    for feed in cfg.get("feeds", []):
        key = feed["url"]
        try:
            items = fetch_feed(key); cache[key] = items
        except Exception as e:
            print(f"WARN: feed fetch failed: {e}", file=sys.stderr)
            items = cache.get(key, []); used_cache = True
        def enrich(it):
            it = dict(it); it["platform"] = feed["platform"]
            override = (site.get("blog_image_overrides") or {}).get(it["url"])
            if override: it["image"] = override
            return it
        for it in items[: feed.get("latest_count", 3)]:
            latest.append(enrich(it))
        if feed.get("home"):
            pkey = "popular:" + feed["home"]
            try:
                praw = fetch_popular(feed["home"]); cache[pkey] = praw
            except Exception as e:
                print(f"WARN: popular fetch failed: {e}", file=sys.stderr)
                praw = cache.get(pkey, []); used_cache = True
            by_url = {it["url"]: it for it in items}
            for pr in praw[:3]:
                base = by_url.get(pr["url"]) or {"title": pr["title"], "url": pr["url"], "date": "", "image": None, "sort": 0}
                popular.append(enrich(base))
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")

    def project_html(p):
        cls = "proj proj--big" if p["featured"] else "proj"
        meta = " · ".join(x for x in [esc(p["lang"]), f"★ {p['stars']}" if p["stars"] != "" else "", f"更新 {esc(p['updated'])}" if p["updated"] else ""] if x)
        bg = f'<div class="proj-bg" style="background-image:url(\'./{esc(p["bg"])}\')"></div>' if p.get("bg") else ""
        return f"""<a class="{cls}" href="{esc(p['url'])}" target="_blank" rel="noopener" data-search="{esc((p['name']+' '+p['desc']+' '+p['lang']).lower())}">
        {bg}<div class="proj-body"><div class="proj-top"><span class="proj-meta">{meta}</span></div>
        <h3>{esc(p['name'])}</h3><p>{esc(p['desc'])}</p></div></a>"""

    def wb_html(w):
        banner = ""
        if w.get("banner"):
            import base64 as _b64, os as _os
            _stem = _os.path.splitext(w["banner"])[0]
            _jpg = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "common", "assets", "banners", _stem + ".jpg")
            if _os.path.exists(_jpg):
                _src = "data:image/jpeg;base64," + _b64.b64encode(open(_jpg, "rb").read()).decode()
            else:
                _src = site.get('old_root', '../') + w["banner"]
            banner = f'<div class="wb-banner"><img src="{_src}" alt=""></div>'
        href = esc(site.get('old_root', '../') + w['page']) if w.get('page') else esc(site['old_site_url'])
        return f"""<a class="wb" href="{href}" data-search="{esc((w['title']+' '+w['desc']+' '+w['tag']).lower())}">
        {banner}<div class="wb-body">
        <h3>{esc(w['title'])}</h3><p>{esc(w['desc'])}</p></div></a>"""

    def card_html(c):
        img = c.get("image") or site.get("blog_fallback_image", "")
        # Large images fill the 16:9 frame (cover). Small ones are shown
        # at natural size (scale-down) instead of being upscaled blurry.
        small = bool(c.get("iw") and (c["iw"] < 400 or c.get("ih", 0) < 225))
        cls = "card-media card-media--small" if small else "card-media"
        media = f'<div class="{cls}"><img src="{esc(img)}" alt="" loading="lazy"></div>' if img else ""
        date = f'<span class="card-date">{esc(c["date"])}</span>' if c.get("date") else ""
        return f"""<a class="card" href="{esc(c['url'])}" target="_blank" rel="noopener">{media}
        <div class="card-body"><div class="card-meta">{date}</div>
        <h3 class="card-title">{esc(c['title'])}</h3></div></a>"""

    movies = [c for c in cfg.get("manual_cards", []) if c["platform"] == "YouTube"]
    movie_section = ""
    if movies:
        m = movies[0]
        movie_section = f"""
  <section class="section" id="movie">
    <div class="section-head"><h2>動画</h2></div>
    <div class="movie">
      <a class="movie-media" href="{esc(m['url'])}" target="_blank" rel="noopener"><img src="{esc(m.get('image',''))}" alt="" loading="lazy"><span class="play">▶</span></a>
      <div class="movie-body"><h3>{esc(m['title'])}</h3><p>{esc(m.get('note',''))}</p>
      <a class="btn" href="{esc(m['url'])}" target="_blank" rel="noopener">YouTubeで見る</a></div>
    </div>
  </section>"""

    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    note = '<p class="note">一部のカードはキャッシュから表示しています</p>' if used_cache else ""
    page = f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>{esc(site['name'])}｜{esc(site['hero_jp'])}</title>
<meta name="description" content="{esc(site['hero_lead'])}">
<link rel="stylesheet" href="./common/style.css">
</head>
<body>
<header class="header">
  <a class="brand" href="#top"><span class="brand-mark">W</span><span>{esc(site['name'])}</span><span class="badge">{esc(site['test_label'])}</span></a>
  <nav><a href="#articles">OSSのTIPS</a><a href="#writing">ブログ</a><a href="#software">作成したソフト</a><a href="https://x.com/WAKU_TAKE_A">X</a><a href="./common/caution.html">注意点</a></nav>
</header>

<section class="hero" id="top">
  <h1>{esc(site['hero_en'])}</h1>
  {('<p class="hero-jp">' + esc(site['hero_jp']) + '</p>') if site['hero_jp'] else ''}
  <p class="lead">{esc(site['hero_lead'])}</p>
  <div class="hero-actions">
    <a class="btn btn--accent" href="#articles">OSSのTIPS</a>
    <a class="btn btn--accent" href="#writing">ブログ</a>
    <a class="btn btn--accent" href="#software">作成したソフト</a>
    <a class="btn btn--accent" href="https://x.com/WAKU_TAKE_A" target="_blank" rel="noopener">X</a>
    <a class="btn btn--accent" href="./common/caution.html">注意点</a>
  </div>
</section>

<main>
  <section class="section" id="articles">
    <div class="section-head"><h2>OSSのTIPS</h2></div>
    <div class="bento bento--wb">
      {"".join(wb_html(w) for w in cfg.get("workbench", []))}
    </div>
    <p class="more"><a href="{esc(site['old_site_url'])}">旧サイトで記事をすべて見る →</a></p>
  </section>

  <section class="section" id="writing">
    <div class="section-head"><h2>ブログ</h2></div>
    <p class="label sub-label">最新の記事</p>
    <div class="cards">{"".join(card_html(c) for c in latest) or "<p>記事を取得できませんでした。</p>"}</div>
    <p class="label sub-label">人気の記事</p>
    <div class="cards">{"".join(card_html(c) for c in popular) or "<p>記事を取得できませんでした。</p>"}</div>
    {note}
    <p class="more"><a href="{esc(site['blog_url'])}" target="_blank" rel="noopener">Bloggerでブログをすべて見る →</a></p>
  </section>

  <section class="section" id="software">
    <div class="section-head"><h2>作成したソフト</h2></div>
    <div class="bento">
      {"".join(project_html(p) for p in projects)}
    </div>
    <p class="more"><a href="{esc(site['github_url'])}" target="_blank" rel="noopener">GitHubでリポジトリをすべて見る →</a></p>
  </section>
  {movie_section}

  <section class="section" id="origin">
    <div class="info origin">
      
      <h2>{esc(site.get('origin_title',''))}</h2>
      {"".join(f"<p>{esc(t)}</p>" for t in site.get('origin_paras', []))}
    </div>
  </section>

</main>

<footer>
  <span>© 2026 {esc(site['name'])}</span>
</footer>
</body>
</html>
"""
    OUT.write_text(page, encoding="utf-8")
    print(f"wrote {OUT} (projects={len(projects)}, latest={len(latest)}, cache_used={used_cache})")

if __name__ == "__main__":
    main()
