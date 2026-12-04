# Media Dock — Linux media server launcher and automation dashboard

A GTK4 launcher and control dashboard for Linux media servers. Media Dock can discover local containers, track user services, show basic music-pipeline health, and offer optional desktop widgets. Existing service links and preferences in `~/.config/media-dock/config.json` are preserved on upgrade. Nothing is installed, started, or stopped simply by opening the app; operational controls require explicit confirmation.

## Automation Center (v0.5.2)

Select **Media Dock → Automation center** to see scripts belonging to the
media stack, without a noisy inventory of GNOME background services or every
Docker container. The panel checks these locations without recursively scanning
container/application source trees:

- `~/docker/media-stack/` for top-level `.sh` and `.py` helpers.
- `~/docker/media-stack/scripts/`, `automation/`, `automations/`, `bin/`,
  and `tasks/` for immediate child script files.
- Scripts explicitly registered through **Add media script**, which can live
  elsewhere under the user's home directory.
- The `docker-weekly-update.service` maintenance job, shown read-only with
  status and journal logs if installed. Use **Docker updates** to run updates.

Unrelated user systemd services, Docker containers, and system units are **not
discovered or shown** in the Automation Center. The rest of Media Dock still
monitors Docker health and music services through its dedicated panels.

Discovering a script never executes it. Scripts must be user-owned `.sh` or
`.py` files within the user's home folder, and the **Enable run** action
explicitly registers a discovered script before the **Run** button appears.
Every run requires confirmation and saves output to
`~/.cache/media-dock/script-logs/`. The updater is intentionally read-only
in this window.

Existing user configuration and custom script registrations are preserved.
The application does not alter Docker Compose files, systemd jobs, or scripts.

### Publishing as a reusable app

Media Dock is built for *discovery first, control by explicit opt-in*, not as a
hard-coded copy of the original developer's home server. The current 12
popular media service links are a **starter catalog**, not a requirement:
users can edit those shortcuts independently of discovered containers.

A possible future **first-download setup assistant** will offer: hardware/
storage preflight, existing-server import or fresh Docker installation,
select-your-own-apps presets, Compose configuration preview, secure permissions,
VPN routing tests, persistence/backups, upgrades, and rollback. That setup
assistant is intentionally a separate optional module, **not implemented
or advertised as working in v0.5.0**. Nothing today silently installs or
reconfigures another person's media stack.

## v0.5.1 — cancellation and stalled Docker updater detection

The Docker updates window now checks the **actual updater process** every second,
even if a surviving child keeps the pseudo-terminal open. This fixes the window
remaining locked when the updater was terminated externally. It shows elapsed
time and time since the last output, warns after 90 seconds of silence, and has a
**Cancel update** button with confirmation, SIGTERM of the updater process group,
and SIGKILL escalation after 8 seconds. Canceling a partially deployed update
does not roll back containers.

Progress now moves forward through image checking, pulling, and container
deployment/readiness rather than regressing to download stage when late messages
mention a downloaded image. Silence is reported as silence, not success.

**Important: the GUI is not the service updater.** For an existing locally
installed update script, enforce an external deadline around every potentially
hanging `docker compose up --wait` invocation using GNU coreutils `timeout`.
Docker Compose's `--wait-timeout` covers its *readiness wait*, not every possible
CLI/client hang. The recommended guarded pattern is:

```bash
if timeout --signal=TERM --kill-after=20s 300s \
    docker compose --progress plain up -d --no-build --pull never \
        --wait --wait-timeout 240; then
    echo "Deployment completed"
else
    result=$?
    echo "Deployment failed or timed out (exit ${result})" >&2
    exit 1
fi
```

The local updater is user-managed and **is not silently overwritten by an
app release**. Apply this change to your installed updater separately and
verify the Bash syntax, Compose configuration, and the scheduled service status.
This same deadline must apply when the systemd timer runs unattended.

## Docker container updates (new in v0.4.5)

Use **Media Dock → Docker updates** to monitor Compose-managed containers
found on the local Docker host. The panel shows
the weekly systemd timer's next run and last result, live container health,
and a per-service update display. **Update now** requests confirmation,
then runs the existing `/usr/local/bin/update-docker-stacks` script in
a pseudo-terminal so Docker Compose can emit its real interactive progress.
When Docker does not report a percentage, the progress indicator pulses
instead of inventing one.

**View weekly logs** reads the last 180 journal entries for
`docker-weekly-update.service`; while a scheduled update is running, the
display refreshes automatically. The weekly service and timer remain
independent of the GUI. The updater script's existing flock lock prevents
two simultaneous runs. The new panel does not install the updater or the
systemd timer and does not itself change the schedule.

The optional **Update now** action requires an existing executable updater script
at `/usr/local/bin/update-docker-stacks` and an account already permitted
to run Docker. For automatic updates, the existing systemd service and timer
must also be installed. The dashboard uses no sudo or password-storage
shortcut. **Back up application databases and verify restore procedures
before enabling automatic upgrades**; the bundled GUI does not back up
databases, validate compatibility, or automatically roll back failures.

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

Media Dock has a **Check updates** action in the hamburger menu. It also
checks for a new stable release in the background on every fresh launch and
once every 24 hours while the launcher remains open.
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

After an approved update installed through the launcher, Media Dock automatically
restarts itself. Separately running widgets and Conky processes may need a manual restart.
No Docker containers are changed. The updater will not install missing system
packages during an upgrade; use `bash install.sh` if new dependencies are needed.

### Publishing your GitHub repository

The GitHub connector currently can't create a new repository. To do the initial
publish on a computer with `git` and `gh` installed:

```bash
sudo apt install git gh
# From the extracted media-dock folder:
gh auth login
bash publish.sh                # creates a private repo, commits and pushes a tag
# or explicitly: bash publish.sh --public
```

The script uses the authenticated GitHub account `Medfordj88`, creates the
`media-dock` repository if it doesn't exist, pushes the source to `main`, and
pushes a `vX.Y.Z` tag. GitHub Actions runs tests and attaches a packaged ZIP to
the release. For later versions, edit `version.py`, commit, and push a matching
new tag. Do not replace an existing tagged release in place.

**Private repository:** GitHub Releases require authentication. Keep GitHub CLI
signed in on this computer with `gh auth login`; the updater uses `gh api` and
`gh release download` without storing a GitHub personal access token.
**Public repository:** public GitHub Releases can be checked without `gh`.
Only code is included. Local `~/.config/media-dock/config.json`, VPN credentials
and Docker settings are never included in the repository or release archive.

## v0.4.1 accessibility and layout fix

This version fixes unreadable navy-on-black toolbar controls under certain GTK themes,
moves primary actions into a high-contrast, wrapping toolbar, and displays all media
services in a compact responsive grid. Group labels remain visible on each tile.
The header is deliberately reserved for the app title and small icon actions.
Existing configuration and update behavior are unchanged.

## v0.4.2 — Drives & folders at the bottom of Media Dock

Below the media service tiles, the main dashboard now shows **Drives & folders**.
It lists **Home**, **Downloads** (if present), **File system**, mounted storage
volumes (internal, USB, NTFS, exFAT, Linux filesystems), and mounted network
shares such as SMB/NFS. Locations accessible through the desktop's GVFS FUSE
mount directory are detected where available. Mounts are rescanned on startup,
on demand via **Refresh drives**, and periodically. These tiles open the folder
in your normal file manager with **Open ↗**.

Use **+ Pin folder** to browse to any mounted directory (for example `/mnt/media`,
`/srv/media`, or a media library beneath your home directory), give it a friendly
label, and keep it in the bottom section. Pins are saved in your existing
`~/.config/media-dock/config.json` file under `folder_shortcuts`; if a pinned
mount disappears, the shortcut stays listed as **Unavailable**, with Open disabled
until the directory exists again. Unpinning a shortcut never deletes the folder.

The app never mounts/unmounts drives or changes file permissions. Unmounted
volumes and network locations not accessible to the current account cannot be
opened until they are mounted in Linux Files or configured as a mount.

The drive list belongs only to the main Media Dock dashboard, not the Conky
wallpaper panel. The wallpaper remains dedicated to monitoring status.

## v0.4.3 legacy updater compatibility

Media Dock v0.4.1 used a strict, verified update archive allowlist. v0.4.2
introduced `drive_shortcuts.py` and the older updater correctly rejected it.
The v0.4.3 release places mounted-drive helpers in the existing `config.py`
module and the release ZIP uses only the old manifest. The drives section
remains at the bottom of the dashboard. The release job rejects unexpected
archive entries to prevent future incompatible OTA packages.

## v0.4.4 storage shortcuts cleanup

The dashboard shows only detected mounted drives, network shares, and explicit
pins. Generic Home, Downloads, File System, and the GVFS mount root no longer
appear automatically; those locations can still be pinned if wanted.
Known mounts `/mnt/plexmedia` and `/mnt/plexmedia2` display as Plex Media 1
and Plex Media 2, overriding generic disk names such as New Volume.


## ChatGPT integration

Media Dock can poll a private Google spreadsheet and send explicitly queued movie
and all-season TV requests to local Seerr. No public port or OpenAI API key is
needed. This is an optional integration; existing launchers remain unchanged.

### One-time setup on the media server

1. Create a private Google spreadsheet with a tab named `Requests`. Set A1:H1
   to exactly the following columns (one per cell):
   `request_id, type, title, year, quality, seasons, status, result`.
2. In Google Cloud Console, enable the Google Sheets API in a project, create a
   dedicated service account and download its JSON key. Share only the request
   spreadsheet with the service account's email as an editor. Never publish it
   or share credentials in chat. Keep the spreadsheet private and limit editors.
3. Install the optional system packages:
   ```bash
   sudo apt install python3-google-auth python3-requests
   mkdir -p ~/.config/media-dock
   install -m 600 /path/to/downloaded-service-account.json ~/.config/media-dock/google-service-account.json
   ```
   Remove unneeded downloaded copies after verifying the protected file.
4. In Seerr Settings > General, locate the API key. Media Dock connects only
   to local Seerr at http://127.0.0.1:5055/api/v1. Do not paste the key into chat.
5. Open Media Dock > Settings > Configure ChatGPT / Seerr bridge. Enter the
   spreadsheet ID (between /d/ and the next slash in its URL), local credential
   path, Seerr key and polling interval. Enable and save.
6. Test with a single known movie, then request more. For example, paste this
   tab-separated row into A2 (leaving the last cell blank):
   ```text
   test-001	movie	Home Alone	1990	standard		queued
   ```

The existing ChatGPT Google Drive connection can append rows once you provide
the spreadsheet URL. Ask ChatGPT to queue only the media you explicitly want
requested. Recommendations alone should never trigger requests.

### Queue protocol

- Unique request_id, type movie or tv, exact title, four-digit release/first-air
  year, quality standard or 4k, seasons blank for movies or all for TV.
- Only status queued is actionable. Do not sort, delete, edit or move existing
  rows while the worker is enabled; append new rows at the bottom.
- Results: submitted (accepted by Seerr, not necessarily approved/downloaded),
  available, duplicate, review, or processing (claimed, outcome not yet known).
  Partially available shows and ambiguous matches require manual review.
- Before requeuing review/processing rows, disable the worker and verify the
  outcome in Seerr. No destructive operations, direct downloads, or arbitrary
  commands are accepted from the sheet.
- The service runs while the UI is closed during the user session. For startup
  before login, systemd user lingering must be configured separately if desired.
- Check logs with `journalctl --user -u media-dock-chatgpt-bridge.service -n 50`.
  Disable the bridge in Settings to stop processing; credentials are stored in
  private local files. Never commit them. Revoke the service account key and
  rotate the Seerr key if exposed.

## Browser remote access

Media Dock can launch native web dashboards through a named outbound Cloudflare
Tunnel. Android, iOS, and desktop browsers use Cloudflare Access sign-in. Each
service uses its own hostname so root-relative URLs, application cookies, and
WebSocket connections stay on that service's origin.

### Prepare Cloudflare and the host

1. Use a domain in your Cloudflare account. Create a locally managed named
   tunnel and add a DNS route to it for the portal and each service hostname.
   Create a **self-hosted Access application for the entire hostname** of each
   route, with HTTPS, an identity provider, and a user allow policy. Give each
   application its own audience. Avoid Bypass and Service Auth policies. Add a
   Cloudflare cache bypass for these hostnames if you have a cache rule.
2. Install `cloudflared`, Caddy, PyJWT and cryptography. On Ubuntu-based
   hosts, `python3-jwt` and `python3-cryptography` provide the Python modules.
   Media Dock starts its own Caddy instance with the admin API disabled. If
   installing a Caddy package on a host without an existing Caddy service,
   keep the packaged default web service disabled.
3. Copy the tunnel's UUID-named credential JSON into
   `~/.config/media-dock/` with mode 0600. Media Dock needs the tunnel
   credential file, not the account-level Cloudflare certificate. The file
   is named `<tunnel UUID>.json`.
4. Verify each app still requires its own login when accessed from
   `127.0.0.1`. Disable any native localhost authentication exception before
   allowing that app remotely. The proxy forwards native authentication and
   never logs into an app on the user's behalf.

[Cloudflare Tunnel setup](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/)
[Cloudflare Access applications](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/)

### Configure Media Dock

Open **Settings → Configure browser remote access**, or edit
`~/.config/media-dock/remote-access.json`. Use the hostname and audience for
each Access application. Both Cloudflare and the local service allowlist
must permit an identity. Listing a service is opt-in.

```json
{
  "team": "your-access-team",
  "tunnel": "a98b175e-ccc4-40ec-81c7-69e7fe20f0a1",
  "portal": {
    "host": "dock.example.com",
    "audience": "replace-with-the-portal-application-audience",
    "users": ["owner@example.com"]
  },
  "services": [
    {
      "name": "Radarr",
      "host": "radarr.example.com",
      "port": 7878,
      "audience": "replace-with-the-radarr-application-audience",
      "users": ["owner@example.com"],
      "native_auth_verified": true
    }
  ]
}
```

Add Sonarr on port 8989 and Seerr on port 5055 using their own hostnames,
audiences and permission lists. Upstreams are limited to local HTTP ports.

```bash
/usr/bin/python3 ~/.local/share/media-dock/config.py --remote-enable
/usr/bin/python3 ~/.local/share/media-dock/config.py --remote-check
journalctl --user -u media-dock-remote.service -n 50
```

Re-run `--remote-enable` to apply saved changes. The user service starts at
login, restarts on failure, and lets `cloudflared` reconnect to Cloudflare.
Use `--remote-disable` to stop it. On the host the gateway, auth handler,
and tunnel metrics listen only on loopback, on ports 8765–8767. Existing
Docker port exposure is governed by the host and router configuration.

Visit the portal HTTPS URL to sign in and open an authorized app. Use
**Add to Home Screen** on iOS Safari or the browser's **Install app** action
where offered. The portal polls tunnel status after a disruption. It serves
the portal, status and install assets only after authentication. Native
dashboards may present their own sign-in and browser-specific behavior.


## Flight Recorder (0.6.0)

Open **Flight Recorder** in the main dashboard. The local systemd user service
starts after installation and normally runs even when the dashboard is closed.
It runs during the user session; recording before login requires separately
configured systemd user lingering. Stop recording from the panel to opt out;
that preference is preserved on upgrades. Start recording to resume.

The timeline records Docker lifecycle/health events from the daemon's limited
recent event buffer, observed container state/image/network/restart changes,
mount appearance/disappearance, local disk space threshold crossings (10% free),
boot ID changes, and SHA-256 fingerprints of readable user-owned Compose files
identified by container labels. Snapshots are sampled every 60 seconds plus
probe time; Docker events are polled about every 10 seconds plus probe time.
Missing coverage is marked unknown rather than as an outage. History before
installation or while the recorder was off is not guaranteed. Rapid changes
between snapshots or events evicted from Docker's buffer may be missed.

Mark as working saves a user-asserted reference, not a verified end-to-end health
check. Compare known-good shows the observed items that changed. Correlation,
application-specific failure diagnosis, automated repairs, remote access and
configuration restoration are not part of this recorder release.

Data remains in a private local SQLite file under
`~/.local/state/media-dock/flight-recorder/`. No API credentials, environment
variables, raw Compose contents, healthcheck logs, or external telemetry are
collected. Local paths, container names and image IDs are retained; treat the
database as private. Event rows are pruned to 90 days and 100,000 records;
SQLite's configured page cap is about 250 MiB at the default page size (temporary
journals are separate). Known-good and latest snapshots remain until replaced.
Uninstall stops the service but keeps history. Delete that directory manually
only after stopping the recorder if you want to erase its history.

Diagnostics: `journalctl --user -u media-dock-flight-recorder.service -n 50`.
The recorder never modifies Docker containers, volumes, or Compose files.
