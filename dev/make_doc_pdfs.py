# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Builds the kit's PDF documents from their text in dev/docs-src and from the markdown guides.

dev/docs-src/KNOWN ISSUES.txt becomes KNOWN ISSUES.pdf in the kit folder, and so on.
GUIDE.md becomes GUIDE.pdf next to it, and so on for every file in GUIDES: people read the
markdown on GitHub and the PDF in the kit.
Edit the text, run this, then update SHA256SUMS.txt. Each PDF ends with the checksum of its
text, so dev/ci/docs_lint.py can tell when a PDF is out of date.

Needs Chromium with Playwright: pip install -r requirements-dev.txt; playwright install chromium
(or set CHROMIUM to the program file of a Chromium you already have)
Run from the kit folder: python3 dev/make_doc_pdfs.py [part of a file name]
"""
import base64
import hashlib
import html
import os
import re
import sys
import urllib.parse

from markdown_it import MarkdownIt
from playwright.sync_api import sync_playwright

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(KIT, "dev", "docs-src")
GUIDES = ["GUIDE.md", "FAQ.md", "CALIBRATION - DMM and K-type method.md", "docs/TESTER COVER NOTE.md",
          "SCHOOL LAB EDITION/GUIDE.md", "SCHOOL LAB EDITION/CALIBRATION - DMM and K-type method.md"]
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
GUIDE_CSS = """
a { color: #8a4b08 } code { font: 9pt 'Cascadia Mono', 'Liberation Mono', Consolas, monospace; background: #f6eedf; padding: 0 1mm }
pre code { font-size: inherit; background: none; padding: 0 } h3 { font-size: 11.5pt } ol { padding-left: 7mm }
kbd { font: 9pt 'Cascadia Mono', 'Liberation Mono', Consolas, monospace; border: .2mm solid #b9a98f; border-radius: 1mm; padding: 0 1.2mm }
table { border-collapse: collapse; width: 100%; margin: 0 0 4mm; break-inside: avoid } tr { break-inside: avoid }
th, td { text-align: left; vertical-align: top; padding: 1.3mm 2mm; border-bottom: .2mm solid #d9ccb5 } th { background: #fbf5ea }
table.photos { table-layout: fixed; break-inside: avoid } table.photos thead { display: table-row-group }
table.photos th { background: none } table.photos th, table.photos td { border: 0 } table.photos img { max-height: 72mm }
td:empty { height: 6mm }
img { max-width: 100% } body > img, p > img, table img { width: auto; max-height: 55mm; break-after: avoid } p > img + img, p > img:has(+ img) { max-width: 32% }
ul.check { list-style: none; padding-left: 0 }
.ok { color: #1b7f3b } .bad { color: #b3261e }
.box { border-left: 1.2mm solid #2457a6; background: #f3f6fb; padding: 2.5mm 4mm 1.5mm; margin: 0 0 4mm; break-inside: avoid }
.box.warning { border-color: #d98200; background: #fdf6e7 }
.box.caution { border: 1mm solid #6e130e; background: #b3261e; color: #fff; font-size: 11.5pt; padding: 4mm 5mm 2.5mm }
.box.caution h1 { font-size: 27pt; border: 0; padding: 0; margin: 0 0 2mm } .box.caution strong { text-decoration: underline }
.box.caution > p:first-child strong { text-decoration: none; font-size: 14pt }
"""
# On-screen text keeps the colors the scripts print: [OK] green, [X] and STOP red.
GREEN = r"\[OK\]|PERFECT MATCH"
RED = r"\[X\]|STOP\b|NEVER connect|NOTHING"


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


def slug(text):
    """The anchor GitHub gives a heading."""
    return re.sub(r"[^\w\- ]", "", text.strip().lower()).replace(" ", "-")


def render_guide(text, folder):
    """A markdown guide as HTML: GitHub's boxes, photos built in, links to kit files as file names."""
    out = MarkdownIt("commonmark", {"html": True}).enable("table").render(text)
    out = re.sub(r"<(h[1-3])>(.*?)</\1>", lambda m: '<%s id="%s">%s</%s>' % (
        m[1], slug(html.unescape(re.sub("<[^>]+>", "", m[2]))), m[2], m[1]), out)
    out = re.sub(r"<blockquote>\s*<p>\[!(\w+)\]\s*", lambda m: '<div class="box %s"><p>' % m[1].lower(), out)
    out = out.replace("<p></p>", "").replace("</blockquote>", "</div>")
    out = re.sub(r"<ul>(?=\s*<li>\[ \])", '<ul class="check">', out).replace("<li>[ ] ", "<li>\u2610 ")
    out = re.sub(r"<table>(?=\s*<thead>\s*<tr>\s*<th><img)", '<table class="photos">', out)
    for words, color in ((GREEN, "ok"), (RED, "bad")):
        out = re.sub(r"<strong>(?=%s)" % words, '<strong class="%s">' % color, out)

    def picture(m):
        path = os.path.join(folder, urllib.parse.unquote(m[1]))
        kind = "svg+xml" if path.endswith(".svg") else "jpeg"
        with open(path, "rb") as f:
            return 'src="data:image/%s;base64,%s"' % (kind, base64.b64encode(f.read()).decode())

    def link(m):
        target = urllib.parse.unquote(html.unescape(m[1]))
        if re.match(r"https?:|#", target):
            return m[0]
        name = os.path.basename(target)
        return "<b>%s</b>" % (html.escape(name[:-3] + ".pdf") if name.endswith(".md") and m[2] == name[:-3] else m[2])

    # Red words are pictures on GitHub, which can't color text; the PDF prints them as text.
    out = re.sub(r'<img src="[^"]*nothing-ever\.svg" alt="([^"]+)"[^>]*>', r'<strong class="bad">\1</strong>', out)
    out = re.sub(r"<source [^>]*>", "", out)
    out = re.sub(r'(?<=\s)src="([^"]+)"', picture, out)
    return re.sub(r'<a href="([^"]+)">(.*?)</a>', link, out)


def main():
    want = sys.argv[1].lower() if len(sys.argv) > 1 else ""
    with sync_playwright() as pw:
        page = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM")).new_page()
        jobs = [(os.path.join(folder, n), os.path.join(KIT, os.path.relpath(os.path.join(folder, n), SRC)))
                for folder, _, names in os.walk(SRC) for n in sorted(names) if n.endswith(".txt")]
        jobs += [(os.path.join(KIT, *g.split("/")),) * 2 for g in GUIDES]
        for src, dst in jobs:
            name, ext = os.path.splitext(os.path.basename(src))
            if want not in os.path.basename(src).lower():
                continue
            dst = os.path.splitext(dst)[0] + ".pdf"
            with open(src, "rb") as f:
                raw = f.read().replace(b"\r\n", b"\n")
            text = raw.decode("utf-8")
            guide = ext == ".md"
            page.set_content(f"<!doctype html><html lang='en'><meta charset='utf-8'><title>{html.escape(name)}"
                             f"</title><style>{CSS}{GUIDE_CSS if guide else ''}</style>"
                             f"{render_guide(text, os.path.dirname(src)) if guide else render(text)}</html>")
            foot = ("<div style='font:7.5pt Arial;color:#777;width:100%;padding:0 18mm;display:flex;"
                    "justify-content:space-between'><span>Faux Pi: " + html.escape(name) +
                    "</span><span><span class='pageNumber'></span> of <span class='totalPages'></span></span></div>")
            pdf = page.pdf(prefer_css_page_size=True, print_background=True, display_header_footer=True,
                           header_template="<span></span>", footer_template=foot)
            with open(dst, "wb") as f:
                f.write(pdf.rstrip() + b"\n%text-sha256:" + hashlib.sha256(raw).hexdigest().encode() + b"\n")
            print(os.path.relpath(dst, KIT))


if __name__ == "__main__":
    main()
