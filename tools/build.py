import os
import re
import sys

import openpyxl

USAGE = 'python build.py strings.xlsx [output folder] [extra.tsv]'

PLACEHOLDER = re.compile(r"#[\w.]+#|%[a-z]*")
TEXT_CODE = re.compile(r"#[\w.]+#")
BS = chr(92)


def esc(s):
    return s.replace("\r", "").replace("\n", BS + "n").replace("\t", BS + "t")


def pattern_line(original, translation):
    pat, pos, group = "", 0, {}
    for n, m in enumerate(PLACEHOLDER.finditer(original), 1):
        pat += re.escape(original[pos:m.start()]) + "(.*?)"
        group.setdefault(m.group(), n)
        pos = m.end()
    pat += re.escape(original[pos:])
    pat = pat.replace(BS + "\n", BS + "n").replace("\n", BS + "n")
    missing = [p for p in PLACEHOLDER.findall(translation) if p not in group]
    if missing:
        print("  WARNING: placeholder not in original:", missing, "|", original[:60])
    rep = PLACEHOLDER.sub(lambda m: "$%d" % group[m.group()] if m.group() in group else m.group(), translation)
    return "r:^%s$\t%s" % (pat, esc(rep))


def main():
    if len(sys.argv) < 2:
        sys.exit(USAGE)
    sheet = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else "mod"
    extra = sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "extra.tsv")
    os.makedirs(out, exist_ok=True)

    ws = openpyxl.load_workbook(sheet)["strings"]
    lines, seen, templates = [], set(), []
    for row in ws.iter_rows(min_row=2, values_only=True):
        original, translation = row[7], row[8]
        if not original or not translation or translation == original or original in seen:
            continue
        seen.add(original)
        if TEXT_CODE.search(original):
            templates.append(esc(original))
        if PLACEHOLDER.search(original):
            lines.append(pattern_line(original, translation))
        else:
            lines.append("%s\t%s" % (esc(original), esc(translation)))

    if os.path.exists(extra):
        for raw in open(extra, encoding="utf-8").read().splitlines():
            if raw.startswith("//") or "\t" not in raw:
                continue
            key, value = raw.split("\t", 1)
            if value.strip():
                lines.append("%s\t%s" % (key, value))

    with open(os.path.join(out, "translation.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(out, "templates.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(templates) + "\n")
    print("translation.txt: %d entries | templates.txt: %d" % (len(lines), len(templates)))


if __name__ == "__main__":
    main()
