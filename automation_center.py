"""GTK4 control panel for media-stack scripts and scheduled maintenance.

This window does not install a stack or run commands on startup.
"""
from __future__ import annotations

import copy

from gi.repository import GLib, Gtk, Pango

from automation_backend import (
    add_script, add_system_unit, may_control, music_pipeline, perform_action,
    recent_logs, set_control, snapshot,
)
from config import save_config


def _text(message: str, style: str = "form-help") -> Gtk.Label:
    widget = Gtk.Label(label=message, xalign=0)
    widget.set_wrap(True)
    widget.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    widget.add_css_class(style)
    return widget


class AutomationCenter:
    def __init__(self, owner):
        self.owner = owner
        self.closed = False
        self.busy = False
        self.window = Gtk.ApplicationWindow(application=owner.app, title="Automation center")
        self.window.set_transient_for(owner.window)
        self.window.set_default_size(960, 730)
        self.window.set_size_request(580, 420)
        self.window.connect("close-request", self.on_close)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.set_margin_top(20)
        outer.set_margin_bottom(20)
        outer.set_margin_start(22)
        outer.set_margin_end(22)
        self.window.set_child(outer)
        outer.append(_text("Automation center", "page-title"))
        outer.append(_text(
            "Scripts from ~/docker/media-stack and scripts you added explicitly. "
            "The scheduled Docker updater is shown for status and logs only.",
            "page-subtitle",
        ))
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=9)
        for title, handler in (
            ("Refresh", self.refresh),
            ("Add media script", lambda: self.add_dialog("script")),
        ):
            button = Gtk.Button(label=title)
            button.add_css_class("media-action")
            button.connect("clicked", lambda _w, fn=handler: fn())
            bar.append(button)
        outer.append(bar)
        self.status = _text("Discovering integrations…", "form-help")
        outer.append(self.status)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_vexpand(True)
        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        scroll.set_child(self.content)
        outer.append(scroll)
        outer.append(_text(
            "Scripts are never run automatically by this window. Enable run explicitly "
            "for discovered scripts; the Docker updater is controlled in Docker updates.",
            "grid-note",
        ))
        self.window.present()
        self.refresh()
        GLib.timeout_add_seconds(30, self.tick)

    def on_close(self, _window):
        self.closed = True
        return False

    def tick(self):
        if self.closed:
            return False
        self.refresh()
        return True

    def refresh(self):
        if self.closed or self.busy:
            return
        self.busy = True
        self.status.set_text("Checking local integrations…")
        current_config = copy.deepcopy(self.owner.config)
        future = self.owner.executor.submit(snapshot, current_config)
        future.add_done_callback(lambda f: GLib.idle_add(self.show_snapshot, f))

    def show_snapshot(self, future):
        self.busy = False
        if self.closed:
            return False
        try:
            items = future.result()
        except Exception as exc:
            self.status.set_text("Unable to discover integrations: " + str(exc))
            return False

        while child := self.content.get_first_child():
            self.content.remove(child)
        scripts = [item for item in items if item.kind == "script"]
        updater = [item for item in items if item.kind == "system_service"]
        self.status.set_text(
            "%d media scripts · %s" % (
                len(scripts), "scheduled updater detected" if updater else "updater not installed"
            )
        )

        self.content.append(_text("Media-stack scripts · " + str(len(scripts)), "section-title"))
        if not scripts:
            self.content.append(_text(
                "No Bash/Python helpers found in ~/docker/media-stack. "
                "Add a media-related script manually if it lives elsewhere."
            ))
        for item in scripts:
            self.content.append(self.make_row(item))

        self.content.append(_text("Scheduled Docker updater", "section-title"))
        if not updater:
            self.content.append(_text(
                "docker-weekly-update.service is not installed or cannot be queried."
            ))
        for item in updater:
            self.content.append(self.make_row(item))
        return False

    def make_row(self, item):
        row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        row.add_css_class("drive-card")
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        name = item.detail if item.kind == "script" else item.name
        name_label = _text(name, "drive-name")
        name_label.set_hexpand(True)
        header.append(name_label)
        state_style = "status-up" if item.state in ("running", "active", "ready") else "status-down"
        header.append(_text(item.state, state_style))
        row.append(header)
        if item.detail and item.kind != "script":
            row.append(_text(item.detail[:200], "drive-help"))
        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        if item.kind in ("docker", "user_service"):
            approve = Gtk.CheckButton(label="Allow controls")
            approve.set_active(may_control(item, self.owner.config))
            approve.connect("toggled", lambda w, i=item: self.toggle_permission(w, i))
            buttons.append(approve)
        self.action_button(buttons, "Logs", lambda _w, i=item: self.show_logs(i))
        if item.kind == "script" and item.state == "ready" and not may_control(item, self.owner.config):
            self.action_button(buttons, "Enable run", lambda _w, i=item: self.enable_script(i))
        if may_control(item, self.owner.config):
            if item.kind == "script":
                self.action_button(buttons, "Run", lambda _w, i=item: self.confirm(i, "run"))
            elif item.kind != "system_service":
                for action in ("start", "stop", "restart"):
                    self.action_button(buttons, action.capitalize(),
                                       lambda _w, i=item, a=action: self.confirm(i, a))
        row.append(buttons)
        return row

    @staticmethod
    def action_button(parent, name, callback):
        button = Gtk.Button(label=name)
        button.add_css_class("media-action")
        button.connect("clicked", callback)
        parent.append(button)

    def enable_script(self, item):
        previous = copy.deepcopy(self.owner.config)
        try:
            add_script(self.owner.config, item.name)
            save_config(self.owner.config)
        except (OSError, ValueError) as exc:
            self.owner.config = previous
            self.status.set_text("Cannot enable script: " + str(exc))
            return
        self.refresh()

    def toggle_permission(self, widget, item):
        previous = copy.deepcopy(self.owner.config)
        try:
            set_control(self.owner.config, item, widget.get_active())
            save_config(self.owner.config)
        except (OSError, ValueError) as exc:
            self.owner.config = previous
            self.status.set_text("Cannot save permission: " + str(exc))
            self.refresh()
            return
        self.refresh()

    def confirm(self, item, action):
        dialog = Gtk.Dialog(title="Confirm automation action", transient_for=self.window, modal=True)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Confirm " + action, Gtk.ResponseType.OK)
        content = dialog.get_content_area()
        content.set_margin_top(20)
        content.set_margin_bottom(20)
        content.set_margin_start(20)
        content.set_margin_end(20)
        content.append(_text(
            "Run %s on %s (%s)? This can interrupt downloads or background tasks. "
            "The command runs as your current Linux user, without sudo."
            % (action, item.name, item.kind)
        ))
        dialog.connect("response", lambda d, response:
                       (d.close(), self.launch_action(item, action))
                       if response == Gtk.ResponseType.OK else d.close())
        dialog.present()

    def launch_action(self, item, action):
        if self.closed:
            return
        self.status.set_text("Running " + action + " on " + item.name + "…")
        config = copy.deepcopy(self.owner.config)
        task = self.owner.executor.submit(perform_action, item, config, action)
        task.add_done_callback(lambda f: GLib.idle_add(self.action_result, f))

    def action_result(self, future):
        if self.closed:
            return False
        try:
            self.status.set_text(future.result() or "Command completed.")
        except Exception as exc:
            self.status.set_text("Action failed: " + str(exc))
        self.refresh()
        return False

    def show_logs(self, item):
        if self.closed:
            return
        self.status.set_text("Reading logs for " + item.name + "…")
        task = self.owner.executor.submit(recent_logs, item)
        task.add_done_callback(lambda f: GLib.idle_add(self.present_logs, item, f))

    def present_logs(self, item, future):
        if self.closed:
            return False
        try:
            output = future.result()
        except Exception as exc:
            output = "Could not read logs: " + str(exc)
        win = Gtk.Window(title="Logs · " + item.name)
        win.set_transient_for(self.window)
        win.set_default_size(850, 550)
        box = Gtk.ScrolledWindow()
        view = Gtk.TextView()
        view.set_editable(False)
        view.set_cursor_visible(False)
        view.set_monospace(True)
        view.get_buffer().set_text(output)
        box.set_child(view)
        win.set_child(box)
        win.present()
        self.status.set_text("Logs loaded for " + item.name)
        return False

    def add_dialog(self, kind):
        title = "Add a media-stack script" if kind == "script" else "Track a system service"
        prompt = ("Absolute path to a media-related .py or .sh script inside your home folder:"
                  if kind == "script" else "System unit name, e.g. backup.service:")
        dialog = Gtk.Dialog(title=title, transient_for=self.window, modal=True)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Add", Gtk.ResponseType.OK)
        content = dialog.get_content_area()
        content.set_margin_top(18)
        content.set_margin_bottom(18)
        content.set_margin_start(20)
        content.set_margin_end(20)
        content.set_spacing(9)
        content.append(_text(prompt))
        entry = Gtk.Entry()
        entry.set_hexpand(True)
        content.append(entry)

        def done(d, response):
            if response != Gtk.ResponseType.OK:
                d.close()
                return
            value = entry.get_text().strip()
            try:
                if kind == "script":
                    add_script(self.owner.config, value)
                else:
                    add_system_unit(self.owner.config, value)
                save_config(self.owner.config)
            except (OSError, ValueError) as exc:
                self.status.set_text("Cannot add integration: " + str(exc))
                return
            d.close()
            self.refresh()

        dialog.connect("response", done)
        dialog.present()
