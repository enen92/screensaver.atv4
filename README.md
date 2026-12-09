# Aerial (screensaver.atv4)

Apple TV Aerial screensavers for Kodi 19 (Matrix) and later. The proposed 3.0.6 update restores playback on Kodi 21.2 (Omega). Version 3.0.6 was confirmed working on an NVIDIA SHIELD Android TV device running Kodi 21.2 and Android TV 11 on 2026-12-09.

[Changelog](changelog.txt)

## Install or update

1. Download `screensaver.atv4-3.0.6.zip` from the [tested contributor fork release](https://github.com/ImmacularIT/screensaver.atv4/releases/tag/v3.0.6) while this update is under review. Use the add-on ZIP asset, not GitHub's automatically generated source-code ZIP.
2. In Kodi, enable **Settings → System → Add-ons → Unknown sources** if required to install ZIP files from this trusted source.
3. Go to **Add-ons → Install from zip file** and choose the downloaded ZIP. You can install over an existing Aerial version to retain your settings and offline videos.
4. Select **Settings → Interface → Screensaver → Screensaver mode → Aerial** if it is not already selected.
5. If Apple videos fail to stream, complete the one-time certificate setup below, restart Kodi and select **Preview**.

The 3.0.6 package has been tested from the contributor's fork; availability from the official Kodi repository requires review and acceptance by the maintainer and Team Kodi.

## Apple HTTPS certificate setup (Kodi 21.2 / NVIDIA SHIELD)

If Kodi displays **Playback failed — One or more items failed to play**, and `kodi.log` shows cURL error 60 or Python `CERTIFICATE_VERIFY_FAILED: unable to get local issuer certificate` for `sylvan.apple.com`, the device may not trust Apple's certificate chain. Aerial 3.0.6 includes a fingerprint-verified Apple Root CA and a reversible setup tool. SSL certificate and hostname verification remain enabled.

### One-time configuration

1. Install Aerial **3.0.6** or later.
2. Open **Settings → Interface → Screensaver → Settings** (with Aerial selected), or open the Aerial add-on information page and choose **Configure**.
3. In the **Aerial Screensavers** category, find **Apple HTTPS certificate**, below General Settings.
4. Select **Configure Apple certificate for Kodi streaming**.
5. Read the warning: this optional action extends the trust store for **all Kodi HTTPS connections**, not only Aerial. Accept if you want to proceed.
6. Wait for the confirmation: *Apple certificate verified and Kodi CA bundle configured. Fully exit and restart Kodi, then preview Aerial.*
7. **Fully quit Kodi and relaunch it.** Returning to the SHIELD home screen alone may leave Kodi running. If necessary use Android TV's Settings → Apps → Kodi → Force stop, then reopen Kodi.
8. Select **Settings → Interface → Screensaver → Preview**. Start with HEVC, 4K and HDR disabled (1080p H.264). Enable HEVC, 4K and HDR as supported by your hardware after playback succeeds. Leave Local files only disabled for streaming.

No root access, Android system certificate changes, manual PEM conversions or Kodi upgrade are required. If you already configured the certificate successfully and playback works, you do not need to repeat setup for this release. After a Kodi upgrade, you may rerun setup to rebuild the combined bundle from that version's original CA store.

### What changes on your device

- The bundled Apple Root CA is verified against Apple's published SHA-256 fingerprint. The tool performs a real, hostname-verified TLS handshake with `sylvan.apple.com` before making configuration changes.
- It preserves the built-in Kodi CA bundle byte-for-byte, including UTF-8 certificate names, and adds only the verified Apple root if absent. The combined trust anchors are checked against the original set.
- It creates `special://masterprofile/aerial-cacerts.pem` and configures `special://masterprofile/advancedsettings.xml` using Kodi's supported `network/catrustfile` option:

```xml
<advancedsettings>
    <network>
        <catrustfile>special://masterprofile/aerial-cacerts.pem</catrustfile>
    </network>
</advancedsettings>
```

This example illustrates the added setting, not a replacement for existing XML. The tool preserves existing settings and makes a uniquely named `advancedsettings.xml.aerial-*.bak` backup if it changes an existing file. It refuses to overwrite an unrelated custom CA bundle. On NVIDIA SHIELD, the master profile is normally `/storage/emulated/0/Android/data/org.xbmc.kodi/files/.kodi/userdata/`. Kodi's default certificate file and Android's system trust store are not modified.

Python catalog updates and offline downloads use the included Apple trust anchor only for HTTPS requests to the exact Apple Aerial host; other hosts retain normal trust handling. Apple Root CA is a private Apple trust anchor, so extending Kodi-wide trust is opt-in. See [certificate provenance](resources/certs/README.txt), [Apple PKI](https://www.apple.com/certificateauthority/public/) and [Kodi SSL certificates](https://kodi.wiki/view/SSL_certificates).

### Undo the configuration

Before uninstalling Aerial, open the same **Apple HTTPS certificate** section, choose **Remove Apple certificate configuration**, confirm and fully restart Kodi. This removes Aerial's `catrustfile` setting and leaves other settings intact. The generated PEM file may remain on disk but is no longer configured. If removing manually, remove only the `catrustfile` entry pointing to `aerial-cacerts.pem`, or restore your appropriate backup after reviewing any later settings changes. Do not remove unrelated settings or certificates.

### Troubleshooting

| Symptom | Action |
| --- | --- |
| ASCII decoding error at byte 35721 / 0xc5 | Upgrade from 3.0.5 to 3.0.6 and rerun certificate setup. |
| Setup says certificate verification failed | Check device date/time, network and `kodi.log`. Do not bypass SSL verification. |
| Existing custom CA bundle detected | Setup will not overwrite it. Ask the administrator of that bundle to add the verified Apple root if appropriate. |
| Setup succeeds but playback still fails | Fully quit and reopen Kodi; enable debug logging and inspect cURL errors and `[Aerial]` messages. Try 1080p H.264 first. |
| Catalog refresh fails | Disable **Try to update the video list from Apple** to use the included catalog. This does not disable certificate checks. |
| HTTP 403/404 | Report the affected URL and format; this is distinct from certificate failure. |

Logs can be found under `special://logpath/kodi.log`. Remove private paths, credentials and other sensitive information before posting an issue.

## Release 3.0.6

- Restored HTTPS streaming; corrected the certificate installer for non-ASCII labels in Kodi 21.2.
- Preserved all 124 original scenes and 586 video URLs, location settings and offline functionality.
- 24 automated regression tests passed, including validation of the actual Kodi 21.2 CA bundle (145 original trust anchors, 146 after adding Apple Root CA). A live Apple TLS 1.3 handshake succeeded.
- Real-world playback confirmed by the contributor on NVIDIA SHIELD with Kodi 21.2. Other platforms, every individual URL and resolution/HDR combination, and availability of the older Apple manifest have not all been verified.

## Build and test

Run `python -m unittest discover -s tests -v`, `python -m tools.check_kodi_ca` (requires internet access to fetch the pinned upstream CA file), and `python tools/build_zip.py`. The output is `dist/screensaver.atv4-3.0.6.zip`. The original upstream publishing workflows are unchanged in this proposal. Its legacy Matrix checker was observed to fail before add-on validation under Python 3.7; the contributor's separate repair build passed.

## Plugin Features

- JSON-based video playlist fetching and playback
  - Custom JSON by default to include all scenes Apple ever published
  - Configurable to download the latest Apple JSON on each run
- Display Power Management Signaling (DPMS) configurable
  - When the display is supposed to go to sleep, pause/stop the Aerials video and turn the display off or put it into standby via HDMI CEC
- Choose from playback of:
  - HEVC H.265 or AVC H.264 codec (H.264 default)
  - 4K or 1080p resolution (1080p default)
  - High Dynamic Range (HDR) Dolby Vision or Standard Dynamic Range (SDR default)
- Filtering of videos by location/scene
- Offline caching of selected video quality
  - Download location by location or all at once
  - Full offline mode to prevent all network calls, using only local videos and JSON
  - Checksum validation to prevent unnecessary re-downloading of cached videos
- Custom JSON file count and gigabytes per quality level:
  - H.264 1080P SDR: 122 files, 39.4GB
  - H.265 1080P SDR: 116 files, 24.5GB
  - H.265 1080P HDR: 116 files, 37.8GB
  - H.265 4K SDR: 116 files, 48.9GB
  - H.265 4K HDR: 116 files, 75.3GB

## Aerials History
- When the Apple TV first came out with Aerials screensavers, Apple published a [V1 JSON manifest](http://a1.phobos.apple.com/us/r1000/000/Features/atv/AutumnResources/videos/entries.json) with all the different videos. Locations featured San Francisco, New York, China, Hong Kong, Greenland, Dubai, Los Angeles, and others. They were published in 1080p H.264 format
  - This JSON also included a `timeOfDay` key indicating if the video was shot during the day or night 
  - Later on, Apple changed the URL to a [V2 JSON manifest](http://a1.v2.phobos.apple.com.edgesuite.net/us/r1000/000/Features/atv/AutumnResources/videos/entries.json). As of March 2021, V1 and V2 contents are identical
- Later on in October 2018, Apple published a large refresh of Aerials in 4K resolution with HDR color space and in a more modern H.265 "HEVC" codec. 
  - While this included re-colored, extended versions of some of the original set of videos, it also retired others.
- Through the rest of 2018 and up until the beginning of 2020, Apple continued to release new 4K HDR Aerials scenes. 20+ underwater vistas, new scenes from existing locations, and globe-spanning shots from the International Space Station are all now included.
- At some point, Apple started vending the JSON manifest at a [new URL](https://sylvan.apple.com/Aerials/resources.tar) and bundled into a tarball `resources.tar`. (Thanks to the [other](https://github.com/JohnCoates/Aerial/issues/463#issuecomment-423128752) big Aerials project for this)
  - As part of this update, Apple removed the `timeOfDay` key so this plugin's filtering based on time of day is no longer possible without manually adding JSON keys for each scene
  - The new JSON contained new URLs for the original videos, possibly behind a Content Delivery Network (CDN). For example, a Greenland video's URL changed from http://a1.phobos.apple.com/us/r1000/000/Features/atv/AutumnResources/videos/comp_GL_G004_C010_v03_6Mbps.mov to http://a1.v2.phobos.apple.com.edgesuite.net/us/r1000/000/Features/atv/AutumnResources/videos/comp_GL_G004_C010_v03_6Mbps.mov (adding `.v2` and `.edgesuite.net`)
- [Benjamin Mayo](https://github.com/benjaminmayo) published a [Google Doc](https://docs.google.com/spreadsheets/d/1bboTohF06r-fafrImTExAPqM9m6h2m2lgJyAkQuYVJI/edit?usp=sharing) with a historical record of all the Aerials videos and links to all their different variants (H264, HDR, 4K, etc.) and also hosts a [website](https://bzamayo.com/watch-all-the-apple-tv-aerial-video-screensavers) for streaming all the different options
  - Videos added to Apple's catalog after January 2020 don't seem to be reflected here, as of January 2022
- Apple started appending the tvOS version number to the URL of the tarball, so as of 2022-01-01 and tvOS 15 [this URL](https://sylvan.apple.com/Aerials/resources-15.tar) is the link to get the latest `entries.json`

# Screenshots

![Screenshot1](resources/screenshots/screenshot-01.jpg)

![Screenshot2](resources/screenshots/screenshot-02.jpg)

![Screenshot3](resources/screenshots/screenshot-03.jpg)

![Screenshot4](resources/screenshots/screenshot-04.jpg)

