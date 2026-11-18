#!/usr/bin/python3
"""Media Dock: native GTK4 launcher for self-hosted web apps on Linux."""

from __future__ import annotations

import concurrent.futures
import json
import subprocess
import time
import copy
import socket
import sys
import uuid
import webbrowser
from pathlib import Path
from urllib.parse import urlsplit

try:
    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, Gio, GLib, Gtk, Pango
except (ImportError, ValueError) as exc:
    sys.exit(
        "Media Dock requires GTK4 Python bindings. On Zorin/Ubuntu, run:\n"
        "  sudo apt install python3-gi gir1.2-gtk-4.0\n"
        f"Details: {exc}"
    )

from drive_shortcuts import combine_shortcuts, discover_volumes, validate_folder_path

from config import (
    ACCENTS, APP_NAME, CONFIG_FILE, GROUPS, load_config, resolve_url,
    save_config, validate_server_host, validate_service_url, default_config,
)

CSS = """
/* Explicit foregrounds: GTK themes may otherwise make dark buttons nearly invisible. */
window { background: #10141e; color: #f3f6fc; }
headerbar { background: #182133; color: #f5f7fc; border-bottom: 1px solid #38465b; box-shadow: none; }
headerbar button, headerbar button label, headerbar button image { color: #f5f7fc; }
headerbar button { border-radius: 9px; background: #27364c; min-height: 32px; min-width: 34px; }
headerbar button:hover { background: #3b526e; }
button { color: #eef4ff; }
button label { color: inherit; }
.brand { color: #f7f9ff; font-size: 18px; font-weight: 750; }
.subbrand { color: #bbc9df; font-size: 12px; }
.page-title { font-size: 25px; font-weight: 750; color: #f7f9ff; }
.page-subtitle { font-size: 13px; color: #b2c3d9; }
.section-title { color: #ecf1fa; font-size: 16px; font-weight: 700; }
.section-count { color: #b1bfd4; font-size: 12px; }
.search-field { border-radius: 11px; min-height: 40px; background: #1e2b3d; border: 1px solid #576b85; color: #fff; caret-color: #fff; }
.search-field:focus { border-color: #94abff; }
.pill { color: #e4edfb; background: #2b3a51; border: 1px solid #4d607e; padding: 6px 12px; border-radius: 15px; }
.quick-actions { margin-top: 2px; }
button.media-action { min-height: 42px; padding: 8px 13px; border-radius: 10px; border: 1px solid #627d9d;
                      background: #2d4567; color: #ffffff; font-size: 14px; font-weight: 650; box-shadow: none; }
button.media-action label { color: #ffffff; }
button.media-action:hover { background: #41628b; border-color: #98b7d9; }
button.media-action:focus-visible { outline: 2px solid #a4c7ff; outline-offset: 2px; }
checkbutton.wallpaper-autostart { color: #f5f7ff; font-size: 13px; }
checkbutton.wallpaper-autostart label { color: #f5f7ff; }
checkbutton.wallpaper-autostart check { background: #283951; border: 1px solid #a2b5d1; }
.grid-note { color: #9fafc7; font-size: 12px; }
.service-card { background: #1d293b; border-radius: 13px; border: 1px solid #415470; padding: 13px; }
.service-card:hover { background: #293a52; border-color: #87a4c9; }
.card-title { color: #ffffff; font-size: 16px; font-weight: 700; }
.card-url { color: #c4d0e0; font-size: 12px; }
.card-group { color: #93b8e7; font-size: 11px; font-weight: 650; }
.badge { border-radius: 10px; min-width: 38px; min-height: 38px; font-weight: 800; font-size: 15px; }
.badge-orange { color: #ffd79e; background: #5b3b26; }
.badge-coral { color: #ffd3c6; background: #59313a; }
.badge-violet { color: #ddceff; background: #3f345e; }
.badge-blue { color: #c2e0ff; background: #27486a; }
.badge-green { color: #baf3d2; background: #244a43; }
.badge-cyan { color: #b9f7fb; background: #22525e; }
.badge-pink { color: #ffd2ec; background: #5c3655; }
.status { color: #d3dded; font-size: 12px; }
.status-up { color: #8cf2c3; }
.status-down { color: #ffa8aa; }
button.launch-button { min-height: 35px; min-width: 72px; border-radius: 9px; background: #3d5c86; color: #ffffff; border: 1px solid #6580aa; }
button.launch-button label { color: #ffffff; }
button.launch-button:hover { background: #527aaf; }
button.edit-button { color: #d9e5f7; border: none; box-shadow: none; background: transparent; min-width: 34px; min-height: 34px; }
button.edit-button:hover { color: #fff; background: #405775; }
.dialog-bg { background: #192536; color: #f5f8ff; padding: 24px; }
.form-heading { color: #fff; font-size: 17px; font-weight: 700; }
.form-label { color: #e1e9f8; font-size: 13px; }
.form-help { color: #becce0; font-size: 13px; }
.error-text { color: #ffa8a8; font-size: 12px; }
.empty-note { color: #d0dbee; font-size: 14px; }
.drive-area { padding-top: 17px; border-top: 1px solid #53637b; }
.drive-name { color: #ffffff; font-size: 15px; font-weight: 700; }
.drive-path { color: #bfcee4; font-size: 12px; }
.drive-help { color: #b9c8e0; font-size: 12px; }
.drive-online { color: #86efbe; font-size: 12px; }
.drive-offline { color: #ffb6b6; font-size: 12px; }
.drive-card { background: #202d40; padding: 11px; border: 1px solid #4d6481; border-radius: 11px; }
button.drive-open { background: #385a84; border: 1px solid #6584aa; border-radius: 9px; color: #fff; min-height: 35px; min-width: 70px; }
button.drive-open label { color: #fff; }
button.drive-open:hover { background: #547aa5; }
button.drive-add { background: #2d4567; color: #fff; border: 1px solid #7895b4; min-height: 39px; border-radius: 10px; }
button.drive-add label { color: #fff; }

"""


def tcp_reachable(url: str) -> bool:
    """Quick port check: reachable means listening, not full app health."""
    try:
        parts = urlsplit(url)
        port = parts.port or (443 if parts.scheme == "https" else 80)
        with socket.create_connection((parts.hostname, port), timeout=0.75):
            return True
    except (OSError, ValueError, TypeError):
        return False


def label(text: str, css: str | None = None, xalign: float = 0.0) -> Gtk.Label:
    result = Gtk.Label(label=text, xalign=xalign)
    if css:
        result.add_css_class(css)
    return result


class MediaDock:
    def __init__(self):
        self.app = Gtk.Application(application_id="com.local.MediaDock")
        self.app.connect("activate", self.activate)
        self.executor = concurrent.futures.ThreadPoolExecutor(max_workers=6)
        self.config_error = None
        try:
            self.config = load_config()
        except ValueError as exc:
            # Preserve a malformed file so users can fix it; do not overwrite.
            self.config = default_config()
            self.config_error = str(exc)
        self.window = None
        self.search = None
        self.groups_box = None
        self.status_summary = None
        self.status_widgets = {}
        self.statuses = {}
        self.update_button = None
        self.update_check_active = False
        self.drive_volumes = []
        self.drive_cards = None
        self.drives_refresh_button = None
        self.drives_refresh_active = False
        self.drives_last_checked = 0

    def run(self, argv):
        return self.app.run(argv)

    def activate(self, app):
        if self.window:
            self.window.present()
            return
        display = Gdk.Display.get_default()
        if display:
            provider = Gtk.CssProvider()
            provider.load_from_data(CSS.encode("utf-8"))
            Gtk.StyleContext.add_provider_for_display(
                display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
        self.window = Gtk.ApplicationWindow(application=app, title=APP_NAME)
        self.window.set_default_size(1080, 760)
        self.window.set_size_request(600, 420)
        self.window.connect("close-request", self.on_close)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.window.set_child(root)
        header = Gtk.HeaderBar()
        header.set_show_title_buttons(True)
        header_title = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        header_title.append(label("Media Dock", "brand"))
        header_title.append(label("Home media stack", "subbrand"))
        header.set_title_widget(header_title)

        # Keep the header lean; long actions live in a high-contrast toolbar
        # that can wrap instead of being clipped by GNOME's title buttons.
        refresh = Gtk.Button.new_from_icon_name("view-refresh-symbolic")
        refresh.set_tooltip_text("Refresh service reachability")
        refresh.connect("clicked", lambda _: self.refresh_statuses())
        header.pack_end(refresh)

        settings = Gtk.Button.new_from_icon_name("emblem-system-symbolic")
        settings.set_tooltip_text("Server settings")
        settings.connect("clicked", lambda _: self.edit_server())
        header.pack_end(settings)

        add_btn = Gtk.Button.new_from_icon_name("list-add-symbolic")
        add_btn.set_tooltip_text("Add a launcher")
        add_btn.connect("clicked", lambda _: self.edit_service())
        header.pack_end(add_btn)
        self.window.set_titlebar(header)

        toolbar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=11)
        toolbar.set_margin_top(19)
        toolbar.set_margin_bottom(9)
        toolbar.set_margin_start(22)
        toolbar.set_margin_end(22)
        root.append(toolbar)
        intro = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        intro.set_valign(Gtk.Align.CENTER)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        text.append(label("Your media, one click away.", "page-title"))
        text.append(label("Quick links to the apps you already run on your server.", "page-subtitle"))
        intro.append(text)
        self.status_summary = label("Checking services…", "pill")
        self.status_summary.set_halign(Gtk.Align.END)
        self.status_summary.set_hexpand(True)
        intro.append(self.status_summary)
        toolbar.append(intro)

        actions = Gtk.FlowBox()
        actions.add_css_class("quick-actions")
        actions.set_selection_mode(Gtk.SelectionMode.NONE)
        actions.set_min_children_per_line(1)
        actions.set_max_children_per_line(5)
        actions.set_column_spacing(10)
        actions.set_row_spacing(8)
        actions.set_homogeneous(False)

        def action(label_text, tooltip, handler):
            button = Gtk.Button(label=label_text)
            button.add_css_class("media-action")
            button.set_tooltip_text(tooltip)
            button.connect("clicked", handler)
            actions.append(button)
            return button

        action("Floating widget", "Open the floating clickable shortcut panel", lambda _: self.open_widget())
        action("Stack Flow", "See the media pipeline and VPN routing", lambda _: self.launch_tool("flow_chart.py"))
        action("Wallpaper widget", "Start the Conky wallpaper monitor", lambda _: self.launch_tool("wallpaper_widget.py", "--start"))
        self.update_button = action("Check updates", "Check GitHub Releases for a verified update", lambda _: self.check_updates(manual=True))
        autostart = Gtk.CheckButton(label="Wallpaper at login")
        autostart.add_css_class("wallpaper-autostart")
        autostart.set_tooltip_text("Start the Conky wallpaper panel after login")
        autostart.set_active((Path.home() / ".config/autostart/media-dock-wallpaper.desktop").exists())
        autostart.connect("toggled", self.toggle_wallpaper_autostart)
        actions.append(autostart)
        toolbar.append(actions)

        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text("Search Plex, Seerr, downloads, music…")
        self.search.add_css_class("search-field")
        self.search.connect("search-changed", lambda _: self.render_services())
        toolbar.append(self.search)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_vexpand(True)
        root.append(scroll)
        self.groups_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.groups_box.set_margin_top(3)
        self.groups_box.set_margin_bottom(20)
        self.groups_box.set_margin_start(22)
        self.groups_box.set_margin_end(22)
        scroll.set_child(self.groups_box)

        if self.config_error:
            notice = label(
                "Config issue: running temporary defaults. Your config file was not changed.",
                "error-text"
            )
            toolbar.append(notice)
            notice.set_tooltip_text(self.config_error)

        self.render_services()
        self.refresh_statuses()
        self.refresh_drives()
        GLib.timeout_add_seconds(60, self.periodic_refresh)
        self.window.present()
        GLib.timeout_add_seconds(3, self.auto_check_updates)

    def launch_tool(self, filename: str, *arguments: str):
        script = Path(__file__).with_name(filename)
        try:
            Gio.Subprocess.new(["/usr/bin/python3", str(script), *arguments], Gio.SubprocessFlags.NONE)
        except GLib.Error as exc:
            print(f"Could not launch {filename}: {exc}", file=sys.stderr)

    def open_widget(self):
        self.launch_tool("widget.py")

    def auto_check_updates(self):
        """Check at most once daily without blocking the GTK event loop."""
        stamp = Path.home() / ".cache/media-dock-update-check.json"
        try:
            last = json.loads(stamp.read_text(encoding="utf-8")).get("checked_at", 0)
            if time.time() - float(last) < 86400:
                return False
        except (OSError, ValueError, TypeError):
            pass
        try:
            stamp.parent.mkdir(parents=True, exist_ok=True)
            stamp.write_text(json.dumps({"checked_at": time.time()}), encoding="utf-8")
        except OSError:
            pass
        self.check_updates(manual=False)
        return False

    def check_updates(self, manual=False):
        if self.update_check_active:
            return
        self.update_check_active = True
        if self.update_button:
            self.update_button.set_sensitive(False)
            self.update_button.set_label("Checking…")

        def work():
            from updater import inspect_release, latest_release
            return inspect_release(latest_release())

        future = self.executor.submit(work)
        future.add_done_callback(lambda f: GLib.idle_add(
            self.show_update_result, f, manual
        ))

    def show_update_result(self, future, manual):
        self.update_check_active = False
        if self.update_button:
            self.update_button.set_sensitive(True)
            self.update_button.set_label("Check updates")
        if self.window is None:
            return False
        try:
            meta = future.result()
        except Exception as exc:
            if manual:
                self.show_update_message("Update check failed", str(exc))
            return False
        if not meta["available"]:
            if manual:
                self.show_update_message("Up to date", f"Media Dock {meta['current']} is current.")
            return False
        dialog, content = self.create_dialog(
            "Media Dock update available",
            f"Installed: {meta['current']}    Latest: {meta['latest']}\n"
            "Download from your GitHub Releases and verify its SHA-256 before installing?",
            480,
        )
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        actions.set_halign(Gtk.Align.END)
        later = Gtk.Button(label="Later")
        later.connect("clicked", lambda _: dialog.close())
        actions.append(later)
        install = Gtk.Button(label="Install verified update")
        install.add_css_class("suggested-action")
        install.connect("clicked", lambda _: (dialog.close(), self.install_update()))
        actions.append(install)
        content.append(actions)
        dialog.present()
        return False

    def install_update(self):
        if self.update_button:
            self.update_button.set_sensitive(False)
            self.update_button.set_label("Updating…")

        def work():
            script = str(Path(__file__).with_name("updater.py"))
            return subprocess.run(["/usr/bin/python3", script, "--install"],
                                  capture_output=True, text=True, timeout=120)

        future = self.executor.submit(work)
        future.add_done_callback(lambda f: GLib.idle_add(self.show_install_result, f))

    def show_install_result(self, future):
        if self.update_button:
            self.update_button.set_sensitive(True)
            self.update_button.set_label("Check updates")
        try:
            result = future.result()
            if result.returncode:
                self.show_update_message("Update failed", result.stderr.strip() or "Check the updater output.")
            else:
                self.show_update_message("Update installed", "Restart Media Dock and the widget to use the new version.\n" + result.stdout.strip())
        except Exception as exc:
            self.show_update_message("Update failed", str(exc))
        return False

    def show_update_message(self, heading, message):
        dialog, content = self.create_dialog(heading, message, 470)
        close = Gtk.Button(label="OK")
        close.set_halign(Gtk.Align.END)
        close.connect("clicked", lambda _: dialog.close())
        content.append(close)
        dialog.present()

    def toggle_wallpaper_autostart(self, button):
        from wallpaper_widget import AUTOSTART, enable_autostart
        try:
            if button.get_active():
                enable_autostart()
            else:
                AUTOSTART.unlink(missing_ok=True)
        except OSError as exc:
            print(f"Could not change wallpaper autostart: {exc}", file=sys.stderr)
            button.set_active(not button.get_active())

    def on_close(self, _window):
        self.executor.shutdown(wait=False, cancel_futures=True)
        return False

    def periodic_refresh(self):
        if self.window is None:
            return False
        self.refresh_statuses()
        if time.time() - self.drives_last_checked > 110:
            self.refresh_drives()
        return True

    def service_url(self, service):
        return resolve_url(service["url"], self.config["server_host"])

    def render_services(self):
        if not self.groups_box:
            return
        while child := self.groups_box.get_first_child():
            self.groups_box.remove(child)
        self.status_widgets = {}
        query = self.search.get_text().casefold().strip() if self.search else ""
        services = [s for s in self.config["services"] if query in (
            s["name"] + " " + s.get("group", "") + " " + self.service_url(s)
        ).casefold()]
        if not services:
            empty = label("No launchers match. Try a different search.", "empty-note")
            empty.set_margin_top(32)
            empty.set_halign(Gtk.Align.CENTER)
            self.groups_box.append(empty)
        else:
            grid = Gtk.FlowBox()
            grid.set_selection_mode(Gtk.SelectionMode.NONE)
            grid.set_homogeneous(True)
            grid.set_column_spacing(12)
            grid.set_row_spacing(12)
            grid.set_min_children_per_line(1)
            grid.set_max_children_per_line(4)
            grid.set_activate_on_single_click(False)
            for service in services:
                grid.append(self.make_card(service))
            self.groups_box.append(grid)
        self.render_drive_section()
        self.update_summary()

    def render_drive_section(self):
        """Always placed after the service tiles inside the main scroll area."""
        section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        section.add_css_class("drive-area")
        section.set_margin_top(18)

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        headings = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        headings.set_hexpand(True)
        headings.append(label("Drives & folders", "section-title"))
        hint = label(
            "Mounted drives and network shares appear automatically. Pin your favorite folders below.",
            "drive-help"
        )
        hint.set_wrap(True)
        hint.set_max_width_chars(65)
        headings.append(hint)
        top.append(headings)
        section.append(top)

        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        pin = Gtk.Button(label="+ Pin folder")
        pin.add_css_class("drive-add")
        pin.connect("clicked", lambda _: self.pin_folder())
        controls.append(pin)
        refresh = Gtk.Button(label="Refresh drives")
        refresh.add_css_class("drive-add")
        refresh.set_sensitive(not self.drives_refresh_active)
        refresh.connect("clicked", lambda _: self.refresh_drives())
        self.drives_refresh_button = refresh
        controls.append(refresh)
        section.append(controls)

        grid = Gtk.FlowBox()
        grid.set_selection_mode(Gtk.SelectionMode.NONE)
        grid.set_homogeneous(True)
        grid.set_column_spacing(11)
        grid.set_row_spacing(11)
        grid.set_min_children_per_line(1)
        grid.set_max_children_per_line(4)
        self.drive_cards = grid
        section.append(grid)
        self.groups_box.append(section)
        self.populate_drive_cards()

    def populate_drive_cards(self):
        grid = self.drive_cards
        if grid is None:
            return
        while child := grid.get_first_child():
            grid.remove(child)
        pinned = self.config.get("folder_shortcuts", [])
        places = combine_shortcuts(pinned, self.drive_volumes)
        for item in places:
            grid.append(self.make_drive_card(item))

    def make_drive_card(self, item):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        card.add_css_class("drive-card")
        card.set_size_request(207, 100)
        title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        icon = {
            "drive": "drive-harddisk-symbolic", "network": "network-server-symbolic",
            "folder": "folder-symbolic", "home": "user-home-symbolic",
        }.get(item["kind"], "folder-symbolic")
        icon_widget = Gtk.Image.new_from_icon_name(icon)
        icon_widget.set_pixel_size(23)
        title_row.append(icon_widget)
        name = label(item["name"], "drive-name")
        name.set_hexpand(True)
        name.set_ellipsize(Pango.EllipsizeMode.END)
        name.set_tooltip_text(item["name"])
        title_row.append(name)
        card.append(title_row)
        path_label = label(item["path"], "drive-path")
        path_label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        path_label.set_tooltip_text(item["path"])
        card.append(path_label)
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=7)
        available = bool(item.get("available", False))
        footer.append(label("● Mounted" if available else "● Unavailable",
                            "drive-online" if available else "drive-offline"))
        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        footer.append(spacer)
        if item.get("pinned"):
            remove = Gtk.Button.new_from_icon_name("list-remove-symbolic")
            remove.add_css_class("edit-button")
            remove.set_tooltip_text("Unpin folder (does not delete any files)")
            remove.connect("clicked", lambda _, p=item["path"]: self.unpin_folder(p))
            footer.append(remove)
        opener = Gtk.Button(label="Open ↗")
        opener.add_css_class("drive-open")
        opener.set_sensitive(available)
        opener.set_tooltip_text("Open this location in Files" if available else "This location is not mounted")
        opener.connect("clicked", lambda _, path=item["path"]: self.open_folder(path))
        footer.append(opener)
        card.append(footer)
        return card

    def refresh_drives(self):
        if self.drives_refresh_active:
            return
        self.drives_refresh_active = True
        if self.drives_refresh_button:
            self.drives_refresh_button.set_sensitive(False)
        try:
            future = self.executor.submit(discover_volumes)
        except RuntimeError:
            self.drives_refresh_active = False
            return
        future.add_done_callback(lambda f: GLib.idle_add(self.drives_done, f))

    def drives_done(self, future):
        self.drives_refresh_active = False
        self.drives_last_checked = time.time()
        if self.drives_refresh_button:
            self.drives_refresh_button.set_sensitive(True)
        try:
            self.drive_volumes = future.result()
        except Exception as exc:
            print(f"Media Dock drive discovery failed: {exc}", file=sys.stderr)
        if self.window is not None:
            self.populate_drive_cards()
        return False

    def open_folder(self, path: str):
        folder = Path(path)
        if not folder.is_dir():
            self.show_update_message("Drive not available", f"Mount the drive or reconnect the share before opening:\n{path}")
            return
        try:
            Gio.AppInfo.launch_default_for_uri(folder.as_uri(), None)
        except (GLib.Error, ValueError) as exc:
            self.show_update_message("Could not open Files", str(exc))

    def unpin_folder(self, path: str):
        changed = copy.deepcopy(self.config)
        changed["folder_shortcuts"] = [
            item for item in changed.get("folder_shortcuts", [])
            if item.get("path") != path
        ]
        try:
            save_config(changed)
        except OSError as exc:
            self.show_update_message("Could not unpin folder", str(exc))
            return
        self.config = changed
        self.populate_drive_cards()

    def pin_folder(self):
        dialog, content = self.create_dialog(
            "Pin a folder or mounted drive",
            "Pick a folder to show at the bottom of Media Dock. This creates a shortcut only; nothing is moved or mounted.",
            490,
        )
        name = self.add_field(content, "Display name", "", "e.g. Media library")
        path = self.add_field(content, "Folder path", "", "/mnt/media")
        browse = Gtk.Button(label="Browse folders…")
        browse.set_halign(Gtk.Align.START)
        content.append(browse)

        def browse_folder(_):
            chooser = Gtk.FileChooserNative.new(
                "Choose folder", dialog, Gtk.FileChooserAction.SELECT_FOLDER,
                "Select", "Cancel",
            )

            def selected(native, response):
                if response == Gtk.ResponseType.ACCEPT:
                    selected_file = native.get_file()
                    if selected_file and selected_file.get_path():
                        path.set_text(selected_file.get_path())
                native.destroy()

            chooser.connect("response", selected)
            chooser.show()

        browse.connect("clicked", browse_folder)
        error = label("", "error-text")
        error.set_wrap(True)
        error.set_visible(False)
        content.append(error)
        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        buttons.set_halign(Gtk.Align.END)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda _: dialog.close())
        buttons.append(cancel)
        save = Gtk.Button(label="Pin folder")
        save.add_css_class("suggested-action")
        buttons.append(save)
        content.append(buttons)

        def do_pin(_):
            try:
                location = validate_folder_path(path.get_text())
                title = name.get_text().strip() or Path(location).name or "Folder"
                if len(title) > 64:
                    raise ValueError("Please use a display name under 65 characters.")
                changed = copy.deepcopy(self.config)
                pins = changed.setdefault("folder_shortcuts", [])
                for item in pins:
                    if item.get("path") == location:
                        item["name"] = title
                        break
                else:
                    pins.append({"id": uuid.uuid4().hex, "name": title, "path": location})
                save_config(changed)
            except (ValueError, OSError) as exc:
                error.set_text(str(exc))
                error.set_visible(True)
                return
            self.config = changed
            self.populate_drive_cards()
            dialog.close()

        save.connect("clicked", do_pin)
        dialog.present()

    def make_card(self, service):
        sid = service["id"]
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        card.add_css_class("service-card")
        card.set_size_request(218, 121)
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        mark = label(str(service.get("mark") or service["name"][:2]).upper(), "badge", 0.5)
        accent = str(service.get("accent", "blue"))
        mark.add_css_class("badge-" + (accent if accent in ACCENTS else "blue"))
        mark.set_valign(Gtk.Align.START)
        top.append(mark)
        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        info.set_hexpand(True)
        info.set_valign(Gtk.Align.CENTER)
        service_name = label(service["name"], "card-title")
        service_name.set_ellipsize(Pango.EllipsizeMode.END)
        info.append(service_name)
        address = self.service_url(service)
        parts = urlsplit(address)
        short = parts.netloc + (parts.path if parts.path not in ("/", "") else "")
        url_label = label(short, "card-url")
        url_label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        url_label.set_max_width_chars(35)
        url_label.set_tooltip_text(address)
        info.append(url_label)
        info.append(label(service.get("group", "Tools"), "card-group"))
        top.append(info)
        card.append(top)

        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        footer.set_valign(Gtk.Align.END)
        status = label("● Checking", "status")
        state = self.statuses.get(sid)
        self.set_status_label(status, state)
        footer.append(status)
        self.status_widgets[sid] = status
        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        footer.append(spacer)
        edit_btn = Gtk.Button.new_from_icon_name("document-edit-symbolic")
        edit_btn.add_css_class("edit-button")
        edit_btn.set_tooltip_text(f"Edit {service['name']}")
        edit_btn.connect("clicked", lambda _, s=service: self.edit_service(s))
        footer.append(edit_btn)
        open_btn = Gtk.Button(label="Open ↗")
        open_btn.add_css_class("launch-button")
        open_btn.connect("clicked", lambda _, s=service: self.open_service(s))
        footer.append(open_btn)
        card.append(footer)
        return card

    def set_status_label(self, widget, state):
        widget.remove_css_class("status-up")
        widget.remove_css_class("status-down")
        if state is True:
            widget.set_text("● Reachable")
            widget.add_css_class("status-up")
        elif state is False:
            widget.set_text("● No response")
            widget.add_css_class("status-down")
        else:
            widget.set_text("● Checking")

    def update_summary(self):
        total = len(self.config["services"])
        online = sum(self.statuses.get(s["id"]) is True for s in self.config["services"])
        if self.status_summary:
            self.status_summary.set_text(f"{online}/{total} reachable")

    def refresh_statuses(self):
        for service in self.config["services"]:
            sid = service["id"]
            self.statuses[sid] = None
            if sid in self.status_widgets:
                self.set_status_label(self.status_widgets[sid], None)
            url = self.service_url(service)
            try:
                future = self.executor.submit(tcp_reachable, url)
            except RuntimeError:
                continue
            future.add_done_callback(lambda f, sid=sid, url=url: GLib.idle_add(
                self.status_done, sid, url, f.result() if not f.exception() else False
            ))
        self.update_summary()

    def status_done(self, sid, checked_url, reachable):
        current = next((s for s in self.config["services"] if s["id"] == sid), None)
        if current is None or self.service_url(current) != checked_url:
            return False
        self.statuses[sid] = reachable
        if sid in self.status_widgets:
            self.set_status_label(self.status_widgets[sid], reachable)
        self.update_summary()
        return False

    def open_service(self, service):
        url = self.service_url(service)
        try:
            Gio.AppInfo.launch_default_for_uri(url, None)
        except GLib.Error:
            webbrowser.open(url)

    def create_dialog(self, heading: str, subtitle: str, width=450):
        dialog = Gtk.Window(title=heading, transient_for=self.window, modal=True)
        dialog.set_default_size(width, -1)
        main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=15)
        main.add_css_class("dialog-bg")
        dialog.set_child(main)
        main.append(label(heading, "form-heading"))
        if subtitle:
            explanation = label(subtitle, "form-help")
            explanation.set_wrap(True)
            main.append(explanation)
        return dialog, main

    def add_field(self, main, title, value="", placeholder=""):
        holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        holder.append(label(title, "form-label"))
        entry = Gtk.Entry()
        entry.set_text(value)
        if placeholder:
            entry.set_placeholder_text(placeholder)
        holder.append(entry)
        main.append(holder)
        return entry

    def edit_server(self):
        dialog, main = self.create_dialog(
            "Server settings",
            "Enter 127.0.0.1 when using this app on your Zorin server. "
            "For another computer, enter the server's LAN IP or hostname. "
            "Every launcher containing {host} updates automatically.",
        )
        host_entry = self.add_field(main, "Server hostname or IP", self.config["server_host"], "192.168.0.113")
        vpn_entry = self.add_field(main, "Gluetun Docker container name", self.config.get("vpn_container", "gluetun"), "gluetun")
        torrent_entry = self.add_field(main, "qBittorrent Docker container name", self.config.get("torrent_container", "qbittorrent"), "qbittorrent")
        error = label("", "error-text")
        error.set_visible(False)
        main.append(error)
        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        buttons.set_halign(Gtk.Align.END)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda _: dialog.close())
        buttons.append(cancel)
        save = Gtk.Button(label="Save server")
        save.add_css_class("suggested-action")
        buttons.append(save)
        main.append(buttons)

        def do_save(_):
            try:
                host = validate_server_host(host_entry.get_text())
                for service in self.config["services"]:
                    validate_service_url(service["url"], host)
                updated = copy.deepcopy(self.config)
                updated["server_host"] = host
                for entry, key in ((vpn_entry, "vpn_container"), (torrent_entry, "torrent_container")):
                    value = entry.get_text().strip()
                    if not value or any(ch in value for ch in ("/", "\\", " ", "\n")):
                        raise ValueError("Enter a Docker container name without spaces or paths.")
                    updated[key] = value
                save_config(updated)
            except (ValueError, OSError) as exc:
                error.set_text(str(exc))
                error.set_visible(True)
                return
            self.config = updated
            self.render_services()
            self.refresh_statuses()
            dialog.close()

        save.connect("clicked", do_save)
        dialog.present()

    def edit_service(self, original=None):
        is_edit = original is not None
        service = copy.deepcopy(original) if is_edit else {
            "id": uuid.uuid4().hex,
            "name": "",
            "url": "http://{host}:1234",
            "group": "Tools",
            "mark": "",
            "accent": "blue",
        }
        dialog, main = self.create_dialog(
            "Edit launcher" if is_edit else "Add launcher",
            "The app opens the URL in your default browser. "
            "Use {host} to follow your global server setting.",
        )
        name_entry = self.add_field(main, "Display name", service["name"], "Your application")
        url_entry = self.add_field(main, "Web address", service["url"], "http://{host}:1234")
        mark_entry = self.add_field(main, "Badge letters (optional)", service.get("mark", ""), "e.g. TV")

        grid = Gtk.Grid(column_spacing=12, row_spacing=8)
        grid.attach(label("Category", "form-label"), 0, 0, 1, 1)
        grid.attach(label("Color", "form-label"), 1, 0, 1, 1)
        group_combo = Gtk.DropDown.new_from_strings(GROUPS)
        try:
            group_combo.set_selected(GROUPS.index(service.get("group", "Tools")))
        except ValueError:
            group_combo.set_selected(GROUPS.index("Tools"))
        accent_combo = Gtk.DropDown.new_from_strings(ACCENTS)
        try:
            accent_combo.set_selected(ACCENTS.index(service.get("accent", "blue")))
        except ValueError:
            accent_combo.set_selected(ACCENTS.index("blue"))
        grid.attach(group_combo, 0, 1, 1, 1)
        grid.attach(accent_combo, 1, 1, 1, 1)
        main.append(grid)
        widget_checkbox = Gtk.CheckButton(label="Show in desktop widget")
        widget_checkbox.set_active(service.get("widget", True))
        main.append(widget_checkbox)
        error = label("", "error-text")
        error.set_visible(False)
        error.set_wrap(True)
        main.append(error)
        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        buttons.set_margin_top(6)
        if is_edit:
            remove = Gtk.Button(label="Remove")
            remove.add_css_class("destructive-action")
            buttons.append(remove)

            def remove_service(_):
                changed = copy.deepcopy(self.config)
                changed["services"] = [s for s in changed["services"] if s["id"] != service["id"]]
                try:
                    save_config(changed)
                except OSError as exc:
                    error.set_text(str(exc))
                    error.set_visible(True)
                    return
                self.config = changed
                self.statuses.pop(service["id"], None)
                self.render_services()
                dialog.close()

            remove.connect("clicked", remove_service)
        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        buttons.append(spacer)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda _: dialog.close())
        buttons.append(cancel)
        save = Gtk.Button(label="Save" if is_edit else "Add launcher")
        save.add_css_class("suggested-action")
        buttons.append(save)
        main.append(buttons)

        def do_save(_):
            try:
                name = name_entry.get_text().strip()
                if not name:
                    raise ValueError("Enter a launcher name.")
                service["name"] = name
                service["url"] = url_entry.get_text().strip()
                service["mark"] = mark_entry.get_text().strip()[:3] or name[:2].upper()
                service["group"] = GROUPS[group_combo.get_selected()]
                service["accent"] = ACCENTS[accent_combo.get_selected()]
                service["widget"] = widget_checkbox.get_active()
                validate_service_url(service["url"], self.config["server_host"])
                changed = copy.deepcopy(self.config)
                if is_edit:
                    changed["services"] = [service if s["id"] == service["id"] else s for s in changed["services"]]
                else:
                    changed["services"].append(service)
                save_config(changed)
            except (ValueError, OSError) as exc:
                error.set_text(str(exc))
                error.set_visible(True)
                return
            self.config = changed
            self.statuses.pop(service["id"], None)
            self.render_services()
            self.refresh_statuses()
            dialog.close()

        save.connect("clicked", do_save)
        dialog.present()


if __name__ == "__main__":
    raise SystemExit(MediaDock().run(sys.argv))
