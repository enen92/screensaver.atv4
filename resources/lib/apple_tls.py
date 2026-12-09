"""Apple-only TLS trust and explicit, reversible Kodi trust-store setup.

SPDX-License-Identifier: GPL-2.0-only
"""
import hashlib
import os
from pathlib import Path
import socket
import ssl
import tempfile
import xml.etree.ElementTree as ET
from urllib import request
from urllib.parse import urlsplit

APPLE_HOST = "sylvan.apple.com"
ROOT_PATH = Path(__file__).resolve().parents[1] / "certs" / "apple-root-ca.pem"
ROOT_SHA256 = "b0b1730ecbc7ff4505142c49f1295e6eda6bcaed7e2c68c5be91b5a11001f024"
KODI_BUNDLE = "special://masterprofile/aerial-cacerts.pem"


def verified_root():
    pem = ROOT_PATH.read_text(encoding="ascii").strip() + "\n"
    if pem.count("-----BEGIN CERTIFICATE-----") != 1 or pem.count("-----END CERTIFICATE-----") != 1:
        raise ValueError("Expected exactly one Apple root certificate")
    der = ssl.PEM_cert_to_DER_cert(pem)
    if hashlib.sha256(der).hexdigest() != ROOT_SHA256:
        raise ValueError("Apple root certificate fingerprint mismatch")
    return pem


def apple_context():
    # Trust only the fingerprint-verified Apple root for this host. No insecure fallback.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(cadata=verified_root())
    return context


def is_apple_url(url):
    parsed = urlsplit(url)
    return (parsed.scheme == "https" and parsed.hostname == APPLE_HOST
            and parsed.username is None and parsed.password is None
            and parsed.port in (None, 443))


class AppleRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not is_apple_url(newurl):
            raise OSError("Apple TLS request refused cross-host or insecure redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def urlopen(url, timeout):
    if is_apple_url(url):
        opener = request.build_opener(request.HTTPSHandler(context=apple_context()), AppleRedirect())
        return opener.open(url, timeout=timeout)
    return request.urlopen(url, timeout=timeout)


def probe_apple():
    # Require a real, hostname-verified handshake from the user's network before
    # offering to extend Kodi-wide trust. No HTTP body or video is downloaded.
    with socket.create_connection((APPLE_HOST, 443), timeout=10) as raw:
        with apple_context().wrap_socket(raw, server_hostname=APPLE_HOST) as conn:
            return conn.version()


def atomic_write(path, data):
    path = Path(path)
    fd, temp = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def merged_settings(original):
    # Preserve comments and all existing setting elements. Refuse ambiguous XML
    # or existing custom CA configurations rather than silently replacing them.
    if original is None:
        root = ET.Element("advancedsettings")
    else:
        root = ET.fromstring(original, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    if root.tag != "advancedsettings":
        raise ValueError("Invalid advancedsettings.xml root")
    networks = root.findall("network")
    if len(networks) > 1:
        raise ValueError("Multiple network sections; manual configuration required")
    network = networks[0] if networks else ET.SubElement(root, "network")
    nodes = network.findall("catrustfile")
    if len(nodes) > 1 or (nodes and (nodes[0].text or "").strip() not in ("", KODI_BUNDLE)):
        raise ValueError("Existing custom CA bundle detected; not overwritten")
    node = nodes[0] if nodes else ET.SubElement(network, "catrustfile")
    node.text = KODI_BUNDLE
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def bundle_fingerprints(path):
    # OpenSSL reads PEM files directly and accepts non-ASCII certificate labels
    # outside the PEM blocks. Do not decode a whole CA file as ASCII.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(cafile=str(path))
    fingerprints = {hashlib.sha256(cert).hexdigest()
                    for cert in context.get_ca_certs(binary_form=True)}
    if not fingerprints:
        raise ValueError("CA bundle contains no trusted CA certificates")
    return fingerprints


def validate_combined_bundle(profile, combined, base_fingerprints):
    fd, temp = tempfile.mkstemp(prefix="aerial-ca-validation-", dir=str(profile))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(combined)
        fingerprints = bundle_fingerprints(temp)
        if fingerprints != base_fingerprints | {ROOT_SHA256}:
            raise ValueError("Combined CA bundle changed the original trust anchors")
    finally:
        os.unlink(temp)


def install_kodi_bundle(profile, default_bundle):
    profile = Path(profile)
    config = profile / "advancedsettings.xml"
    bundle = profile / "aerial-cacerts.pem"
    original = config.read_bytes() if config.exists() else None
    modified = merged_settings(original)
    # Keep Kodi's full existing built-in trust store. Never replace it with an Apple-only bundle.
    base = Path(default_bundle).read_bytes()
    if not base or b"-----BEGIN CERTIFICATE-----" not in base:
        raise ValueError("Kodi default CA bundle not readable or empty")
    base_fingerprints = bundle_fingerprints(default_bundle)
    root = verified_root().encode("ascii")
    # Keep every original byte, including UTF-8 comments and trailing newlines.
    # Avoid adding the same trust anchor twice when Kodi already includes it.
    combined = base if ROOT_SHA256 in base_fingerprints else base + b"\n" + root
    validate_combined_bundle(profile, combined, base_fingerprints)
    if original is not None and original != modified:
        # Keep a unique backup instead of overwriting a previous backup.
        fd, backup = tempfile.mkstemp(prefix="advancedsettings.xml.aerial-", suffix=".bak", dir=str(profile))
        with os.fdopen(fd, "wb") as stream:
            stream.write(original)
    atomic_write(bundle, combined)
    atomic_write(config, modified)


def remove_kodi_bundle(profile):
    profile = Path(profile)
    config = profile / "advancedsettings.xml"
    if not config.exists():
        return False
    original = config.read_bytes()
    root = ET.fromstring(original, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    networks = root.findall("network")
    if root.tag != "advancedsettings" or len(networks) > 1:
        raise ValueError("Unexpected advancedsettings.xml; no changes made")
    if not networks:
        return False
    network = networks[0]
    nodes = network.findall("catrustfile")
    if len(nodes) != 1 or (nodes[0].text or "").strip() != KODI_BUNDLE:
        return False
    network.remove(nodes[0])
    if not len(network) and not network.attrib and not (network.text or "").strip():
        root.remove(network)
    fd, backup = tempfile.mkstemp(prefix="advancedsettings.xml.aerial-", suffix=".bak", dir=str(profile))
    with os.fdopen(fd, "wb") as stream:
        stream.write(original)
    atomic_write(config, ET.tostring(root, encoding="utf-8", xml_declaration=True))
    # Keep the bundle on disk until Kodi restarts; it is no longer configured.
    return True


def configure(remove=False):
    import xbmc
    import xbmcgui
    import xbmcvfs

    dialog = xbmcgui.Dialog()
    title = "Aerial - Apple certificate"
    profile = xbmcvfs.translatePath("special://masterprofile/")
    try:
        if remove:
            if dialog.yesno(title, "Remove Aerial's Kodi-wide CA configuration? Other settings will be kept. Restart Kodi afterward."):
                changed = remove_kodi_bundle(profile)
                dialog.ok(title, "Configuration removed. Fully restart Kodi." if changed else "Aerial CA configuration is not active.")
            return
        if not dialog.yesno(title, "Add the verified Apple Root CA to a copy of Kodi's existing CA bundle? This extends trust for ALL Kodi HTTPS connections, not just Aerial. SSL verification stays enabled. Restart required."):
            return
        # Check for conflicts before probing or touching files.
        config = Path(profile) / "advancedsettings.xml"
        merged_settings(config.read_bytes() if config.exists() else None)
        version = probe_apple()
        xbmc.log("[Aerial] Verified Apple TLS handshake: " + version, xbmc.LOGINFO)
        install_kodi_bundle(profile, xbmcvfs.translatePath("special://xbmc/system/certs/cacert.pem"))
        dialog.ok(title, "Apple certificate verified and Kodi CA bundle configured. Fully exit and restart Kodi, then preview Aerial.")
    except Exception as exc:
        xbmc.log("[Aerial] Certificate setup failed: {}".format(exc), xbmc.LOGERROR)
        dialog.ok(title, "Certificate setup failed. No insecure fallback was used. See kodi.log: {}".format(exc))
