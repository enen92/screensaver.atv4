"""
   Copyright (C) 2015- enen92
   This file is part of screensaver.atv4 - https://github.com/enen92/screensaver.atv4

   SPDX-License-Identifier: GPL-2.0-only
   See LICENSE for more information.
"""

import io
import json
import os
import tarfile
from random import shuffle
from . import apple_tls

import xbmc
import xbmcvfs

from .commonatv import addon, addon_path, find_ranked_key_in_dict, compute_block_key_list

# Apple's URL of the resources.tar file containing entries.json
apple_resources_tar_url = "https://sylvan.apple.com/Aerials/resources-15.tar"

# The installed catalog is read-only. Never overwrite it with a remote manifest.
local_entries_json_path = os.path.join(addon_path, "resources", "entries.json")
MAX_MANIFEST_BYTES = 16 * 1024 * 1024
MAX_ARCHIVE_BYTES = 128 * 1024 * 1024


def validate_catalog(data):
    if not isinstance(data, dict) or not isinstance(data.get("assets"), list):
        raise ValueError("Invalid Aerial catalog")
    keys = compute_block_key_list(True, True, True)
    if not any(isinstance(asset, dict) and isinstance(asset.get("accessibilityLabel"), str)
               and find_ranked_key_in_dict(asset, keys) for asset in data["assets"]):
        raise ValueError("Catalog contains no supported videos")
    return data


def read_catalog(path):
    with open(path, encoding="utf-8") as f:
        return validate_catalog(json.load(f))


def get_latest_entries_from_apple():
    xbmc.log("[Aerial] Fetching Apple catalog over HTTPS", xbmc.LOGINFO)
    with apple_tls.urlopen(apple_resources_tar_url, timeout=15) as response:
        payload = response.read(MAX_ARCHIVE_BYTES + 1)
    if len(payload) > MAX_ARCHIVE_BYTES:
        raise ValueError("Apple archive exceeds size limit")
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:*") as archive:
        member = archive.getmember("entries.json")
        if not member.isfile() or member.size > MAX_MANIFEST_BYTES:
            raise ValueError("Invalid Apple entries.json member")
        with archive.extractfile(member) as manifest:
            return validate_catalog(json.load(manifest))


def load_catalog(force_offline, refresh):
    if not refresh:
        return read_catalog(local_entries_json_path)
    profile = xbmcvfs.translatePath(addon.getAddonInfo("profile"))
    cached = os.path.join(profile, "entries.json")
    if not force_offline:
        try:
            catalog = get_latest_entries_from_apple()
        except Exception as exc:
            xbmc.log("[Aerial] Catalog refresh failed: {}".format(exc), xbmc.LOGWARNING)
        else:
            try:
                os.makedirs(profile, exist_ok=True)
                with open(cached + ".tmp", "w", encoding="utf-8") as f:
                    json.dump(catalog, f)
                os.replace(cached + ".tmp", cached)
            except OSError as exc:
                xbmc.log("[Aerial] Could not cache catalog: {}".format(exc), xbmc.LOGWARNING)
            return catalog
    try:
        return read_catalog(cached)
    except (OSError, ValueError):
        return read_catalog(local_entries_json_path)


class AtvPlaylist:
    def __init__(self, ):
        self.playlist = []
        # Set a class variable as the Bool response of our Setting.
        self.force_offline = addon.getSettingBool("force-offline")
        if not xbmc.getCondVisibility("Player.HasMedia"):
            self.top_level_json = load_catalog(
                self.force_offline, addon.getSettingBool("get-videos-from-apple"))
        else:
            self.top_level_json = {}

    def get_playlist_json(self):
        return self.top_level_json

    def compute_playlist_array(self):
        if self.top_level_json:

            # Parse the H264, HDR, and 4K settings to determine URL preference.
            block_key_list = compute_block_key_list(addon.getSettingBool("enable-4k"),
                                                    addon.getSettingBool("enable-hdr"),
                                                    addon.getSettingBool("enable-hevc"))

            # Top-level JSON has assets array, initialAssetCount, version. Inspect each block in "assets"
            for block in self.top_level_json["assets"]:
                # Each block contains a location/scene whose name is stored in accessibilityLabel. These may recur
                # Retrieve the location name
                if not isinstance(block, dict) or not isinstance(block.get("accessibilityLabel"), str):
                    continue
                location = block["accessibilityLabel"]
                try:
                    # Get the corresponding setting Bool by adding "enable-" + lowercase + no whitespace
                    current_location_enabled = addon.getSettingBool("enable-" + location.lower().replace(" ", ""))
                except TypeError:
                    xbmc.log("Location {} did not have a matching enable/disable setting".format(location),
                             level=xbmc.LOGDEBUG)
                    # Leave the location in the rotation if we couldn't find a corresponding setting disabling it
                    current_location_enabled = True

                # Skip the rest of the loop if the current block's location setting has been explicitly disabled
                if not current_location_enabled:
                    continue

                # Get the URL from the current block to download
                url = find_ranked_key_in_dict(block, block_key_list)

                # If the URL is empty/None, skip the rest of the loop
                if not url:
                    continue

                # Preserve the catalog scheme and Kodi's TLS certificate verification.

                # Get just the file's name, without the Apple HTTP URL part
                file_name = url.split("/")[-1]

                # By default, we assume a local copy of the file doesn't exist
                exists_on_disk = False
                # Inspect the disk to see if the file exists in the download location
                local_file_path = os.path.join(addon.getSetting("download-folder"), file_name)
                if addon.getSetting("download-folder") and xbmcvfs.exists(local_file_path):
                    # Mark that the file exists on disk
                    exists_on_disk = True
                    # Overwrite the network URL with the local path to the file
                    url = local_file_path
                    xbmc.log("Video available locally, path is: {}".format(local_file_path), level=xbmc.LOGDEBUG)

                # If the file exists locally or we're not in offline mode, add it to the playlist
                if exists_on_disk or not self.force_offline:
                    xbmc.log("Adding video for location {} to playlist".format(location), level=xbmc.LOGDEBUG)
                    self.playlist.append(url)

            # Now that we're done building the playlist, shuffle and return to the caller
            shuffle(self.playlist)
            return self.playlist
        else:
            return None
