# Media Dock roadmap

[Current handoff](HANDOFF.md) · [Contributor workflow](AGENTS.md)

Goal: manage a Linux media server from a compact desktop dashboard without needing a terminal for routine operations. Keep local control useful with remote features disabled.

## Implemented baseline

See [version.py](version.py) for the detailed release history. These entries describe repository behavior. Deployment on a particular machine requires separate verification.

| Version | Capability |
| --- | --- |
| 0.4.x | Launchers, VPN monitoring, wallpaper, mounted drives, pinned folders, OTA and Docker update progress |
| 0.5.0–0.5.2 | Media automation, music pipeline health, stalled update recovery and restricted script discovery |
| 0.5.3–0.5.11 | Dashboard and settings cleanup, live service metrics, scheduled update checks, approved restart and cumulative release notes |
| 0.5.12–0.5.14 | Compact three-column cards and shared VPN labels |
| 0.5.15 | New Docker web app suggestions on launch and refresh, approval, deferral, ignore and Games launchers |
| 0.5.16 | Optional private Sheets queue for ChatGPT to Seerr requests with duplicate detection |
| 0.5.17 | Optional Cloudflare browser access, per-service permissions and installable portal |

## Suggested validation order

These are proposed checks, not confirmed bugs or release dates. Mark a check complete with evidence and link the relevant change or test result.

### 1. Desktop regression pass

- [ ] Exercise the latest card width adjustment with large download, upload and disk values. Confirm three equal columns, legible units, complete tooltips and no qBittorrent address clipping.
- [ ] Introduce a test Docker web app. Verify add, defer, ignore, repeat refresh and restart. Preserve manually edited launchers and avoid duplicates or overlapping dialogs.
- [ ] Check Stack Flow and wallpaper placement after disconnecting and restoring a selected display. Record Xorg and Wayland results separately.

### 2. Pairing relay preview on relay-v0.6.0

The single-host preview includes desktop pairing, a shared app selection list and native dashboard navigation. Treat [relay/README.md](relay/README.md) as the detailed test plan.

- [ ] Run protocol checks and validate pairing expiry, one-time use, reconnect and revocation on an isolated deployment.
- [ ] Verify default native login enforcement and explicit pairing-only consent per app. Check denial for unselected apps, unknown apps remaining status-only and access after revocation.
- [ ] Exercise redirects, cookies, WebSockets, origin boundaries, two-host isolation and capacity. Record supported apps and limitations.
- [ ] Keep experimental relay changes out of stable OTA until release gates pass and release is authorized.

### 3. Upgrade and operations

- [ ] Test fresh install and upgrade with custom links, drive pins, ignored apps and enabled widgets. Confirm restart and cumulative changelog after skipping versions.
- [ ] In a disposable stack, test Docker update cancellation, stalled recovery and retry. Confirm script discovery never executes a helper.
- [ ] Verify optional Seerr duplicate handling and that disabled integrations remain disabled across reinstall.

## Planning rules

Keep roadmap items tied to observable outcomes. Add new requests here with scope and acceptance checks. Move completed work to the implemented section with a version or commit. Keep unmerged branch experiments separate until reviewed.
