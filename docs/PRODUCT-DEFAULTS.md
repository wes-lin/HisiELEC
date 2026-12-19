# Board-verified product defaults

The application package and image overlay use project-owned defaults; never
copy userdata from a running box into a public image.

## Defaults integrated 2026-12-05

- HiSTB HEVC maximum coded size: 4096x2160 in both Kodi adapter and native
  video library. H.264 remains limited to 1920x1080. The existing UHD MMZ
  minimum remains unchanged. Tested on a 4096x1706 Main10 60fps source;
  short test showed native hardware frames and no new OOM, not full-film
  certification of all 4096 sources.
- Pinned Noto Sans CJK SC Regular font, SHA-256
  `2c76254f6fc379fddfce0a7e84fb5385bb135d3e399294f6eeb6680d0365b74b`,
  stored in `resources/fonts/` with its SIL OFL license. Kodi receives a
  regular font file named `hisielec-noto-cjk.ttf`; FreeType detects OTF content.
- Header separator U+2219 replaced with supported U+00B7.

## Contuary default skin, integrated 2026-12-09

The image ships the pinned Contuary skin `skin.contuary` 2.5.0 from
`https://github.com/kontell/skin.contuary` branch `omega`, commit
`0974a89cbe6a8e6a9992550848a1e4f4a004d233`. `scripts/build-contuary-skin.sh`
clones that exact commit, refuses a dirty tree, and stages a patched copy under
`$HISIELEC_WORK/contuary-build/addon`; the upstream checkout is never edited.
Patches live in `patches/contuary/` and are applied with `patch --forward`:

- `0001-settings-distribution-entry.patch` adds the HisiELEC settings entry to
  the skin's own settings panel and keeps the Event log item present but hidden.
- `0002-cjk-font-fallback.patch` repoints the default fontset at `arial.ttf`.
  Upstream's bundled `NotoSans-Regular.ttf` has 3176 glyphs and no Han
  characters, so Chinese labels render blank with it; the image's `arial.ttf`
  carries 34312 glyphs including full Han coverage.

`scripts/skin-contuary.py` asserts the addon id, version, `xbmc.gui` 5.17.0
requirement, the exact settings-panel patch state, and that no shipped XML
references `skin.estuary`. Every check fails the build rather than shipping a
half-patcher skin.

Fresh userdata selects `skin.contuary` with the `Arial` fontset. Estuary stays
installed and enabled as the fallback: Kodi resolves a failed skin load against
the built-in default name in `system/settings/settings.xml`, which must remain
`skin.estuary`. Removing Estuary would turn any Contuary load failure into a
fatal exit with no usable UI.

Selecting it in userdata is not enough on its own: the add-on must also be
enabled before Kodi loads the skin. See "First-boot skin enablement" below.

## Display standby only, no real suspend (2026-12-09)

The bundled remote is a USB 2.4G dongle (`BLE Remote KMA Dongle`). Its HID
nodes deliver keys, but the platform provides no working hardware wakeup path:
the dongle reports `power/wakeup=enabled` while its upstream controller
`/sys/bus/usb/devices/usb3/power/wakeup` stays `disabled`, and enabling only the
leaf is not enough. A real S3 suspend therefore strands the box with no way back
except cutting power.

Kodi derives its Suspend entry from logind's `CanSuspend`, so the policy is
turned off image-wide in `runtime/sleep-no-suspend.conf`, installed as
`/etc/systemd/sleep.conf.d/50-hisielec-no-suspend.conf`. With `AllowSuspend=no`
logind answers `na`, the entry disappears, and the only reachable sleep is the
designed display standby: Kodi Quit (status 0) runs `hisielec-standby.sh`, which
cuts TMDS, and `hisielec-powerd` starts Kodi again on the next power key.

`AllowSuspend=nob` is deliberately not used; it still permits root-level
suspend requests and this failure mode costs the remote entirely.

Operationally: never restart `systemd-logind` while Kodi is running. It owns the
device-access sessions, and a restart leaves the running Kodi holding evdev
descriptors that no longer receive events, so every remote key is silently lost
while volume keys (which bypass libinput) still work. Apply logind changes with
a full reboot, or restart `hisielec.service` afterwards so Kodi re-grabs the
devices.

`scripts/check-image-defaults.py` asserts the sleep and logind policy plus the
standby wiring in the prepared overlay. It runs in `assemble-image.sh` right
after the overlay is built, separately from `check-product-defaults.py`, because
the packaged application tree has no `/etc`.
## First-boot skin enablement (2026-12-10)

A fresh profile ships no Kodi add-on database, and Kodi enables an add-on only
through that database. Two approaches were tried and rejected before the current
one:

- Enabling through JSON-RPC from `enable-settings.sh`. Kodi must already render a
  skin before its RPC exists, so the first boot settled on Estuary; Contuary was
  only selectable afterwards.
- Seeding `Addons33.db` ahead of time. This hard-codes Kodi's table definitions,
  which drift between releases, and a schema mismatch makes Kodi discard the file.

The shipped solution uses Kodi's own manifest. `CAddonMgr::Init()` reads
`system/addon-manifest.xml`, and `CAddonDatabase::SyncInstalled()` inserts every
add-on listed there with `enabled=1` on the first scan. `Init()` runs before
`Application` loads the skin, so a listed skin is enabled in time for the very
first load. `configure-bookworm-skin.py` therefore appends:

```xml
<addon optional="true">skin.contuary</addon>
<addon optional="true">script.hisielec.settings</addon>
```

`optional="true"` is deliberate: Kodi enables the add-on on first scan, but the
user can still disable or switch away from it afterwards. A plain `<addon>` entry
would make the skin a mandatory system add-on.

Result on a freshly imaged board: the first `load skin from` line is already
`skin.contuary`, and `skin.contuary`, `skin.estuary` and
`script.hisielec.settings` are all `enabled=1` in the database. Estuary stays
listed in the upstream manifest because Kodi resolves a failed skin load against
the built-in default skin name.

`enable-settings.sh` remains only as a runtime backstop for the settings add-on
in case a user or an older image disabled it. `check-product-defaults.py` asserts
that both entries exist in the manifest and carry `optional="true"`.

## Build integration

`build-kodi.sh` applies project overlays and rebuilds the native video library
and Kodi. `package-prototype.py` stages the pinned Contuary skin, invokes
`configure-bookworm-skin.py`, copies project userdata defaults, and invokes
`check-product-defaults.py` before manifest generation. Image assembly consumes
that packaged application, runs `check-product-defaults.py` again, then builds
the overlay and runs `check-image-defaults.py` on it for the rootfs-level
policy (systemd units, logind, sleep).

Skin configuration is idempotent: Compact is recreated from unscaled Default,
so applying it again never rescales an already-compact set.

Run the artifact check:

```sh
python3 HisiELEC/scripts/check-product-defaults.py build/hisielec/bookworm/prototype
```

The check validates bundled font checksum/license, Compact sizes, header
geometry, default font/log settings and absence of personal WebDAV config.

## Privacy and upgrade behavior

Default sources contain only `/mnt/media/`; passwords, WebDAV sources, tokens,
SSH credentials and Wi-Fi credentials are not imported from the box. Keep
personal network sources as a separate private backup.

Existing userdata is not overwritten by launcher initialization, so a fresh
image gets these defaults while upgrades preserving userdata keep the user's
chosen font and log level. `Noto Compact` remains available to select manually.
No journald/rsyslog services, thumbnail-generation options or swap settings
were changed as part of this integration.
