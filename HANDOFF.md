# Media Dock | Current handoff

[Agent instructions](AGENTS.md) · [Roadmap](ROADMAP.md) · [Operator guide](README.md)

## Resume here

Initial code snapshot [658ca59](https://github.com/Medfordj88/media-dock/commit/658ca59beeb7b312a24a910a9da9ce5b98bf2eed) on relay-v0.6.0. The latest change at that snapshot adjusts service-card metric width. version.py reports 0.5.17. The relay remains experimental. Verify the actual installed version separately.

For a fresh Antigravity workspace:

```sh
git clone --branch relay-v0.6.0 https://github.com/Medfordj88/media-dock.git
cd media-dock
git status -sb
git log -5 --oneline
```

For an existing checkout, inspect local changes first. Fetch origin and compare HEAD with origin/relay-v0.6.0 before switching or pulling. Do not overwrite work in progress. Read AGENTS.md and ROADMAP.md. No prior chat is needed to start.

## Host and architecture

John develops on Zorin OS 18.2 with GNOME. The desktop runs a Docker media stack. A fresh workspace may lack Docker, GTK, a display, user systemd or the actual services. Missing integrations there do not establish a production failure.

| Area | Starting point and behavior |
| --- | --- |
| Dashboard | media_dock.py handles GTK4 cards, initial_discovery, discovery_done and user interaction. Preserve three equal columns at normal desktop width, compact I/O rates and readable qBittorrent VPN labels. |
| State | config.py and ~/.config/media-dock/config.json. Preserve custom URLs, drive shortcuts, ignored apps and preferences. |
| Operations | stack_health.py and the dashboard cover stack health. Automation Center is scoped to media-stack helpers and registered scripts. Docker updates have their own progress and cancellation controls. |
| Desktop | widget.py and wallpaper_widget.py cover widget work. Check monitor fallback and return under Xorg. Wayland can limit wallpaper placement. |
| Distribution | install.sh copies files to ~/.local/share/media-dock. updater.py uses release metadata from version.py and media-dock-linux.zip. Check installer coverage for new modules. |
| Remote | README.md describes Cloudflare Tunnel and Access. relay/agent.py and relay/worker.mjs implement a separate experimental pairing path. Review relay/README.md before touching authorization. |

## Verification and next session

Run from the repo root in a development checkout:

```sh
bash -n install.sh
python3 -m py_compile media_dock.py config.py updater.py stack_health.py widget.py wallpaper_widget.py relay/agent.py
(cd relay && node --check worker.mjs && node --test protocol.test.mjs)
git diff --check
```

On a graphical test host, launch with /usr/bin/python3 media_dock.py. Use a disposable profile for settings tests. Check refresh, long metrics, discovery decisions and restart persistence. Only run bash install.sh --no-deps when intentionally updating the local installation. It can refresh an enabled bridge.

### Latest work

Documentation bootstrap only. Reviewed repository sources and release notes. No desktop, Docker, relay deployment or upgrade tests performed. Suggested next step is the card regression check in ROADMAP.md. No active runtime defect was confirmed in this review.

Keep this section current with the change, verification results, unresolved issues and next action. Use Git history for older entries.
