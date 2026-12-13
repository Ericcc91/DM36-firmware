#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bundle the matching DM-32UV codeplug editor, retaining the companion site's CHIRP and PIN support."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "integration/cps"
BASE = "ec62a1ef36c273dc54f0ac5f5da6e29aca47f5bc"
URL = "https://github.com/donttellmeimcute/dm32-web-cps-flasher.git"
INSTRUCTIONS = """DM-32UV Codeplug Editor / Editor de codeplug DM-32UV

Extract this folder, then run / Descomprime esta carpeta y ejecuta:
  python3 -m http.server 8000 --bind 127.0.0.1
Windows:
  py -m http.server 8000 --bind 127.0.0.1
Español: http://localhost:8000/codeplug/
English: http://localhost:8000/en/codeplug/
Open in Chrome or Edge. Use the programming cable with the radio booted normally.
"""


def package(out, source=URL, firmware_dir=ROOT / "dist"):
    strings = json.loads((ASSETS / "strings.json").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp)
        def git(*args):
            subprocess.run(["git", "-C", tree, *args], check=True)
        git("init", "-q")
        git("fetch", "-q", "--depth=1", str(source), BASE)
        git("checkout", "-q", "--detach", BASE)
        git("apply", str(ASSETS / "editor.patch"))
        git("apply", str(ASSETS / "m17-destinations.patch"))
        git("apply", str(ASSETS / "p25-adp.patch"))
        manifests = sorted(firmware_dir.resolve().glob("rfoundry-dm32-*.json"))
        if not manifests:
            raise ValueError(f"No firmware manifests in {firmware_dir}")
        # Bind the offline release inventory and both footer stamps to the firmware being published.
        subprocess.run([sys.executable, tree / "tools/set_firmware.py", *manifests], check=True)
        for lang, name in (("es", "codeplug/index.html"), ("en", "en/codeplug/index.html")):
            p = tree / name
            html = p.read_text()
            mark = re.search(r'(<script type="application/json" id="i18n">)(.*?)(</script>)', html, re.S)
            if not mark:
                raise ValueError(f"Missing editor translations in {name}")
            labels = json.loads(mark[2])
            labels.update(strings[lang])
            html = html[:mark.start(2)] + json.dumps(labels, ensure_ascii=False) + html[mark.end(2):]
            html = re.sub(r'<script[^>]*src="[^"]*/(?:pwa|kofi-supporters|visit-counter)\.js[^"]*"[^>]*></script>', "", html)
            p.write_text(html)
        # Test the actual modules shipped to users as well as their firmware-source equivalents.
        suite = (ROOT / "build/current/site/tests/p25-lists.test.mjs").read_text()
        test_path = tree / "tests/release-lists.test.mjs"
        test_path.write_text(suite)
        write_test = tree / "tests/release-file-write.test.mjs"
        write_test.write_bytes((ASSETS / "file-write.test.mjs").read_bytes())
        subprocess.run(["node", "--test", str(test_path), str(write_test)], check=True)
        git("apply", str(ASSETS / "capacity-plus.patch"))
        shutil.copyfile(ASSETS / "capacity-plus.test.mjs", tree / "tests/capacity-plus.test.mjs")
        subprocess.run(["node", "--test", str(tree / "tests/capacity-plus.test.mjs")], check=True)
        shutil.copyfile(ASSETS / "p25-adp.test.mjs", tree / "tests/p25-adp.test.mjs")
        subprocess.run(["node", "--test", str(tree / "tests/p25-adp.test.mjs")], check=True)
        paths = ["LICENSE", "NOTICE", "codeplug/index.html", "en/codeplug/index.html", "manifest.webmanifest"]
        for directory in ("static", "data"):
            paths.extend(p.relative_to(tree).as_posix() for p in sorted((tree / directory).rglob("*")) if p.is_file())
        out.parent.mkdir(parents=True, exist_ok=True)
        with ZipFile(out, "w", ZIP_DEFLATED) as z:
            for name in paths:
                z.write(tree / name, name)
            z.writestr("README.txt", INSTRUCTIONS)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=URL, help="pinned editor Git repository or local mirror")
    parser.add_argument("--out", type=Path, default=ROOT / "dist/dm32-codeplug-editor.zip")
    parser.add_argument("--firmware-dir", type=Path, default=ROOT / "dist", help="packaged firmware manifests and images")
    args = parser.parse_args()
    package(args.out, args.source, args.firmware_dir)
