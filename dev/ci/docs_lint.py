#!/usr/bin/env python3
"""Docs check: the kit's writing rules that a script can check.

Run from the kit folder:  python3 dev/ci/docs_lint.py
Exit 0 = every rule passes. Each failure prints file, line and the rule.

The rules:
  1. Nothing local is committed (virtual environments, caches, backups, .bin/.hex).
  2. NO 5V first: the red warning opens both guides, the cover note, the README
     and both START HERE files.
  3. Claims: "120+ hours" always reads "120+ hours of long-term runs at 100 C"
     (history files exempt). No "can't brick" claims: wiring 5 V destroys the chip.
  4. US spelling (common UK forms).
  5. Box headers (the bold first line of a > [!...] box) in the guides are in Title Case.
  6. On-screen [OK] and [X] are bold in the guides (dev/make_doc_pdfs.py prints them green and red).
  7. Previous disclosure: no step number before the steps are introduced
     (README before "Getting started", guides before the Step 1 heading).
  8. Privacy: no real user names in paths; tester handles only in
     CONTRIBUTORS.md and release-note credits.
  9. PDFs: each text in dev/docs-src and each markdown guide has its PDF in the kit,
     built from the text as it is now (dev/make_doc_pdfs.py).
 10. No merge leftovers (<<<<<<<, >>>>>>>) in any text file.
 11. Links and pictures in the guides and the README point to files and headings that exist.
Judgment calls (tone, clarity, accuracy) need a human review.
"""
import hashlib, os, re, subprocess, sys, urllib.parse

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
os.chdir(ROOT)

# History files record what was true at the time; claim and spelling rules
# that police current wording skip them.
HISTORY = {'docs/CHANGELOG.md', 'docs/VERSION.txt', 'docs/RELEASE-NOTES.md'}
LEGAL = {'LICENSE.txt', 'LICENSE-DOCS.txt', 'THIRD-PARTY NOTICES.txt'}
GUIDES = ['GUIDE.md', 'SCHOOL LAB EDITION/GUIDE.md']
CAL = 'CALIBRATION - DMM and K-type method.md'
PAGES = GUIDES + ['FAQ.md', CAL, 'SCHOOL LAB EDITION/' + CAL, 'docs/TESTER COVER NOTE.md']  # read on GitHub, PDFs in the kit

problems = []
def bad(path, line, rule, text=''):
    problems.append(f'{path}:{line}: {rule}' + (f'  [{text.strip()[:90]}]' if text else ''))

def tracked():
    out = subprocess.run(['git', 'ls-files', '-z'], capture_output=True, text=True)
    if out.returncode == 0 and out.stdout:
        return [f for f in out.stdout.split('\0') if f]
    found = []
    for d, dirs, files in os.walk('.'):
        dirs[:] = [x for x in dirs if x != '.git']
        found += [os.path.relpath(os.path.join(d, f)).replace(os.sep, '/') for f in files]
    return found

def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read().replace('\r\n', '\n')

def lineno(text, pos):
    return text.count('\n', 0, pos) + 1

files = tracked()
docs = [f for f in files if f.endswith(('.txt', '.md'))
        and not f.startswith(('third_party/', '.github/')) and f != 'SHA256SUMS.txt'
        and f not in LEGAL]

# 1. Repo hygiene: nothing local or personal committed.
JUNK = re.compile(r'(^|/)(\.venv[^/]*|venv|__pycache__|backups|\.pytest_cache)/|\.(pyc|bin|hex)$|(^|/)\.DS_Store$|(^|/)Thumbs\.db$')
for f in files:
    if JUNK.search(f):
        bad(f, 0, 'local or personal file committed (virtual environment, cache, backup or firmware image)')

# 2. NO 5V warning comes first.
for f in GUIDES + ['docs/TESTER COVER NOTE.md']:
    first_box = re.search(r'^> \[!(\w+)\]\n((?:>.*\n)+)', read(f), re.M)
    if not first_box or first_box[1] != 'CAUTION' or '# NO 5V' not in first_box[2]:
        bad(f, 0, 'the first box in the page must be the red [!CAUTION] box with the "# NO 5V" line')
t = read('README.md')
caution = t.find('[!CAUTION]')
if caution < 0 or caution > t.find('\n## ') or '5V' not in t[caution:caution + 300]:
    bad('README.md', 0, 'README must open with the [!CAUTION] NO 5V box, before the first section')
for f in ['dev/docs-src/START HERE.txt', 'dev/docs-src/SCHOOL LAB EDITION/START HERE.txt']:
    if not re.search(r"NEVER CONNECT THE ST-LINK'S 5V PIN|NO 5V", '\n'.join(read(f).split('\n')[:40])):
        bad(f, 0, 'the NO 5V warning must be in the first 40 lines')

# 3. Claim wording and banned claims.
for f in docs:
    t = read(f)
    flat = re.sub(r'\s+', ' ', t)
    if f not in HISTORY:
        for m in re.finditer(r'120\+ hours', flat):
            if not re.match(r'120\+ hours of long-term runs at 100 ?(°C|C)\b', flat[m.start():]):
                bad(f, 0, 'claim wording must be exactly "120+ hours of long-term runs at 100 °C" (100 C in .txt)', flat[m.start():m.start() + 60])
    for m in ([] if f in HISTORY else re.finditer(r"(can'?t|cannot|can not|won'?t|never) (be )?brick|unbrick|brick-?proof", t, re.I)):
        bad(f, lineno(t, m.start()), 'no "can\'t brick" claims (wiring 5 V can destroy the chip)', t[m.start():m.start() + 50])

# 4. US spelling (common UK forms). Product names go in ALLOW.
UK = r'colour\w*|behaviour\w*|favour\w*|honour\w*|neighbour\w*|flavour\w*|centre[sd]?|metres?|litres?|fibres?|calibre|grey|' \
     r'catalogue|aluminium|programme|whilst|amongst|defence|licence[sd]?|' \
     r'(?:organ|real|optim|recogn|minim|maxim|summar|initial|custom|prioriti|apolog|standard|util|visual|normal|categor)is(?:e|ed|es|ing|ation)|' \
     r'analys(?:e|ed|es|ing)|(?:travel|cancel|label|model|signal|fuel|level|total)l(?:ed|ing)'
ALLOW = {'Fibreheart', 'fibreheart'}
for f in docs:
    if f in LEGAL:
        continue
    t = read(f)
    for m in re.finditer(r'\b(' + UK + r')\b', t, re.I):
        line_start = t.rfind('\n', 0, m.start()) + 1
        line = t[line_start:t.find('\n', m.start())]
        if any(a in line for a in ALLOW) or 'http' in line:
            continue
        bad(f, lineno(t, m.start()), f'US spelling: "{m.group(0)}"', line)

# 5. Boxes use Title Case headers.
SMALL = {'a', 'an', 'the', 'and', 'or', 'but', 'nor', 'of', 'to', 'in', 'on', 'for', 'at', 'by', 'with', 'from', 'as', 'vs'}
def title_case_ok(h):
    words = re.findall(r"[A-Za-z][\w'’-]*", h)
    for i, w in enumerate(words):
        if w.lower() in SMALL and i > 0:
            if w != w.lower():
                return False
        elif not w[0].isupper():
            return False
    return True
for f in PAGES:
    t = read(f)
    for m in re.finditer(r'^> \[!\w+\]\n> (.*)', t, re.M):
        h = re.fullmatch(r'\*\*(.+)\*\*', m[1])
        if h and not title_case_ok(h[1].replace("ST-Link's 3.3V", 'X')):
            bad(f, lineno(t, m.start()), 'box header must be Title Case', h[1])
        elif not h and not m[1].startswith('# NO 5V'):
            bad(f, lineno(t, m.start()), 'a box starts with its header in bold', m[1])

# 6. On-screen results are bold, so the PDFs can print them in the scripts' colors.
for f in PAGES:
    t = read(f)
    for m in re.finditer(r'(?<!\*\*)\[(OK|X)\]', t):
        bad(f, lineno(t, m.start()), f'{m[0]} must be bold: **{m[0]}**', t[m.start() - 30:m.end() + 20])

# 7. Previous disclosure: no step number before the steps are introduced.
t = read('README.md')
end = t.find('## Getting started')
for m in re.finditer(r'\bsteps? [1-7]\b', t[:end], re.I):
    bad('README.md', lineno(t, m.start()), 'names a step before "Getting started" introduces the steps', t[m.start() - 30:m.end() + 20])
for f in GUIDES:
    t = read(f)
    first = re.search(r'^## Step 1', t, re.M)
    if not first:
        bad(f, 0, 'no "Step 1" heading found')
        continue
    head = re.sub(r'\]\([^)]*\)', ']', t[:first.start()])  # link addresses aren't text
    for m in re.finditer(r'\bsteps? [1-7]\b', head, re.I):
        bad(f, 0, 'names a step before the Step 1 heading', m.group(0))

# 8. Privacy: no real user names in paths; tester handles only where credits are allowed.
CREDIT_OK = {'docs/CONTRIBUTORS.md', 'docs/RELEASE-NOTES.md'}
HANDLES = ['SK360', 'confuzled-dev']
EXAMPLE_NAMES = {'JOHNSM~1'}  # made-up names the docs use on purpose
for f in [x for x in files if x.endswith(('.txt', '.md', '.bat', '.sh', '.py', '.yml'))
          and not x.startswith('third_party/') and x != 'dev/ci/docs_lint.py']:
    check_paths = f in docs
    t = read(f)
    for m in re.finditer(r'[A-Za-z]:\\+Users\\+([^\\\s"\'<>%]+)|/(?:home|Users)/([A-Za-z][\w.-]*)', t):
        name = m.group(1) or m.group(2)
        if not check_paths or name in EXAMPLE_NAMES or name.lower() in ('public', 'default', 'runner', 'user', 'username', 'you', 'yourname', 'name', 'me', 'shared', '<user>'):
            continue
        bad(f, lineno(t, m.start()), 'a real-looking user name in a path; use %USERPROFILE% or <user>', m.group(0))
    if f not in CREDIT_OK:  # (handles)
        for h in HANDLES:
            if re.search(r'\b' + re.escape(h) + r'\b', t, re.I):
                bad(f, 0, f'tester handle "{h}" only in CONTRIBUTORS.md and release-note credits')

# 9. PDFs match their text. make_doc_pdfs.py ends each PDF with its text's checksum.
SRC = 'dev/docs-src/'
for f in [x for x in files if x.startswith(SRC) and x.endswith('.txt')] + PAGES:
    pdf = os.path.splitext(f[len(SRC):] if f.startswith(SRC) else f)[0] + '.pdf'
    if pdf not in files:
        bad(f, 0, f'no PDF for this text: {pdf} (run dev/make_doc_pdfs.py)')
        continue
    want = hashlib.sha256(open(f, 'rb').read().replace(b'\r\n', b'\n')).hexdigest().encode()
    if want not in open(pdf, 'rb').read()[-200:]:
        bad(pdf, 0, 'the PDF is older than its text (run dev/make_doc_pdfs.py)')

# 10. No merge leftovers.
for f in files:
    data = open(f, 'rb').read()
    if b'\0' in data[:8000]:
        continue
    for m in re.finditer(rb'^(<{7} |>{7} )', data, re.M):
        bad(f, data.count(b'\n', 0, m.start()) + 1, 'merge leftover: keep one version and delete the markers')

# 11. Links and pictures lead somewhere.
def anchors(t):
    found = set(re.findall(r'<a id="([^"]+)">', t))
    for h in re.findall(r'^#{1,6} (.+)', re.sub(r'```.*?```', '', t, flags=re.S), re.M):
        found.add(re.sub(r'[^\w\- ]', '', h.strip().lower()).replace(' ', '-'))
    return found
for f in PAGES + ['README.md']:
    t = read(f)
    for m in re.finditer(r'\]\(([^)\s]+)\)|(?:src|srcset)="([^"]+)"', t):
        path, _, anchor = urllib.parse.unquote(m[1] or m[2]).partition('#')
        if re.match(r'https?:', path):
            continue
        full = os.path.normpath(os.path.join(os.path.dirname(f), path)) if path else f
        if not os.path.exists(full):
            bad(f, lineno(t, m.start()), 'link to a file that is not in the kit', path)
        elif anchor and anchor not in anchors(read(full)):
            bad(f, lineno(t, m.start()), 'link to a heading that does not exist', anchor)

if problems:
    print('Docs check: %d problem(s). The rules are listed at the top of dev/ci/docs_lint.py.' % len(problems))
    print('\n'.join(problems))
    sys.exit(1)
print('Docs check: all rules pass (%d docs).' % len(docs))
