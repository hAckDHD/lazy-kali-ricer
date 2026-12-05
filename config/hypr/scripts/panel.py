#!/usr/bin/env python3
"""Drop-down control panels for the bar (GTK).

  panel.py network     Ethernet section (switch per device) and Wi-Fi section
                       (radio switch + nearby networks, click one to join).
  panel.py bluetooth   Bluetooth power switch + paired devices (switch = connected).
  panel.py calendar    Month calendar under the clock, today marked.

Running it again while a panel is open closes that panel. Esc closes it too.
"""
import datetime
import os
import re
import signal
import subprocess
import sys
import threading

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

APP_ID = "rice-panel"  # Hyprland window rule matches this class
BT_HEIGHT = 520        # Bluetooth panel height in px (see Panel.__init__)
MODES = ("network", "bluetooth", "calendar")
WIDTH = {"calendar": 340}  # panel width in px; 440 when not listed
TITLE = {"calendar": "rice-calendar"}  # a second window rule matches this title and centres it under the clock
PIDFILE = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "rice-panel.pid")

CSS = b"""
window { background: transparent; }
#panel {
    background: rgba(22, 25, 30, 0.97);
    border: 2px solid __LKR_PRIMARY__;
    border-radius: 14px;
    padding: 16px;
}
* { font-family: "Hack", "Font Awesome 6 Free Solid", "Font Awesome 6 Brands Regular", monospace; font-size: 14px; color: #dfe9e3; }
.section { color: __LKR_ACCENT__; font-weight: bold; font-size: 15px; }
.card { background: #23272e; border-radius: 10px; padding: 10px 12px; }
.name { font-weight: bold; }
.sub { color: #8a988f; font-size: 12px; }
.on { color: __LKR_PRIMARY__; }
.off { color: #ff5370; }
separator { background: rgba(__LKR_ACCENT_RGB__, 0.35); min-height: 1px; margin: 6px 0; }
switch { background: #3a3f48; border-radius: 14px; border: none; min-width: 46px; min-height: 24px; }
switch:checked { background: __LKR_PRIMARY__; }
switch slider { background: #f2f5f3; border-radius: 12px; min-width: 22px; min-height: 22px; margin: 1px; border: none; }
switch image { color: transparent; }
list, row { background: transparent; }
row { border-radius: 10px; padding: 0; margin: 2px 0; }
row:hover .card, row:selected .card { background: #2e3440; }
row.active .card { border-left: 3px solid __LKR_PRIMARY__; }
entry { background: #15181c; border: 1px solid __LKR_ACCENT__; border-radius: 8px; padding: 6px 8px; color: #ffffff; }
button { background: __LKR_PRIMARY__; border: none; border-radius: 8px; padding: 6px 12px; }
button label { color: #0a0f0b; font-weight: bold; }
scrolledwindow { border: none; }
calendar { background: transparent; border: none; padding: 4px; }
calendar.header { background: transparent; border: none; }
calendar.button { background: transparent; color: __LKR_ACCENT__; }
calendar.button:hover { color: __LKR_PRIMARY__; }
calendar:indeterminate { color: #4a5149; }
calendar.highlight { color: __LKR_ACCENT__; font-weight: bold; }
calendar:selected { background: __LKR_PRIMARY__; color: #0a0f0b; border-radius: 8px; }
.today { color: __LKR_PRIMARY__; font-size: 18px; font-weight: bold; }
"""


def run(*cmd, timeout=25):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        return 1, "timed out"


def nm_rows(*args):
    """Rows of a terse nmcli listing, split on unescaped colons."""
    out = run("nmcli", "-t", *args)[1]
    return [[f.replace("\\:", ":") for f in re.split(r"(?<!\\):", line)] for line in out.splitlines() if line]


def bt_devices(kind=None):
    args = ("devices", kind) if kind else ("devices",)
    return [line.split(" ", 2)[1:] for line in run("bluetoothctl", *args)[1].splitlines()
            if line.startswith("Device ")]


def label(text, cls=None, xalign=0.0):
    w = Gtk.Label(label=text, xalign=xalign)
    w.set_ellipsize(3)
    if cls:
        w.get_style_context().add_class(cls)
    return w


class Panel(Gtk.Window):
    def __init__(self, mode):
        super().__init__(title=TITLE.get(mode, APP_ID))
        self.mode = mode
        self.width = WIDTH.get(mode, 440)
        self.busy = False
        self.scanning = False        # Bluetooth discovery running?
        self.scan_proc = None        # the `bluetoothctl scan on` process kept alive while scanning
        self.scan_timer = 0          # GLib source id that redraws found devices
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_default_size(self.width, -1)
        if mode == "bluetooth":
            # Fixed height: Hyprland grows a floating window from its centre, so a panel that
            # resized as the scan found devices would creep up over the bar. The list scrolls instead.
            self.set_size_request(440, BT_HEIGHT)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)
        self.connect("key-press-event", lambda _w, e: e.keyval == Gdk.KEY_Escape and Gtk.main_quit())
        self.connect("destroy", lambda *_: self.stop_scan())
        self.connect("destroy", Gtk.main_quit)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, name="panel")
        self.add(self.box)
        self.refresh()

    # ----- plumbing -----
    def act(self, *cmd):
        """Run a command off the UI thread, then redraw with the new state."""
        if self.busy:
            return
        self.busy = True

        def work():
            code, msg = run(*cmd)
            if code != 0 or "Failed" in msg:
                run("notify-send", "-u", "critical", self.mode.capitalize(), msg[-200:] or "Failed")
            GLib.idle_add(self.done)

        threading.Thread(target=work, daemon=True).start()

    def done(self):
        self.busy = False
        self.refresh()

    def refresh(self):
        # Keep the device list where the user scrolled it: the scan redraws every 2 s.
        pos = self.scroll.get_vadjustment().get_value() if getattr(self, "scroll", None) else 0
        self.scroll = None
        for child in self.box.get_children():
            self.box.remove(child)
        getattr(self, "build_" + self.mode)()
        self.box.show_all()
        if self.mode != "bluetooth":
            self.resize(self.width, 1)
        if self.scroll and pos:
            adj = self.scroll.get_vadjustment()
            GLib.idle_add(lambda: adj.set_value(min(pos, adj.get_upper() - adj.get_page_size())) and False)

    def scroll_area(self):
        """A vertical box inside a scrolled window that fills the rest of the panel."""
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        self.scroll.add(inner)
        self.box.pack_start(self.scroll, True, True, 0)
        return inner

    def header(self, title, state=None, on_toggle=None):
        row = Gtk.Box(spacing=10)
        row.pack_start(label(title, "section"), True, True, 0)
        if on_toggle:
            row.pack_end(self.switch(state, on_toggle), False, False, 0)
        self.box.pack_start(row, False, False, 0)

    def scan_header(self, title):
        """Section header with a Scan / Stop-scan button on the right (Bluetooth)."""
        row = Gtk.Box(spacing=10)
        row.pack_start(label(title, "section"), True, True, 0)
        btn = Gtk.Button(label="Stop scan" if self.scanning else "Scan")
        btn.connect("clicked", lambda _b: self.toggle_scan())
        row.pack_end(btn, False, False, 0)
        self.box.pack_start(row, False, False, 0)

    def toggle_scan(self):
        self.stop_scan() if self.scanning else self.start_scan()
        self.refresh()

    def start_scan(self):
        # Discovery lives only as long as the bluetoothctl that started it stays connected,
        # so hold an interactive bluetoothctl open with "scan on" rather than a one-shot command.
        if self.scanning:
            return
        try:
            self.scan_proc = subprocess.Popen(["bluetoothctl"], stdin=subprocess.PIPE,
                                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True)
            self.scan_proc.stdin.write("scan on\n")
            self.scan_proc.stdin.flush()
        except OSError:
            self.scan_proc = None
            return
        self.scanning = True
        self.scan_timer = GLib.timeout_add_seconds(2, self._scan_tick)  # redraw newly found devices

    def _scan_tick(self):
        if not self.scanning:
            return False
        self.refresh()
        return True

    def stop_scan(self):
        if not self.scanning:
            return
        self.scanning = False
        if self.scan_timer:
            GLib.source_remove(self.scan_timer)
            self.scan_timer = 0
        if self.scan_proc:
            self.scan_proc.terminate()  # closing the connection stops discovery
            try:
                self.scan_proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.scan_proc.kill()
            self.scan_proc = None

    def pair(self, mac):
        # mac is a controller address (hex and colons), safe to interpolate.
        self.act("bash", "-c", "bluetoothctl pair %s && bluetoothctl trust %s && bluetoothctl connect %s"
                 % (mac, mac, mac))

    def switch(self, state, on_toggle):
        sw = Gtk.Switch(valign=Gtk.Align.CENTER)
        sw.set_active(bool(state))
        sw.connect("state-set", lambda _s, want: on_toggle(want) or True)
        return sw

    def card(self, title, sub, sub_cls="sub", end=None):
        card = Gtk.Box(spacing=10)
        card.get_style_context().add_class("card")
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        text.pack_start(label(title, "name"), False, False, 0)
        text.pack_start(label(sub, sub_cls), False, False, 0)
        card.pack_start(text, True, True, 0)
        if end:
            card.pack_end(end, False, False, 0)
        return card

    # ----- network -----
    def build_network(self):
        self.header("  Ethernet")
        wired = [r for r in nm_rows("-f", "DEVICE,TYPE,STATE,CONNECTION", "device") if r[1] == "ethernet"]
        wired.sort(key=lambda r: not r[2].startswith("connected"))  # connected adapters first
        for dev, _typ, state, conn in wired:
            up = state.startswith("connected")
            sw = self.switch(up, lambda want, d=dev: self.act("nmcli", "device", "connect" if want else "disconnect", d))
            self.box.pack_start(self.card(dev, ("Connected · " + conn) if up else state.capitalize(),
                                          "on" if up else "off", sw), False, False, 0)
        if not wired:
            self.box.pack_start(label("No wired adapter", "sub"), False, False, 0)

        self.box.pack_start(Gtk.Separator(), False, False, 0)
        radio = run("nmcli", "radio", "wifi")[1] == "enabled"
        self.header("  Wi-Fi", radio, lambda want: self.act("nmcli", "radio", "wifi", "on" if want else "off"))
        if not radio:
            self.box.pack_start(label("Wi-Fi is off", "sub"), False, False, 0)
            return

        saved = {r[0] for r in nm_rows("-f", "NAME", "connection", "show")}
        nets, seen = [], set()
        for row in nm_rows("-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan", "auto"):
            if len(row) >= 4 and row[1] and row[1] not in seen:
                seen.add(row[1])
                nets.append(row[:4])
        nets.sort(key=lambda r: r[0].strip() != "*")  # the connected network first
        if not nets:
            self.box.pack_start(label("No networks in range", "sub"), False, False, 0)
            return

        lst = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        for in_use, ssid, sig, sec in nets:
            active = in_use.strip() == "*"
            secured = bool(sec) and sec != "--"
            sub = "Connected" if active else ("%s%s" % (sec if secured else "Open", " · saved" if ssid in saved else ""))
            row = Gtk.ListBoxRow()
            holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            holder.pack_start(self.card(("  " if secured else "") + ssid, sub, "on" if active else "sub",
                                        label(sig + "%", "on", 1.0)), False, False, 0)
            row.add(holder)
            if active:
                row.get_style_context().add_class("active")
            row.net = (ssid, active, secured, ssid in saved, holder)
            lst.add(row)
        lst.connect("row-activated", self.on_wifi)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.set_min_content_height(min(64 * len(nets), 380))
        scroll.add(lst)
        self.box.pack_start(scroll, True, True, 0)

    def on_wifi(self, _lst, row):
        ssid, active, secured, known, holder = row.net
        if active:
            self.act("nmcli", "connection", "down", "id", ssid)
        elif known:
            self.act("nmcli", "connection", "up", "id", ssid)
        elif not secured:
            self.act("nmcli", "device", "wifi", "connect", ssid)
        elif len(holder.get_children()) == 1:  # new secured network: ask for the password inline
            line = Gtk.Box(spacing=8, margin_top=6, margin_bottom=4)
            entry = Gtk.Entry(visibility=False, placeholder_text="Password")
            join = Gtk.Button(label="Join")
            go = lambda *_: entry.get_text() and self.act("nmcli", "device", "wifi", "connect", ssid,
                                                          "password", entry.get_text())
            entry.connect("activate", go)
            join.connect("clicked", go)
            line.pack_start(entry, True, True, 0)
            line.pack_end(join, False, False, 0)
            holder.pack_start(line, False, False, 0)
            holder.show_all()
            entry.grab_focus()

    # ----- bluetooth -----
    def build_bluetooth(self):
        # With bluetoothd stopped (Kali ships it disabled) every bluetoothctl call just waits,
        # so check the service first and let the switch start it.
        if run("systemctl", "is-active", "--quiet", "bluetooth")[0] != 0:
            self.stop_scan()
            self.header("  Bluetooth", False, lambda want: want and self.act(
                "bash", "-c", "pkexec systemctl enable --now bluetooth && sleep 1 && bluetoothctl power on"))
            self.box.pack_start(label("Bluetooth service is stopped. Turn on to start it.", "off"), False, False, 0)
            return
        powered = "Powered: yes" in run("bluetoothctl", "show", timeout=5)[1]
        self.header("  Bluetooth", powered,
                    lambda want: self.act("bluetoothctl", "power", "on" if want else "off"))
        if not powered:
            self.stop_scan()
            self.box.pack_start(label("Bluetooth is off", "off"), False, False, 0)
            return
        self.box.pack_start(Gtk.Separator(), False, False, 0)

        connected = {mac for mac, _ in bt_devices("Connected")}
        paired = bt_devices("Paired")
        paired.sort(key=lambda d: d[0] not in connected)  # connected devices first
        paired_macs = {mac for mac, _ in paired}

        self.scan_header("Paired devices")
        body = self.scroll_area()  # paired + nearby devices scroll; the header and Scan button stay put
        for mac, name in paired:
            on = mac in connected
            sw = self.switch(on, lambda want, m=mac: self.act("bluetoothctl", "connect" if want else "disconnect", m))
            body.pack_start(self.card(name, "Connected" if on else "Not connected", "on" if on else "sub", sw),
                            False, False, 0)
        if not paired:
            body.pack_start(label("No paired devices", "sub"), False, False, 0)

        if self.scanning:  # new devices found by the running scan, not yet paired
            body.pack_start(Gtk.Separator(), False, False, 0)
            body.pack_start(label("Nearby — scanning …", "section"), False, False, 0)
            nearby = [(mac, name) for mac, name in bt_devices() if mac not in paired_macs]
            for mac, name in nearby:
                btn = Gtk.Button(label="Pair")
                btn.connect("clicked", lambda _b, m=mac: self.pair(m))
                body.pack_start(self.card(name or mac, mac, "sub", btn), False, False, 0)
            if not nearby:
                body.pack_start(label("Searching for devices …", "sub"), False, False, 0)

    # ----- calendar -----
    def build_calendar(self):
        today = datetime.date.today()
        self.box.pack_start(label(today.strftime("%A"), "section"), False, False, 0)
        self.box.pack_start(label(today.strftime("%-d %B %Y"), "today"), False, False, 0)
        self.box.pack_start(Gtk.Separator(), False, False, 0)
        cal = Gtk.Calendar()
        cal.set_display_options(Gtk.CalendarDisplayOptions.SHOW_HEADING | Gtk.CalendarDisplayOptions.SHOW_DAY_NAMES
                                | Gtk.CalendarDisplayOptions.SHOW_WEEK_NUMBERS)

        def mark(c):  # bold today only while its month is shown (Gtk months count from 0)
            c.clear_marks()
            year, month, _day = c.get_date()
            if (year, month + 1) == (today.year, today.month):
                c.mark_day(today.day)

        cal.connect("month-changed", mark)
        mark(cal)
        self.box.pack_start(cal, False, False, 0)
        back = Gtk.Button(label="Today", halign=Gtk.Align.END)
        back.connect("clicked", lambda _b: (cal.select_month(today.month - 1, today.year), cal.select_day(today.day)))
        self.box.pack_start(back, False, False, 0)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode not in MODES:
        sys.exit(__doc__)
    # Second click on the bar item closes the open panel instead of stacking another.
    try:
        with open(PIDFILE) as f:
            old_pid, old_mode = f.read().split()
        os.kill(int(old_pid), signal.SIGTERM)
        if old_mode == mode:
            os.remove(PIDFILE)
            return
    except (OSError, ValueError):
        pass
    with open(PIDFILE, "w") as f:
        f.write("%d %s" % (os.getpid(), mode))

    GLib.set_prgname(APP_ID)
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                             Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    signal.signal(signal.SIGTERM, lambda *_: Gtk.main_quit())
    GLib.timeout_add(300, lambda: True)  # let Python see SIGTERM while GTK idles
    Panel(mode).show_all()
    Gtk.main()
    try:
        with open(PIDFILE) as f:
            if f.read().split()[0] == str(os.getpid()):
                os.remove(PIDFILE)
    except (OSError, IndexError):
        pass


if __name__ == "__main__":
    main()
