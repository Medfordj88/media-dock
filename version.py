"""Release metadata. Add CHANGELOG notes and bump VERSION before publishing."""
VERSION = "0.6.0"
REPOSITORY = "Medfordj88/media-dock"
RELEASE_ASSET = "media-dock-linux.zip"


# User-facing notes shipped with every release, including offline OTA updates.
CHANGELOG = {
    "0.6.0": (
        "Introduced Flight Recorder: persistent local event history for Docker, mounts, disk space, system and Compose changes.",
        "Search and filter recorded events, mark a known-good reference and compare subsequent observations.",
        "Background user service with local retention and explicit stop/start controls.",
    ),
    "0.5.17": (
        "Optional browser remote access through an outbound Cloudflare Tunnel.",
        "Per-service Cloudflare Access permissions and an installable Media Dock web dashboard.",
    ),
    "0.5.16": (
        "Optional ChatGPT-to-Seerr integration using a private Google Sheets queue.",
        "Background movie and TV request processing, exact matching and duplicate detection.",
    ),
    "0.5.15": (
        "Discover locally published Docker web apps on launch and during dashboard refreshes.",
        "Approve, defer or ignore new app suggestions; existing launchers stay unchanged.",
        "Added a Games category and automatic ROMarr and RomM launcher suggestions.",
    ),
    "0.5.14": (
        "Shortened the shared VPN network indicator to prevent qBittorrent name and address clipping.",
        "Reduced metrics panel width while preserving full readings in tooltips.",
    ),
    "0.5.13": (
        "Restored three service cards per row with equal column widths.",
        "Constrained live usage labels so readings cannot expand cards or wrap units.",
    ),
    "0.5.12": (
        "Moved live network and disk readings into the upper-right of service cards.",
        "Restored compact service cards to fit more launchers on screen.",
    ),
    "0.5.11": (
        "Added a version-by-version changelog to the update completion popup.",
        "Shows changes from skipped releases as well as the latest version.",
    ),
    "0.5.10": ("Restored the update completion popup after automatic restart.",),
    "0.5.9": ("Check for updates on every launch and every 24 hours while running.",),
    "0.5.8": ("Automatically restart Media Dock after an approved app update.",),
    "0.5.7": (
        "Added live network download/upload and disk read/write rates to service cards.",
        "Refresh I/O metrics every five seconds; identify shared VPN traffic.",
    ),
    "0.5.6": ("Moved the hamburger menu beside the dashboard heading.",),
    "0.5.5": ("Moved wallpaper-at-login into Settings and cleaned up dashboard controls.",),
    "0.5.4": ("Combined launcher, settings, refresh and update controls into a hamburger menu.",),
    "0.5.3": ("Moved the update check beside the reachability indicator.",),
    "0.5.2": ("Restricted Automation Center discovery to media-stack scripts and the scheduled updater.",),
    "0.5.1": ("Added Docker update cancellation and recovery for stalled processes.",),
    "0.5.0": (
        "Added the Automation Center with opt-in script controls and music pipeline monitoring.",
        "Improved Docker Compose discovery and compatibility with older OTA installers.",
    ),
    "0.4.5": ("Added a Docker update dashboard with live progress.",),
    "0.4.4": ("Improved drive discovery and Plex media drive labels.",),
    "0.4.3": ("Restored OTA compatibility with v0.4.1 while preserving drive shortcuts.",),
    "0.4.2": ("Added mounted drive cards and pinned folders.",),
    "0.4.1": ("Added the launcher, VPN monitoring, Conky wallpaper and OTA updates.",),
}


def changes_between(previous, current):
    """Return documented releases newer than previous, newest first."""
    def key(value):
        parts = str(value).removeprefix("v").split(".")
        if len(parts) != 3 or not all(p.isascii() and p.isdigit() for p in parts):
            raise ValueError("Invalid stable version")
        return tuple(map(int, parts))
    try:
        before, after = key(previous), key(current)
    except ValueError:
        return []
    return [(version, CHANGELOG[version])
            for version in sorted(CHANGELOG, key=key, reverse=True)
            if before < key(version) <= after]
