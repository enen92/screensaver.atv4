"""
   Copyright (C) 2015- enen92
   This file is part of screensaver.atv4 - https://github.com/enen92/screensaver.atv4

   SPDX-License-Identifier: GPL-2.0-only
   See LICENSE for more information.
"""

import hashlib
import json
import os
import time
from .apple_tls import urlopen
from urllib.error import URLError

import xbmc
import xbmcvfs

from .commonatv import *


class Downloader:

    def __init__(self, ):
        self.stop = False
        self.dp = None
        self.path = None

    # Given a list of URLs, attempt to download them into the download folder
    def download_videos_from_urls(self, urllist):
        self.dp = xbmcgui.DialogProgress()
        self.dp.create(translate(32000), translate(32019))

        # Get a dict of checksums (key=filename, value=checksum) if the setting is enabled
        if addon.getSettingBool("enable-checksums"):
            with open(os.path.join(addon_path, "resources", "checksums.json")) as f:
                checksums = f.read()
            checksums = json.loads(checksums)
        else:
            # If the setting was disabled, initialize an empty dict
            checksums = {}

        failed = 0
        try:
            for url in urllist:
                if self.stop or self.dp.iscanceled():
                    break
                video_file = url.split("/")[-1]
                local_video_path = os.path.join(addon.getSetting("download-folder"), video_file)
                try:
                    if xbmcvfs.exists(local_video_path) and video_file in checksums:
                        digest = hashlib.md5()
                        with xbmcvfs.File(local_video_path) as f:
                            while True:
                                block = f.readBytes(1024 * 1024)
                                if not block:
                                    break
                                digest.update(block)
                        if digest.hexdigest() == checksums[video_file]:
                            continue
                    # Retry transient connection errors once; continue with other files on failure.
                    for attempt in range(2):
                        try:
                            self.download(local_video_path, url, video_file)
                            break
                        except (OSError, URLError) as exc:
                            if self.stop or self.dp.iscanceled():
                                break
                            if attempt == 1:
                                raise
                            xbmc.log("[Aerial] Retrying {}: {}".format(url, exc), xbmc.LOGWARNING)
                except Exception as exc:
                    failed += 1
                    xbmc.log("[Aerial] Download failed for {}: {}".format(url, exc), xbmc.LOGERROR)
        finally:
            self.dp.close()
        if failed:
            dialog.ok(translate(32000), "{} video download(s) failed. See kodi.log.".format(failed))

    def download(self, path, url, name):
        xbmc.log("[Aerial] Downloading {}".format(url), xbmc.LOGINFO)
        self.dp.update(0, name)
        temp = path + ".part"
        backup = path + ".bak"
        if xbmcvfs.exists(backup):
            if not xbmcvfs.exists(path):
                if not xbmcvfs.rename(backup, path):
                    raise OSError("Could not restore existing download")
            else:
                xbmcvfs.delete(backup)
        if xbmcvfs.exists(temp):
            xbmcvfs.delete(temp)
        start_time = time.time()
        file_size_dl = 0
        block_sz = 64 * 1024
        try:
            with urlopen(url, timeout=20) as response:
                content_type = response.headers.get("Content-Type", "").lower()
                if "text/html" in content_type or "application/json" in content_type:
                    raise OSError("Server returned a non-video response")
                length = response.headers.get("Content-Length")
                file_size = int(length) if length else None
                with xbmcvfs.File(temp, "w") as f:
                    numblocks = 0
                    while not self.stop and not self.dp.iscanceled():
                        buffer = response.read(block_sz)
                        if not buffer:
                            break
                        if not f.write(bytearray(buffer)):
                            raise OSError("Unable to write downloaded video")
                        file_size_dl += len(buffer)
                        numblocks += 1
                        self.dialogdown(name, numblocks, block_sz, file_size, self.dp, start_time)
            if self.stop or self.dp.iscanceled():
                self.stop = True
                return
            if not file_size_dl or (file_size is not None and file_size_dl != file_size):
                raise OSError("Incomplete video download")
            # Move the old video aside only after the new file is complete.
            if xbmcvfs.exists(path) and not xbmcvfs.rename(path, backup):
                raise OSError("Could not preserve existing video")
            if not xbmcvfs.rename(temp, path):
                if xbmcvfs.exists(backup) and not xbmcvfs.rename(backup, path):
                    xbmc.log("[Aerial] Existing video preserved at " + backup, xbmc.LOGERROR)
                raise OSError("Could not install completed video")
            if xbmcvfs.exists(backup):
                xbmcvfs.delete(backup)
        finally:
            if xbmcvfs.exists(temp):
                xbmcvfs.delete(temp)

    def dialogdown(self, name, numblocks, blocksize, filesize, dp, start_time):
        try:
            percent = int(min(numblocks * blocksize * 100 / filesize, 100))
            currently_downloaded = float(numblocks) * blocksize / (1024 * 1024)
            kbps_speed = numblocks * blocksize / (time.time() - start_time)
            if kbps_speed > 0:
                eta = (filesize - numblocks * blocksize) / kbps_speed
            else:
                eta = 0
            kbps_speed = kbps_speed / 1024
            total = float(filesize) / (1024 * 1024)
            mbs = '%.02f MB %s %.02f MB' % (currently_downloaded, translate(32015), total)
            e = ' (%.0f Kb/s) ' % kbps_speed
            tempo = translate(32016) + ' %02d:%02d' % divmod(eta, 60)
            dp.update(percent, f"{name} - {mbs}{e}\n{tempo}")
        except Exception:
            percent = 100
            dp.update(percent)

        if dp.iscanceled():
            self.stop = True
