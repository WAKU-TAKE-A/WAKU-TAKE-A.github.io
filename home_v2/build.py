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
NS = {"content": "http://purl.org/rss/1.0/modules/content/"}

def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "home-v2-build/1.0", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8"))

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
        if m and "feedburner" not in m.group(1): thumb = m.group(1)
        items.append({"title": title, "url": link, "date": dt.strftime("%Y.%m.%d") if dt else "",
                      "sort": dt.timestamp() if dt else 0, "image": thumb})
    items.sort(key=lambda x: x["sort"], reverse=True)
    return items

def esc(s): return html.escape(s or "", quote=True)

def main():
    cfg = json.loads(SOURCES.read_text(encoding="utf-8"))
    site = cfg["site"]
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
                    "updated": (d.get("updated_at") or "")[:10]}
            cache[key] = info
        except Exception as e:
            print(f"WARN: repo fetch failed ({repo}): {e}", file=sys.stderr)
            info = cache.get(key) or {"name": repo, "url": f"https://github.com/WAKU-TAKE-A/{repo}",
                    "desc": p["desc"], "lang": "", "stars": "", "updated": ""}
            used_cache = True
        info["featured"] = bool(p.get("featured"))
        projects.append(info)

    latest = []
    for feed in cfg.get("feeds", []):
        key = feed["url"]
        try:
            items = fetch_feed(key); cache[key] = items
        except Exception as e:
            print(f"WARN: feed fetch failed: {e}", file=sys.stderr)
            items = cache.get(key, []); used_cache = True
        for it in items[: feed.get("latest_count", 3)]:
            it = dict(it); it["platform"] = feed["platform"]; latest.append(it)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")

    def project_html(p):
        cls = "proj proj--big" if p["featured"] else "proj"
        meta = " · ".join(x for x in [esc(p["lang"]), f"★ {p['stars']}" if p["stars"] != "" else "", f"更新 {esc(p['updated'])}" if p["updated"] else ""] if x)
        return f"""<a class="{cls}" href="{esc(p['url'])}" target="_blank" rel="noopener" data-search="{esc((p['name']+' '+p['desc']+' '+p['lang']).lower())}">
        <div class="proj-top"><span class="tag">OSS</span><span class="proj-meta">{meta}</span></div>
        <h3>{esc(p['name'])}</h3><p>{esc(p['desc'])}</p><span class="arrow">GitHubで開く →</span></a>"""

    def wb_html(w):
        return f"""<a class="wb" href="{esc(site['old_site_url'])}" data-search="{esc((w['title']+' '+w['desc']+' '+w['tag']).lower())}">
        <div class="proj-top"><span class="tag tag--alt">{esc(w['tag'])}</span></div>
        <h3>{esc(w['title'])}</h3><p>{esc(w['desc'])}</p><span class="arrow">旧サイトで探す →</span></a>"""

    def card_html(c):
        media = (f'<div class="card-media"><img src="{esc(c["image"])}" alt="" loading="lazy"></div>' if c.get("image")
                 else f'<div class="card-media card-media--fallback"><span>{esc(c["platform"])}</span></div>')
        date = f'<span class="card-date">{esc(c["date"])}</span>' if c.get("date") else ""
        return f"""<a class="card" href="{esc(c['url'])}" target="_blank" rel="noopener">{media}
        <div class="card-body"><div class="card-meta"><span class="tag">{esc(c['platform'])}</span>{date}</div>
        <h3 class="card-title">{esc(c['title'])}</h3><span class="arrow">読む →</span></div></a>"""

    movies = [c for c in cfg.get("manual_cards", []) if c["platform"] == "YouTube"]
    movie_section = ""
    if movies:
        m = movies[0]
        movie_section = f"""
  <section class="section" id="movie">
    <div class="section-head"><span class="label">MOVIE</span><h2>動画</h2></div>
    <div class="movie">
      <a class="movie-media" href="{esc(m['url'])}" target="_blank" rel="noopener"><img src="{esc(m.get('image',''))}" alt="" loading="lazy"><span class="play">▶</span></a>
      <div class="movie-body"><span class="tag">YouTube</span><h3>{esc(m['title'])}</h3><p>{esc(m.get('note',''))}</p>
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
<link rel="stylesheet" href="./style.css">
</head>
<body>
<header class="header">
  <a class="brand" href="#top"><span class="brand-mark">W</span><span>{esc(site['name'])}</span><span class="badge">{esc(site['test_label'])}</span></a>
  <nav><a href="#projects">Projects</a><a href="#workbench">Workbench</a><a href="#writing">Writing</a><a href="#about">About</a></nav>
</header>

<section class="hero" id="top">
  <p class="label">PERSONAL ENTRANCE</p>
  <h1>{esc(site['hero_en'])}</h1>
  <p class="hero-jp">{esc(site['hero_jp'])}</p>
  <p class="lead">{esc(site['hero_lead'])}</p>
  <div class="hero-actions">
    <a class="btn btn--accent" href="#projects">OSSを見る</a>
    <a class="btn" href="{esc(site['old_site_url'])}">Tips（旧サイト）を開く</a>
    <a class="btn" href="{esc(site['blog_url'])}" target="_blank" rel="noopener">ブログ</a>
  </div>
  <div class="search">
    <input id="q" type="search" placeholder="このページ内のカードを検索（例: ImageJ、Python、PowerPoint）" aria-label="カード検索">
    <span class="search-hint">入力すると Projects / Workbench が絞り込まれます</span>
  </div>
</section>

<main>
  <section class="section" id="projects">
    <div class="section-head"><span class="label">PROJECTS</span><h2>OSS — 作ったもの</h2></div>
    <div class="bento">
      {"".join(project_html(p) for p in projects)}
    </div>
  </section>

  <section class="section" id="workbench">
    <div class="section-head"><span class="label">WORKBENCH</span><h2>Tips — 仕事で見返す</h2></div>
    <p class="section-lead">記事の実体は旧サイトにあります。ここは入口だけです。昇格後は旧サイトが <strong>wiki.html</strong> になり、この欄から直リンクします。</p>
    <div class="bento bento--wb">
      {"".join(wb_html(w) for w in cfg.get("workbench", []))}
    </div>
    <p><a class="btn" href="{esc(site['old_site_url'])}">旧サイト全体を開く →</a></p>
  </section>

  <section class="section" id="writing">
    <div class="section-head"><span class="label">WRITING</span><h2>ブログ — 最新の記事</h2></div>
    <div class="cards">{"".join(card_html(c) for c in latest) or "<p>記事を取得できませんでした。</p>"}</div>
    {note}
  </section>
  {movie_section}

  <section class="section" id="about">
    <div class="info">
      <span class="label">ABOUT THIS TRIAL</span>
      <h2>このページは自分のサイトの「玄関化」試作です</h2>
      <p>元のサイトには一切手を入れていません。試作はこのフォルダ（home_v2）の中だけにあります。本体は GitHub / 旧サイト / Blogger に置いたまま、ここはカードとリンクの入口に徹します。</p>
      <p class="note">生成日: {generated} ／ noindex 設定 ／ Projectsの言語・★数・更新日は生成時に GitHub API から取得</p>
    </div>
  </section>
</main>

<footer>
  <span>© 2026 {esc(site['name'])}</span>
  <nav><a href="{esc(site['github_url'])}" target="_blank" rel="noopener">GitHub</a><a href="{esc(site['blog_url'])}" target="_blank" rel="noopener">Blogger</a><a href="{esc(site['old_site_url'])}">旧サイト</a></nav>
</footer>
<script>
const q = document.getElementById('q');
q.addEventListener('input', () => {{
  const v = q.value.trim().toLowerCase();
  document.querySelectorAll('[data-search]').forEach(el => {{
    el.style.display = (!v || el.dataset.search.includes(v)) ? '' : 'none';
  }});
}});
document.addEventListener('keydown', e => {{
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {{ e.preventDefault(); q.focus(); }}
}});
</script>
</body>
</html>
"""
    OUT.write_text(page, encoding="utf-8")
    print(f"wrote {OUT} (projects={len(projects)}, latest={len(latest)}, cache_used={used_cache})")

if __name__ == "__main__":
    main()
