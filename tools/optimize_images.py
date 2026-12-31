#!/usr/bin/env python3
"""Make every page's images load fast without losing visible quality.

For a new page:
  1. Put full-quality JPG and PNG files in originals/ (or images/; they get moved).
  2. Write plain tags in the page:  <img src="../images/NAME.jpg" alt="...">
  3. Run from the repository folder:  python3 tools/optimize_images.py
     (needs Pillow: pip install pillow)

It converts each picture to WebP in several widths, never larger than the original,
and updates the page so that browsers pick the right width, load the top image first,
load the others on scroll, and reserve space for each one. SVG drawings stay as they are.
To replace a picture, put the new file in originals/ under the same name and run this again.
Each copy's name includes a code made from its original, so visitors never see an old version.
"""
import glob, hashlib, io, os, re, shutil
from PIL import Image

WIDTHS = (640, 1100, 1400)      # smaller copies; the largest is the original width, up to MAX
MAX = 1960                # twice the 980 px content width, for high-resolution screens
QUALITY = 90
# Display sizes, set about 15% high: browsers round down when choosing a copy, which looks soft.
PHONE = "(max-width:860px) 115vw, "
SIZES = {"hero": "(max-width:860px) 175vw, 1250px", "wide": PHONE + "1150px",
         "three": PHONE + "365px", "two": PHONE + "560px"}


def convert(name, path):
    """Write the WebP copies and return [(width, file)], width, height."""
    code = hashlib.sha1(open(path, "rb").read()).hexdigest()[:6]
    im = Image.open(path)
    alpha = im.convert("RGBA").getextrema()[3][0] < 255
    im = im.convert("RGBA" if alpha else "RGB")
    w, h = im.size
    top = min(w, MAX)
    out = []
    for size in [x for x in WIDTHS if x < top * 0.9] + [top]:
        file = f"images/{name}.{code}-{size}.webp"
        if not os.path.exists(file):
            r = im if size == w else im.resize((size, round(h * size / w)), Image.LANCZOS)
            lossy, exact = io.BytesIO(), io.BytesIO()
            r.save(lossy, "WEBP", quality=QUALITY, method=6)
            r.save(exact, "WEBP", lossless=True, method=6)
            best = exact if exact.tell() <= lossy.tell() * 1.15 else lossy
            open(file, "wb").write(best.getvalue())
        out.append((size, file))
    return out, w, h


def svg_size(path):
    box = re.search(r'viewBox="([^"]+)"', open(path).read())
    return [round(float(x)) for x in box.group(1).split()[2:]] if box else None


def main():
    for path in glob.glob("images/*.jpg") + glob.glob("images/*.jpeg") + glob.glob("images/*.png"):
        shutil.move(path, os.path.join("originals", os.path.basename(path)))
    made = {}
    for path in sorted(glob.glob("originals/*")):
        name = os.path.splitext(os.path.basename(path))[0]
        made[name] = convert(name, path)

    for page in glob.glob("*/index.html"):
        html = open(page).read()
        first = [True]

        def fix(m):
            tag, before = m.group(0), html[:m.start()]
            top, first[0] = first[0], False
            tag = re.sub(r' (srcset|sizes|width|height|loading|decoding|fetchpriority)="[^"]*"', "", tag)
            src = re.search(r'src="\.\./images/([^"?]+)[^"]*"', tag)
            name, ext = os.path.splitext(src.group(1))
            if ext == ".svg":
                size, new = svg_size("images/" + src.group(1)), src.group(0)
            else:
                files, w, h = made[name.split(".")[0]]
                size = (w, h)
                box = re.findall(r'<(?:div|section)[^>]*class="(two|three|hero)\b', before)
                kind = "hero" if top else "wide" if 'class="wide"' in tag else box[-1] if box else "two"
                pick = next((f for s, f in files if s >= 1100), files[-1][1])
                new = f'src="../{pick}"'
                if len(files) > 1:
                    new += ' srcset="' + ", ".join(f"../{f} {s}w" for s, f in files) + f'" sizes="{SIZES[kind]}"'
            if size:
                new += f' width="{size[0]}" height="{size[1]}"'
            new += ' fetchpriority="high"' if top else ' loading="lazy" decoding="async"'
            return tag.replace(src.group(0), new)

        new = re.sub(r"<img\b[^>]*>", fix, html)
        if new != html:
            open(page, "w").write(new)
            print("updated", page)

    # remove copies of pictures that were replaced or deleted
    keep = {f for files, _, _ in made.values() for _, f in files}
    for old in set(glob.glob("images/*.webp")) - keep:
        os.remove(old)


if __name__ == "__main__":
    main()
