import hashlib
from pathlib import Path
import ssl
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from resources.lib import apple_tls as tls


class AppleTLSTests(unittest.TestCase):
    def test_published_fingerprint(self):
        pem = tls.verified_root()
        self.assertEqual(hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest(), tls.ROOT_SHA256)
        ctx = tls.apple_context()
        self.assertTrue(ctx.check_hostname)
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertEqual(ctx.cert_store_stats()["x509_ca"], 1)

    def test_modified_certificate_rejected(self):
        with patch.object(tls, "ROOT_SHA256", "0" * 64):
            with self.assertRaises(ValueError):
                tls.verified_root()

    def test_exact_host_only(self):
        self.assertTrue(tls.is_apple_url("https://sylvan.apple.com/a.mov"))
        for url in ("http://sylvan.apple.com/a", "https://sylvan.apple.com.evil.example/a",
                    "https://sylvan.apple.com@evil.example/a", "https://sylvan.apple.com:444/a"):
            self.assertFalse(tls.is_apple_url(url))

    def test_redirect_rejected(self):
        with self.assertRaises(OSError):
            tls.AppleRedirect().redirect_request(None, None, 302, "", {}, "http://sylvan.apple.com/a")
        with self.assertRaises(OSError):
            tls.AppleRedirect().redirect_request(None, None, 302, "", {}, "https://example.com/a")

    def test_legacy_host_uses_normal_opener(self):
        with patch.object(tls.request, "urlopen") as opener:
            tls.urlopen("http://legacy.example/a.mov", timeout=5)
            opener.assert_called_once_with("http://legacy.example/a.mov", timeout=5)

    def test_existing_settings_preserved(self):
        original = b"<advancedsettings><!--keep--><network><curlretries>2</curlretries></network><loglevel>1</loglevel></advancedsettings>"
        result = tls.merged_settings(original)
        self.assertIn(b"<!--keep-->", result)
        root = ET.fromstring(result)
        self.assertEqual(root.findtext("network/curlretries"), "2")
        self.assertEqual(root.findtext("loglevel"), "1")
        self.assertEqual(root.findtext("network/catrustfile"), tls.KODI_BUNDLE)

    def test_custom_bundle_refused(self):
        with self.assertRaises(ValueError):
            tls.merged_settings(b"<advancedsettings><network><catrustfile>/existing.pem</catrustfile></network></advancedsettings>")

    def test_install_and_remove(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            default = p / "default.pem"
            default.write_text(tls.verified_root(), encoding="ascii")
            config = p / "advancedsettings.xml"
            config.write_text("<advancedsettings><loglevel>1</loglevel></advancedsettings>")
            tls.install_kodi_bundle(p, default)
            self.assertTrue((p / "aerial-cacerts.pem").read_bytes().startswith(default.read_bytes()))
            self.assertEqual(ET.parse(config).findtext("network/catrustfile"), tls.KODI_BUNDLE)
            self.assertTrue(list(p.glob("advancedsettings.xml.aerial-*.bak")))
            self.assertTrue(tls.remove_kodi_bundle(p))
            self.assertIsNone(ET.parse(config).find("network/catrustfile"))
            self.assertEqual(ET.parse(config).findtext("loglevel"), "1")
            self.assertFalse(tls.remove_kodi_bundle(p))

    def test_non_ascii_kodi_certificate_labels(self):
        # Reproduce the actual Omega CA bundle label and exact error byte.
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            default = p / "default.pem"
            label = "NetLock Arany (Class Gold) Főtanúsítvány\n".encode("utf-8")
            original = b"# Kodi CA bundle\n" + label + tls.verified_root().encode("ascii") + b"\n"
            self.assertIn(b"\xc5", original)
            with self.assertRaises(UnicodeDecodeError):
                original.decode("ascii")
            default.write_bytes(original)
            tls.install_kodi_bundle(p, default)
            self.assertEqual((p / "aerial-cacerts.pem").read_bytes(), original)
            self.assertEqual(default.read_bytes(), original)
            self.assertEqual(tls.bundle_fingerprints(p / "aerial-cacerts.pem"), {tls.ROOT_SHA256})
            self.assertEqual(ET.parse(p / "advancedsettings.xml").findtext("network/catrustfile"), tls.KODI_BUNDLE)
            self.assertFalse(list(p.glob("aerial-ca-validation-*")))

    def test_add_root_to_non_ascii_existing_bundle(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            default = p / "default.pem"
            # Select an unrelated root from the platform trust store.
            der = next(c for c in ssl.create_default_context().get_ca_certs(binary_form=True)
                       if hashlib.sha256(c).hexdigest() != tls.ROOT_SHA256)
            other = ssl.DER_cert_to_PEM_cert(der).encode("ascii")
            original = "Főtanúsítvány\n".encode("utf-8") + other + b"\n"
            default.write_bytes(original)
            tls.install_kodi_bundle(p, default)
            combined = (p / "aerial-cacerts.pem").read_bytes()
            self.assertEqual(combined, original + b"\n" + tls.verified_root().encode("ascii"))
            self.assertEqual(tls.bundle_fingerprints(p / "aerial-cacerts.pem"),
                             {hashlib.sha256(der).hexdigest(), tls.ROOT_SHA256})

    def test_malformed_pem_never_changes_config(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            default = p / "default.pem"
            default.write_bytes(b"-----BEGIN CERTIFICATE-----\ninvalid\n-----END CERTIFICATE-----\n")
            with self.assertRaises(ssl.SSLError):
                tls.install_kodi_bundle(p, default)
            self.assertFalse((p / "advancedsettings.xml").exists())
            self.assertFalse((p / "aerial-cacerts.pem").exists())

    def test_invalid_base_bundle_never_changes_config(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            default = p / "default.pem"
            default.write_text("invalid")
            with self.assertRaises(ValueError):
                tls.install_kodi_bundle(p, default)
            self.assertFalse((p / "advancedsettings.xml").exists())


if __name__ == "__main__":
    unittest.main()
