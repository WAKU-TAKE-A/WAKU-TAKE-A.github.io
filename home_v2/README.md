# home_v2 — 自分のサイト玄関化の試作

- 目的: waku-take-a.github.io のトップを「玄関型」に見直す試作。OSSメイン、仕事Tips、たまのブログ。
- 元のサイトには一切手を入れていない。試作はこのフォルダの中だけ。
- 構成: build.py（標準ライブラリのみ）+ sources.json + style.css。生成時に GitHub API（Projects 6件の言語・★数・更新日）と Blogger RSS（最新3件）を取得し、失敗時は feeds_cache.json を使う。
- 試作中: noindex、現トップからリンクなし、相対パスのみ。
- Workbench 6件はカテゴリ入口（ImageJ／Java／Python／R／Windows／Infra）。実体は旧サイト側。

## 昇格手順（まだ実施しない）

1. リポジトリ側で現 index.html を wiki.html に改名する。
2. sources.json の site.old_site_url を ../index.html から ./wiki.html に変えて再生成する。
3. home_v2 の生成物（index.html / style.css）をルートに置く。
4. 新トップの Workbench から wiki.html へリンクされていることを確認する。

## 再生成

```bash
python3 build.py
```
