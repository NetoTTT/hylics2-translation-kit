import collections
import os
import re
import struct
import sys

import openpyxl
import UnityPy
from openpyxl.styles import Font, PatternFill

USAGE = 'python extract.py "<game folder>" [output folder]'

ASSET_RE = re.compile(r"(level\d+|sharedassets\d+\.assets|resources\.assets)")
CDATA_RE = re.compile(rb"<(\w+)><!\[CDATA\[(.*?)\]\]></\1>", re.S)
WORD_RE = re.compile(r"[A-Za-z]+")
HANDWRITTEN_RE = re.compile(r"(ControlMessages_|Instructions_|MouseInputNotSupported)")

REWIRED_UI = {
    "Done", "Restore Defaults", "Calibrate", "Assign Controller", "Assigned Controllers:", "Actions",
    "Keyboard", "Controller", "Mouse", "Vertical Joystick Axis", "Horizontal Joystick Axis", "Jump",
    "Accept", "Cancel", "Dodge", "Run", "Slap", "Up Arrow", "Down Arrow", "Left Arrow", "Right Arrow",
    "Space", "Return", "D-Pad Up", "D-Pad Down", "D-Pad Left", "D-Pad Right", "Right Shoulder",
    "Left Shoulder", "Right Trigger", "Left Trigger", "Left Stick X", "Left Stick Y", "Right Stick X",
    "Right Stick Y", "Left Stick Button", "Right Stick Button", "Back", "Remove", "Replace", "Add",
    "Swap", "Yes", "No", "Left Mouse Button", "Right Mouse Button", "Mouse Wheel",
}
MANUAL = ["NEW", "LOAD", "INPUT", "EXIT", "Loading"]
ORK_TEXT_FIELDS = {"0", "name", "description", "value"}


def scene_strings(raw):
    i, n = 0, len(raw)
    while i + 4 < n:
        size = struct.unpack_from("<I", raw, i)[0]
        if 3 <= size < 4000 and i + 4 + size <= n:
            try:
                s = raw[i + 4:i + 4 + size].decode("utf-8")
            except UnicodeDecodeError:
                i += 1
                continue
            if " " in s and len(WORD_RE.findall(s)) >= 2 and all(c.isprintable() or c in "\n\r\t" for c in s) \
                    and "CDATA" not in s and not s.startswith("<"):
                yield s
                i += 4 + ((size + 3) & ~3)
                continue
        i += 1


def classify(source, field, text, asset):
    t = text.strip()
    if t in REWIRED_UI:
        return "yes", "controls screen"
    if source == "scene" and asset == "sharedassets0.assets":
        if re.search(r"(\{0\}|[Pp]ress a|[Pp]ress any|restore the default)", t) and not t.startswith("UnityEngine"):
            return "review", "controls screen message"
        return "no", "Rewired/Unity internal"
    if source == "ork" and field == "comment":
        return "no", "developer comment"
    if source == "ork" and field not in ORK_TEXT_FIELDS:
        return "no", "ORK internal (%s)" % field
    if source == "ork" and field == "value" and not re.search(r"[a-z]{2,} [a-z]{2,}", t):
        return "no", "ORK internal (value)"
    if re.fullmatch(r"(\s*(%\w*|#[\w.]+#|[()+\-:/]))+\s*", t):
        return "no", "placeholder only"
    if not re.search(r"[A-Za-z]", t):
        return "no", "no letters"
    if " " not in t and re.fullmatch(r"[A-Za-z0-9_\-./:]+", t) and re.search(r"[a-z][A-Z]|_|\d", t):
        return "no", "identifier"
    if t == "New State":
        return "no", "identifier"
    if " " not in t:
        return "review", "single word"
    return "yes", "text"


def main():
    if len(sys.argv) < 2:
        sys.exit(USAGE)
    data = os.path.join(sys.argv[1], "Hylics2_Windows_Data")
    out = sys.argv[2] if len(sys.argv) > 2 else "."
    tex_out = os.path.join(out, "textures_original")
    os.makedirs(tex_out, exist_ok=True)

    rows = collections.OrderedDict()

    def add(source, asset, field, text):
        if not text.strip():
            return
        if text not in rows:
            rows[text] = [source, asset, field, 0]
        rows[text][3] += 1

    for asset in sorted(f for f in os.listdir(data) if ASSET_RE.fullmatch(f)):
        print("reading", asset)
        env = UnityPy.load(os.path.join(data, asset))
        for o in env.objects:
            if o.type.name == "Texture2D":
                tex = o.read()
                if HANDWRITTEN_RE.match(tex.m_Name):
                    tex.image.save(os.path.join(tex_out, tex.m_Name + ".png"))
                continue
            if o.type.name != "MonoBehaviour":
                continue
            try:
                raw = o.get_raw_data()
            except Exception:
                continue
            if b"CDATA" in raw:
                for m in CDATA_RE.finditer(raw):
                    add("ork", asset, m.group(1).decode(), m.group(2).decode("utf-8", "replace"))
            else:
                for s in scene_strings(raw):
                    add("scene", asset, "string", s)
    for s in sorted(REWIRED_UI) + MANUAL:
        if s not in rows:
            rows[s] = ["manual", "", "", 1]

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "strings"
    ws.append(["id", "translate", "category", "source", "file", "field", "count", "original", "translation", "notes"])
    for c in ws[1]:
        c.font = Font(bold=True)
    fills = {"yes": "C6EFCE", "no": "F2F2F2", "review": "FFEB9C"}
    totals = collections.Counter()
    for i, (text, (source, asset, field, count)) in enumerate(rows.items(), 1):
        tr, cat = ("yes", "manual") if source == "manual" else classify(source, field, text, asset)
        totals[tr] += 1
        ws.append([i, tr, cat, source, asset, field, count, text, "", ""])
        ws.cell(ws.max_row, 2).fill = PatternFill("solid", fgColor=fills[tr])
    for col, w in zip("ABCDEFGHIJ", [6, 9, 24, 8, 20, 12, 6, 80, 80, 20]):
        ws.column_dimensions[col].width = w
    ws.auto_filter.ref = ws.dimensions
    ws.freeze_panes = "A2"
    path = os.path.join(out, "strings.xlsx")
    wb.save(path)
    print("saved", path, dict(totals))
    print("textures in", tex_out, len(os.listdir(tex_out)))


if __name__ == "__main__":
    main()
