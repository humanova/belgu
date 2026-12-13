"""Make a self-contained offline copy of the public build that opens straight from disk (file://).

Usage (after `build.py --public`):
    uv run python site/build/offline.py [--zip]

Reads site/dist, writes site/offline/belgu-offline-<date>/ (and a .zip next to it with --zip).
- Folder links ("en/f/tb-5/") get an explicit index.html, since file:// shows a directory listing instead.
- Every idx/*.json also ships as idx/*.js; site.js/map.js load those when opened from disk (fetch is blocked on file://).
- Cache-busting ?v= queries are dropped; fonts and CSS masks are inlined as data: URIs (CORS blocks them on file://).
- Turfan Archive (DTA/BBAW) images are never included, same as the deployed site.
Unchanged files are hard-linked, so the copy costs little disk space.
"""
import base64
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DIST = HERE.parent / "dist"
OUT_ROOT = HERE.parent / "offline"
DATE = datetime.date.today().isoformat()
NAME = f"belgu-offline-{DATE}"
OUT = OUT_ROOT / NAME
SKIP = ("img/bbaw/", "img/thumb/bbaw/", "img/og/")      # og: link-preview cards, only used on the web
WEB_ONLY = ("404.html", "sitemap.xml", "robots.txt", "llms.txt")      # only meaningful on the web server

# href="…" / src="…" / action="…" / meta refresh url=… / location.replace("…"
ATTR = re.compile(r'''(\b(?:href|src|action)=")([^"]*)(")|(content="\d+;\s*url=)([^"]*)(")|(location\.replace\(")([^"]*)(")''')
EXTERNAL = re.compile(r"^([a-z][a-z0-9+.-]*:|#|//|/)", re.I)
FOLDER = re.compile(r"^([^?#]*/|\.\.?)([?#].*)?$")
VQUERY = re.compile(r"\?v=[0-9a-zA-Z]+(?=$|#)")
PRELOAD = re.compile(r'<link rel="preload"[^>]*as="font"[^>]*>')
CSSURL = re.compile(r'''url\((["']?)([^)"']+)\1\)''')
MIME = {".svg": "image/svg+xml", ".ttf": "font/ttf", ".woff2": "font/woff2", ".png": "image/png"}

README = f"""Belgü — offline copy ({DATE})

Open index.html in this folder with any web browser. Everything works without an
internet connection: the catalogue, search, the map, sign details and all images.

Links that point to other websites (DOIs, publishers, turkicacademy.org page previews,
the web archive) need a connection.

This is a snapshot of https://belgu.org/ as of {DATE}. When citing, give the
online address of the page and the date.
"""


def fix_url(u):
    if not u or EXTERNAL.match(u):
        return u
    u = VQUERY.sub("", u)
    m = FOLDER.match(u)
    if m:
        u = m.group(1).rstrip("/") + "/index.html" + (m.group(2) or "")
        if u.startswith("/"):  # "./" or "../" collapsed oddly; keep relative
            u = u[1:]
    return u


def fix_html(s):
    def sub(m):
        if m.group(1):
            return m.group(1) + fix_url(m.group(2)) + m.group(3)
        if m.group(4):
            return m.group(4) + fix_url(m.group(5)) + m.group(6)
        return m.group(7) + fix_url(m.group(8)) + m.group(9)
    return PRELOAD.sub("", ATTR.sub(sub, s))


def inline_css(path):
    """Fonts and CSS masks are CORS fetches, which browsers refuse on file://; embed them as data: URIs."""
    def sub(m):
        u = m.group(2)
        if u.startswith(("data:", "http:", "https:", "#")):
            return m.group(0)
        f = (path.parent / VQUERY.sub("", u)).resolve()
        if not f.is_file() or f.suffix not in MIME:
            return m.group(0)
        return f'url("data:{MIME[f.suffix]};base64,{base64.b64encode(f.read_bytes()).decode()}")'
    return CSSURL.sub(sub, path.read_text(encoding="utf-8"))


def main():
    if not (DIST / "index.html").exists():
        sys.exit("site/dist is empty; run build.py --public first")
    if OUT.exists():
        shutil.rmtree(OUT)
    n_html = n_js = n_link = 0
    for dp, dns, fns in os.walk(DIST):
        rel_dir = os.path.relpath(dp, DIST)
        rel_dir = "" if rel_dir == "." else rel_dir + "/"
        if any(rel_dir.startswith(s) for s in SKIP):
            dns[:] = []
            continue
        (OUT / rel_dir).mkdir(parents=True, exist_ok=True)
        for fn in fns:
            if not rel_dir and fn in WEB_ONLY:
                continue
            src, dst = Path(dp) / fn, OUT / rel_dir / fn
            if fn.endswith(".html"):
                html = fix_html(src.read_text(encoding="utf-8"))
                if not rel_dir and fn == "index.html":      # the language chooser goes to a folder: open its index.html
                    html = html.replace('location.replace(l+"/")', 'location.replace(l+"/index.html")')
                dst.write_text(html, encoding="utf-8")
                n_html += 1
                continue
            if fn.endswith(".css"):
                dst.write_text(inline_css(src), encoding="utf-8")
                continue
            os.link(src, dst)
            n_link += 1
            if rel_dir == "idx/" and fn.endswith(".json"):
                data = json.loads(src.read_text(encoding="utf-8"))
                (OUT / rel_dir / (fn[:-5] + ".js")).write_text(
                    f"(window.__J=window.__J||{{}})[{json.dumps(fn)}]=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n",
                    encoding="utf-8")
                n_js += 1
    (OUT / "README.txt").write_text(README, encoding="utf-8")
    print(f"{OUT}: {n_html} pages rewritten, {n_js} data scripts, {n_link} files linked")
    if "--zip" in sys.argv:
        z = OUT_ROOT / f"{NAME}.zip"
        z.unlink(missing_ok=True)
        subprocess.run(["zip", "-q", "-r", "-X", "-n", ".jpg:.jpeg:.png:.webp:.pdf:.ttf:.woff2", z.name, NAME],
                       cwd=OUT_ROOT, check=True)
        print(f"{z}: {z.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
