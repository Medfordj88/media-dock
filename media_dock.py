#!/usr/bin/python3
"""Media Dock: native GTK4 launcher for self-hosted web apps on Linux."""

from __future__ import annotations

import concurrent.futures
import codecs
import os
import pty
import re
import json
import signal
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

from config import combine_shortcuts, discover_volumes, validate_folder_path, sample_service_io, discover_dashboard_apps, docker_excluded
from version import VERSION, changes_between

from config import (
    ACCENTS, APP_NAME, CONFIG_FILE, GROUPS, load_config, resolve_url,
    REMOTE_FILE, remote_load, remote_save,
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
menubutton.dashboard-menu > button { min-height: 34px; min-width: 36px; padding: 4px; border-radius: 9px; background: #27364c; border: 1px solid #415470; color: #f5f7fc; box-shadow: none; }
button.remote-shortcut { min-height: 34px; min-width: 36px; padding: 4px 9px; border-radius: 9px; background: #27364c; border: 1px solid #415470; color: #f5f7fc; box-shadow: none; }
button.remote-shortcut:hover { background: #3b526e; }
button.remote-shortcut:focus-visible { outline: 2px solid #a4c7ff; outline-offset: 2px; }
menubutton.dashboard-menu > button:hover, menubutton.dashboard-menu > button:checked { background: #3b526e; }
menubutton.dashboard-menu > button:focus-visible { outline: 2px solid #a4c7ff; outline-offset: 2px; }
popover.media-menu > contents { background: #1d293b; color: #f5f7fc; border: 1px solid #4d607e; border-radius: 12px; padding: 6px; }
popover.media-menu button { background: transparent; color: #f5f7fc; border: none; border-radius: 7px; padding: 7px 10px; min-height: 24px; }
popover.media-menu button:hover, popover.media-menu button:focus-visible { background: #3b526e; }
popover.media-menu button:disabled { opacity: 0.55; }
checkbutton.wallpaper-autostart { color: #f5f7ff; font-size: 13px; }
checkbutton.wallpaper-autostart label { color: #f5f7ff; }
checkbutton.wallpaper-autostart check { background: #283951; border: 1px solid #a2b5d1; }
.grid-note { color: #9fafc7; font-size: 12px; }
.service-card { background: #1d293b; border-radius: 13px; border: 1px solid #415470; padding: 13px; }
.service-card:hover { background: #293a52; border-color: #87a4c9; }
.card-title { color: #ffffff; font-size: 16px; font-weight: 700; }
.card-url { color: #c4d0e0; font-size: 12px; }
.card-group { color: #93b8e7; font-size: 11px; font-weight: 650; }
.card-io { color: #c6d7ed; font-size: 11px; }
.card-io-panel { background: #152132; border-radius: 7px; padding: 4px 6px; }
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
.docker-update-info { padding: 12px; background: #202d40; border: 1px solid #4d6481; border-radius: 11px; }
.docker-update-name { color: #f0f5fd; font-size: 13px; }
.docker-update-log { background: #0b121d; color: #d9e7ff; font-size: 12px; }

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
        self.io_widgets = {}
        self.io_values = {}
        self.io_baseline = {}
        self.io_active = False
        self.update_button = None
        self.update_check_active = False
        self.update_install_active = False
        self.restart_requested = False
        self.updated_from = os.environ.pop("MEDIA_DOCK_UPDATED_FROM", "")
        self.docker_update_panel = None
        self.automation_center = None
        self.drive_volumes = []
        self.drive_cards = None
        self.drives_refresh_button = None
        self.drives_refresh_active = False
        self.drives_last_checked = 0
        self.discovery_active = False
        self.discovery_dialog = None
        self.discovery_snoozed = set()

    def run(self, argv):
        status = self.app.run(argv)
        if self.restart_requested:
            # Release GTK's single-instance registration before starting the
            # newly installed code. exec replaces this process, not the host.
            self.executor.shutdown(wait=False, cancel_futures=True)
            script = str(Path(__file__).resolve())
            env = os.environ.copy()
            env["MEDIA_DOCK_UPDATED_FROM"] = VERSION
            os.execve(sys.executable, [sys.executable, script, *argv[1:]], env)
        return status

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

        menu = Gtk.MenuButton()
        menu.set_icon_name("open-menu-symbolic")
        menu.add_css_class("dashboard-menu")
        menu.set_valign(Gtk.Align.CENTER)
        menu.set_tooltip_text("Media Dock menu")
        popover = Gtk.Popover()
        popover.add_css_class("media-menu")
        menu_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)

        def menu_action(title, handler):
            button = Gtk.Button(label=title)

            def clicked(_button):
                popover.popdown()
                handler()

            button.connect("clicked", clicked)
            menu_box.append(button)

        menu_action("Add a launcher", self.edit_service)
        menu_action("Settings", self.edit_server)
        menu_action("Remote access", self.open_remote_menu)
        menu_action("Refresh services", self.refresh_statuses)
        menu_action("Discover apps", lambda: self.scan_dashboard_apps(manual=True))
        menu_box.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        # Keep a regular Gtk.Button so the updater can change its label and
        # sensitivity while checking or installing.
        self.update_button = Gtk.Button(label="Check updates")
        self.update_button.set_tooltip_text("Check GitHub Releases for a verified update")

        def check_from_menu(_button):
            popover.popdown()
            self.check_updates(manual=True)

        self.update_button.connect("clicked", check_from_menu)
        menu_box.append(self.update_button)
        popover.set_child(menu_box)
        menu.set_popover(popover)
        self.window.set_titlebar(header)

        toolbar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=11)
        toolbar.set_margin_top(19)
        toolbar.set_margin_bottom(9)
        toolbar.set_margin_start(22)
        toolbar.set_margin_end(22)
        root.append(toolbar)
        intro = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        intro.set_valign(Gtk.Align.CENTER)
        intro.append(menu)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        text.set_hexpand(True)
        title = label("Your media, one click away.", "page-title")
        title.set_wrap(True)
        text.append(title)
        subtitle = label("Quick links to the apps you already run on your server.", "page-subtitle")
        subtitle.set_wrap(True)
        text.append(subtitle)
        intro.append(text)

        remote_shortcut = Gtk.Button(icon_name="network-workgroup-symbolic")
        remote_shortcut.add_css_class("remote-shortcut")
        remote_shortcut.set_tooltip_text("Remote access — pair devices and manage connections")
        remote_shortcut.set_valign(Gtk.Align.CENTER)
        remote_shortcut.connect("clicked", lambda _: self.open_remote_menu())
        intro.append(remote_shortcut)
        self.status_summary = label("Checking services…", "pill")
        self.status_summary.set_halign(Gtk.Align.END)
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
        action("Docker updates", "Check and update Docker containers with live progress", lambda _: self.open_docker_updates())
        action("Automation center", "Monitor and manage discovered scripts and services", lambda _: self.open_automation_center())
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
        self.refresh_service_io()
        GLib.timeout_add_seconds(5, self.refresh_service_io)
        self.window.present()
        GLib.idle_add(self.show_restart_confirmation)
        GLib.timeout_add_seconds(3, self.auto_check_updates)
        GLib.timeout_add_seconds(8, self.initial_discovery)
        GLib.timeout_add_seconds(24 * 60 * 60, self.daily_check_updates)

    def launch_tool(self, filename: str, *arguments: str):
        script = Path(__file__).with_name(filename)
        try:
            Gio.Subprocess.new(["/usr/bin/python3", str(script), *arguments], Gio.SubprocessFlags.NONE)
        except GLib.Error as exc:
            print(f"Could not launch {filename}: {exc}", file=sys.stderr)

    def open_docker_updates(self):
        if self.docker_update_panel and not self.docker_update_panel.closed:
            self.docker_update_panel.window.present()
            return
        self.docker_update_panel = DockerUpdatePanel(self)

    def open_automation_center(self):
        if self.automation_center and not self.automation_center.closed:
            self.automation_center.window.present()
            return
        from automation_center import AutomationCenter
        self.automation_center = AutomationCenter(self)

    def open_widget(self):
        self.launch_tool("widget.py")

    def auto_check_updates(self):
        """Check once on every fresh launch without blocking the GTK event loop."""
        self.check_updates(manual=False)
        return False

    def daily_check_updates(self):
        """Check for new releases every 24 hours while the launcher runs."""
        self.check_updates(manual=False)
        return True

    def check_updates(self, manual=False):
        if self.update_check_active or self.update_install_active:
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
        if self.update_install_active:
            return
        if self.restart_blocked():
            self.show_update_message("Update postponed",
                                     "Finish the active Docker or automation operation before updating Media Dock.")
            return
        self.update_install_active = True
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
        self.update_install_active = False
        if self.update_button:
            self.update_button.set_sensitive(True)
            self.update_button.set_label("Check updates")
        try:
            result = future.result()
            if result.returncode:
                self.show_update_message("Update failed", result.stderr.strip() or "Check the updater output.")
            elif "Media Dock updated to " in result.stdout:
                if self.restart_blocked():
                    self.show_update_message("Update installed",
                                             "Media Dock will restart once the active operation finishes.")
                    GLib.timeout_add_seconds(2, self.restart_when_idle)
                else:
                    self.restart_when_idle()
            else:
                self.show_update_message("Up to date", result.stdout.strip() or "No new version was installed.")
        except Exception as exc:
            self.show_update_message("Update failed", str(exc))
        return False

    def restart_blocked(self):
        docker = self.docker_update_panel
        automation = self.automation_center
        return bool((docker and not docker.closed and docker.running)
                    or (automation and not automation.closed and automation.busy))

    def restart_when_idle(self):
        if self.restart_blocked():
            return True
        self.restart_requested = True
        self.app.quit()
        return False

    def show_restart_confirmation(self):
        previous = self.updated_from
        self.updated_from = ""
        marker = Path(__file__).resolve().with_name(".update-complete")
        try:
            versions = marker.read_text(encoding="utf-8").splitlines()
            marker.unlink()
            if len(versions) == 2 and versions[1] == VERSION:
                previous = versions[0]
        except FileNotFoundError:
            pass
        except (OSError, UnicodeError) as exc:
            print(f"Could not read update confirmation: {exc}", file=sys.stderr)
        if previous and previous != VERSION:
            dialog, content = self.create_dialog(
                "Update installed",
                f"Media Dock has successfully updated and restarted.\n"
                f"Previous version: {previous}    Installed version: {VERSION}",
                560,
            )
            content.append(label("What's new", "section-title"))
            scroll = Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            scroll.set_max_content_height(320)
            scroll.set_propagate_natural_height(True)
            notes = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            releases = changes_between(previous, VERSION)
            for release, changes in releases:
                notes.append(label(f"v{release}", "section-title"))
                for change in changes:
                    item = label("• " + change, "form-help")
                    item.set_wrap(True)
                    notes.append(item)
            if not releases:
                notes.append(label("No detailed release notes available.", "form-help"))
            scroll.set_child(notes)
            content.append(scroll)
            close = Gtk.Button(label="OK")
            close.set_halign(Gtk.Align.END)
            close.connect("clicked", lambda _: dialog.close())
            content.append(close)
            dialog.present()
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
            button.handler_block_by_func(self.toggle_wallpaper_autostart)
            try:
                button.set_active(AUTOSTART.exists())
            finally:
                button.handler_unblock_by_func(self.toggle_wallpaper_autostart)
            self.show_update_message("Wallpaper at login", f"Could not change autostart: {exc}")

    def on_close(self, _window):
        self.executor.shutdown(wait=False, cancel_futures=True)
        return False

    def initial_discovery(self):
        self.scan_dashboard_apps()
        return False

    def periodic_refresh(self):
        if self.window is None:
            return False
        self.refresh_statuses()
        self.scan_dashboard_apps()
        if time.time() - self.drives_last_checked > 110:
            self.refresh_drives()
        return True

    def scan_dashboard_apps(self, manual=False):
        if self.config_error or self.discovery_active or self.discovery_dialog is not None:
            return
        if any(w.get_visible() and w.get_modal() and w.get_transient_for() == self.window
               for w in Gtk.Window.list_toplevels()):
            return
        self.discovery_active = True
        try:
            future = self.executor.submit(discover_dashboard_apps, copy.deepcopy(self.config), manual)
        except RuntimeError:
            self.discovery_active = False
            return
        future.add_done_callback(lambda f: GLib.idle_add(self.discovery_done, f, manual))

    def discovery_done(self, future, manual):
        self.discovery_active = False
        if self.window is None or not self.window.get_visible():
            return False
        try:
            candidates = future.result()
        except Exception as exc:
            if not manual:
                return False
            candidates = []
            message = "Docker discovery is unavailable: " + str(exc)
        else:
            message = "No new local Docker web apps were found."
        if self.discovery_dialog is not None or any(
                w.get_visible() and w.get_modal() and w.get_transient_for() == self.window
                for w in Gtk.Window.list_toplevels()):
            return False
        current_keys = {s.get("discovery_key") for s in self.config["services"]}
        current_urls = {self.service_url(s) for s in self.config["services"]}
        candidates = [s for s in candidates if s["discovery_key"] not in current_keys
                      and self.service_url(s) not in current_urls
                      and (manual or s["discovery_key"] not in self.discovery_snoozed)]
        if not candidates and not manual:
            return False
        dialog, body = self.create_dialog(
            "New apps discovered" if candidates else "Discover apps",
            "Add the Docker web apps you want in Media Dock. Existing launchers are unchanged."
            if candidates else message, 560)
        self.discovery_dialog = dialog
        keys = {s["discovery_key"] for s in candidates}

        def on_close(_window):
            self.discovery_snoozed.update(keys)
            self.discovery_dialog = None
            return False

        dialog.connect("close-request", on_close)
        choices = []
        if candidates:
            scroll = Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            scroll.set_max_content_height(280)
            scroll.set_propagate_natural_height(True)
            rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
            scroll.set_child(rows)
            for service in candidates:
                check = Gtk.CheckButton(label=service["name"] + "  ·  " + service["group"])
                check.set_active(True)
                rows.append(check)
                rows.append(label(self.service_url(service), "form-help"))
                choices.append((check, service))
            body.append(scroll)
        error = label("", "error-text")
        error.set_wrap(True)
        error.set_visible(False)
        body.append(error)
        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        buttons.set_halign(Gtk.Align.END)
        body.append(buttons)
        later = Gtk.Button(label="Not now" if candidates else "Close")
        later.connect("clicked", lambda _: dialog.close())
        buttons.append(later)

        def apply(ignore=False):
            changed = copy.deepcopy(self.config)
            dismissed = set(changed.get("discovery_ignored", []))
            if ignore:
                dismissed.update(keys)
            else:
                for check, service in choices:
                    if check.get_active():
                        changed["services"].append(service)
                        dismissed.discard(service["discovery_key"])
            changed["discovery_ignored"] = sorted(dismissed)
            try:
                save_config(changed)
            except (OSError, ValueError) as exc:
                error.set_text(str(exc))
                error.set_visible(True)
                return
            self.config = changed
            self.render_services()
            self.refresh_statuses()
            self.refresh_service_io()
            dialog.close()

        if candidates:
            ignore = Gtk.Button(label="Ignore all")
            ignore.set_tooltip_text("Hide these suggestions until Discover apps is chosen manually")
            ignore.connect("clicked", lambda _: apply(True))
            buttons.append(ignore)
            add = Gtk.Button(label="Add selected")
            add.add_css_class("suggested-action")
            add.connect("clicked", lambda _: apply())
            buttons.append(add)
        dialog.present()
        return False

    def service_url(self, service):
        return resolve_url(service["url"], self.config["server_host"])

    def render_services(self):
        if not self.groups_box:
            return
        while child := self.groups_box.get_first_child():
            self.groups_box.remove(child)
        self.status_widgets = {}
        self.io_widgets = {}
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
            # Keep the dashboard at three equal columns even when a metrics
            # label reports a long rate. The labels below can shrink safely.
            grid.set_min_children_per_line(3)
            grid.set_max_children_per_line(3)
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
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=7)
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
        service_name.set_tooltip_text(service["name"])
        info.append(service_name)
        address = self.service_url(service)
        parts = urlsplit(address)
        short = parts.netloc + (parts.path if parts.path not in ("/", "") else "")
        url_label = label(short, "card-url")
        url_label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        url_label.set_max_width_chars(35)
        url_label.set_tooltip_text(address)
        info.append(url_label)
        category = label(service.get("group", "Tools"), "card-group")
        category.set_ellipsize(Pango.EllipsizeMode.END)
        info.append(category)
        top.append(info)

        metrics = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        metrics.set_valign(Gtk.Align.CENTER)
        metrics.set_halign(Gtk.Align.END)
        metrics.set_size_request(132, -1)
        metrics.add_css_class("card-io-panel")
        network = label("Net: —", "card-io")
        disk = label("Disk: —", "card-io")
        for metric in (network, disk):
            # Do not let changing telemetry expand a FlowBox child's
            # minimum width or wrap a unit onto a separate line.
            metric.set_ellipsize(Pango.EllipsizeMode.END)
            metric.set_width_chars(0)
            metric.set_max_width_chars(32)
            metrics.append(metric)
        self.io_widgets[sid] = (network, disk)
        self.set_service_io_labels(sid)
        top.append(metrics)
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

    @staticmethod
    def compact_io_text(value):
        """Format live card metrics compactly while keeping full units in tooltips."""
        text = value.replace("Net shared:", "Net*:", 1) if value.startswith("Net shared:") else value
        for long_unit, short_unit in ((" KiB/s", " K/s"), (" MiB/s", " M/s"), (" GiB/s", " G/s")):
            text = text.replace(long_unit, short_unit)
        return text.replace("  ", " ")

    def set_service_io_labels(self, sid):
        widgets = self.io_widgets.get(sid)
        if not widgets:
            return
        network, disk, tooltip = self.io_values.get(
            sid, ("Net: —", "Disk: —", "Waiting for two Docker samples."))
        for widget, value in zip(widgets, (network, disk)):
            # Keep the shared-network indicator and units compact on the card;
            # the full explanation and unabridged rate remain available on hover.
            widget.set_text(self.compact_io_text(value))
            widget.set_tooltip_text(value + "\n" + tooltip)

    def refresh_service_io(self):
        if self.io_active:
            return True
        self.io_active = True
        config = copy.deepcopy(self.config)
        try:
            future = self.executor.submit(sample_service_io, config, self.io_baseline)
        except RuntimeError:
            self.io_active = False
            return False
        future.add_done_callback(lambda f: GLib.idle_add(self.service_io_done, f, config))
        return True

    def service_io_done(self, future, sampled_config):
        self.io_active = False
        if self.config != sampled_config:
            self.io_baseline = {}
            self.io_values = {}
        else:
            try:
                self.io_values, self.io_baseline = future.result()
            except Exception as exc:
                self.io_values, self.io_baseline = {}, {}
                print(f"Media Dock I/O sampling failed: {exc}", file=sys.stderr)
        for sid in self.io_widgets:
            self.set_service_io_labels(sid)
        return False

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

    def edit_wallpaper_position(self):
        from wallpaper_widget import (ALIGNMENTS, placement_settings, display_monitors, save_placement)
        settings = placement_settings()
        dialog, main = self.create_dialog(
            "Wallpaper position",
            "The wallpaper automatically realigns when monitor resolution or layout changes. "
            "Choose an anchor and display; changes apply to the running widget within a few seconds.",
            width=490,
        )
        main.append(label("Position", "form-label"))
        positions = Gtk.DropDown.new_from_strings([a.replace("_", " ").title() for a in ALIGNMENTS])
        positions.set_selected(ALIGNMENTS.index(settings["alignment"]))
        main.append(positions)
        main.append(label("Display", "form-label"))
        monitors = ["rightmost", "primary"]
        monitors += [m["name"] for m in display_monitors() if m["name"] not in monitors]
        if settings["monitor"] not in monitors:
            monitors.append(settings["monitor"])
        captions = ["Rightmost display (automatic)", "Primary display (automatic)"] + monitors[2:]
        display = Gtk.DropDown.new_from_strings(captions)
        display.set_selected(monitors.index(settings["monitor"]))
        main.append(display)
        main.append(label("Horizontal margin (pixels)", "form-label"))
        x = Gtk.SpinButton.new_with_range(0, 1000, 1)
        x.set_value(settings["gap_x"])
        main.append(x)
        main.append(label("Vertical margin (pixels)", "form-label"))
        y = Gtk.SpinButton.new_with_range(0, 1000, 1)
        y.set_value(settings["gap_y"])
        main.append(y)
        error = label("", "error-text")
        error.set_wrap(True)
        main.append(error)
        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda _: dialog.close())
        buttons.append(cancel)
        save = Gtk.Button(label="Save position")
        save.add_css_class("suggested-action")
        def apply(_):
            try:
                save_placement({"alignment": ALIGNMENTS[positions.get_selected()],
                                "monitor": monitors[display.get_selected()],
                                "gap_x": x.get_value_as_int(), "gap_y": y.get_value_as_int()})
            except (OSError, ValueError) as exc:
                error.set_text(str(exc))
                return
            dialog.close()
        save.connect("clicked", apply)
        buttons.append(save)
        main.append(buttons)
        dialog.present()

    def edit_server(self):
        dialog, main = self.create_dialog(
            "Settings",
            "Enter 127.0.0.1 when using this app on your Zorin server. "
            "For another computer, enter the server's LAN IP or hostname. "
            "Every launcher containing {host} updates automatically.",
        )
        host_entry = self.add_field(main, "Server hostname or IP", self.config["server_host"], "192.168.0.113")
        vpn_entry = self.add_field(main, "Gluetun Docker container name", self.config.get("vpn_container", "gluetun"), "gluetun")
        torrent_entry = self.add_field(main, "qBittorrent Docker container name", self.config.get("torrent_container", "qbittorrent"), "qbittorrent")

        main.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        main.append(label("Wallpaper widget", "section-title"))
        from wallpaper_widget import AUTOSTART
        autostart = Gtk.CheckButton(label="Wallpaper at login")
        autostart.add_css_class("wallpaper-autostart")
        autostart.set_tooltip_text("Start the Conky wallpaper panel after login")
        autostart.set_active(AUTOSTART.exists())
        autostart.connect("toggled", self.toggle_wallpaper_autostart)
        main.append(autostart)
        main.append(label("This preference takes effect immediately.", "form-help"))
        placement = Gtk.Button(label="Wallpaper position…")
        placement.connect("clicked", lambda _: (dialog.close(), self.edit_wallpaper_position()))
        main.append(placement)

        main.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        main.append(label("Docker updates", "section-title"))
        confirm_docker = Gtk.CheckButton(label="Confirm before manual container updates")
        confirm_docker.set_active(self.config.get("confirm_docker_updates", True) is not False)
        main.append(confirm_docker)

        main.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        main.append(label("ChatGPT integration", "section-title"))
        bridge = Gtk.Button(label="Configure ChatGPT / Seerr bridge")
        def open_bridge(_):
            dialog.close()
            self.edit_chatgpt_bridge()
        bridge.connect("clicked", open_bridge)
        main.append(bridge)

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
                updated["confirm_docker_updates"] = confirm_docker.get_active()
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

    def open_remote_menu(self):
        # Stable packages retain the advanced tunnel UI until the relay is bundled.
        if (Path(__file__).resolve().parent / "relay" / "desktop.py").is_file():
            self.edit_relay_pairing()
        else:
            self.edit_remote_access()

    def edit_relay_pairing(self):
        # Development branch preview only. Stable OTA packaging is unchanged.
        from relay import desktop as relay
        dialog, main = self.create_dialog("Remote access",
            "Pair a phone or computer using a private, one-time link. No account or domain needed.", width=560)
        status = label("Checking relay service…", "form-help")
        status.set_wrap(True)
        main.append(status)
        choices = []
        current = {}
        try:
            current = relay.agent.load()
        except (OSError, ValueError):
            pass
        previously = {tuple(s) for s in current.get("services", [])}
        main.append(label("Shared applications", "section-title"))
        main.append(label("Selected supported apps can be opened from paired devices. Other apps show status only.", "form-help"))
        scroll = Gtk.ScrolledWindow(min_content_height=130, max_content_height=230, propagate_natural_height=True)
        apps = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        scroll.set_child(apps)
        for name, port in relay.local_services(self.config):
            app = relay.matching_app(name, port)
            check = Gtk.CheckButton(label=name if app else name + " (status only)")
            check.set_active((name,port) in previously)
            apps.append(check)
            choices.append((name,port,check))
        main.append(scroll)
        selection = Gtk.Box(spacing=6)
        for caption, selected in (("Select all", True), ("Deselect all", False)):
            b = Gtk.Button(label=caption)
            b.connect("clicked", lambda _, value=selected: [c.set_active(value) for _,_,c in choices])
            selection.append(b)
        main.append(selection)
        consent = Gtk.CheckButton(label="Allow access using Media Dock pairing alone")
        consent.set_active(bool(current.get("relay_only")))
        main.append(consent)
        warning = label("If enabled, every selected supported app may be fully controlled by any paired device, even when its own login is disabled or unverified. Only pair trusted devices. Existing app logins are not removed. This preview still uses a trusted hosted relay.", "form-help")
        warning.set_wrap(True)
        main.append(warning)
        name = self.add_field(main, "New device name", "Phone")
        qr = Gtk.Picture()
        qr.set_size_request(180,180)
        qr.set_visible(False)
        main.append(qr)
        link = Gtk.Entry(editable=False)
        link.set_visibility(False)
        link.set_visible(False)
        main.append(link)
        copy_button = Gtk.Button(label="Copy private pairing link")
        copy_button.set_visible(False)
        main.append(copy_button)
        copy_button.connect("clicked", lambda _: Gdk.Display.get_default().get_clipboard().set(link.get_text()))
        main.append(label("Paired devices", "section-title"))
        device_scroll = Gtk.ScrolledWindow(min_content_height=90, max_content_height=180, propagate_natural_height=True)
        device_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        device_scroll.set_child(device_box)
        main.append(device_scroll)
        buttons = Gtk.Box(spacing=6)
        main.append(buttons)
        controls = []
        closed = [False]
        busy = [False]
        def close_dialog(*_):
            closed[0] = True
            return False
        dialog.connect("close-request", close_dialog)
        def set_busy(value):
            busy[0] = value
            for button in controls:
                button.set_sensitive(not value)
        def execute(fn, done):
            if busy[0]:
                return
            set_busy(True)
            def finish(f):
                if closed[0]:
                    return False
                set_busy(False)
                try:
                    done(f.result())
                except ValueError as exc:
                    # Only local validation raises ValueError in the relay controls.
                    status.set_text(str(exc) if str(exc).endswith("native application does not match the selected local service") or str(exc)=="Select at least one local application" else "Operation failed. Check relay configuration.")
                except Exception:
                    # Avoid displaying request URLs, tokens or process output.
                    status.set_text("Operation failed. Check relay service, native login and required dependencies.")
                return False
            self.executor.submit(fn).add_done_callback(lambda f: GLib.idle_add(finish,f))
        def show_devices(items):
            child = device_box.get_first_child()
            while child:
                following = child.get_next_sibling()
                device_box.remove(child)
                child = following
            if not items:
                device_box.append(label("No paired devices", "form-help"))
            for device in items:
                row = Gtk.Box(spacing=6)
                title = label(device["name"], "form-help")
                title.set_hexpand(True)
                row.append(title)
                button = Gtk.Button(label="Revoke")
                row.append(button)
                button.connect("clicked", lambda _, key=device["id"]: execute(
                    lambda: (relay.revoke(key), relay.devices())[1], show_devices))
                device_box.append(row)
        def refresh_result(value):
            running, items = value
            status.set_text("Remote access enabled (agent running)" if running else "Remote access disabled (agent stopped)")
            show_devices(items)
        def query():
            running = relay.active()
            return running, relay.devices() if relay.agent.CONFIG.exists() else []
        def refresh(_=None):
            execute(query, refresh_result)
        def enable(_):
            selected = [(n,p) for n,p,c in choices if c.get_active()]
            allowed = sorted({app for n,p in selected if (app := relay.matching_app(n,p))})
            approved = consent.get_active()
            execute(lambda: (relay.enable(selected,allowed,approved),query())[1],refresh_result)
        def disable(_):
            execute(lambda: (relay.disable(),query())[1],refresh_result)
        def pair_device(_):
            device_name = name.get_text().strip() or "Phone"
            def show_pair(value):
                url,png = value
                link.set_text(url)
                link.set_visible(True)
                copy_button.set_visible(True)
                if png:
                    qr.set_paintable(Gdk.Texture.new_from_bytes(GLib.Bytes.new(png)))
                    qr.set_visible(True)
                status.set_text("Scan the QR code or copy the private link. Expires in 5 minutes; refresh after pairing.")
            execute(lambda: relay.pair(device_name),show_pair)
        for title,callback in (("Enable / Apply",enable),("Disable",disable),
                               ("Pair device",pair_device),("Refresh",refresh)):
            b=Gtk.Button(label=title)
            b.connect("clicked",callback)
            buttons.append(b)
            controls.append(b)
        revoke=Gtk.Button(label="Revoke all devices")
        revoke.connect("clicked",lambda _:execute(lambda:(relay.revoke_all(),relay.devices())[1],show_devices))
        main.append(revoke)
        controls.append(revoke)
        advanced = Gtk.Expander(label="Advanced")
        tunnel = Gtk.Button(label="Configure Cloudflare Tunnel")
        def open_tunnel(_):
            dialog.close()
            self.edit_remote_access()
        tunnel.connect("clicked", open_tunnel)
        advanced.set_child(tunnel)
        main.append(advanced)
        dialog.present()
        refresh()

    def edit_remote_access(self):
        dialog, main = self.create_dialog(
            "Browser remote access",
            "Enter your Cloudflare Access applications and the users allowed on each hostname.",
            width=620,
        )
        editor = Gtk.TextView(monospace=True)
        editor.set_wrap_mode(Gtk.WrapMode.CHAR)
        buffer = editor.get_buffer()
        try:
            buffer.set_text(REMOTE_FILE.read_text(encoding="utf-8"))
        except FileNotFoundError:
            buffer.set_text(json.dumps({
                "team": "", "tunnel": "",
                "portal": {"host": "", "audience": "", "users": []},
                "services": [],
            }, indent=2))
        except OSError as exc:
            main.append(label(str(exc), "error-text"))
        scroll = Gtk.ScrolledWindow(min_content_height=260, child=editor)
        main.append(scroll)
        status = label("", "form-help")
        status.set_wrap(True)
        main.append(status)

        def save_remote(_):
            try:
                remote_save(json.loads(buffer.get_text(buffer.get_start_iter(),
                                                       buffer.get_end_iter(), True)))
            except (OSError, ValueError, TypeError, KeyError) as exc:
                status.set_text(f"Could not save remote settings. {exc}")
                return
            status.set_text("Saved. Run --remote-enable from the setup guide to apply these settings.")

        def visit_remote(_):
            try:
                webbrowser.open("https://" + remote_load()["portal"]["host"] + "/")
            except (OSError, ValueError, TypeError, KeyError) as exc:
                status.set_text(f"Remote access needs a valid configuration. {exc}")

        actions = Gtk.Box(spacing=8)
        for caption, callback in (
            ("Save configuration", save_remote),
            ("Open web dashboard", visit_remote),
            ("Setup guide", lambda _: webbrowser.open(
                "https://github.com/Medfordj88/media-dock/blob/main/README.md#browser-remote-access")),
        ):
            button = Gtk.Button(label=caption)
            button.connect("clicked", callback)
            actions.append(button)
        main.append(actions)
        dialog.present()

    def edit_chatgpt_bridge(self):
        from config import bridge_load, bridge_validate, bridge_save, bridge_systemd, BRIDGE_UNIT
        dialog, main = self.create_dialog(
            "ChatGPT integration",
            "Connect a private Requests sheet to local Seerr. Only rows marked queued are processed. "
            "Credentials stay on this computer. Keep the queue append-only while enabled.", width=520)
        try:
            settings = bridge_load()
        except (ValueError, OSError):
            settings = {"sheet_id": "", "credentials": "", "api_key": "", "interval": 15, "enabled": False}
        sheet = self.add_field(main, "Google spreadsheet ID", str(settings.get("sheet_id", "")))
        cred = self.add_field(main, "Service account JSON file", str(settings.get("credentials", "")),
                              "~/.config/media-dock/google-service-account.json")
        key = self.add_field(main, "Local Seerr API key", str(settings.get("api_key", "")))
        key.set_visibility(False)
        interval = self.add_field(main, "Polling interval (seconds)", str(settings.get("interval", 15)))
        enabled = Gtk.CheckButton(label="Enable background request processing")
        enabled.set_active(bool(settings.get("enabled")))
        main.append(enabled)
        error = label("", "form-help")
        error.set_wrap(True)
        main.append(error)
        try:
            state = subprocess.run(["systemctl", "--user", "is-active", BRIDGE_UNIT],
                                   capture_output=True, text=True, timeout=3).stdout.strip()
            error.set_text("Background service: " + (state or "not installed"))
        except (OSError, subprocess.TimeoutExpired):
            error.set_text("Background service status unavailable.")
        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        buttons.set_halign(Gtk.Align.END)
        docs = Gtk.Button(label="Setup guide")
        docs.connect("clicked", lambda _: webbrowser.open("https://github.com/Medfordj88/media-dock/blob/main/README.md#chatgpt-integration"))
        buttons.append(docs)
        save = Gtk.Button(label="Save")
        save.add_css_class("suggested-action")
        buttons.append(save)
        main.append(buttons)

        def do_save(_):
            try:
                updated = {"sheet_id": sheet.get_text().strip(),
                           "credentials": cred.get_text().strip(),
                           "api_key": key.get_text().strip(),
                           "interval": int(interval.get_text()),
                           "enabled": enabled.get_active()}
                if updated["enabled"]:
                    updated = bridge_validate(updated)
                    from google.oauth2.service_account import Credentials
                    from google.auth.transport.requests import AuthorizedSession
                    Credentials.from_service_account_file(updated["credentials"])
                bridge_save(updated)
                bridge_systemd(updated["enabled"])
            except ImportError:
                error.set_text("Install python3-google-auth and python3-requests first; see setup guide.")
                return
            except ValueError as exc:
                error.set_text(str(exc) if type(exc) is ValueError else "Invalid bridge settings.")
                return
            except (OSError, subprocess.SubprocessError):
                error.set_text("Could not configure the service. Check systemd user service logs.")
                return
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
                if service.get("discovery_key"):
                    ignored = set(changed.get("discovery_ignored", []))
                    ignored.add(service["discovery_key"])
                    changed["discovery_ignored"] = sorted(ignored)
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



class DockerUpdatePanel:
    """Live Docker Compose updater UI. Runs the existing locked updater script."""

    SCRIPT = Path("/usr/local/bin/update-docker-stacks")
    SERVICE = "docker-weekly-update.service"
    TIMER = "docker-weekly-update.timer"
    ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))")
    BYTES = re.compile(r"(\d+(?:\.\d+)?)\s*([KMGT]?B)\s*/\s*(\d+(?:\.\d+)?)\s*([KMGT]?B)", re.I)
    PERCENT = re.compile(r"(?<!\d)(100|[1-9]?\d)%")

    def __init__(self, owner):
        self.owner = owner
        self.closed = False
        self.running = False
        self.weekly_running = False
        self.process = None
        self.master_fd = None
        self.pty_watch_id = None
        self.watchdog_id = None
        self.started_at = None
        self.last_output_at = None
        self.cancel_requested_at = None
        self.current_stage = 1
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self.partial = ""
        self.rows = {}
        self.layer_rows = {}
        self.layer_states = {}
        self.image_checks = {}
        self.image_results = {}
        self.stack_results = {}
        self.recreated = set()
        self.manual_result = False
        self.current_stack = ""
        self.previous_journal = ""
        self.journal_run = None
        self.last_log_line = ""
        self.last_refresh = 0.0
        self.last_journal_refresh = 0.0

        window = Gtk.ApplicationWindow(application=owner.app, title="Docker updates")
        window.set_transient_for(owner.window)
        window.set_default_size(850, 720)
        window.set_size_request(520, 420)
        window.connect("close-request", self.on_close)
        self.window = window

        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        page.set_margin_top(20)
        page.set_margin_bottom(20)
        page.set_margin_start(22)
        page.set_margin_end(22)
        window.set_child(page)

        title = label("Docker container updates", "page-title")
        page.append(title)
        page.append(label(
            "Discovered Compose containers · Update now uses your installed updater script.",
            "page-subtitle",
        ))

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        info.add_css_class("docker-update-info")
        self.state_label = label("Checking update services…", "section-title")
        self.next_label = label("Next scheduled run: checking…", "form-help")
        self.last_label = label("Last scheduled run: checking…", "form-help")
        self.health_label = label("Container health: checking…", "form-help")
        for widget in (self.state_label, self.next_label, self.last_label, self.health_label):
            info.append(widget)
        page.append(info)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=9)
        actions.set_halign(Gtk.Align.START)
        self.update_btn = Gtk.Button(label="Update now")
        self.update_btn.add_css_class("media-action")
        self.update_btn.connect("clicked", self.confirm_update)
        actions.append(self.update_btn)

        refresh_btn = Gtk.Button(label="Refresh status")
        refresh_btn.add_css_class("media-action")
        refresh_btn.connect("clicked", lambda _: self.refresh_status())
        actions.append(refresh_btn)

        logs_btn = Gtk.Button(label="View weekly logs")
        logs_btn.add_css_class("media-action")
        logs_btn.connect("clicked", lambda _: self.show_journal())
        actions.append(logs_btn)

        self.cancel_btn = Gtk.Button(label="Cancel update")
        self.cancel_btn.add_css_class("media-action")
        self.cancel_btn.set_visible(False)
        self.cancel_btn.connect("clicked", self.confirm_cancel)
        actions.append(self.cancel_btn)
        page.append(actions)

        stage = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        self.stage_label = label("Idle — no downloads in progress", "form-help")
        self.elapsed_label = label("", "form-help")
        self.stage_bar = Gtk.ProgressBar()
        self.stage_bar.set_pulse_step(0.05)
        stage.append(self.stage_label)
        stage.append(self.elapsed_label)
        self.summary_label = label("", "form-help")
        self.summary_label.set_wrap(True)
        stage.append(self.summary_label)
        stage.append(self.stage_bar)
        page.append(stage)

        services_heading = label("Containers", "section-title")
        page.append(services_heading)
        services_scroll = Gtk.ScrolledWindow()
        services_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        services_scroll.set_min_content_height(130)
        services_scroll.set_vexpand(True)
        self.services_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        services_scroll.set_child(self.services_box)
        page.append(services_scroll)

        self.layers_heading = label("Image layers — live download / extraction", "section-title")
        page.append(self.layers_heading)
        self.layers_scroll = Gtk.ScrolledWindow()
        self.layers_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.layers_scroll.set_min_content_height(150)
        self.layers_scroll.set_max_content_height(240)
        self.layers_scroll.set_propagate_natural_height(True)
        self.layers_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.layers_scroll.set_child(self.layers_box)
        page.append(self.layers_scroll)
        self.layers_heading.set_visible(False)
        self.layers_scroll.set_visible(False)

        expander = Gtk.Expander(label="Details / update history")
        expander.set_expanded(False)
        log_scroll = Gtk.ScrolledWindow()
        log_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        log_scroll.set_min_content_height(175)
        log_scroll.set_vexpand(True)
        self.log_view = Gtk.TextView()
        self.log_view.set_editable(False)
        self.log_view.set_cursor_visible(False)
        self.log_view.set_monospace(True)
        self.log_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.log_view.add_css_class("docker-update-log")
        self.log_buffer = self.log_view.get_buffer()
        log_scroll.set_child(self.log_view)
        expander.set_child(log_scroll)
        page.append(expander)
        page.append(label(
            "Each image layer has one fixed progress bar. Unknown totals show activity or bytes, "
            "not an invented percentage. Details retain errors and status changes. "
            "Updated containers may restart.",
            "grid-note",
        ))

        self.append_log("Ready. Update now runs /usr/local/bin/update-docker-stacks.")
        self.refresh_status()
        GLib.timeout_add_seconds(6, self.tick)
        window.present()

    def on_close(self, _window):
        # A killed child might leave a PTY open. Check the actual process, not
        # only the cached running flag, before preventing the window from closing.
        if self.running:
            self.finish_process()
        if self.running:
            self.stage_label.set_text(
                "Update command still active. Use Cancel update before closing."
            )
            return True
        self.closed = True
        return False

    def append_log(self, entry):
        entry = entry.strip()
        if not entry or entry == self.last_log_line or self.closed:
            return
        self.last_log_line = entry
        if len(entry) > 700:
            entry = entry[:700] + "…"
        end = self.log_buffer.get_end_iter()
        self.log_buffer.insert(end, entry + "\n")
        if self.log_buffer.get_line_count() > 650:
            self.log_buffer.delete(
                self.log_buffer.get_start_iter(), self.log_buffer.get_iter_at_line(130)
            )
        self.log_view.scroll_to_iter(self.log_buffer.get_end_iter(), 0.0, False, 0.0, 0.0)

    def add_row(self, key):
        if key in self.rows:
            return
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        name = label(key, "docker-update-name")
        name.set_hexpand(True)
        status = label("Waiting", "form-help", 1.0)
        row.append(name)
        row.append(status)
        bar = Gtk.ProgressBar()
        bar.set_pulse_step(0.07)
        bar.set_visible(False)
        box.append(row)
        box.append(bar)
        self.services_box.append(box)
        self.rows[key] = (status, bar)

    def set_row(self, key, text, fraction=None, pulse=False):
        if key not in self.rows:
            self.add_row(key)
        status, bar = self.rows[key]
        status.set_text(text)
        if fraction is not None:
            bar.set_visible(True)
            bar.set_fraction(max(0.0, min(1.0, fraction)))
            bar.set_show_text(True)
            bar.set_text(f"{fraction:.0%}")
        elif pulse:
            bar.set_visible(True)
            bar.set_show_text(False)
            bar.pulse()
        elif text == "Failed":
            bar.set_show_text(False)
            bar.set_fraction(0)

    @staticmethod
    def percent_of(text):
        match = DockerUpdatePanel.PERCENT.search(text)
        if match:
            return int(match.group(1)) / 100
        match = DockerUpdatePanel.BYTES.search(text)
        if match:
            scale = {"B": 1, "KB": 1000, "MB": 1000**2,
                     "GB": 1000**3, "TB": 1000**4}
            done = float(match.group(1)) * scale[match.group(2).upper()]
            total = float(match.group(3)) * scale[match.group(4).upper()]
            if total > 0:
                return min(1.0, done / total)
        return None

    @classmethod
    def layer_progress(cls, line):
        """Return (layer id, phase, amount, fraction), or None for ordinary logs."""
        match = re.match(
            r"^\s*(?:sha256:)?([0-9a-f]{12,64})\s+"
            r"(Pulling fs layer|Download(?:ing| complete)|Extract(?:ing|ion complete)|"
            r"Pull complete|Already exists|Waiting|Verifying Checksum|"
            r"Retrying in(?: \d+ seconds?)?)\b(.*)$", line, re.I)
        if not match or re.search(r"\b(?:error|failed|denied|fatal|timeout|warning)\b", line, re.I):
            return None
        layer, phase, detail = match.groups()
        # Remove textual progress bars, retain Docker's bytes or percentages.
        amount = re.sub(r"\[[=> .-]*\]", "", detail).strip()
        fraction = cls.percent_of(amount)
        if phase.lower() in ("download complete", "extraction complete", "pull complete", "already exists"):
            fraction = 1.0
        return layer.lower(), phase, amount, fraction

    def clear_layers(self):
        while (child := self.layers_box.get_first_child()) is not None:
            self.layers_box.remove(child)
        self.layer_rows.clear()
        self.layer_states.clear()
        self.layers_heading.set_visible(False)
        self.layers_scroll.set_visible(False)

    def show_layer(self, progress):
        layer, phase, amount, fraction = progress
        # Compose plain output provides layer IDs but does not reliably identify
        # their owning service. Do not assign shared layers to guessed containers.
        key = (self.current_stack, layer)
        if key not in self.layer_rows:
            block = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            name = label((self.current_stack + " / " if self.current_stack else "") + layer[:12], "docker-update-name")
            name.set_hexpand(True)
            status = label("", "form-help", 1.0)
            row.append(name)
            row.append(status)
            bar = Gtk.ProgressBar()
            bar.set_pulse_step(.05)
            block.append(row)
            block.append(bar)
            self.layers_box.append(block)
            self.layer_rows[key] = (status, bar)
        status, bar = self.layer_rows[key]
        status.set_text(phase + (" · " + amount if amount else ""))
        bar.set_show_text(fraction is not None)
        if fraction is not None:
            bar.set_fraction(fraction)
            bar.set_text(f"{fraction:.0%}")
        else:
            if self.layer_states.get(key) != (phase.lower(), None):
                bar.set_fraction(0)
            if phase.lower() in ("downloading", "extracting", "verifying checksum"):
                bar.pulse()
        self.layer_states[key] = (phase.lower(), fraction)
        self.layers_heading.set_visible(True)
        self.layers_scroll.set_visible(True)
        if phase.lower() not in ("waiting", "already exists"):
            self.set_stage(2)

    def route_update_line(self, line):
        # Preserve failures before considering any routine progress filtering.
        progress = self.layer_progress(line)
        if progress is not None:
            self.show_layer(progress)
            return
        self.track_line(line)
        # Service progress belongs in its existing bar; log meaningful changes,
        # not every byte counter or repeated percentage.
        if not re.search(r"\b(?:error|failed|denied|fatal|timeout|warning)\b", line, re.I):
            if re.search(r"\b(?:Downloading|Extracting|Pulling)\b", line, re.I):
                if self.percent_of(line) is not None or re.search(r"\d+(?:\.\d+)?\s*[KMGT]?B\b", line, re.I):
                    return
        self.append_log(line)

    def set_stage(self, stage):
        if stage <= self.current_stage:
            return
        self.current_stage = stage
        titles = {
            1: "Stage 1 / 3 — checking images",
            2: "Stage 2 / 3 — downloading updated images",
            3: "Stage 3 / 3 — deploying containers / checking readiness",
        }
        self.stage_label.set_text(titles[stage])

    def render_update_summary(self, final=False):
        total = len(self.image_checks)
        checked = sum(value in ("checked", "failed") for value in self.image_checks.values())
        changed = sum(value == "changed" for value in self.image_results.values())
        unchanged = sum(value == "unchanged" for value in self.image_results.values())
        failed = sum(value == "failed" for value in self.image_checks.values())
        self.summary_label.set_text(
            f"{checked}/{total} image checks finished" + ("" if final else " (discovered so far)") +
            f"  ·  {changed} new images  ·  {unchanged} unchanged  ·  {failed} pull failures"
            + (f"  ·  {len(self.recreated)} containers recreated" if final else "")
        )
        self.stage_bar.set_visible(total > 0)
        self.stage_bar.set_show_text(False)
        self.stage_bar.set_fraction(checked / total if total else 0)

    def track_line(self, line):
        line = line.strip()
        lower = line.lower()
        match = re.search(r"([\w.-]+):\s+scanning services", lower)
        if match is None:
            match = re.search(r"(?:scanning|updating)\s+(?:compose\s+)?([\w.-]+)", lower)
        if match:
            self.current_stack = match.group(1)
            self.current_stage = 1
            self.stage_label.set_text(f"{self.current_stack} — checking images")
        if not self.current_stack:
            return
        stack = self.current_stack
        def key(name):
            return f"{stack}/{name}"

        scan = re.match(r"^Checking\s+([\w.-]+)\s+(\S+)$", line, re.I)
        if scan:
            k = key(scan.group(1))
            self.image_checks.setdefault(k, "pending")
            self.set_row(k, "Checking", None, True)
        attempt = re.match(r"^Pulling\s+([\w.-]+)\s+\(attempt (\d+) of (\d+)\)", line, re.I)
        if attempt:
            k = key(attempt.group(1))
            self.image_checks[k] = "pending"
            self.set_stage(2)
            self.set_row(k, f"Checking registry ({attempt.group(2)}/{attempt.group(3)})", None, True)
        checked = re.match(r"^SUCCESS:\s+([\w.-]+) image check completed\.", line, re.I)
        failed = re.match(r"^ERROR:\s+([\w.-]+) failed after retries\.", line, re.I)
        if checked or failed:
            k = key((checked or failed).group(1))
            self.image_checks[k] = "checked" if checked else "failed"
            self.set_row(k, "Image checked" if checked else "Failed", 1.0 if checked else None)
        outcome = re.match(r"^[✓↻+!]\s+([\w.-]+)\s+(up to date|update downloaded|new or previously stopped|image unavailable)", line, re.I)
        if outcome:
            k = key(outcome.group(1))
            value = outcome.group(2).lower()
            if value == "image unavailable":
                self.image_checks[k] = "failed"
                self.set_row(k, "Failed")
            else:
                self.image_checks[k] = "checked"
                self.image_results[k] = "unchanged" if value == "up to date" else "changed"
                self.set_row(k, "Up to date" if value == "up to date" else "New image ready", 1.0)
        if lower.startswith("applying changes"):
            self.set_stage(3)
        deployment = re.match(r"^Container\s+([\w.-]+)\s+(Recreate|Recreated|Starting|Started|Running|Waiting|Healthy|Unhealthy|Error|Failed)\b", line, re.I)
        if deployment:
            name, phase = deployment.groups()
            k = key(name)
            if k in self.rows:
                phase = phase.lower()
                if phase == "recreated":
                    self.recreated.add(k)
                if phase in ("unhealthy", "error", "failed"):
                    self.set_row(k, "Failed")
                elif phase in ("healthy", "running", "started"):
                    # Preserve image outcome separately from container readiness.
                    result = self.image_results.get(k)
                    self.set_row(k, {"changed": "New image · running", "unchanged": "Unchanged · running"}.get(result, "Running"), 1.0)
                else:
                    self.set_row(k, phase.capitalize(), None, True)
        success = re.match(r"^SUCCESS:\s+([\w.-]+) is running\.", line, re.I)
        failure = re.match(r"^ERROR:\s+(?:Pull failed for\s+([\w.-]+)|([\w.-]+) failed to start or become healthy|Cannot load\s+([\w.-]+) configuration)", line, re.I)
        if success:
            self.stack_results[success.group(1)] = "success"
        elif failure:
            self.stack_results[next(v for v in failure.groups() if v)] = "failed"
        self.render_update_summary()

    def finalize_rows(self):
        for k, result in self.image_results.items():
            stack = k.split("/", 1)[0]
            if self.stack_results.get(stack) == "success":
                self.set_row(k, "Updated" if result == "changed" else "Up to date", 1.0)
            elif self.stack_results.get(stack) == "failed":
                self.set_row(k, "Stack failed · image " + ("downloaded" if result == "changed" else "unchanged"))
            else:
                self.set_row(k, "Image checked · deployment unconfirmed")
        for k, value in self.image_checks.items():
            if value == "failed":
                self.set_row(k, "Failed")
            elif k not in self.image_results:
                self.set_row(k, "Image checked · result unavailable" if value == "checked" else "Not completed")
        self.render_update_summary(final=True)

    def consume_text(self, text):
        self.partial += self.ANSI.sub("", text).replace("\r", "\n")
        chunks = self.partial.split("\n")
        self.partial = chunks.pop()
        for line in chunks:
            clean = "".join(ch for ch in line if ch.isprintable() or ch == "\t").strip()
            if clean:
                self.route_update_line(clean)

    def read_pty(self, fd, _condition):
        try:
            data = os.read(fd, 32768)
        except (OSError, BlockingIOError) as exc:
            if isinstance(exc, BlockingIOError):
                return True
            data = b""
        if data:
            self.last_output_at = time.monotonic()
            self.consume_text(self.decoder.decode(data))
            return True
        if self.partial.strip():
            self.route_update_line(self.partial.strip())
            self.partial = ""
        try:
            os.close(fd)
        except OSError:
            pass
        if self.master_fd == fd:
            self.master_fd = None
        self.pty_watch_id = None
        GLib.timeout_add(250, self.finish_process)
        return False

    def finish_process(self):
        if self.process is None:
            return False
        code = self.process.poll()
        if code is None:
            return True
        self.running = False
        self.manual_result = True
        self.process = None
        self.update_btn.set_sensitive(True)
        self.cancel_btn.set_visible(False)
        if self.pty_watch_id is not None:
            GLib.source_remove(self.pty_watch_id)
            self.pty_watch_id = None
        if self.master_fd is not None:
            try:
                os.close(self.master_fd)
            except OSError:
                pass
            self.master_fd = None
        if self.watchdog_id is not None:
            GLib.source_remove(self.watchdog_id)
            self.watchdog_id = None
        if self.cancel_requested_at is not None:
            self.stage_label.set_text("Update canceled — verify container status")
            self.state_label.set_text("Update canceled")
            self.stage_bar.set_fraction(0.0)
            self.append_log(f"Updater canceled (exit {code}). Check for partially applied updates.")
        elif code == 0:
            self.stage_label.set_text("Update completed successfully")
            self.state_label.set_text("Update finished")
            self.stage_bar.set_fraction(1.0)
            self.stage_bar.set_visible(True)
            self.append_log("Finished successfully. Refreshing container health…")
        else:
            self.stage_label.set_text(f"Update finished with errors (exit {code})")
            self.state_label.set_text("Update failed — review log")
            self.stage_bar.set_fraction(0.0)
            self.append_log(f"Update failed with exit code {code}.")
        self.finalize_rows()
        self.refresh_status()
        return False

    def start_update(self):
        if self.running or self.closed:
            return
        if not self.SCRIPT.is_file() or not os.access(self.SCRIPT, os.X_OK):
            self.owner.show_update_message(
                "Docker updater missing",
                "Install /usr/local/bin/update-docker-stacks from the weekly updater setup first."
            )
            return
        try:
            master, slave = pty.openpty()
            try:
                proc = subprocess.Popen(
                    [str(self.SCRIPT)], stdin=subprocess.DEVNULL,
                    stdout=slave, stderr=slave, start_new_session=True,
                    close_fds=True,
                )
            finally:
                os.close(slave)
            os.set_blocking(master, False)
        except OSError as exc:
            self.owner.show_update_message("Could not start Docker update", str(exc))
            return
        self.process = proc
        self.master_fd = master
        self.running = True
        self.manual_result = False
        self.image_checks.clear()
        self.image_results.clear()
        self.stack_results.clear()
        self.recreated.clear()
        self.summary_label.set_text("Checking configured services…")
        self.clear_layers()
        for status, bar in self.rows.values():
            status.set_text("Waiting")
            bar.set_show_text(False)
            bar.set_fraction(0)
            bar.set_visible(True)
        self.current_stack = ""
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self.partial = ""
        self.last_log_line = ""
        self.current_stage = 1
        self.started_at = time.monotonic()
        self.last_output_at = self.started_at
        self.cancel_requested_at = None
        self.update_btn.set_sensitive(False)
        self.cancel_btn.set_visible(True)
        self.cancel_btn.set_sensitive(True)
        self.elapsed_label.set_text("Elapsed: 0:00")
        self.state_label.set_text("Updating containers…")
        self.stage_label.set_text("Stage 1 / 3 — checking registries")
        self.stage_bar.set_fraction(0)
        self.stage_bar.set_visible(False)
        self.append_log("=== Manual Docker update started ===")
        self.pty_watch_id = GLib.io_add_watch(master, GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self.read_pty)
        GLib.timeout_add(350, self.pulse)
        self.watchdog_id = GLib.timeout_add_seconds(1, self.watch_update)

    def pulse(self):
        if not self.running or self.closed:
            return False
        # Do not present a moving indicator as evidence of progress on a stalled task.
        if self.last_output_at is not None and time.monotonic() - self.last_output_at < 90:
            for key, (phase, fraction) in self.layer_states.items():
                if fraction is None and phase in ("downloading", "extracting", "verifying checksum"):
                    self.layer_rows[key][1].pulse()
        return True

    def watch_update(self):
        """Poll the parent independent of PTY EOF, including abnormal child exits."""
        if self.closed or not self.running or self.process is None:
            self.watchdog_id = None
            return False
        now = time.monotonic()
        if self.process.poll() is not None:
            self.finish_process()
            self.watchdog_id = None
            return False
        elapsed = int(now - self.started_at)
        quiet = int(now - self.last_output_at)
        self.elapsed_label.set_text(
            f"Elapsed: {elapsed // 60}:{elapsed % 60:02d}  ·  "
            f"No new output: {quiet // 60}:{quiet % 60:02d}"
        )
        if self.cancel_requested_at is not None:
            if now - self.cancel_requested_at > 8:
                self.stop_process_group(signal.SIGKILL)
                self.cancel_requested_at = now  # avoid repeated rapid attempts
                self.state_label.set_text("Canceling stalled updater (force-stop sent)")
        elif quiet >= 90:
            self.state_label.set_text(
                "No updater output for 90+ seconds — may be stalled. Cancel is available."
            )
        return True

    def stop_process_group(self, signum):
        if self.process is None or self.process.poll() is not None:
            return
        # start_new_session=True makes the child the leader of its own
        # process group; signal the entire group, not the Docker daemon.
        try:
            os.killpg(self.process.pid, signum)
        except ProcessLookupError:
            pass
        except PermissionError as exc:
            self.append_log("Could not terminate updater: " + str(exc))

    def confirm_cancel(self, _button):
        if not self.running or self.cancel_requested_at is not None:
            return
        dialog = Gtk.Window(title="Cancel Docker update?", transient_for=self.window, modal=True)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        box.add_css_class("dialog-bg")
        dialog.set_child(box)
        note = label(
            "Stop this update and any Compose commands it started? "
            "Containers already recreated will not be rolled back. "
            "Check health afterward; the next scheduled update is unaffected.",
            "form-help",
        )
        note.set_wrap(True)
        box.append(note)
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        cancel = Gtk.Button(label="Keep running")
        cancel.connect("clicked", lambda _: dialog.close())
        proceed = Gtk.Button(label="Stop update")
        proceed.add_css_class("media-action")
        proceed.connect("clicked", lambda _: (dialog.close(), self.cancel_update()))
        actions.append(cancel)
        actions.append(proceed)
        box.append(actions)
        dialog.present()

    def cancel_update(self):
        if not self.running or self.process is None:
            return
        self.cancel_requested_at = time.monotonic()
        self.cancel_btn.set_sensitive(False)
        self.stage_label.set_text("Canceling update…")
        self.state_label.set_text("Sending stop signal to updater and child commands")
        self.append_log("Cancellation requested — sending SIGTERM to updater process group.")
        self.stop_process_group(signal.SIGTERM)

    def confirm_update(self, _button):
        if self.running or self.closed:
            return
        if self.owner.config.get("confirm_docker_updates", True) is False:
            self.start_update()
            return
        dialog = Gtk.Window(title="Docker updates", transient_for=self.window, modal=True)
        dialog.set_default_size(400, -1)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        body.add_css_class("dialog-bg")
        dialog.set_child(body)
        body.append(label("Check for and install container updates?", "form-heading"))
        message = label("Updated containers may restart briefly.", "form-help")
        message.set_wrap(True)
        body.append(message)
        skip = Gtk.CheckButton(label="Don't ask again")
        body.append(skip)
        error = label("", "error-text")
        error.set_wrap(True)
        error.set_visible(False)
        body.append(error)
        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        buttons.set_halign(Gtk.Align.END)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda _: dialog.close())
        proceed = Gtk.Button(label="Update now")
        proceed.add_css_class("media-action")

        def apply(_):
            if skip.get_active():
                updated = copy.deepcopy(self.owner.config)
                updated["confirm_docker_updates"] = False
                try:
                    save_config(updated)
                except (OSError, ValueError) as exc:
                    error.set_text("Could not save preference: " + str(exc))
                    error.set_visible(True)
                    return
                self.owner.config = updated
            dialog.close()
            self.start_update()

        proceed.connect("clicked", apply)
        buttons.append(cancel)
        buttons.append(proceed)
        body.append(buttons)
        dialog.present()

    @staticmethod
    def get_snapshot():
        def props(unit):
            result = subprocess.run(
                ["systemctl", "show", unit,
                 "--property=LoadState,ActiveState,Result,NextElapseUSecRealtime,"
                 "LastTriggerUSec,ExecMainExitTimestamp"],
                capture_output=True, text=True, timeout=8,
            )
            return dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)

        timer = props(DockerUpdatePanel.TIMER)
        service = props(DockerUpdatePanel.SERVICE)
        containers = {}
        ids = subprocess.run(["docker", "ps", "-aq"], capture_output=True,
                             text=True, timeout=10)
        if ids.returncode == 0 and ids.stdout.strip():
            info = subprocess.run(
                ["docker", "inspect", *ids.stdout.split()],
                capture_output=True, text=True, timeout=15,
            )
            if info.returncode == 0:
                for item in json.loads(info.stdout):
                    labels = item.get("Config", {}).get("Labels") or {}
                    if docker_excluded(labels):
                        continue
                    stack = labels.get("com.docker.compose.project", "")
                    name = labels.get("com.docker.compose.service", "")
                    if not stack or not name:
                        continue
                    state = item.get("State", {})
                    health = (state.get("Health") or {}).get("Status")
                    containers[f"{stack}/{name}"] = health or state.get("Status", "unknown")

        services = set(containers)
        # Discover Compose-managed workloads except those explicitly opted out.
        return timer, service, containers, sorted(services)

    def refresh_status(self):
        if self.closed:
            return
        future = self.owner.executor.submit(self.get_snapshot)
        future.add_done_callback(lambda f: GLib.idle_add(self.apply_snapshot, f))

    def apply_snapshot(self, future):
        if self.closed:
            return False
        try:
            timer, service, containers, names = future.result()
        except Exception as exc:
            self.health_label.set_text(f"Status unavailable: {exc}")
            return False
        next_run = timer.get("NextElapseUSecRealtime", "") or "not scheduled"
        last_run = service.get("ExecMainExitTimestamp", "") or "never"
        if timer.get("LoadState") != "loaded":
            next_run = "timer not installed"
        self.next_label.set_text("Next weekly update: " + next_run)
        self.last_label.set_text(
            "Last scheduled run: " + last_run + " · " + service.get("Result", "unknown")
        )
        self.weekly_running = service.get("ActiveState") == "activating"
        if not self.running and not self.manual_result:
            self.state_label.set_text(
                "Weekly update currently running" if self.weekly_running else
                "Updater ready" if self.SCRIPT.exists() else "Updater script not installed"
            )
        healthy = sum(1 for x in containers.values() if x in ("healthy", "running"))
        self.health_label.set_text(
            f"Container health: {healthy}/{len(containers)} running or healthy"
            if containers else "Container health: no Compose containers found"
        )
        for key in names:
            self.add_row(key)
            if not self.running and not self.weekly_running and not self.manual_result:
                state = containers.get(key, "not running")
                status, bar = self.rows[key]
                status.set_text(state.capitalize())
                bar.set_visible(False)
        return False

    def show_journal(self):
        if self.running or self.closed:
            return
        future = self.owner.executor.submit(
            lambda: subprocess.run(
                ["journalctl", "-u", self.SERVICE, "-n", "180",
                 "-o", "cat", "--no-pager"],
                capture_output=True, text=True, timeout=12,
            )
        )
        future.add_done_callback(lambda f: GLib.idle_add(self.display_journal, f))

    def display_journal(self, future):
        if self.closed or self.running:
            return False
        try:
            output = future.result()
            contents = output.stdout.strip() or output.stderr.strip() or "No update history yet."
        except Exception as exc:
            contents = str(exc)
        if contents == self.previous_journal:
            return False
        self.previous_journal = contents
        self.log_buffer.set_text("")
        self.last_log_line = ""
        self.current_stack = ""
        lines = contents.splitlines()[-180:]
        markers = [i for i, line in enumerate(lines) if "========== DOCKER UPDATE:" in line]
        if markers:
            marker = lines[markers[-1]]
            if marker != self.journal_run:
                if not self.manual_result:
                    self.clear_layers()
                    self.image_checks.clear()
                    self.image_results.clear()
                    self.stack_results.clear()
                    self.recreated.clear()
                    self.current_stage = 1
                self.journal_run = marker
            lines = lines[markers[-1]:]
        for line in lines:
            if self.manual_result:
                if self.layer_progress(line) is None:
                    self.append_log(line)
            else:
                self.route_update_line(line)
        return False

    def tick(self):
        if self.closed:
            return False
        now = time.monotonic()
        if now - self.last_refresh > 15:
            self.last_refresh = now
            self.refresh_status()
        if self.weekly_running and not self.running and now - self.last_journal_refresh > 6:
            self.last_journal_refresh = now
            self.show_journal()
        return True


if __name__ == "__main__":
    raise SystemExit(MediaDock().run(sys.argv))
