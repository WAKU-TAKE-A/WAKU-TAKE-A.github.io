# test-site（玄関型ホームページ試作）

WAKU-TAKE-A.github.io の配下で試す、玄関型ホームページの骨組み。
本文や動画は外部プラットフォームに置き、このページは入口（カードとリンク）に徹する。

## 構成

- `index.html` — 生成物（直接編集しない）
- `style.css` — デザイン一式。色・余白は先頭の CSS 変数で一元管理
- `build.py` — 生成スクリプト（Python 標準ライブラリのみ）
- `sources.json` — フィードと手動カード、プラットフォーム一覧の設定
- `feeds_cache.json` — フィード取得のキャッシュ（取得失敗時はこれで表示を維持）
- `assets/` — 画像。リポジトリ上は `*.svg`（写真・イラストを base64 で内包した自己完結 SVG。GitHub への一括送信がテキストしか扱えないための試作用の措置で、本番では通常の jpg/png に戻す）。ローカルには元画像（hero.jpg / icon.png / mark.png / thumb-*.jpg）もあり、`make_svg_wrappers.py` で SVG を作り直せる

## 再生成

```bash
python3 build.py
```

Blogger の RSS を取得して「最新の記事」カードを作り直す。
YouTube のサムネイルは初回に `assets/` へ取り込んで自前化する。

## プラットフォームの足し方

- RSS があるもの: `sources.json` の `feeds` に1件足す
- 手動カード（stand.fm など）: `manual_cards` に title / url / image / note を足す
- 一覧への表示: `platforms` に1件足す

## 注意

- このページは試作用。`noindex` を付けてあり、トップページからリンクしていない。
- パスは相対指定（`./assets/...`）。本番ではフォルダの中身をそのまま新リポジトリのルートへ移せる。
