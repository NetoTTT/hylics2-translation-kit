import json
import math
import os
import random
import sys
from collections import deque

import numpy as np
from PIL import Image, ImageDraw

USAGE = 'python compose.py <textures_original folder> <targets.json> [output folder]'

LABELS = {
    "ControlMessages_Default": ["DefaultControls..."],
    "ControlMessages_Jump": ["Ju___Spacebar"],
    "ControlMessages_Menu": ["Me_u>Q"],
    "ControlMessages_Arrows": ["Move", "↓", "Arrows"],
    "ControlMessages_Accept": ["Accept>En_r"],
    "ControlMessages_Customize": ["View&", "_", "_", "Customize", "Controlsvi_", "_", "the__________", "_"],
    "MouseInputNotSupported_Text": ["(MouseInput" + "_" * 15 + "!_)"],
    "Instructions_AirDash": ["Aird_sh", "_", "gr_nts", "_" * 12, "_" * 5, "_"],
    "Instructions_ChargeShot": ["Holdslapbutto_", "tocharg_shot"],
    "Instructions_DoubleJump": ["DoubleJumpres__", "afterabriefd_ay"],
}
X_HEIGHT = set("acemnorsuvwxz")
DESCENDERS = set("gjpqy")
COLORS = {"white": (255, 255, 255), "pink": (247, 140, 140)}
MARKS = {}
for base, mark, chars in [
    ("aeiou", "acute", "áéíóú"), ("aeiou", "grave", "àèìòù"), ("aeiou", "circumflex", "âêîôû"),
    ("aon", "tilde", "ãõñ"), ("aeiouy", "diaeresis", "äëïöüÿ"), ("c", "cedilla", "ç"),
]:
    for b, c in zip(base, chars):
        MARKS[c] = (b, mark)
        MARKS[c.upper()] = (b.upper(), mark)


def components(mask):
    h, w = mask.shape
    lab = np.zeros((h, w), np.int32)
    comps = []
    for y0, x0 in zip(*np.nonzero(mask)):
        if lab[y0, x0]:
            continue
        n = len(comps) + 1
        q = deque([(y0, x0)])
        lab[y0, x0] = n
        pts = []
        while q:
            y, x = q.popleft()
            pts.append((y, x))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < h and 0 <= xx < w and mask[yy, xx] and not lab[yy, xx]:
                        lab[yy, xx] = n
                        q.append((yy, xx))
        ys, xs = zip(*pts)
        comps.append(dict(id=n, x0=min(xs), x1=max(xs), y0=min(ys), y1=max(ys), n=len(pts)))
    return lab, comps


def segment(img):
    lab, comps = components(img[..., 3] > 40)
    comps = sorted((c for c in comps if c["n"] >= 6), key=lambda c: (c["y0"] + c["y1"]) / 2)
    groups = []
    for c in comps:
        cy = (c["y0"] + c["y1"]) / 2
        for g in groups:
            if min(k["y0"] for k in g) - 4 <= cy <= max(k["y1"] for k in g) + 4:
                g.append(c)
                break
        else:
            groups.append([c])
    groups.sort(key=lambda g: min(k["y0"] for k in g))
    lines = []
    for g in groups:
        g.sort(key=lambda c: c["x0"])
        letters = []
        for c in g:
            if letters:
                L = letters[-1]
                overlap = min(L["x1"], c["x1"]) - max(L["x0"], c["x0"])
                if overlap > 0.5 * (min(L["x1"] - L["x0"], c["x1"] - c["x0"]) + 1):
                    L["ids"].append(c["id"])
                    L["x0"], L["y0"] = min(L["x0"], c["x0"]), min(L["y0"], c["y0"])
                    L["x1"], L["y1"] = max(L["x1"], c["x1"]), max(L["y1"], c["y1"])
                    continue
            letters.append(dict(ids=[c["id"]], x0=c["x0"], x1=c["x1"], y0=c["y0"], y1=c["y1"]))
        lines.append(letters)
    return lab, comps, lines


def load_glyphs(src):
    lib = {}
    for name, labels in LABELS.items():
        img = np.array(Image.open(os.path.join(src, name + ".png")).convert("RGBA"))
        lab, comps, lines = segment(img)
        for li, text in enumerate(labels):
            letters = lines[li]
            if len(text) != len(letters):
                raise SystemExit("segmentation mismatch in %s line %d: %d labels, %d glyphs" % (name, li, len(text), len(letters)))
            good = [(c, L) for c, L in zip(text, letters) if c != "_"]
            if not good:
                continue
            ref = [L for c, L in good if c in X_HEIGHT] or [L for c, L in good]
            xh = float(np.median([L["y1"] - L["y0"] + 1 for L in ref]))
            for c, L in good:
                ids = list(L["ids"])
                if c in "ij!":
                    for k in comps:
                        cx = (k["x0"] + k["x1"]) / 2
                        if k["id"] not in ids and k["n"] < 200 and L["x0"] - 6 <= cx <= L["x1"] + 6 and L["y0"] - xh * 1.2 <= k["y1"] <= L["y0"] + 2:
                            ids.append(k["id"])
                m = np.isin(lab, ids)
                ys, xs = np.nonzero(m)
                y0, y1, x0, x1 = ys.min(), ys.max(), xs.min(), xs.max()
                alpha = np.where(m[y0:y1 + 1, x0:x1 + 1], img[y0:y1 + 1, x0:x1 + 1, 3], 0).astype(np.uint8)
                lib.setdefault(c, []).append(dict(alpha=alpha, xh=xh))
    return lib


def stroke_width(lib):
    runs = []
    for glyphs in lib.values():
        for g in glyphs:
            for row in g["alpha"] > 100:
                r = 0
                for v in row:
                    if v:
                        r += 1
                    elif r:
                        runs.append(r / g["xh"])
                        r = 0
    return float(np.median(runs))


def pick(lib, c, rnd):
    if c in lib:
        return rnd.choice(lib[c]), None
    if c in MARKS:
        base, mark = MARKS[c]
        return pick(lib, base, rnd)[0], mark
    for alt in (c.lower(), c.upper()):
        if alt in lib:
            return rnd.choice(lib[alt]), None
    raise SystemExit("no glyph for %r; rephrase or add a sample" % c)


def draw_mark(draw, mark, x0, x1, top, xh, width, color):
    cx, s = (x0 + x1) / 2, xh * 0.35
    y = top - xh * 0.25
    if mark == "acute":
        draw.line([(cx - s * 0.3, y), (cx + s * 0.4, y - s * 0.8)], fill=color, width=width)
    elif mark == "grave":
        draw.line([(cx + s * 0.3, y), (cx - s * 0.4, y - s * 0.8)], fill=color, width=width)
    elif mark == "circumflex":
        draw.line([(cx - s * 0.5, y), (cx, y - s * 0.6), (cx + s * 0.5, y)], fill=color, width=width, joint="curve")
    elif mark == "tilde":
        pts = [(cx - s * 0.7 + t * s * 1.4, y - s * 0.3 - math.sin(t * math.pi * 2) * s * 0.25) for t in np.linspace(0, 1, 12)]
        draw.line(pts, fill=color, width=width, joint="curve")
    elif mark == "diaeresis":
        r = width * 0.8
        for dx in (-s * 0.35, s * 0.35):
            draw.ellipse([cx + dx - r, y - s * 0.4 - r, cx + dx + r, y - s * 0.4 + r], fill=color)
    elif mark == "cedilla":
        yb = top + xh
        pts = [(cx, yb), (cx + s * 0.1, yb + s * 0.4), (cx + s * 0.45, yb + s * 0.6), (cx, yb + s * 1.0), (cx - s * 0.35, yb + s * 0.9)]
        draw.line(pts, fill=color, width=width, joint="curve")


def compose_line(lib, parts, xh, stroke, seed):
    rnd = random.Random(seed)
    layer = Image.new("RGBA", (int(xh * 40), int(xh * 4)), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    baseline = int(xh * 2.2)
    x = xh * 0.3
    width = max(2, int(round(stroke * xh)))
    for text, color_name in parts:
        color = COLORS[color_name]
        for c in text:
            if c == " ":
                x += xh * rnd.uniform(0.55, 0.75)
                continue
            g, mark = pick(lib, c, rnd)
            base = MARKS[c][0] if c in MARKS else c
            k = (xh / g["alpha"].shape[0] if base in X_HEIGHT else xh / g["xh"]) * rnd.uniform(0.94, 1.06)
            a = Image.fromarray(g["alpha"])
            a = a.resize((max(1, int(a.width * k)), max(1, int(a.height * k))), Image.LANCZOS)
            a = a.rotate(rnd.uniform(-3, 3), resample=Image.BICUBIC, expand=True)
            if c.isupper() and c not in lib and c.lower() in lib:
                a = a.resize((int(a.width * 1.3), int(a.height * 1.3)), Image.LANCZOS)
            if base in DESCENDERS:
                y = baseline - xh
            elif base in "()":
                y = baseline - a.height * 0.8
            elif base == ">":
                y = baseline - xh * 0.5 - a.height / 2
            else:
                y = baseline - a.height
            y += rnd.uniform(-0.05, 0.05) * xh
            ink = Image.new("RGBA", a.size, color + (255,))
            ink.putalpha(a)
            layer.alpha_composite(ink, (int(x), int(y)))
            if mark:
                draw_mark(draw, mark, x, x + a.width, y if mark != "cedilla" else baseline - xh, xh, width, color + (255,))
            x += a.width + xh * rnd.uniform(0.08, 0.18)
    return layer.crop(layer.getbbox())


def compose(lib, size, lines, stroke, align):
    W, H = size
    xh = 60
    layers = [compose_line(lib, parts, xh, stroke, 1 + i) for i, parts in enumerate(lines)]
    gap = xh * 0.35
    tw = max(l.width for l in layers)
    th = sum(l.height for l in layers) + gap * (len(layers) - 1)
    k = min((W * (0.6 if align == "corner" else 0.94)) / tw, (H * 0.9) / th)
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    y = (H - th * k) / 2
    for l in layers:
        l2 = l.resize((max(1, int(l.width * k)), max(1, int(l.height * k))), Image.LANCZOS)
        x = (W - l2.width) / 2 if align == "center" else W * 0.03 if align == "corner" else (W - tw * k) / 2
        out.alpha_composite(l2, (int(x), int(y)))
        y += l2.height + gap * k
    return out


def main():
    if len(sys.argv) < 3:
        sys.exit(USAGE)
    src, targets_file = sys.argv[1], sys.argv[2]
    out = sys.argv[3] if len(sys.argv) > 3 else "textures"
    os.makedirs(out, exist_ok=True)
    lib = load_glyphs(src)
    stroke = stroke_width(lib)
    print("glyphs available:", "".join(sorted(lib)))
    targets = json.load(open(targets_file, encoding="utf-8"))
    for name, t in targets.items():
        if name.startswith("_"):
            continue
        size = Image.open(os.path.join(src, name + ".png")).size
        compose(lib, size, t["lines"], stroke, t.get("align", "left")).save(os.path.join(out, name + ".png"))
        print("written", name)


if __name__ == "__main__":
    main()
