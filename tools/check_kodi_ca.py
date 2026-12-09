"""Integration check against the exact upstream Kodi 21.2 CA file."""
import hashlib
from pathlib import Path
import tempfile
from urllib.request import urlopen
import xml.etree.ElementTree as ET

from resources.lib import apple_tls as tls

URL = "https://raw.githubusercontent.com/xbmc/xbmc/d1a1d48c3cb3722d39264ffdd8132f755ffecd27/system/certs/cacert.pem"
EXPECTED_BLOB_SHA = "d8fda7d1ae689fd68b645982f797cf63dd144cea"

with urlopen(URL, timeout=30) as response:
    original = response.read(1024 * 1024)
blob = b"blob " + str(len(original)).encode("ascii") + b"\0" + original
assert hashlib.sha1(blob).hexdigest() == EXPECTED_BLOB_SHA, "Unexpected Kodi source file"
assert original[35721] == 0xc5, "Reported byte not reproduced"
try:
    original.decode("ascii")
except UnicodeDecodeError as exc:
    assert exc.start == 35721
else:
    raise AssertionError("Original installer error not reproduced")

with tempfile.TemporaryDirectory() as folder:
    profile = Path(folder)
    source = profile / "kodi-cacert.pem"
    source.write_bytes(original)
    tls.install_kodi_bundle(profile, source)
    combined = profile / "aerial-cacerts.pem"
    assert combined.read_bytes().startswith(original)
    before = tls.bundle_fingerprints(source)
    after = tls.bundle_fingerprints(combined)
    assert after == before | {tls.ROOT_SHA256}
    assert ET.parse(profile / "advancedsettings.xml").findtext("network/catrustfile") == tls.KODI_BUNDLE
    assert source.read_bytes() == original
    assert tls.remove_kodi_bundle(profile)
    print("Exact Kodi 21.2 CA bundle passed: {} original trust anchors, {} combined; byte 35721 = 0xc5".format(len(before), len(after)))
