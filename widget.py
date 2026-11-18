#!/usr/bin/python3
"""Media Dock mini widget. A GTK4 floating launcher for GNOME/Zorin.

This is a regular window, not a GNOME wallpaper-layer extension. In Wayland,
GTK clients cannot themselves set an absolute position or stay below windows.
"""
from __future__ import annotations

import concurrent.futures
import json
import sys
from pathlib import Path

try:
    import gi
    gi.require_version('Gtk', '4.0')
    from gi.repository import Gdk, Gio, GLib, Gtk, Pango
except (ImportError, ValueError) as exc:
    sys.exit(f'GTK4 and PyGObject required: {exc}')

from config import CONFIG_FILE, default_config, load_config, resolve_url, widget_services
from media_dock import tcp_reachable
from stack_health import get_vpn_report

AUTOSTART_FILE = Path.home() / '.config/autostart/media-dock-widget.desktop'
LAUNCHER_FILE = Path.home() / '.local/share/applications/media-dock-widget.desktop'

CSS = '''
window.media-widget { background: #111725; color: #eef2fa; }
.widget-shell { background: #111725; border: 1px solid #39445e; border-radius: 18px; }
.widget-header { padding: 15px 16px 13px; background: #192235; border-radius: 18px 18px 0 0; }
.widget-title { font-size: 17px; font-weight: 800; color: #f5f7ff; }
.widget-detail { font-size: 11px; color: #a7b4cd; }
.widget-logo { font-size: 19px; font-weight: 800; color: #a5b7ff; }
.widget-grid { padding: 15px; }
button.widget-card { border: 1px solid #344058; background: #202b3e; border-radius: 13px; padding: 11px 9px;
                     box-shadow: none; color: #fff; min-width: 124px; min-height: 72px; }
button.widget-card:hover { background: #303d59; border-color: #7d8fd3; }
.widget-mark { font-size: 17px; font-weight: 800; color: #cdd6ff; }
.widget-service { font-size: 12px; font-weight: 650; color: #f3f6fc; }
.widget-state { font-size: 12px; color: #9caabe; }
.widget-up { color: #67dca8; }
.widget-down { color: #ed8a93; }
.widget-amber { color: #f5c66c; }
.widget-vpn { padding: 3px 16px 9px; color: #e1e9f8; font-size: 13px; }
.widget-footer { padding: 11px 15px 13px; background: #172033; border-radius: 0 0 18px 18px; }
button.widget-small { border-radius: 9px; border: 0; background: #27354c; padding: 5px 11px;
                     color: #d8e3fa; box-shadow: none; }
button.widget-small:hover { background: #3d5374; }
.widget-muted { font-size: 11px; color: #9daec6; }
'''


def accessible_label(text, style='widget-service'):
    item = Gtk.Label(label=text)
    item.add_css_class(style)
    item.set_ellipsize(Pango.EllipsizeMode.END)
    return item


class MediaDockWidget:
    def __init__(self):
        self.app = Gtk.Application(application_id='com.local.MediaDockWidget')
        self.app.connect('activate', self.activate)
        self.window = None
        self.executor = concurrent.futures.ThreadPoolExecutor(max_workers=6)
        self.config = default_config()
        self._last_file_snapshot = None
        self.statuses = {}
        self.badges = {}
        self.count_label = None
        self.vpn_label = None
        self.grid_box = None
        self.autostart_button = None
        self._generation = 0
        self._closed = False

    def run(self, argv):
        return self.app.run(argv)

    def activate(self, app):
        if self.window:
            self.window.present()
            return
        display = Gdk.Display.get_default()
        if display:
            provider = Gtk.CssProvider()
            provider.load_from_data(CSS.encode('utf-8'))
            Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.window = Gtk.ApplicationWindow(application=app, title='Media Dock Widget')
        self.window.add_css_class('media-widget')
        self.window.set_decorated(False)
        self.window.set_resizable(False)
        self.window.set_default_size(500, 430)
        self.window.connect('close-request', self.on_close)

        outside = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outside.add_css_class('widget-shell')
        self.window.set_child(outside)

        # A WindowHandle lets the user move a borderless window under GNOME/Wayland.
        drag_handle = Gtk.WindowHandle()
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        header.add_css_class('widget-header')
        drag_handle.set_child(header)
        outside.append(drag_handle)

        logo = accessible_label('▦', 'widget-logo')
        header.append(logo)
        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title_box.append(accessible_label('MEDIA DOCK', 'widget-title'))
        self.count_label = accessible_label('Checking services…', 'widget-detail')
        self.count_label.set_xalign(0)
        title_box.append(self.count_label)
        title_box.set_hexpand(True)
        header.append(title_box)

        refresh = Gtk.Button.new_from_icon_name('view-refresh-symbolic')
        refresh.add_css_class('widget-small')
        refresh.set_tooltip_text('Check services again')
        refresh.connect('clicked', lambda _: self.refresh())
        header.append(refresh)
        close = Gtk.Button.new_from_icon_name('window-close-symbolic')
        close.add_css_class('widget-small')
        close.set_tooltip_text('Close widget (it can be reopened from the applications menu)')
        close.connect('clicked', lambda _: self.window.close())
        header.append(close)

        self.grid_box = Gtk.Grid(column_spacing=8, row_spacing=8)
        self.grid_box.add_css_class('widget-grid')
        self.grid_box.set_column_homogeneous(True)
        outside.append(self.grid_box)
        self.vpn_label = accessible_label('● Gluetun VPN: checking…', 'widget-vpn')
        outside.append(self.vpn_label)

        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        footer.add_css_class('widget-footer')
        outside.append(footer)
        open_full = Gtk.Button(label='Open full launcher ↗')
        open_full.add_css_class('widget-small')
        open_full.connect('clicked', lambda _: self.open_full_launcher())
        footer.append(open_full)
        flow_btn = Gtk.Button(label='Stack Flow ↗')
        flow_btn.add_css_class('widget-small')
        flow_btn.connect('clicked', lambda _: self.open_flow())
        footer.append(flow_btn)
        filler = Gtk.Box()
        filler.set_hexpand(True)
        footer.append(filler)
        self.autostart_button = Gtk.CheckButton(label='Start at login')
        self.autostart_button.add_css_class('widget-muted')
        self.autostart_button.set_active(AUTOSTART_FILE.exists())
        self.autostart_button.connect('toggled', self.toggle_autostart)
        footer.append(self.autostart_button)

        self.reload(force=True)
        self.refresh()
        GLib.timeout_add_seconds(60, self.tick)
        self.window.present()

    def on_close(self, _window):
        self._closed = True
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.window = None
        return False

    def file_snapshot(self):
        try:
            stat = CONFIG_FILE.stat()
            return (stat.st_mtime_ns, stat.st_size)
        except OSError:
            return None

    def reload(self, force=False):
        snapshot = self.file_snapshot()
        if not force and snapshot == self._last_file_snapshot:
            return False
        try:
            loaded = load_config()
        except ValueError:
            # A bad or partially written config should not crash a running widget.
            return False
        self._last_file_snapshot = snapshot
        self.config = loaded
        self.rebuild()
        return True

    def rebuild(self):
        while child := self.grid_box.get_first_child():
            self.grid_box.remove(child)
        self.badges = {}
        services = widget_services(self.config)
        for index, svc in enumerate(services):
            button = Gtk.Button()
            button.add_css_class('widget-card')
            button.set_tooltip_text(resolve_url(svc['url'], self.config['server_host']))
            vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            mark = accessible_label(str(svc.get('mark') or svc['name'][:2]).upper(), 'widget-mark')
            mark.set_xalign(0)
            mark.set_hexpand(True)
            top.append(mark)
            status = accessible_label('●', 'widget-state')
            status.set_tooltip_text('Checking…')
            top.append(status)
            vbox.append(top)
            name = accessible_label(svc['name'])
            name.set_xalign(0)
            vbox.append(name)
            button.set_child(vbox)
            button.connect('clicked', lambda _button, s=svc: self.launch(s))
            self.grid_box.attach(button, index % 3, index // 3, 1, 1)
            self.badges[svc['id']] = status
        if not services:
            notice = accessible_label('No widget shortcuts selected. Edit a service in Media Dock.')
            notice.set_wrap(True)
            self.grid_box.attach(notice, 0, 0, 3, 1)
        self.update_badges()

    def update_badges(self):
        for service_id, widget in self.badges.items():
            state = self.statuses.get(service_id)
            widget.remove_css_class('widget-up')
            widget.remove_css_class('widget-down')
            if state is True:
                widget.add_css_class('widget-up')
                widget.set_tooltip_text('Port reachable')
            elif state is False:
                widget.add_css_class('widget-down')
                widget.set_tooltip_text('No TCP response')
            else:
                widget.set_tooltip_text('Checking…')
        total = len(self.config['services'])
        reachable = sum(self.statuses.get(s['id']) is True for s in self.config['services'])
        if self.count_label:
            self.count_label.set_text(f'{reachable} / {total} services reachable')

    def refresh(self):
        self._generation += 1
        generation = self._generation
        for service in self.config['services']:
            sid = service['id']
            url = resolve_url(service['url'], self.config['server_host'])
            self.statuses[sid] = None
            try:
                future = self.executor.submit(tcp_reachable, url)
            except RuntimeError:
                continue
            def finished(f, sid=sid, url=url, generation=generation):
                try:
                    result = f.result()
                except Exception:
                    result = False
                GLib.idle_add(self.status_done, sid, url, generation, result)
            future.add_done_callback(finished)
        self.update_badges()
        try:
            vpn_future = self.executor.submit(get_vpn_report,
                self.config.get("vpn_container", "gluetun"),
                self.config.get("torrent_container", "qbittorrent"))
            vpn_future.add_done_callback(lambda f, gen=generation: GLib.idle_add(
                self.vpn_done, gen, f.result() if not f.exception() else None
            ))
        except RuntimeError:
            pass

    def vpn_done(self, generation, report):
        if self._closed or generation != self._generation or self.vpn_label is None:
            return False
        for css in ('widget-up', 'widget-down', 'widget-amber'):
            self.vpn_label.remove_css_class(css)
        if report is None:
            state, txt, cls = 'unverified', 'UNKNOWN', 'widget-amber'
        else:
            state = report['vpn'].state
            txt = ('HEALTHY' if state == 'healthy' else
                   'VPN DOWN' if state in ('stopped', 'unhealthy') else 'UNKNOWN')
            cls = ('widget-up' if state == 'healthy' else
                   'widget-down' if state in ('stopped', 'unhealthy') else 'widget-amber')
        self.vpn_label.set_text(f'● Gluetun VPN: {txt}')
        self.vpn_label.add_css_class(cls)
        if report:
            route = report['torrent_vpn_route']
            self.vpn_label.set_tooltip_text(report['vpn'].description + '\n' + report['route_description'])
        return False

    def status_done(self, sid, url, generation, reachable):
        if self._closed or generation != self._generation:
            return False
        svc = next((s for s in self.config['services'] if s['id'] == sid), None)
        if svc is None or resolve_url(svc['url'], self.config['server_host']) != url:
            return False
        self.statuses[sid] = reachable
        self.update_badges()
        return False

    def tick(self):
        if self._closed or self.window is None:
            return False
        self.reload()
        self.refresh()
        return True

    def launch(self, svc):
        url = resolve_url(svc['url'], self.config['server_host'])
        try:
            Gio.AppInfo.launch_default_for_uri(url, None)
        except GLib.Error as exc:
            print(f'Could not open {url}: {exc}', file=sys.stderr)

    def open_flow(self):
        script = Path(__file__).with_name('flow_chart.py')
        try:
            Gio.Subprocess.new(['/usr/bin/python3', str(script)], Gio.SubprocessFlags.NONE)
        except GLib.Error as exc:
            print(f'Could not open Stack Flow: {exc}', file=sys.stderr)

    def open_full_launcher(self):
        script = Path(__file__).with_name('media_dock.py')
        try:
            Gio.Subprocess.new(['/usr/bin/python3', str(script)], Gio.SubprocessFlags.NONE)
        except GLib.Error as exc:
            print(f'Could not open Media Dock: {exc}', file=sys.stderr)

    def toggle_autostart(self, button):
        try:
            if button.get_active():
                if not LAUNCHER_FILE.is_file():
                    raise OSError('Install Media Dock first so its desktop entry exists.')
                AUTOSTART_FILE.parent.mkdir(parents=True, exist_ok=True)
                AUTOSTART_FILE.write_text(LAUNCHER_FILE.read_text(encoding='utf-8'), encoding='utf-8')
            else:
                AUTOSTART_FILE.unlink(missing_ok=True)
        except OSError as exc:
            print(f'Could not change startup preference: {exc}', file=sys.stderr)
            button.set_active(not button.get_active())


if __name__ == '__main__':
    raise SystemExit(MediaDockWidget().run(sys.argv))
