# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Builds the kit's PDF documents from their text in dev/docs-src.

dev/docs-src/KNOWN ISSUES.txt becomes KNOWN ISSUES.pdf in the kit folder, and so on.
Edit the text, run this, then update SHA256SUMS.txt. Each PDF ends with the checksum of its
text, so dev/ci/docs_lint.py can tell when a PDF is out of date.

Needs Chromium with Playwright: pip install playwright; playwright install chromium
(or set CHROMIUM to the program file of a Chromium you already have)
Run from the kit folder: python3 dev/make_doc_pdfs.py [part of a file name]
"""
import hashlib
import html
import os
import re
import sys

from playwright.sync_api import sync_playwright

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(KIT, "dev", "docs-src")
BULLET = re.compile(r"^( *)(- |\d\. )")
CSS = """
@page { size: Letter; margin: 17mm 18mm 18mm }
body { font: 10.5pt/1.45 'Segoe UI', 'Liberation Sans', Arial, sans-serif; color: #2b1f17; margin: 0 }
h1 { font-size: 19pt; line-height: 1.2; margin: 0 0 4mm; padding-bottom: 2mm; border-bottom: 1.2mm solid #f2a541 }
h2 { font-size: 12.5pt; margin: 6mm 0 1.5mm; color: #8a4b08; break-after: avoid }
h3 { font-size: 10.5pt; margin: 3mm 0 1mm; break-after: avoid }
p { margin: 0 0 1.6mm } li.num { list-style: none; margin-left: -4mm } ul, ol { margin: 0 0 2mm; padding-left: 6mm } li { margin: 0 0 1.2mm }
pre { font: 8.6pt/1.4 'Cascadia Mono', 'Liberation Mono', Consolas, monospace; background: #fbf5ea; padding: 2mm 3mm;
      margin: 0 0 3mm; white-space: pre-wrap; break-inside: avoid }
.stop { border: .8mm solid #c4161c; background: #fdecec; color: #7d0d11; padding: 3mm 4mm; margin: 0 0 4mm; break-inside: avoid }
.stop b { font-size: 13pt }
"""


def is_heading(line, following):
    if re.fullmatch(r"[=-]{4,}", following.strip() or "x"):
        return True
    if line.startswith(" ") or not re.match(r"[A-Z]", line) or line.rstrip().endswith((".", ",", ";", ":")):
        return False
    bare = re.sub(r"\(.*?\)|\".*?\"", "", line)
    letters = re.sub(r"[^A-Za-z]", "", bare)
    return len(letters) > 3 and letters.isupper() and len(line) < 90


def column_line(line):
    """Columns lined up with spaces, or a short "A -> B" line, such as the wiring list."""
    text = line.strip()
    if BULLET.match(line) and text.startswith("- "):
        return False
    return bool(re.search(r"\S {3,}\S", text) or re.search(r"^[-\s]{12,}$", text)
                or (" -> " in text and len(text) < 66))


def table_end(block, i):
    """Index after the table that starts at block[i], or i if there isn't one."""
    j = i
    while j < len(block) and (column_line(block[j]) or (j > i and len(block[j]) - len(block[j].lstrip()) > 7)):
        j += 1
    return j if sum(column_line(x) for x in block[i:j]) > 1 else i


def render(text):
    lines = text.replace("\r\n", "\n").split("\n")
    out, i, first = [], 0, True
    while i < len(lines):
        line = lines[i]
        following = lines[i + 1] if i + 1 < len(lines) else ""
        if not line.strip() or re.fullmatch(r"[=-]{4,}", line.strip()):
            i += 1
        elif line.startswith("####"):                      # the NO 5V box
            box = []
            while lines[i].startswith("##"):
                box.append(lines[i].strip("# ").strip())
                i += 1
            title, *rest = [b for b in " \n".join(box).split("\n") if b.strip()]
            title = title.strip(" !")
            out.append(f'<div class="stop"><b>{html.escape(title)}</b><br>{html.escape(" ".join(r.strip() for r in rest))}</div>')
        elif first or is_heading(line, following):
            out.append(("<h1>%s</h1>" if first else "<h2>%s</h2>") % html.escape(line.strip()))
            first = False
            i += 1
        else:
            block = [line]
            i += 1
            while i < len(lines) and lines[i].strip() and not lines[i].startswith("####") and not is_heading(
                    lines[i], lines[i + 1] if i + 1 < len(lines) else ""):
                block.append(lines[i])
                i += 1
            out += blocks(block)
    return "\n".join(out)


def indent(line):
    return len(line) - len(line.lstrip())


def blocks(block):
    """One run of lines without a blank line: tables, small headings, lists and paragraphs."""
    out, items, para = [], [], []

    def flush():
        if items:
            tags = "".join(f'<li{" class=num" if x[0][0].isdigit() else ""}>{html.escape(" ".join(x))}</li>' for x in items)
            out.append(f"<ul>{tags}</ul>")
            items.clear()
        if para:
            out.append("<p>%s</p>" % html.escape(" ".join(para)))
            para.clear()

    depth, i = 0, 0
    while i < len(block):
        line = block[i]
        end = table_end(block, i)
        if end > i:
            flush()
            ind = min(indent(x) for x in block[i:end])
            out.append("<pre>%s</pre>" % html.escape("\n".join(x[ind:] for x in block[i:end])))
            i = end
            continue
        m = BULLET.match(line)
        if m:
            if para:
                flush()
            number = "" if m.group(2) == "- " else m.group(2)
            items.append([number + line[m.end():].strip()])
            depth = len(m.group(1))
        elif items and indent(line) > depth:
            items[-1].append(line.strip())
        else:
            if items:
                flush()
            following = block[i + 1] if i + 1 < len(block) else ""
            # A line that stops early was ended on purpose: the next word would have fitted.
            new_start = not re.match(r"[a-z0-9(]", line.strip())
            if para and new_start and len(block[i - 1]) + len(line.split()[0]) < 70:
                flush()
            if new_start and indent(line) < indent(following) and len(line) < 60 and not line.rstrip().endswith((".", ",")):
                flush()
                out.append("<h3>%s</h3>" % html.escape(line.strip()))
            else:
                para.append(line.strip())
        i += 1
    flush()
    return out


def main():
    want = sys.argv[1].lower() if len(sys.argv) > 1 else ""
    with sync_playwright() as pw:
        page = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM")).new_page()
        for folder, _, names in os.walk(SRC):
            for name in sorted(n for n in names if n.endswith(".txt") and want in n.lower()):
                src = os.path.join(folder, name)
                dst = os.path.join(KIT, os.path.relpath(src, SRC))[:-4] + ".pdf"
                raw = open(src, "rb").read().replace(b"\r\n", b"\n")
                page.set_content(f"<!doctype html><html lang='en'><meta charset='utf-8'><title>{html.escape(name[:-4])}"
                                 f"</title><style>{CSS}</style>{render(raw.decode('utf-8'))}</html>")
                foot = ("<div style='font:7.5pt Arial;color:#777;width:100%;padding:0 18mm;display:flex;"
                        "justify-content:space-between'><span>Faux Pi: " + html.escape(name[:-4]) +
                        "</span><span><span class='pageNumber'></span> of <span class='totalPages'></span></span></div>")
                pdf = page.pdf(prefer_css_page_size=True, print_background=True, display_header_footer=True,
                               header_template="<span></span>", footer_template=foot)
                with open(dst, "wb") as f:
                    f.write(pdf.rstrip() + b"\n%text-sha256:" + hashlib.sha256(raw).hexdigest().encode() + b"\n")
                print(os.path.relpath(dst, KIT))


if __name__ == "__main__":
    main()
