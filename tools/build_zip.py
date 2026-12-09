"""Build the Kodi-installable archive without third-party dependencies."""
from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parents[1]
meta = ET.parse(root / "addon.xml").getroot()
addon_id, version = meta.attrib["id"], meta.attrib["version"]
dist = root / "dist"
dist.mkdir(exist_ok=True)
target = dist / (addon_id + "-" + version + ".zip")
files = [root / name for name in ("addon.xml", "LICENSE", "README.md", "changelog.txt", "icon.png", "fanart.jpg",
                                   "entrypointscreensaver.py", "entrypointscript.py", "service.py")]
files.extend(p for p in (root / "resources").rglob("*")
             if p.is_file() and "__pycache__" not in p.parts and p.suffix not in (".pyc", ".pyo"))
with ZipFile(target, "w", ZIP_DEFLATED) as z:
    for path in sorted(files):
        z.write(path, addon_id + "/" + path.relative_to(root).as_posix())
with ZipFile(target) as z:
    assert z.testzip() is None
    assert addon_id + "/addon.xml" in z.namelist()
print(target)
