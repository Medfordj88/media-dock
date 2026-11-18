# Media Dock 1.2 — launcher, Stack Flow and wallpaper widget

An in-place upgrade for the existing Media Dock application on Zorin OS 18.1. Your edited service links and preferences in `~/.config/media-dock/config.json` are preserved. It **does not change, restart, or create Docker containers**.

## Install / upgrade

1. Extract the ZIP in Downloads, replacing the old extracted folder if needed.
2. Open a terminal in the extracted `media-dock` folder.
3. Run `bash install.sh`. It checks for GTK4/PyGObject and Conky, installing missing packages through apt if required.
4. Open **Media Dock** from the Zorin app menu.

You now get four application menu entries:

- **Media Dock**: full native GTK4 clickable web launcher. Buttons for **Stack Flow**, **Floating widget**, and **Wallpaper widget**.
- **Media Dock Stack Flow**: scrollable, clickable schematic showing request routing, indexer lookup, torrents/VPN, direct Usenet, importing, music and Immich.
- **Media Dock Widget**: the previous movable, clickable *floating* GTK4 widget with an added Gluetun health indicator and Stack Flow button.
- **Media Dock Wallpaper Widget**: the new Conky desktop-layer readout, modeled on the earlier laptop clock. Shows Gluetun VPN and qBittorrent network path prominently, plus service reachability dots. It is **display-only** (not clickable)—use the GTK launcher or floating widget for shortcuts.

### Direct commands

```bash
# Start the true desktop-layer widget
/usr/bin/python3 ~/.local/share/media-dock/wallpaper_widget.py --start

# Stop it, without stopping your other Conky widgets
/usr/bin/python3 ~/.local/share/media-dock/wallpaper_widget.py --stop

# Start the widget automatically on login
/usr/bin/python3 ~/.local/share/media-dock/wallpaper_widget.py --enable-autostart

# Turn off startup (without stopping the running widget)
/usr/bin/python3 ~/.local/share/media-dock/wallpaper_widget.py --disable-autostart

# Open flow view
/usr/bin/python3 ~/.local/share/media-dock/flow_chart.py

# Text-only VPN status diagnostic
/usr/bin/python3 ~/.local/share/media-dock/stack_health.py
```

**Alternatively**, the full Media Dock launcher offers a **Wallpaper at login** checkbox in its top bar. Conky is launched from **Wallpaper widget** there. The default wallpaper location is top right, 48 pixels from the side and 90 from the top, editable in `~/.local/share/media-dock/wallpaper.conky`. To move it, change the Conky `alignment`, `gap_x`, and `gap_y` values and restart the widget. This is a translucent, unframed desktop readout rather than a clickable panel.

## What green/red/amber actually mean

| Indicator | Green | Red | Amber |
|---|---|---|---|
| **Gluetun** | Docker reports its **healthcheck is healthy** | Docker says **unhealthy** or **stopped/missing** | Docker inaccessible, starting, or no configured healthcheck |
| **qBittorrent → Gluetun** | Docker confirms qBittorrent shares Gluetun's network namespace **and** Gluetun is healthy | qBittorrent does not share Gluetun's network namespace | Docker route cannot be verified, or the namespace is shared but VPN health is not healthy |
| **Other apps** | Web port accepts a TCP connection | No TCP response | Haven't checked yet |

The Gluetun healthcheck is a **VPN connectivity health signal**, not independent proof of the external IP address or a full leak audit. The namespace check doesn't detect every application-level proxy route. A healthy Gluetun by itself **does not prove** qBittorrent is using it. Prowlarr's selected-indexer HTTP proxy, FlareSolverr, and slskd routes are shown as architectural notes; their exact app-specific proxy settings are not independently confirmed by these checks. App green dots indicate port reachability only, not full health or download completion.

The stack flow is a **schematic of expected roles**, not an automatically reconstructed Docker graph. In particular, Prowlarr synchronizes indexer definitions, while the *arr managers initiate searches, the download client fetches data, and the managers import it. Immich remains a separate photo branch.

### Docker access

The wallpaper/flow monitors use the read-only `docker inspect` command as your own logged-in user. They never request VPN keys, use sudo to run Docker, restart containers, or publish Gluetun's HTTP control API. If Docker responds **permission denied**, the VPN indicator is amber (unknown). You can test Docker access manually:

```bash
docker inspect --type container gluetun --format '{{.State.Health.Status}}'
```

If your container names differ, use **Media Dock → Server settings** to change the Gluetun and qBittorrent Docker container names. Access to the Docker socket is highly privileged, so do not change permissions or add yourself to the docker group without understanding that implication.

## GNOME / Zorin session

Like your laptop Conky clock, the wallpaper widget uses `own_window_type='desktop'` and a transparent background. For the most dependable wallpaper layering, choose the **Zorin Desktop on Xorg** login session. On Wayland, Conky can be floating or obscured depending on GNOME's compositor; that cannot be guaranteed by a GTK window. The existing clickable GTK widget remains available on either session.

## Refresh rate

- Wallpaper readout: 15 seconds via Conky.
- Stack Flow: 20 seconds and manual refresh button.
- Floating widget: 60 seconds.

## Uninstall

From the extracted ZIP folder run `bash uninstall.sh`. It stops **only** the Media Dock Conky widget, removes launchers and autostart, and keeps saved service preferences.

## Developer tests

```bash
python3 -m unittest discover -s tests -v
```

The GTK graphical view and Conky rendering need validation on your actual Zorin desktop. This build is tested statically and with unit tests, but Docker and the display server cannot be accessed from the packaging environment.


## OTA updates (GitHub Releases)

Media Dock now has a **Check updates** button in the GTK launcher. It also
checks for a new stable release in the background at most once per 24 hours.
It does **not** install code without asking. Once you accept, the updater:

1. Queries the latest stable release in `Medfordj88/media-dock`.
2. Downloads `media-dock-linux.zip` into a temporary folder.
3. Checks the downloaded archive against the SHA-256 digest published by GitHub.
4. Rejects oversized archives, paths outside `media-dock/`, symlinks and unexpected files.
5. Reinstalls the app without `sudo`, retaining `~/.config/media-dock/config.json`.
6. Keeps the previous app at `~/.local/share/media-dock-previous` for rollback.

Manual commands:

```bash
python3 ~/.local/share/media-dock/updater.py --check
python3 ~/.local/share/media-dock/updater.py --install
python3 ~/.local/share/media-dock/updater.py --rollback
```

The current launcher and Conky processes should be restarted after an upgrade.
No Docker containers are changed. The updater will not install missing system
packages during an upgrade; use `bash install.sh` if new dependencies are needed.

### GitHub releases and OTA updates

The private source repository is `Medfordj88/media-dock`. The first published
release is `v0.4.1`.

The `.github/workflows/release.yml` workflow runs tests on every push to
`main`. If the version in `version.py` does not yet have a release, it
packages the Linux application, creates the matching `vX.Y.Z` tag/release,
and uploads `media-dock-linux.zip` plus `SHA256SUMS`. Existing releases are
not replaced. For the next release, change `VERSION`, commit, and push to
`main`.

**Private repository:** Media Dock requires a locally authenticated GitHub
CLI to check and download releases. Run `sudo apt install gh` and then
`gh auth login` once on each Linux computer using the app. The updater uses
`gh api` and `gh release download` without storing credentials in app files.

Use the **Check updates** button in Media Dock or run:

```bash
python3 ~/.local/share/media-dock/updater.py --check
python3 ~/.local/share/media-dock/updater.py --install
```

Local `~/.config/media-dock/config.json`, VPN credentials, and Docker settings
are not committed to GitHub or included in release archives.

## v0.4.1 accessibility and layout fix

This version fixes unreadable navy-on-black toolbar controls under certain GTK themes,
moves primary actions into a high-contrast, wrapping toolbar, and displays all media
services in a compact responsive grid. Group labels remain visible on each tile.
The header is deliberately reserved for the app title and small icon actions.
Existing configuration and update behavior are unchanged.
