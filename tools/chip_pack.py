# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Chip support for the dryer's GD32F303 without the big chip list. Setup (step 1) runs this
when pyOCD's own download didn't work.

pyOCD first downloads a list of about 1850 chip packs from keil.com and many chip makers. When
one of those sites doesn't answer, this chip is missing from the list, and pyOCD doesn't say why.
This needs only the one pack: a copy already on this computer, or else straight from the chip
maker. The download must match the checksum below. Exit code 0 = pyOCD knows the chip now.
"""
import glob
import hashlib
import os
import ssl
import sys
import urllib.request
import zipfile

VENDOR, PACK, VERSION = "GigaDevice", "GD32F30x_DFP", "2.2.1"     # the one used on the real dryer
URL = f"https://gd32mcu.com/data/documents/pack/{VENDOR}.{PACK}.{VERSION}.pack"
SHA256 = "640b4867d3c6e7e799c89cb78935ec1412021e00b210e5ed73d0a030ace7f9d5"
CHIP = "GD32F303CB"
TIMEOUT = 30        # seconds without an answer


def https_context():
    context = ssl.create_default_context()
    try:                                      # Python on macOS can come without certificates
        from pip._vendor import certifi
        context.load_verify_locations(certifi.where())
    except (ImportError, OSError):
        pass
    return context


def add(cache, path):
    """Put the pack at this path in pyOCD's list. False if the file is damaged or a different pack."""
    version = os.path.basename(path)[:-len(".pack")]
    pdsc = os.path.join(cache.data_path, f"{VENDOR}.{PACK}.{version}.pdsc")
    try:
        with zipfile.ZipFile(path) as z:
            if z.testzip():
                return False
            text = z.read(cache.find_pdsc(z) or "")
    except (OSError, KeyError, zipfile.BadZipFile):
        return False
    with open(pdsc, "wb") as f:
        f.write(text)
    cache.add_pack_from_path(pdsc)
    cache._index = {}                         # read the list again from disk
    return any(name.upper().startswith(CHIP) and device["from_pack"]["version"] == version
               for name, device in cache.index.items())


def download(dest):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    part = dest + ".part"
    digest = hashlib.sha256()
    try:
        with urllib.request.urlopen(URL, timeout=TIMEOUT, context=https_context()) as r, open(part, "wb") as f:
            for block in iter(lambda: r.read(1 << 16), b""):
                digest.update(block)
                f.write(block)
        if digest.hexdigest() != SHA256:
            raise OSError("the file isn't the expected one (wrong checksum)")
        os.replace(part, dest)
    finally:
        if os.path.exists(part):
            os.remove(part)


def main():
    import cmsis_pack_manager
    cache = cmsis_pack_manager.Cache(True, False)
    folder = os.path.join(cache.data_path, VENDOR, PACK)
    for path in sorted(glob.glob(os.path.join(glob.escape(folder), "*.pack")), reverse=True):
        if add(cache, path):
            print("       Using the chip support already on this computer.")
            return 0
    print("       Downloading only this chip's support, from the chip maker (gd32mcu.com)...")
    dest = os.path.join(folder, VERSION + ".pack")
    try:
        download(dest)
    except Exception as e:                    # no internet, no answer, cut off, wrong file
        print(f"       That didn't work either: {e}")
        return 1
    return 0 if add(cache, dest) else 1


if __name__ == "__main__":
    sys.exit(main())
