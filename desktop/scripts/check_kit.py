"""Compares every file that build-kit.sh laid out with SHA256SUMS.txt from the original repo, not with the list
inside the downloaded zip. Both build scripts run it, and so does the check on GitHub.

  python scripts/check_kit.py [--in-history]
The list comes from COMMIT: the exact commit a release was made from, named by its full hash. A clone of the original
repo has it. Anywhere else it's downloaded. --in-history: COMMIT must be part of origin/main (used on GitHub, because
GitHub also serves commits from other people's forks under the original's address).
"""
import hashlib
import os
import subprocess
import sys

COMMIT = "0ab3d71fa652fa6b8362202ae2bb32601ee1031b"          # kit V8.15.1(b)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.join(ROOT, "build")
RELEASE = os.path.join(B, "release", "FauxPi-Beta")


def git(*a):
    return subprocess.run(["git", "-C", ROOT, *a], capture_output=True)


def sums():
    r = git("show", COMMIT + ":SHA256SUMS.txt")
    if r.returncode:                                       # curl: a Mac's own Python often has no certificates
        r = subprocess.run(["curl", "-fsSL", "--retry", "3", f"https://raw.githubusercontent.com/OzarkVigilanceCommittee/Faux-Pi/{COMMIT}/SHA256SUMS.txt"],
                           capture_output=True, check=True)
    text = r.stdout
    out = {}
    for ln in text.decode("utf-8").splitlines():
        digest, _, name = ln.strip().partition(" ")
        if len(digest) == 64:
            out[name.strip().lstrip("*").replace("\\", "/")] = digest.lower()
    return out


def files(folder):
    for d, _, names in os.walk(folder):
        for n in names:
            p = os.path.join(d, n)
            yield os.path.relpath(p, folder).replace(os.sep, "/"), hashlib.sha256(open(p, "rb").read()).hexdigest()


def main():
    if "--in-history" in sys.argv and git("merge-base", "--is-ancestor", COMMIT, "origin/main").returncode:
        sys.exit("check_kit: COMMIT isn't part of origin/main")
    want = sums()
    if len(want) < 50:
        sys.exit("check_kit: that isn't a kit's SHA256SUMS.txt")
    release, kit = dict(files(RELEASE)), dict(files(os.path.join(B, "kit")))
    bad = [n for n, h in release.items() if n != "SHA256SUMS.txt" and want.get(n) != h]
    bad += ["kit: " + n for n, h in kit.items() if want.get(n) != h]
    bad += [f"{d}: {n}" for d in ("docs", "photos") for n, h in files(os.path.join(B, d)) if h not in want.values()]
    if not kit or not release:
        bad.append("nothing to check: run build-kit.sh first")
    print(len(release), "release files and", len(kit), "kit files; not matching the original repo:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
