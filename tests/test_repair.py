import io
import json
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
settings = {}
addon = Mock()
addon.getAddonInfo.side_effect = lambda key: str(ROOT) if key == "path" else "profile"
addon.getSetting.side_effect = lambda key: settings.get(key, "")
addon.getSettingBool.side_effect = lambda key: settings.get(key, key.startswith("enable-") and key not in ("enable-4k", "enable-hdr", "enable-hevc"))
xbmc = types.SimpleNamespace(log=Mock(), LOGINFO=1, LOGDEBUG=0, LOGWARNING=2, LOGERROR=3,
                             getCondVisibility=Mock(return_value=False), Monitor=Mock(), Player=Mock())
xbmcgui = types.SimpleNamespace(Dialog=Mock(), WindowXML=type("WindowXML", (), {}),
                                WindowXMLDialog=type("WindowXMLDialog", (), {}), DialogProgress=Mock())
vfs = types.SimpleNamespace(translatePath=lambda path: path, exists=Mock(return_value=False),
                            File=Mock(), rename=Mock(), delete=Mock())
sys.modules.update(xbmc=xbmc, xbmcgui=xbmcgui, xbmcaddon=types.SimpleNamespace(Addon=lambda: addon), xbmcvfs=vfs)
from resources.lib import commonatv, playlist, downloader, offline, atv


class Response(io.BytesIO):
    def __init__(self, data, content_type="video/quicktime", length=None):
        super().__init__(data)
        self.headers = {"Content-Type": content_type, "Content-Length": str(len(data) if length is None else length)}


def archive(data):
    payload = json.dumps(data).encode()
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w") as tar:
        info = tarfile.TarInfo("entries.json")
        info.size = len(payload)
        tar.addfile(info, io.BytesIO(payload))
    return output.getvalue()


class RepairTests(unittest.TestCase):
    def setUp(self):
        settings.clear()
        xbmc.getCondVisibility.return_value = False
        vfs.exists.return_value = False
        vfs.rename.reset_mock()
        vfs.delete.reset_mock()

    def test_existing_catalog(self):
        data = playlist.read_catalog(playlist.local_entries_json_path)
        self.assertEqual(len(data["assets"]), 124)
        urls = {v for a in data["assets"] for k, v in a.items() if k.startswith("url-")}
        self.assertEqual(len(urls), 586)
        self.assertEqual(sum(u.startswith("https://") for u in urls), 578)

    def test_default_playlist_preserves_https(self):
        urls = playlist.AtvPlaylist().compute_playlist_array()
        self.assertEqual(len(urls), 122)
        self.assertEqual(sum(u.startswith("https://") for u in urls), 114)

    def test_4k_hdr_selection(self):
        settings.update({"enable-hevc": True, "enable-hdr": True, "enable-4k": True})
        urls = playlist.AtvPlaylist().compute_playlist_array()
        self.assertEqual(len(urls), 124)
        data = playlist.read_catalog(playlist.local_entries_json_path)
        expected = {a.get("url-4K-HDR") or a.get("url-1080-H264") for a in data["assets"]}
        self.assertEqual(set(urls), expected)
        self.assertEqual(sum(bool(a.get("url-4K-HDR")) for a in data["assets"]), 116)

    def test_empty_quality_falls_back(self):
        keys = commonatv.compute_block_key_list(True, True, True)
        self.assertEqual(commonatv.find_ranked_key_in_dict({"url-4K-HDR": "", "url-4K-SDR": "https://example.com/a.mov"}, keys),
                         "https://example.com/a.mov")

    def test_offline_never_refreshes(self):
        settings.update({"force-offline": True, "get-videos-from-apple": True})
        with tempfile.TemporaryDirectory() as profile, patch.object(vfs, "translatePath", return_value=profile), patch.object(playlist, "get_latest_entries_from_apple") as refresh:
            self.assertEqual(playlist.AtvPlaylist().compute_playlist_array(), [])
            refresh.assert_not_called()

    def test_failed_refresh_uses_bundled_catalog(self):
        with tempfile.TemporaryDirectory() as profile, patch.object(vfs, "translatePath", return_value=profile), patch.object(playlist, "get_latest_entries_from_apple", side_effect=OSError("network")):
            self.assertEqual(len(playlist.load_catalog(False, True)["assets"]), 124)
            self.assertFalse((Path(profile) / "entries.json").exists())

    def test_refresh_cached_separately(self):
        data = {"assets": [{"accessibilityLabel": "Test", "url-1080-H264": "https://example.com/a.mov"}]}
        with tempfile.TemporaryDirectory() as profile, patch.object(vfs, "translatePath", return_value=profile), patch.object(playlist.apple_tls, "urlopen", return_value=Response(archive(data))) as request:
            self.assertEqual(playlist.load_catalog(False, True), data)
            self.assertEqual(json.loads((Path(profile) / "entries.json").read_text()), data)
            request.assert_called_once_with(playlist.apple_resources_tar_url, timeout=15)
            self.assertTrue(playlist.apple_resources_tar_url.startswith("https://"))

    def test_invalid_archive_catalog(self):
        with patch.object(playlist.apple_tls, "urlopen", return_value=Response(archive({"assets": []}))):
            with self.assertRaises(ValueError):
                playlist.get_latest_entries_from_apple()

    def test_offline_download_preserves_https(self):
        settings["download-folder"] = "/videos"
        vfs.exists.return_value = True
        with patch.object(offline.dialog, "select", return_value=0), patch.object(offline, "Downloader") as d:
            offline.offline()
            urls = d.return_value.download_videos_from_urls.call_args.args[0]
            self.assertEqual(len(urls), 122)
            self.assertEqual(sum(u.startswith("https://") for u in urls), 114)

    def test_failed_download_keeps_existing_file(self):
        d = downloader.Downloader()
        d.dp = Mock()
        d.dp.iscanceled.return_value = False
        vfs.exists.side_effect = lambda path: path == "/videos/a.mov"
        try:
            with patch.object(downloader, "urlopen", side_effect=OSError("network")):
                with self.assertRaises(OSError):
                    d.download("/videos/a.mov", "https://example.com/a.mov", "a.mov")
            vfs.rename.assert_not_called()
            self.assertNotIn(unittest.mock.call("/videos/a.mov"), vfs.delete.call_args_list)
        finally:
            vfs.exists.side_effect = None

    def test_incomplete_download_never_replaces_existing(self):
        d = downloader.Downloader()
        d.dp = Mock()
        d.dp.iscanceled.return_value = False
        with patch.object(downloader, "urlopen", return_value=Response(b"data", length=20)), patch.object(vfs, "File") as file:
            file.return_value.__enter__.return_value.write.return_value = True
            with self.assertRaises(OSError):
                d.download("/videos/a.mov", "https://example.com/a.mov", "a.mov")
        vfs.rename.assert_not_called()

    def test_failed_playback_not_repeated(self):
        window = object.__new__(atv.Screensaver)
        window.video_playlist = ["https://example.com/a.mov"]
        window.active = True
        window.atv4player = Mock()
        window.atv4player.play.side_effect = RuntimeError("unavailable")
        window.novideos = Mock()
        with patch.object(atv.monitor, "abortRequested", return_value=False):
            window.start_playback()
        window.atv4player.play.assert_called_once()
        window.novideos.assert_called_once()


if __name__ == "__main__":
    unittest.main()
