#!/usr/bin/python3
"""Media Dock stack-flow visualization with verified Gluetun VPN health."""
from __future__ import annotations

import concurrent.futures
import sys
from pathlib import Path

try:
    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, Gio, GLib, Gtk
except (ImportError, ValueError) as exc:
    sys.exit(f"GTK4 required: {exc}")

from config import default_config, load_config, resolve_url
from media_dock import tcp_reachable
from stack_health import get_vpn_report

STYLE = """
window.stack-flow { background: #101521; color: #eef2fb; }
headerbar { background: #192131; color: #fff; }
.flow-background { background: #101521; }
.flow-title { color: #f5f7fc; font-size: 27px; font-weight: 800; }
.flow-note { color: #9eafc9; font-size: 13px; }
.flow-section { background: #192235; border: 1px solid #33415b; border-radius: 17px; padding: 18px; }
.flow-heading { color: #f0f4fe; font-size: 16px; font-weight: 750; }
.flow-caption { color: #a9b7ce; font-size: 12px; }
button.flow-node { background: #26334b; color: #f3f5fb; border: 1px solid #445776;
                   padding: 9px 13px; border-radius: 12px; min-width: 132px; min-height: 63px; }
button.flow-node:hover { background: #334665; }
button.flow-node:focus { border-color: #9bb5ff; }
button.flow-selected { border-color: #b2c3ff; background: #304663; }
.flow-node-title { color: #f7f8fc; font-size: 13px; font-weight: 750; }
.flow-state { color: #9eaec4; font-size: 11px; }
.flow-green { color: #77e4ae; }
.flow-red { color: #fb8b92; }
.flow-amber { color: #f1ca76; }
.flow-arrow { color: #8297b9; font-size: 24px; }
.flow-detail { background: #1c2940; border-radius: 12px; padding: 14px; }
.flow-detail-title { font-size: 17px; color: #fff; font-weight: 750; }
.flow-detail-note { font-size: 13px; color: #c5d1e3; }
button.flow-action { color: #f4f7ff; background: #354f7a; border-radius: 10px; padding: 8px 14px; }
"""

# Schematic: flows express functional relationships, not a discovery of every
# Docker network, API integration, download path, or application setting.
NODES = {
    "viewer": ("Viewer", "Someone requests a movie or episode. This is a conceptual step."),
    "seerr": ("Seerr", "Accepts movie/TV requests and hands them to Radarr or Sonarr."),
    "managers": ("Sonarr / Radarr", "Sonarr manages TV and Radarr manages movies; they search/download/import media."),
    "manager_all": ("*arr managers", "Sonarr, Radarr and Lidarr manage content and request indexer definitions."),
    "search": ("Search", "Indexers tell the managers what releases are available."),
    "prowlarr": ("Prowlarr", "Synchronizes indexer settings to the *arr apps. Selected requests may use a Gluetun proxy; not automatically verified."),
    "indexers": ("Indexers", "External torrent/Usenet indexer services. Their exact URLs and proxy rules depend on your setup."),
    "http_proxy": ("HTTP proxy", "Selected Prowlarr indexer requests can be sent through Gluetun's HTTP proxy. Proxy configuration is not live-verified."),
    "flaresolverr": ("FlareSolverr", "Used by selected indexers to solve browser challenges. Your prior configuration placed it through Gluetun; the exact runtime route is not independently verified."),
    "qbittorrent": ("qBittorrent", "Torrent client. Its web UI being reachable does not prove its VPN route is working."),
    "gluetun": ("Gluetun", "VPN gateway. Green only when Docker reports the Gluetun healthcheck as healthy."),
    "surfshark": ("Surfshark VPN", "VPN service beyond Gluetun; this is the intended external tunnel, not an independent remote status probe."),
    "peers": ("Torrent peers", "Public P2P traffic should leave via the encrypted VPN when qBittorrent shares Gluetun's network."),
    "sabnzbd": ("SABnzbd", "Usenet client on your regular Docker network, as configured previously."),
    "usenet": ("Usenet provider", "Direct connection; SSL availability depends on SABnzbd configuration."),
    "downloads": ("Downloads", "Completed download folders where Sonarr/Radarr/Lidarr can import items."),
    "library": ("Media library", "Files are organized in movie, TV and music library folders."),
    "plex": ("Plex", "Serves imported files to your playback devices."),
    "lidarr": ("Lidarr", "Music library manager; can use download clients and/or additional automation."),
    "soularr": ("Soularr", "Soulseek-related music automation; exact job flow depends on the local setup."),
    "slskd": ("slskd", "Soulseek downloader; whether it uses a VPN should be inspected separately."),
    "soulseek": ("Soulseek network", "External Soulseek peers. Route not independently verified."),
    "phone": ("Devices / photos", "Photo backups from devices."),
    "immich": ("Immich", "Manages photos separately from Plex's video/music library."),
}

LANES = [
    ("01  Requests and playback", "Requests are handed to the media managers; downloads and imports happen on the lanes below.",
     ["viewer", "seerr", "managers", "library", "plex"]),
    ("02  Indexer lookup", "Prowlarr synchronizes indexer settings; this is not itself the download transport.",
     ["manager_all", "prowlarr", "indexers", "search"]),
    ("03  Selected indexer proxy path", "Only the configured proxy-enabled indexers take this route; proxy configuration is not probed.",
     ["prowlarr", "http_proxy", "gluetun", "indexers"]),
    ("04  FlareSolverr helper · reported VPN path", "FlareSolverr is optional and only used where configured; this pathway is schematic.",
     ["prowlarr", "flaresolverr", "gluetun", "indexers"]),
    ("05  Torrents · VPN path", "Gluetun health and qBittorrent's network namespace are tested separately.",
     ["managers", "qbittorrent", "gluetun", "surfshark", "peers"]),
    ("06  Usenet · direct network", "SABnzbd uses the ordinary network path unless you change your Docker configuration.",
     ["managers", "sabnzbd", "usenet", "downloads"]),
    ("07  Completed media", "Managers import completed files from download folders into the Plex libraries.",
     ["downloads", "managers", "library", "plex"]),
    ("08  Music / Soulseek", "This shows the supporting services, not a verified Soulseek VPN route.",
     ["lidarr", "soularr", "slskd", "soulseek"]),
    ("09  Photos · separate branch", "Immich is independent of the Sonarr/Radarr/Plex request pipeline.",
     ["phone", "immich"]),
]


def text_label(text, style=None):
    node = Gtk.Label(label=text, xalign=0)
    if style:
        node.add_css_class(style)
    return node


class StackFlow:
    def __init__(self):
        self.app = Gtk.Application(application_id="com.local.MediaDockFlow")
        self.app.connect("activate", self.activate)
        self.executor = concurrent.futures.ThreadPoolExecutor(max_workers=10)
        self.config = default_config()
        self.window = None
        self.node_labels = {}
        self.node_buttons = {}
        self.service_statuses = {}
        self.vpn_report = None
        self.selected = "gluetun"
        self.detail_name = None
        self.detail_note = None
        self.open_btn = None
        self.vpn_banner = None
        self.route_banner = None
        self.generation = 0

    def activate(self, app):
        if self.window:
            self.window.present()
            return
        provider = Gtk.CssProvider()
        provider.load_from_data(STYLE.encode("utf-8"))
        display = Gdk.Display.get_default()
        if display:
            Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.window = Gtk.ApplicationWindow(application=app, title="Media Dock · Stack Flow")
        self.window.add_css_class("stack-flow")
        self.window.set_default_size(1320, 860)
        self.window.set_size_request(650, 500)
        self.window.connect("close-request", self.close)
        hb = Gtk.HeaderBar()
        hb.set_title_widget(text_label("Media Dock   /   Stack Flow", "flow-heading"))
        refresh = Gtk.Button(label="↻  Refresh status")
        refresh.connect("clicked", lambda _: self.refresh())
        hb.pack_end(refresh)
        self.window.set_titlebar(hb)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.set_margin_top(22)
        root.set_margin_bottom(20)
        root.set_margin_start(24)
        root.set_margin_end(24)
        self.window.set_child(root)
        heading = text_label("How your media stack runs", "flow-title")
        root.append(heading)
        explanation = text_label("Schematic connections. Green/red app dots check web ports; Gluetun uses Docker health, not TCP reachability.", "flow-note")
        explanation.set_wrap(True)
        root.append(explanation)
        banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=22)
        self.vpn_banner = text_label("● Gluetun: checking…", "flow-amber")
        self.route_banner = text_label("● qBittorrent VPN route: checking…", "flow-amber")
        banner.append(self.vpn_banner)
        banner.append(self.route_banner)
        root.append(banner)

        scroller = Gtk.ScrolledWindow()
        scroller.set_vexpand(True)
        scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        root.append(scroller)
        groups = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        groups.add_css_class("flow-background")
        groups.set_margin_end(7)
        scroller.set_child(groups)
        for title, subtitle, steps in LANES:
            section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            section.add_css_class("flow-section")
            section.append(text_label(title, "flow-heading"))
            caption = text_label(subtitle, "flow-caption")
            caption.set_wrap(True)
            section.append(caption)
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            for i, key in enumerate(steps):
                if i:
                    arrow = text_label("→", "flow-arrow")
                    arrow.set_valign(Gtk.Align.CENTER)
                    row.append(arrow)
                row.append(self.make_node(key))
            section.append(row)
            groups.append(section)

        details = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        details.add_css_class("flow-detail")
        root.append(details)
        detail_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.detail_name = text_label("Select a component", "flow-detail-title")
        self.detail_name.set_hexpand(True)
        detail_row.append(self.detail_name)
        self.open_btn = Gtk.Button(label="Open web UI ↗")
        self.open_btn.add_css_class("flow-action")
        self.open_btn.connect("clicked", self.open_service)
        detail_row.append(self.open_btn)
        details.append(detail_row)
        self.detail_note = text_label("", "flow-detail-note")
        self.detail_note.set_wrap(True)
        details.append(self.detail_note)
        self.select("gluetun")
        self.refresh()
        GLib.timeout_add_seconds(20, self.tick)
        self.window.present()

    def make_node(self, key):
        button = Gtk.Button()
        button.add_css_class("flow-node")
        stack = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        title = text_label(NODES[key][0], "flow-node-title")
        state = text_label("●  Flow component", "flow-state")
        stack.append(title)
        stack.append(state)
        button.set_child(stack)
        button.connect("clicked", lambda _b, key=key: self.select(key))
        self.node_labels.setdefault(key, []).append(state)
        self.node_buttons.setdefault(key, []).append(button)
        return button

    def select(self, key):
        self.selected = key
        for name, buttons in self.node_buttons.items():
            for button in buttons:
                if key == name:
                    button.add_css_class("flow-selected")
                else:
                    button.remove_css_class("flow-selected")
        self.detail_name.set_text(NODES[key][0])
        desc = NODES[key][1]
        if key == "gluetun" and self.vpn_report:
            vpn = self.vpn_report["vpn"]
            desc += f"  Live status: {vpn.state.upper()}. {vpn.description}."
        elif key == "qbittorrent" and self.vpn_report:
            desc += "  " + self.vpn_report["route_description"] + "."
        self.detail_note.set_text(desc)
        apps = {svc["id"]: svc for svc in self.config["services"]}
        self.open_btn.set_sensitive(key in apps)

    def refresh(self):
        try:
            self.config = load_config()
        except ValueError:
            self.config = default_config()
        self.generation += 1
        gen = self.generation
        vpn_future = self.executor.submit(get_vpn_report,
            self.config.get("vpn_container", "gluetun"),
            self.config.get("torrent_container", "qbittorrent"))
        vpn_future.add_done_callback(lambda f: GLib.idle_add(self.vpn_updated, gen, f.result() if not f.exception() else None))
        apps = {svc["id"]: svc for svc in self.config["services"]}
        for key in self.node_labels:
            if key not in apps:
                continue
            svc = apps[key]
            url = resolve_url(svc["url"], self.config["server_host"])
            task = self.executor.submit(tcp_reachable, url)
            task.add_done_callback(lambda f, k=key: GLib.idle_add(self.port_updated, gen, k, f.result() if not f.exception() else False))

    def vpn_updated(self, generation, report):
        if generation != self.generation or self.window is None:
            return False
        self.vpn_report = report
        if report is None:
            self.set_banner(self.vpn_banner, "● Gluetun: unable to check", "amber")
            self.set_banner(self.route_banner, "● qBittorrent route: unknown", "amber")
            return False
        vpn = report["vpn"]
        self.set_banner(self.vpn_banner, f"● Gluetun: {vpn.state.upper()} — {vpn.description}", vpn.color)
        route = report["torrent_vpn_route"]
        route_color = "green" if route is True and vpn.state == "healthy" else "red" if route is False else "amber"
        self.set_banner(self.route_banner, "● qBit → Gluetun: " + ("VERIFIED" if route is True else "NOT SHARED" if route is False else "UNVERIFIED"), route_color)
        self.update_node("gluetun", vpn.state.upper(), vpn.color)
        self.update_node("surfshark", "VPN path" if vpn.state == "healthy" else "VPN unavailable" if vpn.state in ("unhealthy", "stopped") else "Not confirmed", vpn.color)
        self.select(self.selected)
        return False

    def set_banner(self, label, text, color):
        for css in ("flow-green", "flow-red", "flow-amber"):
            label.remove_css_class(css)
        label.set_text(text)
        label.add_css_class("flow-" + color)

    def update_node(self, key, text, color):
        for item in self.node_labels.get(key, []):
            for css in ("flow-green", "flow-red", "flow-amber"):
                item.remove_css_class(css)
            item.add_css_class("flow-" + color)
            item.set_text("●  " + text)

    def port_updated(self, generation, key, value):
        if generation != self.generation or self.window is None:
            return False
        # The torrent Web UI is *not* proof of safe routing.
        self.update_node(key, "UI reachable" if value else "UI no response", "green" if value else "red")
        return False

    def open_service(self, _button):
        svc = next((svc for svc in self.config["services"] if svc["id"] == self.selected), None)
        if not svc:
            return
        url = resolve_url(svc["url"], self.config["server_host"])
        try:
            Gio.AppInfo.launch_default_for_uri(url, None)
        except GLib.Error as exc:
            print(f"Could not open {url}: {exc}", file=sys.stderr)

    def tick(self):
        if self.window is None:
            return False
        self.refresh()
        return True

    def close(self, _win):
        self.window = None
        self.executor.shutdown(wait=False, cancel_futures=True)
        return False


if __name__ == "__main__":
    raise SystemExit(StackFlow().app.run(sys.argv))
