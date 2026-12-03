"""Build the package people download from a release: dist/QuickExport-<version>.zip.

It holds 使用说明.txt, from docs/使用说明.txt, with a BOM and Windows line endings so Notepad shows it right, and a
QuickExport folder with only what Cinema 4D loads: quick_export.pyp, the quickexport package, the icons and the
licence. Unzipped, that folder goes into Cinema 4D's plugins folder as it is.

    python tools/make_release.py 1.0.0
"""
import glob
import os
import sys
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUIDE = "使用说明.txt"
FOLDER = "QuickExport"
PLUGIN_FILES = ["quick_export.pyp", "LICENSE", "quickexport/*.py", "res/icons/*.png"]


def plugin_files():
    """The files the QuickExport folder holds, as paths relative to the repository."""
    found = []
    for pattern in PLUGIN_FILES:
        matches = sorted(glob.glob(os.path.join(ROOT, pattern)))
        if not matches:
            sys.exit("not found: " + pattern)
        found += [os.path.relpath(path, ROOT) for path in matches]
    return found


def _entry(name, path):
    info = zipfile.ZipInfo(name, time.localtime(os.path.getmtime(path))[:6])
    info.compress_type = zipfile.ZIP_DEFLATED
    return info


def build(out):
    guide = os.path.join(ROOT, "docs", GUIDE)
    with open(guide, encoding="utf-8") as f:
        text = f.read().replace("\r\n", "\n").replace("\n", "\r\n")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.writestr(_entry(GUIDE, guide), b"\xef\xbb\xbf" + text.encode("utf-8"))
        for rel in plugin_files():
            path = os.path.join(ROOT, rel)
            with open(path, "rb") as f:
                z.writestr(_entry(FOLDER + "/" + rel.replace(os.sep, "/"), path), f.read())


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    out = os.path.join(ROOT, "dist", "%s-%s.zip" % (FOLDER, sys.argv[1]))
    build(out)
    print(out)
