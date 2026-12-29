"""Build a single self-contained HTML file from map.html + data.js + compressed img/.
Usage:
  python build.py            -> builds web-ready single file (~0.8 MB, Google Fonts via CDN, WebP portraits)
  python build.py --offline  -> also embeds Google Fonts inline as base64 woff2 for full offline use
Outputs both epistemology-tree.html and index.html (ready for GitHub Pages).
"""
import base64, io, json, os, re, shutil, sys, urllib.request
from PIL import Image, ImageOps

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "epistemology-tree.html")
OUT_INDEX = os.path.join(ROOT, "index.html")
OFFLINE = "--offline" in sys.argv
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
KEEP_SUBSETS = {"georgian", "latin", "latin-ext"}

# Portraits render inside 96x96 CSS circles (192x192 @2x Retina); horkheimer uses CSS scale(2.1).
DEFAULT_MIN_SIDE = 180
CUSTOM_MIN_SIDE = {"horkheimer": 250}
WEBP_QUALITY = 70


def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read()


def b64(b, mime):
    return f"data:{mime};base64," + base64.b64encode(b).decode()


def compress_portrait(path, key):
    im = ImageOps.exif_transpose(Image.open(path))
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        rgba = im.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (245, 238, 226))
        bg.paste(rgba, mask=rgba.split()[3])
        im = bg
    else:
        im = im.convert("RGB")

    target = CUSTOM_MIN_SIDE.get(key, DEFAULT_MIN_SIDE)
    min_side = min(im.size)
    if min_side > target:
        scale = target / min_side
        im = im.resize(
            (round(im.width * scale), round(im.height * scale)),
            Image.Resampling.LANCZOS,
        )

    buf = io.BytesIO()
    im.save(buf, format="WEBP", quality=WEBP_QUALITY, method=6)
    return b64(buf.getvalue(), "image/webp")


html = open(os.path.join(ROOT, "map.html"), encoding="utf-8").read()
data = open(os.path.join(ROOT, "data.js"), encoding="utf-8").read()

# images (optimized WebP data URIs)
imgs = {}
img_dir = os.path.join(ROOT, "img")
for f in sorted(os.listdir(img_dir)):
    if f.endswith(".jpg"):
        key = f[:-4]
        imgs[key] = compress_portrait(os.path.join(img_dir, f), key)

# fonts: keep CDN <link> by default for small web bundle, or inline with --offline
font_css = ""
cache = {}
if OFFLINE:
    m = re.search(r'<link rel="stylesheet" href="(https://fonts\.googleapis\.com/css2[^"]+)">', html)
    css = fetch(m.group(1).replace("&amp;", "&")).decode()
    faces = []
    for subset, block in re.findall(r"/\*\s*([\w-]+)\s*\*/\s*(@font-face\s*\{[^}]+\})", css):
        if subset not in KEEP_SUBSETS:
            continue
        url = re.search(r"url\((https://[^)]+)\)", block).group(1)
        if url not in cache:
            cache[url] = b64(fetch(url), "font/woff2")
        faces.append(block.replace(url, cache[url]))
    font_css = "<style>\n" + "\n".join(faces) + "\n</style>\n"
    html = re.sub(r'<link rel="(?:preconnect|stylesheet)"[^>]*>\n?', "", html)

# assemble
html = html.replace('<meta charset="utf-8">\n', "", 1)
html = html.replace(
    '<script src="data.js"></script>',
    "<script>\n" + data + "\nwindow.IMG=" + json.dumps(imgs, separators=(",", ":")) + ";\n</script>",
)
head = (
    '<!doctype html>\n<html lang="ka">\n<head>\n<meta charset="utf-8">\n'
    '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
)
html = (
    head
    + font_css
    + html.replace('<div id="viewport"', '</head>\n<body>\n<div id="viewport"', 1)
    + "\n</body>\n</html>\n"
)

open(OUT, "w", encoding="utf-8").write(html)
shutil.copyfile(OUT, OUT_INDEX)
size_kb = os.path.getsize(OUT) / 1024
print(f"{OUT} & {OUT_INDEX}: {size_kb:.1f} KB ({size_kb/1024:.2f} MB), {len(imgs)} WebP images, {len(cache)} inline fonts")
