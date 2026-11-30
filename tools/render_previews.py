#!/usr/bin/env python3
"""Renders previews from the same scene model that generates watchface.xml.

Writes previews/<face>-{active,ambient}.png, previews/<face>-motion.gif and the
in-app preview drawable for each face. Needs Node + Playwright (Chromium) and Pillow.
Previews approximate the on-watch renderer; they are not pixel-exact.
"""
import base64
import math
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(__file__))
from build_faces import FACES, ROOT, build  # noqa: E402
from wff import state, svg_doc  # noqa: E402
from PIL import Image  # noqa: E402

FONT_DIR = os.path.join(ROOT, "shared", "res", "font")
FONTS = [("Geist Pixel Circle", 400, "geistpixel_circle"), ("Geist", 500, "geist_medium"),
         ("Geist", 600, "geist_semibold"), ("Geist Mono", 500, "geistmono_medium"),
         ("Geist Mono", 400, "geistmono_regular")]


def font_css():
    css = []
    for fam, weight, res in FONTS:
        with open(os.path.join(FONT_DIR, res + ".ttf"), "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        css.append("@font-face{font-family:'%s';font-weight:%d;src:url(data:font/ttf;base64,%s)}" % (fam, weight, b64))
    return "".join(css)


NODE = r"""
const { chromium } = require('playwright');
const jobs = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 450, height: 450 }, deviceScaleFactor: 1 });
  for (const j of jobs) {
    await p.goto('file://' + j.svg);
    await p.evaluate(() => document.fonts.ready);
    await p.screenshot({ path: j.png });
  }
  await b.close();
})();
"""


def lit_ratio(png):
    im = Image.open(png).convert("L")
    w, h = im.size
    px = im.load()
    lit = total = 0
    for y in range(h):
        for x in range(w):
            if (x - w / 2 + 0.5) ** 2 + (y - h / 2 + 0.5) ** 2 <= (w / 2) ** 2:
                total += 1
                if px[x, y] > 12:
                    lit += 1
    return lit / total


def main():
    css = font_css()
    out = os.path.join(ROOT, "previews")
    os.makedirs(out, exist_ok=True)
    tmp = tempfile.mkdtemp()
    jobs, gifs = [], {}
    for key, face in FACES.items():
        nodes = build(key)[0]
        shots = {"active": state(42.3), "ambient": state(42.3, ambient=True)}
        # Motion: 3 s of the live face. Matrix shows the minute rolling over (scan wave + new digits).
        start = 58.6 if key == "matrix" else 41.0
        frames = [state(start + i / 15, accel=(2.5 * math.sin(i / 9), 1.5 * math.cos(i / 11))) for i in range(54)]
        # Then the staggered power-down into always-on (1.2 s) and a short hold.
        t_end = start + 54 / 15
        for j in range(18):
            st = state(t_end + j / 15)
            st["amb_p"] = min(1.0, j / 15)
            frames.append(st)
        for j in range(10):
            frames.append(state(t_end + 18 / 15, ambient=True))
        for name, st in shots.items():
            svg = os.path.join(tmp, "%s-%s.svg" % (key, name))
            open(svg, "w").write(svg_doc(nodes, st, css))
            jobs.append({"svg": svg, "png": os.path.join(out, "%s-%s.png" % (key, name))})
        gifs[key] = []
        for i, st in enumerate(frames):
            svg = os.path.join(tmp, "%s-f%02d.svg" % (key, i))
            open(svg, "w").write(svg_doc(nodes, st, css))
            png = os.path.join(tmp, "%s-f%02d.png" % (key, i))
            jobs.append({"svg": svg, "png": png})
            gifs[key].append(png)
    jf = os.path.join(tmp, "jobs.json")
    json.dump(jobs, open(jf, "w"))
    js = os.path.join(tmp, "shoot.js")
    open(js, "w").write(NODE)
    subprocess.run(["node", js, jf], check=True, cwd=tmp,
                   env=dict(os.environ, NODE_PATH=subprocess.check_output(["npm", "root", "-g"]).decode().strip()))

    for key, frames in gifs.items():
        ims = [Image.open(f).convert("P", palette=Image.ADAPTIVE, colors=64) for f in frames]
        ims[0].save(os.path.join(out, "%s-motion.gif" % key), save_all=True, append_images=ims[1:],
                    duration=67, loop=0, optimize=True)
        # In-app picker preview.
        draw = os.path.join(ROOT, "faces", key, "src", "main", "res", "drawable-nodpi")
        os.makedirs(draw, exist_ok=True)
        Image.open(os.path.join(out, "%s-active.png" % key)).convert("RGB").save(os.path.join(draw, "preview.png"))
        print("%-7s ambient lit %.1f %%   active lit %.1f %%" % (
            key, 100 * lit_ratio(os.path.join(out, "%s-ambient.png" % key)),
            100 * lit_ratio(os.path.join(out, "%s-active.png" % key))))


if __name__ == "__main__":
    main()
