#!/usr/bin/env python3
"""Wrap raster images in self-contained SVG files (base64 data URI inside).
Used only for this test-site push, because the GitHub connector snapshot
can carry UTF-8 text files only. Replace with plain binaries in production.
"""
import base64, sys
from pathlib import Path
from PIL import Image

BASE = Path(__file__).resolve().parent
JOBS = [("hero.jpg", "hero.svg", "image/jpeg"),
        ("icon.png", "icon.svg", "image/png"),
        ("mark.png", "mark.svg", "image/png"),
        ("favicon.png", "favicon.svg", "image/png")]

def wrap(src: Path, mime: str) -> str:
    im = Image.open(src)
    w, h = im.size
    b64 = base64.b64encode(src.read_bytes()).decode()
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}"><image width="{w}" height="{h}" '
            f'href="data:{mime};base64,{b64}"/></svg>\n')

for src_name, out_name, mime in JOBS:
    src = BASE / "assets" / src_name
    out = BASE / "assets" / out_name
    out.write_text(wrap(src, mime), encoding="utf-8")
    print(out_name, out.stat().st_size)
