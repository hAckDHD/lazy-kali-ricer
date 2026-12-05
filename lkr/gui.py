"""GTK window: pick apps, theme, wallpaper and clipboard options, then Apply."""
import math
import os
import re
import shutil
import sys
import threading
import types

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk  # noqa: E402

from . import burp, core, fetch, files, fm, ghidra, hdmiaudio, kit, sync, term  # noqa: E402

NONE, CUSTOM_CMD = "", "__custom__"


def to_hex(rgba):
    return "#%02x%02x%02x" % (round(rgba.red * 255), round(rgba.green * 255), round(rgba.blue * 255))


def to_rgba(hex_colour):
    c = Gdk.RGBA()
    c.parse(hex_colour)
    return c


class Progress(Gtk.Window):
    """Small window for a job that takes a while: what it is doing now, a progress bar, and every step so far.
    It stays open when the job ends, showing the outcome, until it is closed."""

    def __init__(self, parent, title, steps=None, stop=None):
        super().__init__(title=title, transient_for=parent, destroy_with_parent=True,
                         type_hint=Gdk.WindowTypeHint.DIALOG, window_position=Gtk.WindowPosition.CENTER_ON_PARENT)
        self.set_default_size(540, 320)
        self.set_border_width(14)
        self.steps, self.said, self.running = steps, 0, True
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.add(box)
        self.now = Gtk.Label(xalign=0, wrap=True)
        self.now.get_style_context().add_class("heading")
        self.bar = Gtk.ProgressBar(show_text=True)
        self.log = Gtk.Label(xalign=0, yalign=0, wrap=True)
        self.scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.scroll.add(self.log)
        self.close_button = Gtk.Button(label="Close", sensitive=False)
        self.close_button.connect("clicked", lambda *_: self.destroy())
        self.live = Gtk.Label(xalign=0, wrap=True, selectable=True, no_show_all=True)  # speed, count, file now
        self.live.get_style_context().add_class("dim-label")
        box.pack_start(self.now, False, False, 0)
        box.pack_start(self.bar, False, False, 0)
        box.pack_start(self.live, False, False, 0)
        box.pack_start(self.scroll, True, True, 0)
        buttons = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        self.stop_button = None
        if stop:  # a threading.Event the job checks: it ends early, keeping what it finished
            self.stop_button = Gtk.Button(label="Stop")
            self.stop_button.connect("clicked", lambda b: (stop.set(), b.set_sensitive(False), b.set_label("Stopping …")))
            buttons.pack_start(self.stop_button, False, False, 0)
        buttons.pack_start(self.close_button, False, False, 0)
        box.pack_start(buttons, False, False, 0)
        self.connect("delete-event", lambda *_: self.running)  # no closing while the job runs
        self.lines, self.part = [], None
        self.say(title + " …")
        self.pulse = GLib.timeout_add(120, self.tick)
        self.show_all()

    def tick(self):
        if self.running and self.part is None:  # nothing to measure: show that it is alive
            self.bar.pulse()
        return self.running

    def write(self, text):
        self.lines.append(text)
        self.log.set_text("\n".join(self.lines))
        GLib.idle_add(lambda: self.scroll.get_vadjustment().set_value(self.scroll.get_vadjustment().get_upper()) and False)

    def say(self, text, part=None):
        """The job reached a step. part is how far along it is, 0 to 1; without it, each step counts as one of `steps`."""
        if not self.running:
            return
        if self.lines:
            self.lines[-1] = "✓  " + self.lines[-1][3:]
        self.now.set_text(text)
        self.write("…  " + text)
        if part is None and self.steps:
            part = min(self.said / self.steps, 0.95)
        self.said += 1
        self.part = part
        if part is not None:
            self.bar.set_fraction(part)
            self.bar.set_text("%d%%" % round(part * 100))
        else:
            self.bar.set_text("Working …")

    def update(self, text, part=None):
        """Live figures for the step running now: shown under the bar, not added to the list of steps."""
        if not self.running:
            return
        self.live.set_text(text)
        self.live.show()
        if part is not None:
            self.part = part
            self.bar.set_fraction(part)
            self.bar.set_text("%.1f%%" % (part * 100))

    def finish(self, text, failed=False):
        if self.stop_button:
            self.stop_button.hide()
        if self.lines:
            self.lines[-1] = ("✗  " if failed else "✓  ") + self.lines[-1][3:]
        self.running = False
        self.now.set_text("Did not finish" if failed else "Done")
        self.bar.set_fraction(1.0 if not failed else self.part or 0.0)
        self.bar.set_text("Stopped" if failed else "100%")
        self.write("\n" + text)
        self.log.set_selectable(True)  # the outcome can be copied
        self.close_button.set_sensitive(True)
        self.close_button.grab_focus()


class Ricer(Gtk.Window):
    def __init__(self):
        super().__init__(title="lazy-kali-ricer")
        self.set_default_size(760, 640)
        self.set_border_width(12)
        self.set_icon_name("lazy-kali-ricer")  # the menu icon, installed by install.sh and Apply
        self.progress = None  # the Progress window of the job running now
        self.s = core.load()
        self.loading = True  # widgets are being filled: do not treat it as the user editing

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.add(outer)
        book = Gtk.Notebook()
        outer.pack_start(book, True, True, 0)
        for title, build in (("Apps", self.page_apps), ("Displays", self.page_displays), ("Shortcuts", self.page_shortcuts),
                             ("Get apps", self.page_get_apps), ("Browsers & tools", self.page_kit), ("Sync devices", self.page_sync),
                             ("Theme", self.page_theme), ("Wallpaper", self.page_wallpaper), ("App icon", self.page_icon),
                             ("Bar", self.page_bar), ("Terminal", self.page_terminal), ("File manager", self.page_fm),
                             ("Clipboard", self.page_clipboard), ("Update & debug", self.page_debug),
                             ("Uninstall", self.page_uninstall)):
            page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, border_width=14)
            build(page)
            book.append_page(page, Gtk.Label(label=title))

        bottom = Gtk.Box(spacing=10)
        self.status = Gtk.Label(xalign=0, wrap=True, selectable=True)
        self.status.set_text("Detected: %s.\nPick what you want, then Apply. Existing configs are backed up first."
                             % core.hardware())
        apply_btn = Gtk.Button(label="Apply")
        apply_btn.get_style_context().add_class("suggested-action")
        apply_btn.connect("clicked", self.on_apply)
        bottom.pack_start(self.status, True, True, 0)
        bottom.pack_end(apply_btn, False, False, 0)
        outer.pack_start(bottom, False, False, 0)
        book.connect("switch-page", lambda *_: (self.list_uninstall(), self.list_binds(), self.sync_defaults()))  # both change after an Apply
        self.loading = False

    # ----- small builders -----
    def grid(self, page):
        g = Gtk.Grid(column_spacing=14, row_spacing=10)
        page.pack_start(g, False, False, 0)
        return g

    def row(self, grid, n, text, widget, hint=""):
        grid.attach(Gtk.Label(label=text, xalign=0), 0, n, 1, 1)
        grid.attach(widget, 1, n, 1, 1)
        if hint:
            dim = Gtk.Label(label=hint, xalign=0)
            dim.get_style_context().add_class("dim-label")
            grid.attach(dim, 2, n, 1, 1)

    def note(self, page, text):
        lbl = Gtk.Label(label=text, xalign=0, wrap=True)
        lbl.get_style_context().add_class("dim-label")
        page.pack_start(lbl, False, False, 0)

    def head(self, page, text):
        lbl = Gtk.Label(label=text, xalign=0)
        lbl.get_style_context().add_class("heading")
        page.pack_start(lbl, False, False, 0)

    def background(self, button, work, done):
        """Run work() off the GUI thread (it may wait for a password), then done(result) back on it."""
        button.set_sensitive(False)

        def finish(result):
            button.set_sensitive(True)
            done(result)

        threading.Thread(target=lambda: GLib.idle_add(finish, work()), daemon=True).start()

    def job(self, button, title, work, done, steps=None, stop=None):
        """Like background(), with a Progress window. work(say) runs off the GUI thread and reports its steps
        through say(text, part=None), or live figures for the current step with say(text, part, True).
        done(result) puts the outcome in the status line, which the window also shows; when done returns
        (text, failed), the window shows that instead. With stop (a threading.Event) the window has a Stop button."""
        box = self.progress = Progress(self, title, steps, stop)

        def finish(result):
            self.progress = None
            shown = done(result)
            text, failed = shown if isinstance(shown, tuple) else (self.status.get_text(), False)
            box.finish(text, failed)

        self.background(button, lambda: work(lambda text, part=None, live=False:
                                             GLib.idle_add(box.update if live else box.say, text, part) and None), finish)

    def say(self, text):
        """A step of a running job, from any thread: to its Progress window, or the status line when it has none."""
        def show():
            self.progress.say(text) if self.progress else self.status.set_text(text)

        GLib.idle_add(show)

    def check(self, page, text, key):
        box = Gtk.CheckButton(label=text, active=bool(self.s[key]))
        box.connect("toggled", lambda w: self.s.__setitem__(key, w.get_active()))
        page.pack_start(box, False, False, 0)
        return box

    # ----- Apps -----
    def page_apps(self, page):
        self.note(page, "Programs found on this system. Each one gets the key shown on the right. "
                        "Choose \"Custom command\" to type your own, or \"None\" to leave the key unbound.")
        g = self.grid(page)
        self.app_rows = {}  # role -> (combo, entry)
        for n, (role, (label, keys, _cats)) in enumerate(core.ROLES.items()):
            combo = Gtk.ComboBoxText(hexpand=True)
            entry = Gtk.Entry(placeholder_text="command to run", width_chars=24)
            self.app_rows[role] = (combo, entry)

            def changed(_w, role=role, combo=combo, entry=entry):
                if self.loading:
                    return
                custom = combo.get_active_id() == CUSTOM_CMD
                entry.set_sensitive(custom)
                if not custom:
                    entry.set_text(combo.get_active_id())
                self.s["apps"][role] = entry.get_text().strip()

            combo.connect("changed", changed)
            entry.connect("changed", changed)
            box = Gtk.Box(spacing=8, homogeneous=True)
            box.pack_start(combo, True, True, 0)
            box.pack_start(entry, True, True, 0)
            self.row(g, n, label, box, keys)
        self.known = None  # commands seen by the last scan
        self.fill_apps()
        again = Gtk.Button(label="Rediscover installed programs", halign=Gtk.Align.START)
        again.connect("clicked", lambda *_: self.fill_apps())
        page.pack_start(again, False, False, 0)

        n = len(core.ROLES)
        shot = Gtk.ComboBoxText()
        for tool, text in (("flameshot", "Flameshot (region editor)"), ("grim", "grim + slurp (plain region)")):
            binary = "flameshot" if tool == "flameshot" else "grim"
            shot.append(tool, text + ("" if shutil.which(binary) else "  — not installed"))
        shot.set_active_id(self.s["apps"]["screenshot"])
        shot.connect("changed", lambda w: self.s["apps"].__setitem__("screenshot", w.get_active_id()))
        self.row(g, n, "Screenshots", shot, "Print, Super+Shift+S")

        kb = Gtk.Entry(text=self.s["kb_layout"], width_chars=10)
        kb.connect("changed", lambda w: self.s.__setitem__("kb_layout", w.get_text().strip() or "us"))
        self.row(g, n + 1, "Keyboard layout", kb, "XKB code: us, gb, de, us,ru …")
        self.check(page, "Remind me at login that Super+K lists every shortcut", "keys_on_login")

    def fill_apps(self):
        """Scan for installed programs and refill the lists, keeping each current choice."""
        found = core.detect_apps()
        was, self.loading = self.loading, True
        for role, (combo, entry) in self.app_rows.items():
            combo.remove_all()
            for name, cmd in found[role]:
                combo.append(cmd, name)
            combo.append(NONE, "None")
            combo.append(CUSTOM_CMD, "Custom command…")
            current = self.s["apps"].get(role, "")
            if not combo.set_active_id(current):
                combo.set_active_id(CUSTOM_CMD)
            entry.set_text(current)
            entry.set_sensitive(combo.get_active_id() == CUSTOM_CMD)
        self.loading = was
        names = {cmd: name for apps in found.values() for name, cmd in apps}
        if self.known is not None:
            new = sorted(names[c] for c in set(names) - self.known)
            self.status.set_text("Found %d programs. New: %s." % (len(names), ", ".join(new) if new else "none"))
        self.known = set(names)

    # ----- Displays -----
    def page_displays(self, page):
        self.note(page, "Drag the screens to match how they sit on your desk; they snap to each other. "
                        "Identify shows each screen's number on the screen itself. Apply saves the layout.")
        self.screens = core.live_monitors()
        self.picked = self.drag = None  # index of the selected screen; drag = (index, pointer offset)
        self.canvas = Gtk.DrawingArea()
        self.canvas.set_size_request(-1, 300)
        self.canvas.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                               | Gdk.EventMask.POINTER_MOTION_MASK)
        self.canvas.connect("draw", self.draw_screens)
        self.canvas.connect("button-press-event", self.on_screen_press)
        self.canvas.connect("motion-notify-event", self.on_screen_drag)
        self.canvas.connect("button-release-event", self.on_screen_drop)
        page.pack_start(self.canvas, True, True, 0)

        bar = Gtk.Box(spacing=8)
        identify = Gtk.Button(label="Identify screens")
        identify.connect("clicked", self.on_identify)
        self.mode = Gtk.ComboBoxText()
        self.mode.connect("changed", self.on_mode)
        auto = Gtk.Button(label="Back to automatic")
        auto.connect("clicked", self.on_auto_layout)
        fix = Gtk.Button(label="Fix multi-monitor setup")
        fix.set_tooltip_text("Finds every connected screen, gives each its sharpest mode at the highest refresh rate "
                             "it can really show, lines them up side by side in their current order, and applies it. "
                             "Works from Xfce too, before you ever log in to Hyprland.")
        fix.connect("clicked", self.on_fix_monitors)
        bar.pack_start(fix, False, False, 0)
        bar.pack_start(identify, False, False, 0)
        bar.pack_start(Gtk.Label(label="Mode of selected screen"), False, False, 0)
        bar.pack_start(self.mode, False, False, 0)
        bar.pack_end(auto, False, False, 0)
        page.pack_start(bar, False, False, 0)
        if not self.screens:
            self.note(page, "Not in a Hyprland session, so there is nothing to drag yet. "
                            "Fix multi-monitor setup still works: it reads your screens from here.")

        self.head(page, "Audio over HDMI / DisplayPort")
        self.note(page, "A graphics card plays sound to one monitor at a time, so only one shows up as an audio output. "
                        "This gives every monitor with speakers its own output, picked in the bar's volume menu like any other. "
                        "Takes effect on Apply, without restarting audio; checked again at every login.")
        audio = Gtk.Box(spacing=8)
        tick = Gtk.CheckButton(label="Give every monitor with speakers its own audio output", active=bool(self.s["hdmi_audio"]))
        tick.connect("toggled", lambda w: self.s.__setitem__("hdmi_audio", w.get_active()))
        refresh = Gtk.Button(label="Refresh now")
        refresh.set_tooltip_text("Looks for monitors again (after plugging one in) and applies this switch right away.")
        refresh.connect("clicked", self.on_hdmi_audio)
        audio.pack_start(tick, False, False, 0)
        audio.pack_end(refresh, False, False, 0)
        page.pack_start(audio, False, False, 0)
        self.hdmi_label = Gtk.Label(xalign=0, wrap=True)
        self.hdmi_label.get_style_context().add_class("dim-label")
        page.pack_start(self.hdmi_label, False, False, 0)
        self.background(refresh, hdmiaudio.describe, self.hdmi_label.set_text)

    def on_hdmi_audio(self, button):
        core.save(self.s)  # the login refresh reads the saved switch
        self.background(button, lambda: (hdmiaudio.apply(self.s), hdmiaudio.describe()),
                        lambda result: (self.hdmi_label.set_text(result[1]),
                                        self.status.set_text("\n".join(result[0]) or "Audio over HDMI: off.")))

    def view(self):
        """(factor, x offset, y offset) that fits every screen into the canvas."""
        W, H = self.canvas.get_allocated_width(), self.canvas.get_allocated_height()
        x0, y0 = min(m["x"] for m in self.screens), min(m["y"] for m in self.screens)
        x1 = max(m["x"] + m["w"] for m in self.screens)
        y1 = max(m["y"] + m["h"] for m in self.screens)
        f = min((W - 40) / max(1, x1 - x0), (H - 40) / max(1, y1 - y0))
        return f, (W - (x1 - x0) * f) / 2 - x0 * f, (H - (y1 - y0) * f) / 2 - y0 * f

    def draw_screens(self, _area, cr):
        if not self.screens:
            return
        f, ox, oy = self.frozen if self.drag else self.view()
        rgb = lambda h: tuple(v / 255 for v in core._rgb(h))
        for n, m in enumerate(self.screens):
            x, y, w, h = m["x"] * f + ox, m["y"] * f + oy, m["w"] * f, m["h"] * f
            cr.set_source_rgb(0.13, 0.15, 0.18)
            cr.rectangle(x, y, w, h)
            cr.fill()
            cr.set_source_rgb(*rgb(self.s["primary"] if n == self.picked else self.s["inactive"]))
            cr.set_line_width(3 if n == self.picked else 2)
            cr.rectangle(x + 1.5, y + 1.5, w - 3, h - 3)
            cr.stroke()
            cr.save()
            cr.rectangle(x, y, w - 6, h)  # long labels stay inside their screen
            cr.clip()
            cr.set_source_rgb(0.9, 0.93, 0.91)
            cr.set_font_size(max(14, h / 3))
            cr.move_to(x + 12, y + max(14, h / 3) + 6)
            cr.show_text(str(n + 1))
            cr.set_font_size(12)
            cr.move_to(x + 12, y + h - 26)
            cr.show_text(m["name"])
            cr.move_to(x + 12, y + h - 10)
            cr.show_text("%s  at %d,%d" % (m["mode"], m["x"], m["y"]))
            cr.restore()

    def on_screen_press(self, _area, event):
        f, ox, oy = self.frozen = self.view()  # keep the zoom steady while dragging
        px, py = (event.x - ox) / f, (event.y - oy) / f
        for n in reversed(range(len(self.screens))):
            m = self.screens[n]
            if m["x"] <= px <= m["x"] + m["w"] and m["y"] <= py <= m["y"] + m["h"]:
                self.picked, self.drag = n, (n, px - m["x"], py - m["y"])
                self.loading = True
                self.mode.remove_all()
                for mode in m["modes"] or [m["mode"]]:
                    self.mode.append(mode, mode)
                if not self.mode.set_active_id(m["mode"]):
                    self.mode.prepend(m["mode"], m["mode"])
                    self.mode.set_active_id(m["mode"])
                self.loading = False
                break
        self.canvas.queue_draw()

    def on_screen_drag(self, _area, event):
        if self.drag:
            n, dx, dy = self.drag
            f, ox, oy = self.frozen
            self.screens[n]["x"], self.screens[n]["y"] = round((event.x - ox) / f - dx), round((event.y - oy) / f - dy)
            self.canvas.queue_draw()

    def on_screen_drop(self, _area, _event):
        if not self.drag:
            return
        n, self.drag = self.drag[0], None
        me, others = self.screens[n], [m for i, m in enumerate(self.screens) if i != n]
        if others:
            # snap each axis to the nearest edge of another screen: beside it, or flush with it
            xs = [x for o in others for x in (o["x"] - me["w"], o["x"] + o["w"], o["x"], o["x"] + o["w"] - me["w"])]
            ys = [y for o in others for y in (o["y"] - me["h"], o["y"] + o["h"], o["y"], o["y"] + o["h"] - me["h"])]
            me["x"] = min(xs, key=lambda x: abs(x - me["x"]))
            me["y"] = min(ys, key=lambda y: abs(y - me["y"]))
            hit = lambda o: me["x"] < o["x"] + o["w"] and o["x"] < me["x"] + me["w"] and me["y"] < o["y"] + o["h"] and o["y"] < me["y"] + me["h"]
            if any(hit(o) for o in others):  # landed on top of one: put it at the far right instead
                me["x"] = max(o["x"] + o["w"] for o in others)
        self.keep_screens()

    def keep_screens(self):
        """Shift the layout so it starts at 0,0 and store it for Apply."""
        x0, y0 = min(m["x"] for m in self.screens), min(m["y"] for m in self.screens)
        for m in self.screens:
            m["x"], m["y"] = m["x"] - x0, m["y"] - y0
        self.s["monitors"] = [{k: m[k] for k in ("name", "mode", "x", "y", "scale", "transform")} for m in self.screens]
        self.canvas.queue_draw()

    def on_mode(self, combo):
        if self.loading or self.picked is None or not combo.get_active_id():
            return
        m = self.screens[self.picked]
        m["mode"] = combo.get_active_id()
        w, h = (int(v) for v in m["mode"].split("@")[0].split("x"))
        m["w"], m["h"] = (round(h / m["scale"]), round(w / m["scale"])) if m["transform"] % 2 else (round(w / m["scale"]), round(h / m["scale"]))
        self.keep_screens()

    def on_fix_monitors(self, _button):
        screens = core.detect_monitors()
        if not screens:
            self.status.set_text("No connected screens found.")
            return
        self.screens, self.picked = screens, None
        self.keep_screens()
        self.on_apply(None)
        self.status.set_text("Screens set: %s.\n%s" % (", ".join("%s %s" % (m["name"], m["mode"]) for m in screens),
                             "Applied." if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
                             else "Saved. Hyprland uses it at your next login."))

    def on_auto_layout(self, _button):
        self.s["monitors"] = []
        self.status.set_text("Saved layout cleared. After Apply, Hyprland places the screens itself.")

    def on_identify(self, _button):
        """Show each screen's number on that screen for a few seconds."""
        display = Gdk.Display.get_default()
        live = core.live_monitors()  # where the screens are now, to match GTK's screens by position
        for i in range(display.get_n_monitors()):
            g = display.get_monitor(i).get_geometry()
            match = [n for n, m in enumerate(live) if (m["x"], m["y"]) == (g.x, g.y)]
            if not match:
                continue
            m = live[match[0]]
            win = Gtk.Window(title="lazy-kali-ricer identify", decorated=False)
            text = Gtk.Label()
            text.set_markup("<span size='200000' weight='bold'>%d</span>\n<span size='30000'>%s   %s</span>"
                            % (match[0] + 1, GLib.markup_escape_text(m["name"]), m["mode"]))
            text.set_justify(Gtk.Justification.CENTER)
            win.add(text)
            win.fullscreen_on_monitor(Gdk.Screen.get_default(), i)
            win.show_all()
            GLib.timeout_add(2500, win.destroy)

    # ----- File manager -----
    def page_fm(self, page):
        self.default_row(page, "files")
        self.head(page, "Colours")
        self.note(page, "Colours for Thunar (and Nemo) only: other apps keep the GTK theme. Press Apply to save, "
                        "then Restart file manager if it is open: it reads its colours only when it starts.")
        self.check(page, "Colour the file manager", "fm_colours")
        grid = self.grid(page)
        self.fm_buttons = {}
        for n, (key, label) in enumerate((("fm_background", "Background"), ("fm_sidebar", "Sidebar"),
                                          ("fm_text", "Text"), ("fm_selection", "Selected files"))):
            button = Gtk.ColorButton(use_alpha=False, rgba=to_rgba(self.s[key]))
            button.connect("color-set", lambda w, key=key: self.s.__setitem__(key, to_hex(w.get_rgba())))
            self.fm_buttons[key] = button
            self.row(grid, n, label, button)
        row = Gtk.Box(spacing=8)
        take = Gtk.Button(label="Take the theme's colours")
        take.connect("clicked", self.on_fm_theme)
        again = Gtk.Button(label="Restart file manager")
        again.set_tooltip_text("Your default file manager reads its colours only when it starts. This closes its "
                               "windows and opens a fresh one. It waits while it copies or moves files.")
        again.connect("clicked", self.on_fm_restart)
        row.pack_start(take, False, False, 0)
        row.pack_start(again, False, False, 0)
        page.pack_start(row, False, False, 0)

        self.head(page, "Text file manager")
        self.note(page, "A file manager that runs in the terminal and is driven by the keyboard. Install one and "
                        "use it: Super+F then opens it in your default terminal. To go back, pick your graphical "
                        "file manager in the Apps tab.")
        row = Gtk.Box(spacing=8)
        self.fm_text = Gtk.ComboBoxText()
        row.pack_start(self.fm_text, False, False, 0)
        self.fm_use = Gtk.Button(label="Install and use")
        self.fm_use.connect("clicked", self.on_fm_text)
        row.pack_start(self.fm_use, False, False, 0)
        page.pack_start(row, False, False, 0)
        self.fill_fm_text()

    def fill_fm_text(self):
        self.fm_text.remove_all()
        for name, cmd, installed, installable in fm.text_state():
            self.fm_text.append(cmd, name + ("  ✓ installed" if installed else "" if installable else "  (not available)"))
        current = self.s["apps"].get("files", "").split()
        if not (current and self.fm_text.set_active_id(os.path.basename(current[0]))):
            self.fm_text.set_active(0)

    def on_fm_restart(self, _button):
        done, message = fm.restart_file_manager(self.s)
        self.status.set_text(message)

    def on_fm_theme(self, _button):
        dark = lambda h, f: "#%02x%02x%02x" % tuple(round(v * f) for v in core._rgb(h))
        picks = {"fm_background": self.s["wallpaper_color"], "fm_sidebar": dark(self.s["wallpaper_color"], 0.6),
                 "fm_text": "#e6ede8", "fm_selection": self.s["primary"]}
        for key, colour in picks.items():
            self.s[key] = colour
            self.fm_buttons[key].set_rgba(to_rgba(colour))
        self.status.set_text("File manager colours taken from the theme. Press Apply to save.")

    def on_fm_text(self, button):
        cmd = self.fm_text.get_active_id()
        if not cmd:
            return
        state = {c: (inst, able) for _n, c, inst, able in fm.text_state()}
        installed, installable = state.get(cmd, (False, False))

        def use():
            self.make_default(button, "files", cmd)

        if installed:
            use()
            return
        if not installable:
            self.status.set_text("%s is not in this system's package sources." % cmd)
            return

        def done(ok):
            self.fill_fm_text()
            if ok:
                use()
            else:
                self.status.set_text("Install cancelled or failed: %s" % cmd)
            return self.status.get_text(), not ok

        self.job(button, "Installing %s" % cmd, lambda say: (say("Installing %s … (enter your password in the dialog)"
                                                                  % cmd), core.install_packages([cmd]))[1], done)

    # ----- Default apps (File manager, Browsers & tools and Terminal tabs) -----
    DEFAULT_NOTES = {
        "files": "Super+F opens it, and so does every folder other apps open (a browser's Show in folder, "
                 "a download, a USB stick).",
        "browser": "Super+E opens it, and so does every link other apps open.",
        "terminal": "Super+Enter opens it, and apps that need a terminal use it too. Changing the system's own "
                    "terminal setting asks for your password.",
    }

    def default_row(self, page, role):
        self.head(page, "Default %s" % core.ROLES[role][0].lower())
        self.note(page, self.DEFAULT_NOTES[role])
        row = Gtk.Box(spacing=8)
        combo = Gtk.ComboBoxText()
        button = Gtk.Button(label="Make default")
        button.connect("clicked", lambda b: self.make_default(b, role, combo.get_active_id()))
        now = Gtk.Label(xalign=0)
        now.get_style_context().add_class("dim-label")
        for widget in (combo, button, now):
            row.pack_start(widget, False, False, 0)
        page.pack_start(row, False, False, 0)
        if not hasattr(self, "default_rows"):
            self.default_rows = {}
        self.default_rows[role] = (combo, now)
        self.fill_default(role)

    def fill_default(self, role):
        combo, now = self.default_rows[role]
        was, self.loading = self.loading, True
        combo.remove_all()
        choices = core.detect_apps()[role]
        current = self.s["apps"].get(role, "")
        if current and current not in [c for _n, c in choices]:
            choices.insert(0, (current, current))
        for name, cmd in choices:
            combo.append(cmd, name)
        combo.set_active_id(current)
        self.loading = was
        now.set_text("System default now: %s" % (core.system_default(role) or "none"))

    def sync_defaults(self):
        """After the Apps tab changed a choice: show it in the default pickers too."""
        for role, (combo, _now) in getattr(self, "default_rows", {}).items():
            current = self.s["apps"].get(role, "")
            if combo.get_active_id() != current and not combo.set_active_id(current):
                self.fill_default(role)

    def set_app(self, role, cmd):
        """Choose cmd for a role, and show it in the Apps tab."""
        self.s["apps"][role] = cmd
        combo, entry = self.app_rows[role]
        was, self.loading = self.loading, True
        if not combo.set_active_id(cmd):
            combo.set_active_id(CUSTOM_CMD)
        entry.set_text(cmd)
        entry.set_sensitive(combo.get_active_id() == CUSTOM_CMD)
        self.loading = was

    def make_default(self, button, role, cmd):
        """Make cmd the default: for the ricer's keys (Apply) and for the system (xdg-mime, alternatives)."""
        if not cmd:
            return
        self.set_app(role, cmd)
        self.on_apply(None)

        def done(log):
            if role in getattr(self, "default_rows", {}):
                self.fill_default(role)
            self.status.set_text("\n".join(log) or "Default %s: %s." % (core.ROLES[role][0].lower(), cmd))

        self.background(button, lambda: core.set_system_default(role, cmd), done)

    # ----- Shortcuts -----
    def page_shortcuts(self, page):
        self.note(page, "Your own keyboard shortcuts. Click a Keys field and press the combination, then type the "
                        "command it runs. They are added to the Super+K list. Combinations Hyprland already uses "
                        "never reach this window, so they cannot be recorded. Backspace clears a Keys field.")
        self.shortcut_rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.add(self.shortcut_rows)
        page.pack_start(scroll, True, True, 0)
        add = Gtk.Button(label="Add shortcut", halign=Gtk.Align.START)
        add.connect("clicked", lambda *_: self.add_shortcut())
        page.pack_start(add, False, False, 0)
        for sc in self.s["shortcuts"]:
            self.add_shortcut(sc)

        head = Gtk.Label(label="Shortcuts in use now", xalign=0)
        head.get_style_context().add_class("heading")
        page.pack_start(head, False, False, 0)
        self.note(page, "Everything Hyprland answers to at the moment, yours included after an Apply. "
                        "The built-in ones are fixed; pick different keys for your own.")
        self.binds = Gtk.Grid(column_spacing=24, row_spacing=4)
        listing = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        listing.add(self.binds)
        page.pack_start(listing, True, True, 0)
        self.list_binds()

    def list_binds(self):
        for child in self.binds.get_children():
            self.binds.remove(child)
        rows = core.current_binds() or [("", "Open this window inside a Hyprland session to see them.")]
        for n, (keys, what) in enumerate(rows):
            key = Gtk.Label(label=keys, xalign=0, selectable=True)
            key.get_style_context().add_class("dim-label")
            self.binds.attach(key, 0, n, 1, 1)
            self.binds.attach(Gtk.Label(label=what, xalign=0), 1, n, 1, 1)
        self.binds.show_all()

    def add_shortcut(self, sc=None):
        if sc is None:
            sc = {"keys": "", "cmd": "", "desc": ""}
            self.s["shortcuts"].append(sc)
        row = Gtk.Box(spacing=8)
        keys = Gtk.Entry(text=sc["keys"], placeholder_text="Keys: click, then press", width_chars=24, editable=False)
        keys.connect("key-press-event", self.record_keys, sc)
        row.pack_start(keys, False, False, 0)
        for field, hint in (("cmd", "Command to run"), ("desc", "What it does (optional)")):
            entry = Gtk.Entry(text=sc.get(field, ""), placeholder_text=hint)
            entry.connect("changed", lambda w, field=field: sc.__setitem__(field, w.get_text().strip()))
            row.pack_start(entry, True, True, 0)
        remove = Gtk.Button(label="Remove")
        remove.connect("clicked", lambda *_: (self.s["shortcuts"].remove(sc), self.shortcut_rows.remove(row)))
        row.pack_start(remove, False, False, 0)
        self.shortcut_rows.pack_start(row, False, False, 0)
        row.show_all()
        if not sc["keys"]:
            keys.grab_focus()

    def record_keys(self, entry, event, sc):
        """Turn the pressed combination into Hyprland's form, e.g. "SUPER + SHIFT + b"."""
        key = Gdk.keyval_name(Gdk.keyval_to_lower(event.keyval)) or ""
        if re.match(r"(Super|Control|Alt|Shift|Meta|Hyper|ISO_Level\d_Shift|Caps_Lock|Num_Lock)", key):
            return True  # a modifier on its own: wait for the real key
        state = event.state
        mods = [name for mask, name in ((Gdk.ModifierType.SUPER_MASK | Gdk.ModifierType.MOD4_MASK, "SUPER"),
                                        (Gdk.ModifierType.CONTROL_MASK, "CTRL"), (Gdk.ModifierType.MOD1_MASK, "ALT"),
                                        (Gdk.ModifierType.SHIFT_MASK, "SHIFT")) if state & mask]
        if not mods and key in ("Tab", "Escape"):
            return False  # let focus move on
        if not mods and key in ("BackSpace", "Delete"):
            combo = ""
        elif not mods and not re.match(r"(XF86|F\d+$|Print$|Pause$)", key):
            self.status.set_text("Hold Super, Ctrl or Alt with the key: a plain key would stop working for typing.")
            return True
        else:
            combo = " + ".join(mods + [key])
        entry.set_text(combo)
        sc["keys"] = combo
        return True

    # ----- Get apps -----
    def page_get_apps(self, outer):
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        scroll.add(page)
        outer.pack_start(scroll, True, True, 0)
        self.note(page, "Common programs for each job. Tick the ones you want and install them; "
                        "they then show up in the Apps tab. Already installed ones are greyed out.")
        self.catalog = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        page.pack_start(self.catalog, False, False, 0)
        self.get_button = Gtk.Button(label="Install ticked apps", halign=Gtk.Align.START)
        self.get_button.connect("clicked", self.on_get_apps)
        page.pack_start(self.get_button, False, False, 0)

        self.head(page, "Desktop packages")
        self.note(page, "What the desktop itself needs: screen sharing from Discord and browsers, and fonts for every "
                        "script and emoji so text does not show as empty boxes. New installs get these; a setup "
                        "from an older version can add what it lacks here.")
        row = Gtk.Box(spacing=8)
        self.base_button = Gtk.Button(label="Install missing desktop packages")
        self.base_button.connect("clicked", self.on_base)
        row.pack_start(self.base_button, False, False, 0)
        self.base_note = Gtk.Label(xalign=0, wrap=True)
        row.pack_start(self.base_note, False, False, 0)
        page.pack_start(row, False, False, 0)

        self.head(page, "Essential fonts")
        self.note(page, "Names in Discord, or text on web pages, that show as empty boxes or not at all use characters "
                        "no installed font has: fancy maths letters, symbols, rare and old scripts. These fonts cover "
                        "almost all of them, with Unifont as a last resort. Quit Discord fully (also from the tray) and "
                        "open it again afterwards.")
        row = Gtk.Box(spacing=8)
        self.fonts_button = Gtk.Button(label="Install essential fonts")
        self.fonts_button.connect("clicked", self.on_fonts)
        row.pack_start(self.fonts_button, False, False, 0)
        self.fonts_note = Gtk.Label(xalign=0, wrap=True)
        row.pack_start(self.fonts_note, False, False, 0)
        page.pack_start(row, False, False, 0)

        self.head(page, "Vencord on Discord")
        self.note(page, "Vencord adds plugins and themes to the official Discord app. Discord downloads itself the "
                        "first time it opens, so: install Discord above, open it once, close it, then add Vencord. "
                        "A Discord update can remove it; add it again. Client mods are against Discord's terms; "
                        "Vesktop above is the same thing as its own app.")
        row = Gtk.Box(spacing=8)
        self.vencord_buttons = {}
        for key, label in (("open", "Open Discord"), ("install", "Add Vencord"), ("uninstall", "Remove Vencord")):
            button = Gtk.Button(label=label)
            button.connect("clicked", self.on_vencord, key)
            self.vencord_buttons[key] = button
            row.pack_start(button, False, False, 0)
        self.vencord_note = Gtk.Label(xalign=0)
        row.pack_start(self.vencord_note, False, False, 0)
        page.pack_start(row, False, False, 0)

        self.head(page, "Ghidra on Hyprland")
        self.note(page, "On first run Ghidra's licence dialog can come up as a blank white window you can't click, so it "
                        "hangs before its main window ever shows. This records the agreement and silences the other "
                        "start-up pop-ups so Ghidra opens straight to its UI. Safe to run any time.")
        row = Gtk.Box(spacing=8)
        self.ghidra_button = Gtk.Button(label="Fix Ghidra issues")
        self.ghidra_button.connect("clicked", self.on_fix_ghidra)
        row.pack_start(self.ghidra_button, False, False, 0)
        self.ghidra_note = Gtk.Label(xalign=0, wrap=True)
        row.pack_start(self.ghidra_note, False, False, 0)
        page.pack_start(row, False, False, 0)
        self.list_catalog()

    def app_icon(self, pkg):
        theme = Gtk.IconTheme.get_default()
        for name in core.ICONS.get(pkg, "").split() + [pkg, "application-x-executable"]:
            if theme.has_icon(name):
                return Gtk.Image.new_from_icon_name(name, Gtk.IconSize.LARGE_TOOLBAR)
        return Gtk.Image()

    def list_catalog(self):
        for child in self.catalog.get_children():
            self.catalog.remove(child)
        state, self.wanted = core.catalog_state(), []  # (checkbox, package)
        groups = [(core.ROLES[role][0], common) for role, common in core.CATALOG.items()] + list(core.EXTRAS.items())
        for title, common in groups:
            head = Gtk.Label(label=title, xalign=0)
            head.get_style_context().add_class("heading")
            self.catalog.pack_start(head, False, False, 0)
            line = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=6)
            for name, pkg in common:
                if state[pkg] == "missing":  # not in this system's package sources
                    continue
                box = Gtk.CheckButton()
                inner = Gtk.Box(spacing=6)
                inner.pack_start(self.app_icon(pkg), False, False, 0)
                inner.pack_start(Gtk.Label(label=name + ("  ✓" if state[pkg] == "installed" else "")), False, False, 0)
                box.add(inner)
                box.set_sensitive(state[pkg] == "available")
                self.wanted.append((box, pkg))
                line.add(box)
            self.catalog.pack_start(line, False, False, 0)
        self.catalog.show_all()
        self.fill_vencord()
        self.fill_base()
        self.fill_ghidra()
        self.fill_fonts()

    def fill_fonts(self):
        missing = core.missing_fonts()
        self.fonts_button.set_sensitive(bool(missing))
        self.fonts_note.set_text("Missing: %s" % ", ".join(missing) if missing else "All installed  ✓")

    def on_fonts(self, button):
        packages = core.missing_fonts()
        names = ", ".join(packages)

        def work(say):
            say("Installing %s … (enter your password in the dialog)" % names)
            return core.install_fonts(packages)

        def done(ok):
            self.fill_fonts()
            self.status.set_text("Fonts installed. Quit Discord fully (also from the tray) and other open apps, then "
                                 "open them again." if ok else "Install cancelled or failed: %s" % names)
            return self.status.get_text(), not ok

        self.job(button, "Installing essential fonts", work, done)

    def fill_base(self):
        missing = core.missing_base()
        self.base_button.set_sensitive(bool(missing))
        self.base_note.set_text("Missing: %s" % ", ".join(missing) if missing else "All installed  ✓")

    def on_base(self, button):
        packages = core.missing_base()
        names = ", ".join(packages)

        def work(say):
            say("Installing %s … (enter your password in the dialog)" % names)
            return core.install_packages(packages)

        def done(ok):
            self.fill_base()
            self.status.set_text("Installed: %s. Restart open apps to see the new fonts." % names if ok
                                 else "Install cancelled or failed: %s" % names)
            return self.status.get_text(), not ok

        self.job(button, "Installing desktop packages", work, done)

    def fill_vencord(self):
        vencord = core.vencord_state()
        self.vencord_note.set_text({"": "Discord is not installed.", "unopened": "Open Discord once so it can download itself.",
                                    "plain": "Discord is ready for Vencord.", "patched": "Vencord is on Discord  ✓"}[vencord])
        for key, button in self.vencord_buttons.items():
            button.set_sensitive({"open": vencord != "", "install": vencord in ("plain", "patched"),
                                  "uninstall": vencord == "patched"}[key])

    def on_vencord(self, button, key):
        if key == "open":
            core._spawn("discord")
            self.status.set_text("Discord is starting. Let it finish updating, close it, then press Add Vencord.")
            GLib.timeout_add_seconds(20, lambda: self.fill_vencord())  # its files appear after the first update
            return
        if core.discord_running():
            self.status.set_text("Discord is open: close it (also from the tray), then press the button again.")
            return
        self.status.set_text("Working on Discord …")

        def done(ok):
            self.fill_vencord()
            self.status.set_text("Failed. Is Discord closed, and are you online?" if not ok else
                                 "Vencord added. Open Discord: its settings now have a Vencord section." if key == "install" else
                                 "Vencord removed from Discord.")

        self.background(button, lambda: core.vencord(key), done)

    def fill_ghidra(self):
        if not ghidra.installed():
            self.ghidra_button.set_sensitive(False)
            self.ghidra_note.set_text("Install Ghidra above first.")
        elif ghidra.needs_fix():
            self.ghidra_button.set_sensitive(True)
            self.ghidra_note.set_text("Ghidra is installed. Click to fix the blank-window first run.")
        else:
            self.ghidra_button.set_sensitive(True)
            self.ghidra_note.set_text("Fixed  ✓  (click again any time it misbehaves)")

    def on_fix_ghidra(self, button):
        def done(note):
            self.status.set_text(note)
            self.fill_ghidra()

        self.status.set_text("Fixing Ghidra …")
        self.background(button, ghidra.fix, done)

    def on_get_apps(self, _button):
        packages = [pkg for box, pkg in self.wanted if box.get_active()]
        if not packages:
            return
        web = [p for p in packages if p.startswith("web:")]
        packages = [p for p in packages if p not in web]
        failed = [core.WEBAPPS[p[4:]][0] for p in web if not core.add_webapp(p[4:])]
        if failed:
            self.status.set_text("%s needs Brave, Chromium or Chrome: install one above first." % ", ".join(failed))
        if not packages:
            self.list_catalog()
            self.fill_apps()
            return
        names = ", ".join(packages)

        def work(say):
            say("Installing %s … (enter your password in the dialog)" % names)
            return core.install_packages(packages)

        def done(ok):
            self.list_catalog()
            self.fill_apps()
            self.status.set_text("Installed: %s" % names if ok else "Install cancelled or failed: %s" % names)
            return self.status.get_text(), not ok

        self.job(self.get_button, "Installing apps", work, done)

    # ----- Browsers & tools -----
    def page_kit(self, outer):
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        scroll.add(page)
        outer.pack_start(scroll, True, True, 0)

        self.default_row(page, "browser")
        self.head(page, "Your kit")
        self.note(page, "One folder with your tool list (tools.txt), your scripts (tools/), bookmarks (bookmarks.json) "
                        "and extensions (extensions.txt). Keep it in a private GitHub repository: after a reinstall, "
                        "\"Get from GitHub\" brings it back.")
        row = Gtk.Box(spacing=8)
        self.kit_folder = Gtk.FileChooserButton(title="Choose your kit folder", action=Gtk.FileChooserAction.SELECT_FOLDER,
                                                hexpand=True)
        self.kit_folder.connect("file-set", lambda w: self.use_kit(w.get_filename()))
        sample = Gtk.Button(label="Add sample files")
        sample.connect("clicked", self.on_kit_sample)
        row.pack_start(self.kit_folder, True, True, 0)
        row.pack_start(sample, False, False, 0)
        page.pack_start(row, False, False, 0)
        self.note(page, "GitHub: the first time, your browser opens for you to sign in, and you are asked whether "
                        "the kit goes to a new private repository or one you already have.")
        row = Gtk.Box(spacing=8)
        for label, action in (("Get from GitHub", kit.download), ("Upload to GitHub", kit.upload)):
            button = Gtk.Button(label=label)
            button.connect("clicked", self.on_kit_git, action)
            row.pack_start(button, False, False, 0)
        page.pack_start(row, False, False, 0)
        row = Gtk.Box(spacing=12)
        row.pack_start(Gtk.Label(label="Build the kit from this system:", xalign=0), False, False, 0)
        self.build_parts = []  # (checkbox, key)
        for key, label, tip in (
                ("tools", "Tools", "Packages you installed by name, pipx tools, git repositories in ~/tools → tools.txt"),
                ("scripts", "Scripts", "Your own files and folders in ~/tools → the kit's tools/ folder "
                                       "(not git checkouts, not files over 5 MB)"),
                ("exts", "Extensions", "Extensions you added to the ticked browsers → extensions.txt (not Firefox's own add-ons)"),
                ("marks", "Bookmarks", "Bookmarks of the first ticked browser that has any → bookmarks.json (replaces the file)")):
            box = Gtk.CheckButton(label=label, active=True, tooltip_text=tip)
            self.build_parts.append((box, key))
            row.pack_start(box, False, False, 0)
        build = Gtk.Button(label="Build")
        build.get_style_context().add_class("suggested-action")
        build.connect("clicked", self.on_kit_build)
        row.pack_start(build, False, False, 0)
        page.pack_start(row, False, False, 0)
        self.code_box = None
        # kit.upload / kit.download run off the GUI thread and reach the person through these.
        self.kit_ui = types.SimpleNamespace(
            say=self.say,
            code=lambda code: self.from_thread(self.show_code, code),
            ask_repo=lambda allow_new: self.from_thread(self.ask_repo, allow_new),
            confirm=lambda text: self.from_thread(self.confirm, text))

        self.head(page, "Tools")
        self.tools_note = Gtk.Label(xalign=0, wrap=True)
        self.tools_note.get_style_context().add_class("dim-label")
        page.pack_start(self.tools_note, False, False, 0)
        self.tools_button = Gtk.Button(label="Install tools and scripts from the kit", halign=Gtk.Align.START)
        self.tools_button.connect("clicked", self.on_kit_tools)
        page.pack_start(self.tools_button, False, False, 0)
        row = Gtk.Box(spacing=8)
        self.find_entry = Gtk.Entry(placeholder_text="Look for a tool by name, e.g. wireshark", hexpand=True)
        self.find_entry.connect("activate", self.on_kit_find)
        find = Gtk.Button(label="Search")
        find.connect("clicked", self.on_kit_find)
        self.find_add = Gtk.Button(label="Add ticked to tools.txt", sensitive=False)
        self.find_add.connect("clicked", self.on_kit_find_add)
        for widget, grow in ((self.find_entry, True), (find, False), (self.find_add, False)):
            row.pack_start(widget, grow, grow, 0)
        page.pack_start(row, False, False, 0)
        self.find_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.find_scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, min_content_height=150,
                                              no_show_all=True)
        self.find_scroll.add(self.find_list)
        page.pack_start(self.find_scroll, False, False, 0)

        self.head(page, "Cloned repositories")
        self.note(page, "\"Scan this machine\" lists every git checkout under your home folder, and where each was "
                        "cloned from, into the kit's clones.txt (it travels to GitHub with the rest of the kit). "
                        "After a reinstall, \"Restore clones\" clones each one back to the same place. "
                        "Anything already there is left alone unless you say otherwise.")
        self.clones_note = Gtk.Label(xalign=0, wrap=True)
        self.clones_note.get_style_context().add_class("dim-label")
        page.pack_start(self.clones_note, False, False, 0)
        row = Gtk.Box(spacing=8)
        scan = Gtk.Button(label="Scan this machine")
        scan.connect("clicked", self.on_kit_scan_clones)
        self.clones_button = Gtk.Button(label="Restore clones")
        self.clones_button.connect("clicked", self.on_kit_restore_clones)
        row.pack_start(scan, False, False, 0)
        row.pack_start(self.clones_button, False, False, 0)
        page.pack_start(row, False, False, 0)

        self.head(page, "Browsers")
        self.note(page, "Extensions, bookmarks and the Burp setup go to the ticked browsers. Brave and Chromium are in "
                        "the Get apps tab. Tor Browser is not covered here.")
        row, found = Gtk.Box(spacing=14), kit.installed_browsers()
        self.kit_browsers = []  # (checkbox, name)
        for name in list(kit.BROWSERS) + [kit.FIREFOX]:
            box = Gtk.CheckButton(label=name if name in found else name + "  — not installed", active=name in found)
            box.set_sensitive(name in found)
            self.kit_browsers.append((box, name))
            row.pack_start(box, False, False, 0)
        page.pack_start(row, False, False, 0)

        self.head(page, "Extensions")
        self.note(page, "The browser installs the ticked ones itself the next time it starts. It then shows "
                        "\"Managed by your organisation\": that is this list. Untick everything and set again to "
                        "remove the list. You sign in to each extension yourself. Firefox gets the Firefox version "
                        "of each from addons.mozilla.org; extensions of your own from extensions.txt have none.")
        self.ext_flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=4)
        page.pack_start(self.ext_flow, False, False, 0)
        self.ext_button = Gtk.Button(label="Set extensions in ticked browsers", halign=Gtk.Align.START)
        self.ext_button.connect("clicked", self.on_kit_extensions)
        page.pack_start(self.ext_button, False, False, 0)

        self.head(page, "Burp Suite")
        self.note(page, "Pick the port Burp's proxy listens on. Set up makes Burp use it when started from the menu, "
                        "adds FoxyProxy to the browsers ticked above, makes them trust Burp's "
                        "certificate so HTTPS sites open through it, and writes a FoxyProxy settings file with Burp "
                        "on that port. You import that file in FoxyProxy once per browser; after that its menu "
                        "switches Burp on and off.")
        row = Gtk.Box(spacing=10)
        row.pack_start(Gtk.Label(label="Proxy port", xalign=0), False, False, 0)
        self.burp_port = Gtk.SpinButton.new_with_range(1024, 65535, 1)
        self.burp_port.set_value(burp.port(self.s))
        self.burp_port.set_tooltip_text("1024 to 65535. Burp's own default is 8080.")
        row.pack_start(self.burp_port, False, False, 0)
        self.burp_trust = Gtk.CheckButton(label="Trust Burp's certificate", active=True, tooltip_text=(
            "Burp reads HTTPS traffic by signing sites with its own certificate. Ticked: the browsers accept it. "
            "Anyone holding Burp's private key (it is in your home folder) could then pose as any site to these "
            "browsers, so keep it to a testing machine."))
        row.pack_start(self.burp_trust, False, False, 0)
        self.burp_button = Gtk.Button(label="Set up Burp and FoxyProxy")
        self.burp_button.connect("clicked", self.on_burp)
        row.pack_start(self.burp_button, False, False, 0)
        page.pack_start(row, False, False, 0)

        self.head(page, "Bookmarks")
        self.note(page, "Import replaces the bookmarks of the ticked browsers with the file (close the browser first). "
                        "The old ones stay next to it as Bookmarks.bak-<time>. Firefox is different: it keeps its own "
                        "bookmarks and gets these added beside them at its next start (asks for your password).")
        row = Gtk.Box(spacing=8)
        self.marks_file = Gtk.FileChooserButton(title="Choose a bookmarks file", hexpand=True)
        load = Gtk.Button(label="Import")
        load.connect("clicked", self.on_kit_import)
        for widget, grow in ((self.marks_file, True), (load, False)):
            row.pack_start(widget, grow, grow, 0)
        page.pack_start(row, False, False, 0)
        self.fill_kit()

    def ticked_browsers(self):
        return [name for box, name in self.kit_browsers if box.get_active()]

    def use_kit(self, folder):
        if folder:
            self.s["kit_dir"] = folder
            kit.set_dir(folder)
            self.fill_kit()

    def fill_kit(self):
        """Show what the kit folder holds: tool counts, its extensions, its bookmarks file."""
        folder = kit.kit_dir(self.s)
        short = folder.replace(core.HOME, "~")
        if os.path.isdir(folder):
            self.kit_folder.set_filename(folder)
        else:
            self.kit_folder.set_current_folder(core.HOME)
        tools = kit.read_tools(folder)
        if os.path.isfile(os.path.join(folder, "tools.txt")):
            self.tools_note.set_text("%s/tools.txt: packages %d, pipx tools %d, git repositories %d (cloned into ~/tools). "
                                     "%s/tools: %d of your own files, put back in ~/tools. What is already there is skipped."
                                     % (short, len(tools["apt"]), len(tools["pipx"]), len(tools["git"]), short,
                                        kit.count_scripts(folder)))
        else:
            self.tools_note.set_text("No tools.txt in %s yet: \"Add sample files\" puts a template there, or Build makes one. "
                                     "%s/tools: %d of your own files." % (short, short, kit.count_scripts(folder)))
        self.tools_button.set_sensitive(any(tools.values()) or kit.count_scripts(folder) > 0)
        clones = kit.count_clones(folder)
        self.clones_note.set_text(
            "%s/clones.txt: %d git %s. \"Restore clones\" clones each back to its path under ~; you are asked "
            "before anything already there is touched." % (short, clones, "repository" if clones == 1 else "repositories")
            if clones else
            "No clones.txt yet. \"Scan this machine\" records every git checkout under ~ so you can restore them later.")
        self.clones_button.set_sensitive(clones > 0)
        for child in self.ext_flow.get_children():
            self.ext_flow.remove(child)
        # Ticked: what the browsers are told to install now, plus what your kit says you want.
        chosen, self.kit_exts = kit.chosen_extensions() | kit.kit_extension_ids(folder), []  # (checkbox, id)
        for name, ext_id in kit.extensions(folder):
            box = Gtk.CheckButton(label=name, active=ext_id in chosen)
            self.kit_exts.append((box, ext_id))
            self.ext_flow.add(box)
        self.ext_flow.show_all()
        marks = os.path.join(folder, "bookmarks.json")
        if os.path.isfile(marks):
            self.marks_file.set_filename(marks)

    def from_thread(self, fn, *args):
        """Called on a worker thread: run fn on the GUI thread and wait for what it returns."""
        result, done = [], threading.Event()

        def run():
            try:
                result.append(fn(*args))
            finally:
                done.set()

        GLib.idle_add(run)
        done.wait()
        return result[0] if result else None

    def show_code(self, code):
        """Sign-in step: open GitHub's page in the browser and show the code to enter there. "" closes it again."""
        if self.code_box:
            self.code_box.destroy()
            self.code_box = None
        if not code:
            return
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(code, -1)
        self.open_page(kit.DEVICE_PAGE)
        box = Gtk.MessageDialog(transient_for=self, modal=False, message_type=Gtk.MessageType.INFO,
                                buttons=Gtk.ButtonsType.NONE, text="Sign in to GitHub")
        box.format_secondary_markup(
            "Your browser is opening <b>github.com/login/device</b>.\nEnter this code there:\n\n"
            "<span size='xx-large' weight='bold' font_family='monospace'>%s</span>\n\n"
            "It is on your clipboard already: just paste.\nThis window closes by itself once GitHub confirms." % code)
        box.add_button("Open the page again", 1)
        box.add_button("Cancel sign-in", Gtk.ResponseType.CANCEL)
        box.connect("response", lambda _w, answer: self.open_page(kit.DEVICE_PAGE) if answer == 1 else kit.cancel_sign_in())
        box.show_all()
        self.code_box = box
        self.status.set_text("GitHub sign-in: enter the code %s on the page in your browser. Waiting for you …" % code)

    def open_page(self, url):
        """Open a web page in the desktop's default browser, or the one picked in the Apps tab."""
        try:
            Gio.AppInfo.launch_default_for_uri(url, None)
        except GLib.Error:
            if self.s["apps"].get("browser"):
                core._spawn("%s %s" % (self.s["apps"]["browser"], url))

    def confirm(self, text):
        ask = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.WARNING,
                                buttons=Gtk.ButtonsType.OK_CANCEL, text=text)
        go = ask.run() == Gtk.ResponseType.OK
        ask.destroy()
        return go

    def ask_repo(self, allow_new):
        """Which repository holds the kit: ("new", name), ("existing", "owner/name"), or None when cancelled."""
        ask = Gtk.Dialog(title="Your kit on GitHub", transient_for=self, modal=True)
        ask.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Continue", Gtk.ResponseType.OK)
        ask.set_default_response(Gtk.ResponseType.OK)
        box = ask.get_content_area()
        box.set_spacing(8)
        box.set_border_width(14)
        new = Gtk.RadioButton.new_with_label(None, "New repository: created for you, private")
        old = Gtk.RadioButton.new_with_label_from_widget(new, "Existing repository: one you already have on GitHub")
        entry = Gtk.Entry(activates_default=True, width_chars=44)
        hint = Gtk.Label(xalign=0)
        hint.get_style_context().add_class("dim-label")

        def picked(*_):
            entry.set_text("lazy-kali-kit" if new.get_active() else "")
            hint.set_text("Its name." if new.get_active() else "owner/name, or paste its address from the browser.")

        new.connect("toggled", picked)
        if allow_new:
            box.add(new)
            box.add(old)
        else:
            old.set_active(True)
            box.add(Gtk.Label(label="Which repository holds your kit?", xalign=0))
        for widget in (entry, hint):
            box.add(widget)
        picked()
        ask.show_all()
        answer = None
        while ask.run() == Gtk.ResponseType.OK:
            text = entry.get_text().strip()
            if new.get_active() and kit.NEW_NAME.match(text):
                answer = ("new", text)
            elif old.get_active() and kit.repo_slug(text):
                answer = ("existing", kit.repo_slug(text))
            if answer:
                break
            hint.set_text("That is not a repository name. Use letters, digits, - . _"
                          + ("" if new.get_active() else ", as owner/name."))
        ask.destroy()
        return answer

    def on_kit_git(self, button, action):
        folder = kit.kit_dir(self.s)

        def done(message):
            self.status.set_text(message)
            if os.path.isdir(folder):
                self.use_kit(folder)

        self.job(button, "Your kit on GitHub", lambda _say: action(folder, self.kit_ui), done)

    def on_kit_sample(self, _button):
        folder = kit.kit_dir(self.s)
        try:
            added = kit.create_sample(folder)
        except OSError as e:
            self.status.set_text("Failed: %s" % e)
            return
        self.use_kit(folder)
        self.status.set_text("%s: %s" % (folder.replace(core.HOME, "~"),
                                         "added " + ", ".join(added) if added else "the sample files are already there."))

    def on_kit_tools(self, button):
        folder = kit.kit_dir(self.s)
        def done(log):
            self.status.set_text("\n".join(log[-4:]))
            self.list_catalog()
            self.fill_apps()
            return "\n".join(log), False

        self.job(button, "Installing your tools", lambda say: kit.install_tools(folder, say), done)

    def on_kit_scan_clones(self, button):
        folder = kit.kit_dir(self.s)

        def work(say):
            rows = kit.scan_clones(lambda text: say(text))
            kit.save_clones(folder, rows)
            return rows

        def done(rows):
            self.use_kit(folder)
            return ("Found %d git %s under ~, written to %s/clones.txt."
                    % (len(rows), "repository" if len(rows) == 1 else "repositories",
                       folder.replace(core.HOME, "~")), False)

        self.job(button, "Scanning for git clones", work, done)

    def on_kit_restore_clones(self, button):
        folder = kit.kit_dir(self.s)

        def decide(rel, url, kind):
            return self.from_thread(self.ask_clone, rel, url, kind)

        def done(log):
            self.use_kit(folder)
            self.status.set_text("\n".join(log[-4:]))
            return "\n".join(log), False

        self.job(button, "Restoring clones", lambda say: kit.restore_clones(folder, decide, say), done)

    def ask_clone(self, rel, url, kind):
        """A path from clones.txt is already taken: "skip", "pull" or "overwrite"."""
        ask = Gtk.Dialog(title="Already there", transient_for=self, modal=True)
        ask.add_button("Skip", 1)
        if kind == "repo":
            ask.add_button("Update (pull)", 2)
        ask.add_button("Overwrite", 3)
        ask.set_default_response(1)
        box = ask.get_content_area()
        box.set_spacing(6)
        box.set_border_width(14)
        there = ("A git checkout is already at ~/%s." if kind == "repo"
                 else "~/%s already exists and is not a git checkout.") % rel
        label = Gtk.Label(xalign=0, wrap=True)
        label.set_text("%s\nIt was cloned from %s.\n\nOverwrite deletes what is there, then clones again." % (there, url))
        box.add(label)
        ask.show_all()
        answer = ask.run()
        ask.destroy()
        return {1: "skip", 2: "pull", 3: "overwrite"}.get(answer, "skip")

    def on_kit_build(self, _button):
        folder = kit.kit_dir(self.s)
        parts = {key: box.get_active() for box, key in self.build_parts}
        if not any(parts.values()):
            self.status.set_text("Tick what to build: Tools, Scripts, Extensions, Bookmarks.")
            return
        try:
            log = kit.build(folder, self.ticked_browsers(), **parts)
        except OSError as e:
            self.status.set_text("Failed: %s" % e)
            return
        self.use_kit(folder)
        self.status.set_text("\n".join(log + ["Kit built in %s. \"Upload to GitHub\" keeps it safe." % folder.replace(core.HOME, "~")]))

    def on_kit_find(self, _widget):
        for child in self.find_list.get_children():
            self.find_list.remove(child)
        listed = kit.read_tools(kit.kit_dir(self.s))["apt"]
        self.found = []  # (checkbox, package)
        for name, description, state in kit.search_packages(self.find_entry.get_text()):
            mark = "  — in tools.txt" if name in listed else "  ✓ installed" if state == "installed" else ""
            box = Gtk.CheckButton(label="%s%s    %s" % (name, mark, description))
            box.set_sensitive(name not in listed)
            self.found.append((box, name))
            self.find_list.pack_start(box, False, False, 0)
        if not self.found:
            self.find_list.pack_start(Gtk.Label(label="No package with that name.", xalign=0), False, False, 0)
        self.find_add.set_sensitive(bool(self.found))
        self.find_scroll.show()
        self.find_list.show_all()

    def on_kit_find_add(self, _button):
        folder = kit.kit_dir(self.s)
        try:
            added = kit.add_tools(folder, "apt", [name for box, name in self.found if box.get_active()])
        except OSError as e:
            self.status.set_text("Failed: %s" % e)
            return
        self.use_kit(folder)
        self.on_kit_find(None)
        self.status.set_text("Added to tools.txt: %s. \"Install tools and scripts from the kit\" installs them."
                             % ", ".join(added) if added else "Tick a result first.")

    def on_kit_extensions(self, button):
        browsers, ids = self.ticked_browsers(), [ext_id for box, ext_id in self.kit_exts if box.get_active()]
        if not browsers:
            self.status.set_text("Tick a browser first.")
            return

        def done(ok):
            text = "%s: %s" % (", ".join(browsers), "cancelled or failed." if not ok else
                               "%d extensions set. Restart the browser to get them." % len(ids) if ids else
                               "extension list removed.")
            lacking = [box.get_label() for box, ext_id in self.kit_exts if ext_id in kit.no_firefox_version(ids)]
            if ok and lacking and kit.FIREFOX in browsers:
                text += "\nNot in Firefox (no Firefox version known): %s." % ", ".join(lacking)
            self.status.set_text(text)
            self.fill_kit()
            self.list_uninstall()

        self.background(button, lambda: kit.set_extensions(browsers, ids), done)

    def on_burp(self, button):
        self.burp_port.update()  # take a number that was typed but not confirmed with Enter
        number = self.burp_port.get_value_as_int()
        names = self.ticked_browsers()
        trust = self.burp_trust.get_active()
        self.s["burp_port"] = number
        burp.set_port(number)

        def done(result):
            ok, log = result
            Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(burp.IMPORT, -1)
            log.append("The file's path is on your clipboard: paste it in the file dialog (Ctrl+L, Ctrl+V).")
            self.status.set_text("\n".join(log))
            self.fill_kit()
            self.list_uninstall()

        self.background(button, lambda: burp.setup(number, names, trust), done)

    def on_kit_import(self, button):
        path, browsers = self.marks_file.get_filename(), self.ticked_browsers()
        if not path or not browsers:
            self.status.set_text("Choose a bookmarks file and tick a browser first.")
            return
        try:
            count = kit.count_bookmarks(kit.load_bookmarks(path))
        except (OSError, ValueError) as e:
            self.status.set_text("Failed: %s" % e)
            return
        replaced = [b for b in browsers if b != kit.FIREFOX]
        ask = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.WARNING,
                                buttons=Gtk.ButtonsType.OK_CANCEL,
                                text="Replace the bookmarks in %s?" % ", ".join(replaced) if replaced
                                else "Add the bookmarks to Firefox?")
        ask.format_secondary_text(
            ("%d bookmarks from %s take their place. The current ones are kept as Bookmarks.bak-<time>."
             % (count, os.path.basename(path)) if replaced else "%d bookmarks from %s." % (count, os.path.basename(path)))
            + (" Firefox keeps its own bookmarks and gets these added beside them." if kit.FIREFOX in browsers else ""))
        go = ask.run() == Gtk.ResponseType.OK
        ask.destroy()
        if not go:
            return

        def work():
            try:
                return kit.import_bookmarks(path, browsers)
            except (OSError, ValueError) as e:
                return ["Failed: %s" % e]

        def done(log):
            self.status.set_text("\n".join(log))
            self.list_uninstall()

        self.background(button, work, done)

    # ----- Sync devices -----
    def page_sync(self, page):
        self.note(page, "Bring two of your own devices in line over Tailscale: your shortcuts, zsh files, tools and "
                        "browser extensions. Both need lazy-kali-ricer and the same Tailscale account. Screens, apps "
                        "and the theme stay per device. What travels is what was last applied here.")
        self.sync_note = Gtk.Label(xalign=0, wrap=True, selectable=True, no_show_all=True)
        page.pack_start(self.sync_note, False, False, 0)
        row = Gtk.Box(spacing=8)
        self.sync_device = Gtk.ComboBoxText(hexpand=True)
        refresh = Gtk.Button(label="Look again")
        refresh.connect("clicked", lambda *_: self.fill_sync())
        self.sync_user = Gtk.Entry(text=sync.default_user(), width_chars=12,
                                   tooltip_text="Your user name on the other device")
        for widget, grow in ((Gtk.Label(label="Other device:"), False), (self.sync_device, True), (refresh, False),
                             (Gtk.Label(label="User there:"), False), (self.sync_user, False)):
            row.pack_start(widget, grow, grow, 0)
        page.pack_start(row, False, False, 0)
        self.sync_allow = Gtk.Button(halign=Gtk.Align.START)
        self.sync_allow.connect("clicked", self.on_sync_allow)
        page.pack_start(self.sync_allow, False, False, 0)
        self.note(page, "A device has to let the other one in before the two can sync: press this on the device you "
                        "want to reach. It switches on Tailscale SSH, which lets your own devices on your tailnet "
                        "open a shell here, as your Tailscale access rules allow.")
        row = Gtk.Box(spacing=14)
        self.sync_parts = []  # (checkbox, key)
        for key, label in sync.PARTS.items():
            box = Gtk.CheckButton(label=label, active=True)
            self.sync_parts.append((box, key))
            row.pack_start(box, False, False, 0)
        page.pack_start(row, False, False, 0)
        row = Gtk.Box(spacing=8)
        for label, mode, tip in (
                ("Compare", "compare", "Only look: what each device has and the other lacks."),
                ("Copy from it", "from", "The other device is the master: this one becomes like it."),
                ("Copy to it", "to", "This device is the master: the other one becomes like it."),
                ("Merge both", "merge", "Each device gains what only the other has. Nothing is replaced.")):
            button = Gtk.Button(label=label, tooltip_text=tip)
            button.connect("clicked", self.on_sync, mode)
            row.pack_start(button, False, False, 0)
        page.pack_start(row, False, False, 0)
        self.note(page, "Copy: the master's shortcuts and zsh files replace the other device's (the old ones are kept "
                        "as backups). Merge: where both have the same shortcut keys or zsh file with different "
                        "content, each keeps its own and you are told. Tools, scripts and extensions are only ever "
                        "added. The device you sit at installs them right away; the other one lists them in its kit, "
                        "to install from its Browsers & tools tab.")
        self.page_files(page)
        self.sync_result = Gtk.Label(xalign=0, yalign=0, wrap=True, selectable=True)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.add(self.sync_result)
        page.pack_start(scroll, True, True, 0)
        self.sync_ui = types.SimpleNamespace(say=self.say,
                                             open=lambda url: self.from_thread(self.open_page, url))
        self.fill_sync()

    def fill_sync(self):
        """List the other devices and show whether this one lets them in."""
        trouble = sync.problem()
        self.sync_note.set_text(trouble)
        self.sync_note.set_visible(bool(trouble))
        self.sync_found = {d["name"]: d for d in sync.devices()}
        self.sync_device.remove_all()
        for name, dev in self.sync_found.items():
            self.sync_device.append(name, name if dev["online"] else name + "  — offline")
        self.sync_device.set_active(0)
        self.sync_open = sync.reachable()
        self.sync_allow.set_label("Stop letting my other devices reach this one" if self.sync_open
                                  else "Let my other devices reach this one")
        self.sync_allow.set_sensitive(not trouble)

    def on_sync_allow(self, button):
        def done(ok):
            self.fill_sync()
            self.status.set_text("Cancelled or failed." if not ok else
                                 "Your other devices can sync with this one now." if self.sync_open else
                                 "Your other devices can no longer reach this one.")

        self.background(button, lambda: sync.allow(not self.sync_open), done)

    def sync_target(self):
        """(device, user) picked above, or None after saying what is missing."""
        dev = self.sync_found.get(self.sync_device.get_active_id() or "")
        user = self.sync_user.get_text().strip()
        if not dev or not user:
            self.status.set_text(sync.problem() or "Pick the other device first (and your user name there).")
            return None
        sync.remember_user(user)
        return dev, user

    def on_sync(self, button, mode):
        target = self.sync_target()
        parts = [key for box, key in self.sync_parts if box.get_active()]
        if not target or not parts:
            target and self.status.set_text("Tick what to sync first.")
            return
        dev, user = target
        ask = {"from": "Make this device like %s?\n\nIts shortcuts and zsh files replace the ones here. "
                       "The ones here are kept as backups.",
               "to": "Make %s like this device?\n\nThe shortcuts and zsh files here replace the ones there. "
                     "The ones there are kept as backups."}
        if mode in ask and not self.confirm(ask[mode] % dev["name"]):
            return

        def done(result):
            lines, changed = result
            self.sync_result.set_text("\n".join(lines))
            self.status.set_text("Shortcuts changed: press Apply to switch them on." if changed else "Done: see the Sync devices tab.")
            if changed:
                for row in self.shortcut_rows.get_children():
                    self.shortcut_rows.remove(row)
                self.s["shortcuts"] = core.load()["shortcuts"]
                for sc in self.s["shortcuts"]:
                    self.add_shortcut(sc)
            self.fill_kit()
            self.list_catalog()
            self.fill_apps()
            wrong = ("Failed:", "Could not ", "is not installed on", "answered with an error", "has an older lazy-kali-ricer")
            return "\n".join(lines), any(mark in line for line in lines for mark in wrong)

        titles = {"compare": "Comparing with %s", "from": "Copying from %s", "to": "Copying to %s", "merge": "Merging with %s"}
        steps = {"compare": 1, "from": 2, "to": 1, "merge": 3}  # how often sync.sync reports a step
        self.job(button, titles[mode] % dev["name"], lambda _say: sync.sync(dev, user, mode, parts, self.sync_ui), done, steps[mode])

    # ----- Sync devices: files and folders -----
    def page_files(self, page):
        self.head(page, "Files and folders")
        self.note(page, "Get files from the other device. Choose folders in your home folder (the same path on both) "
                        "and, if you only want some, file types. Files only there are copied here. For each file both "
                        "have with other content, you choose: keep yours, take theirs (yours is backed up) or keep "
                        "both. Nothing is deleted, and the other device is only read.")
        folders, types = files.saved()
        self.files_chosen = folders
        row = Gtk.Box(spacing=8)
        self.files_label = Gtk.Label(xalign=0, wrap=True, selectable=True)
        pick = Gtk.Button(label="Choose folders …", tooltip_text="Read the folders on the other device and tick some")
        pick.connect("clicked", self.on_pick_folders)
        row.pack_start(self.files_label, True, True, 0)
        row.pack_start(pick, False, False, 0)
        page.pack_start(row, False, False, 0)
        row = Gtk.Box(spacing=12)
        row.pack_start(Gtk.Label(label="File types:"), False, False, 0)
        self.files_types, preset = [], set()
        for label, exts in files.TYPES.items():
            exts = exts.split()
            on = bool(types) and set(exts) <= set(types)
            preset |= set(exts) if on else set()
            box = Gtk.CheckButton(label=label, active=on, tooltip_text=" ".join(exts))
            self.files_types.append((box, exts))
            row.pack_start(box, False, False, 0)
        self.files_other = Gtk.Entry(placeholder_text="other: iso, kdbx …", width_chars=16,
                                     text=" ".join(t for t in types if t not in preset),
                                     tooltip_text="More endings, separated by spaces or commas")
        row.pack_start(self.files_other, False, False, 0)
        page.pack_start(row, False, False, 0)
        row = Gtk.Box(spacing=8)
        get = Gtk.Button(label="Get files from it")
        get.connect("clicked", self.on_get_files)
        row.pack_start(get, False, False, 0)
        hint = Gtk.Label(label="No type ticked and Other empty: every file.", xalign=0)
        hint.get_style_context().add_class("dim-label")
        row.pack_start(hint, False, False, 0)
        page.pack_start(row, False, False, 0)
        self.show_folders()

    def show_folders(self):
        self.files_label.set_text("Folders: " + (", ".join("~/" + f for f in self.files_chosen)
                                                 or "none chosen yet. Press Choose folders."))

    def chosen_types(self):
        exts = [t for box, group in self.files_types if box.get_active() for t in group]
        return list(dict.fromkeys(exts + files.parse_types(self.files_other.get_text())))

    def on_pick_folders(self, button):
        target = self.sync_target()
        if not target:
            return
        dev, user = target

        def work():
            try:
                return files.remote_folders(dev, user, self.sync_ui), ""
            except files.Trouble as e:
                return None, str(e)

        def done(result):
            found, trouble = result
            if trouble:
                self.status.set_text(trouble)
                return
            self.status.set_text("Tick the folders to get from %s." % dev["name"])
            chosen = self.ask_folders(dev["name"], found)
            if chosen is not None:
                self.files_chosen = files.clean_folders(chosen)
                files.remember(folders=self.files_chosen)
                self.show_folders()
                self.status.set_text("Folders saved. Press Get files from it.")

        self.status.set_text("Reading the folders on %s …" % dev["name"])
        self.background(button, work, done)

    def ask_folders(self, name, found):
        """A tree of the folders on the other device with a box to tick on each. Returns the ticked ones, or None."""
        ask = Gtk.Dialog(title="Folders to get from %s" % name, transient_for=self, modal=True)
        ask.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Use these", Gtk.ResponseType.OK)
        ask.set_default_size(480, 560)
        box = ask.get_content_area()
        box.set_spacing(8)
        box.set_border_width(12)
        box.add(Gtk.Label(label="Folders in your home folder on %s. A ticked folder brings everything inside it." % name,
                          xalign=0, wrap=True))
        store = Gtk.TreeStore(bool, str, str)  # ticked, shown name, path in home
        rows, chosen = {}, set(self.files_chosen)
        for rel in found:  # parents come before their children
            rows[rel] = store.append(rows.get(os.path.dirname(rel)), [rel in chosen, os.path.basename(rel), rel])
        for rel in sorted(chosen - set(found)):  # typed in before, or not there any more
            rows[rel] = store.append(None, [True, rel + "  (not found there)" if not rel.startswith(".") else rel, rel])
        view = Gtk.TreeView(model=store, headers_visible=False)
        tick = Gtk.CellRendererToggle()
        tick.connect("toggled", lambda _cell, path: store[path].__setitem__(0, not store[path][0]))
        column = Gtk.TreeViewColumn()
        text = Gtk.CellRendererText()
        column.pack_start(tick, False)
        column.pack_start(text, True)
        column.add_attribute(tick, "active", 0)
        column.add_attribute(text, "text", 1)
        view.append_column(column)
        for rel in chosen & set(rows):
            parent = store.iter_parent(rows[rel])
            parent and view.expand_to_path(store.get_path(parent))
        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.add(view)
        box.pack_start(scroll, True, True, 0)
        row = Gtk.Box(spacing=8)
        entry = Gtk.Entry(hexpand=True, placeholder_text="Another path in your home folder, e.g. .config/obsidian")
        add = Gtk.Button(label="Add")

        def added(*_):
            rel = entry.get_text().strip().strip("/")
            if rel.startswith("~/"):
                rel = rel[2:]
            if files.inside(rel) and rel not in rows:
                rows[rel] = store.append(None, [True, rel, rel])
                entry.set_text("")

        add.connect("clicked", added)
        entry.connect("activate", added)
        row.pack_start(entry, True, True, 0)
        row.pack_start(add, False, False, 0)
        box.pack_start(row, False, False, 0)
        ask.show_all()
        answer = None
        if ask.run() == Gtk.ResponseType.OK:
            answer = []
            store.foreach(lambda model, _path, it: answer.append(model[it][2]) if model[it][0] else None)
        ask.destroy()
        return answer

    def on_get_files(self, button):
        target = self.sync_target()
        if not target:
            return
        dev, user = target
        if not self.files_chosen:
            self.status.set_text("Choose the folders first.")
            return
        folders, types = list(self.files_chosen), self.chosen_types()
        files.remember(types=types)

        def work():
            try:
                return files.plan(dev, user, folders, types, self.sync_ui), ""
            except (files.Trouble, OSError) as e:
                return None, str(e)

        def finished(lines):
            self.sync_result.set_text("\n".join(lines))
            return "\n".join(lines), any("Failed" in line for line in lines)

        def compared(result):
            the_plan, trouble = result
            if trouble:
                self.status.set_text(trouble)
                return
            new, conflicts = the_plan["new"], the_plan["conflicts"]
            if not new and not conflicts:
                self.sync_result.set_text("\n".join(files.fetch(dev, user, the_plan, {}, self.sync_ui, lambda *_: None)))
                self.status.set_text("Already up to date with %s." % dev["name"])
                return
            if conflicts:
                choices = self.ask_conflicts(the_plan)
                if choices is None:
                    self.status.set_text("Nothing copied.")
                    return
            else:
                if not self.confirm("Get {:,} new files ({}) from {}?\n\nEach one is checked with SHA-256 as it "
                                    "arrives. You can stop at any time and carry on later.".format(
                                        len(new), files.size(sum(n for _r, n, _m in new)), dev["name"])):
                    self.status.set_text("Nothing copied.")
                    return
                choices = {}
            stop = threading.Event()
            self.job(button, "Getting files from %s" % dev["name"],
                     lambda say: files.fetch(dev, user, the_plan, choices, self.sync_ui, say, stop), finished, stop=stop)

        self.status.set_text("Comparing the folders with %s …" % dev["name"])
        self.background(button, work, compared)

    def ask_conflicts(self, the_plan):
        """One row for each file both devices have with other content, each with its own choice.
        Returns {path: "mine" | "theirs" | "both"}, or None when cancelled."""
        conflicts, there, new = the_plan["conflicts"], the_plan["device"], the_plan["new"]
        ask = Gtk.Dialog(title="%d files differ" % len(conflicts), transient_for=self, modal=True)
        ask.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Get files", Gtk.ResponseType.OK)
        ask.set_default_size(860, 520)
        box = ask.get_content_area()
        box.set_spacing(8)
        box.set_border_width(12)
        box.add(Gtk.Label(xalign=0, wrap=True, label=(
            "%d files are on both devices with other content. Choose for each one; to start with, the newer "
            "side wins. Take theirs keeps yours as a backup. Keep both puts theirs next to yours as "
            "\"<name> (from %s).<ext>\".%s" % (len(conflicts), there,
                                                "\n%d new files from %s (%s) are copied too." % (
                                                    len(new), there, files.size(sum(n for _r, n, _m in new))) if new else ""))))
        describe = lambda info, mark: "%s   %s%s" % (files.size(info[0]), files.when(info[1]), "   newer" if mark else "")
        store = Gtk.ListStore(str, str, str, str, str)  # path, here, there, choice shown, choice
        for c in conflicts:
            side = files.newer(c)
            store.append([c["path"], describe(c["here"], side == "mine"), describe(c["there"], side == "theirs"),
                          files.CHOICES[side], side])
        options = Gtk.ListStore(str, str)
        for key, label in files.CHOICES.items():
            options.append([label, key])
        view = Gtk.TreeView(model=store)
        for n, title in ((0, "File"), (1, "Here"), (2, "On " + there)):
            cell = Gtk.CellRendererText(ellipsize=2 if n == 0 else 0)  # 2: Pango.EllipsizeMode.MIDDLE
            column = Gtk.TreeViewColumn(title, cell, text=n)
            column.set_resizable(True)
            column.set_expand(n == 0)
            view.append_column(column)
        pick = Gtk.CellRendererCombo(model=options, text_column=0, has_entry=False, editable=True)

        def picked(_cell, path, it):
            store[path][3], store[path][4] = options[it][0], options[it][1]

        pick.connect("changed", picked)
        view.append_column(Gtk.TreeViewColumn("Do", pick, text=3))
        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.add(view)
        box.pack_start(scroll, True, True, 0)
        row = Gtk.Box(spacing=8)
        row.pack_start(Gtk.Label(label="All of them:"), False, False, 0)

        def every(_button, key):
            for r in store:
                side = key if key != "newer" else ("theirs" if "newer" in r[2] else "mine")
                r[3], r[4] = files.CHOICES[side], side

        for key, label in list(files.CHOICES.items()) + [("newer", "Newer wins")]:
            button = Gtk.Button(label=label)
            button.connect("clicked", every, key)
            row.pack_start(button, False, False, 0)
        box.pack_start(row, False, False, 0)
        ask.show_all()
        answer = {r[0]: r[4] for r in store} if ask.run() == Gtk.ResponseType.OK else None
        ask.destroy()
        return answer

    # ----- Theme -----
    def page_theme(self, page):
        g = self.grid(page)
        self.theme = Gtk.ComboBoxText()
        self.theme.connect("changed", self.on_theme)
        self.row(g, 0, "Theme", self.theme, "Change anything below to make it Custom")

        self.w = {}  # theme key -> (widget, getter, setter)

        def colour(key):
            b = Gtk.ColorButton(use_alpha=False)
            b.connect("color-set", lambda *_: self.edited(key))
            self.w[key] = (b, lambda: to_hex(b.get_rgba()), lambda v: b.set_rgba(to_rgba(v)))
            return b

        def spin(key, lo, hi):
            b = Gtk.SpinButton.new_with_range(lo, hi, 1)
            b.connect("value-changed", lambda *_: self.edited(key))
            self.w[key] = (b, b.get_value_as_int, b.set_value)
            return b

        self.row(g, 1, "Primary colour", colour("primary"), "Focused outline, bar values, highlights")
        self.row(g, 2, "Accent colour", colour("accent"), "Bar icons, second outline colour")
        self.row(g, 3, "Unfocused outline", colour("inactive"))
        self.row(g, 4, "Outline thickness", spin("border_size", 0, 12), "pixels")

        effect = Gtk.ComboBoxText()
        for key, text in core.EFFECTS.items():
            effect.append(key, text)
        effect.connect("changed", lambda *_: self.edited("effect"))
        self.w["effect"] = (effect, effect.get_active_id, effect.set_active_id)
        self.row(g, 5, "Outline effect", effect)

        speed = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 10, 1)
        speed.set_size_request(220, -1)
        speed.connect("value-changed", lambda *_: self.edited("speed"))
        self.w["speed"] = (speed, lambda: int(speed.get_value()), speed.set_value)
        self.row(g, 6, "Effect speed", speed, "For the moving effects")

        self.row(g, 7, "Corner rounding", spin("rounding", 0, 30), "pixels")
        self.row(g, 8, "Gap between windows", spin("gaps_in", 0, 40))
        self.row(g, 9, "Gap at screen edge", spin("gaps_out", 0, 60))
        glow = Gtk.Switch(halign=Gtk.Align.START)
        glow.connect("notify::active", lambda *_: self.edited("glow"))
        self.w["glow"] = (glow, glow.get_active, glow.set_active)
        self.row(g, 10, "Glow around focused window", glow)

        saving = Gtk.Box(spacing=8)
        self.theme_name = Gtk.Entry(placeholder_text="Name for this look", width_chars=24)
        self.theme_name.connect("activate", self.on_save_theme)
        save = Gtk.Button(label="Save as theme")
        save.connect("clicked", self.on_save_theme)
        self.theme_delete = Gtk.Button(label="Delete saved theme")
        self.theme_delete.connect("clicked", self.on_delete_theme)
        for widget in (self.theme_name, save, self.theme_delete):
            saving.pack_start(widget, False, False, 0)
        page.pack_start(saving, False, False, 0)

        self.preview = Gtk.DrawingArea()
        self.preview.set_size_request(-1, 150)
        self.preview.connect("draw", self.draw_preview)
        page.pack_start(self.preview, True, True, 0)
        self.list_themes()
        self.fill_theme()

    def list_themes(self):
        """Refill the theme list: built-in, saved, Custom. Selects the current one."""
        was, self.loading = self.loading, True
        self.theme.remove_all()
        saved = core.user_themes()
        for name in list(core.THEMES) + sorted(n for n in saved if n not in core.THEMES) + [core.CUSTOM]:
            self.theme.append(name, name)
        if not self.theme.set_active_id(self.s["theme"]):  # a saved theme that is gone
            self.s["theme"] = core.CUSTOM
            self.theme.set_active_id(core.CUSTOM)
        self.loading = was
        self.theme_delete.set_sensitive(self.s["theme"] in saved and self.s["theme"] not in core.THEMES)

    def on_save_theme(self, _widget):
        name = self.theme_name.get_text().strip()
        if not name or name == core.CUSTOM or name in core.THEMES:
            self.status.set_text("Type a name that is not a built-in theme." if name else "Type a name for the theme first.")
            return
        core.save_theme(name, self.s)
        self.s["theme"] = name
        self.theme_name.set_text("")
        self.list_themes()
        self.status.set_text("Theme \"%s\" saved. Find it in the Theme list." % name)

    def on_delete_theme(self, _button):
        name = self.s["theme"]
        core.save_theme(name, None)
        self.s["theme"] = core.CUSTOM  # the look stays on screen, only the saved name goes
        self.list_themes()
        self.status.set_text("Saved theme \"%s\" deleted." % name)

    def fill_theme(self):
        self.loading = True
        for key, (_widget, _get, put) in self.w.items():
            put(self.s[key])
        self.loading = False
        self.preview.queue_draw()

    def on_theme(self, combo):
        name = combo.get_active_id()
        if self.loading or name is None:
            return
        self.s["theme"] = name
        themes = core.all_themes()
        self.theme_delete.set_sensitive(name in themes and name not in core.THEMES)
        if name in themes:
            self.s.update(themes[name])
            self.fill_theme()
            self.wall_colour.set_rgba(to_rgba(self.s["wallpaper_color"]))
            self.show_banner()

    def edited(self, key):
        if self.loading:
            return
        self.s[key] = self.w[key][1]()
        self.loading = True
        self.theme.set_active_id(core.CUSTOM)
        self.loading = False
        self.s["theme"] = core.CUSTOM
        self.preview.queue_draw()
        self.show_banner()

    def draw_preview(self, area, cr):
        """Mock desktop: wallpaper colour, an unfocused and a focused window, a bar pill."""
        import cairo

        s, W, H = self.s, area.get_allocated_width(), area.get_allocated_height()
        rgb = lambda h: tuple(v / 255 for v in core._rgb(h))

        def rounded(x, y, w, h, r):
            r = min(r, w / 2, h / 2)
            cr.new_sub_path()
            for cx, cy, a in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0), (x + r, y + h - r, 90), (x + r, y + r, 180)):
                cr.arc(cx, cy, r, math.radians(a), math.radians(a + 90))
            cr.close_path()

        cr.set_source_rgb(*rgb(s["wallpaper_color"]))
        cr.paint()
        gap, top = max(4, s["gaps_out"]), 34
        cr.set_source_rgba(0.05, 0.06, 0.07, 0.88)
        rounded(gap, 6, 150, 22, 8)
        cr.fill()
        cr.set_font_size(12)
        cr.move_to(gap + 10, 22)
        cr.set_source_rgb(*rgb(s["accent"]))
        cr.show_text("CPU ")
        cr.set_source_rgb(*rgb(s["primary"]))
        cr.show_text("12%   14:02")

        half = (W - 2 * gap - s["gaps_in"] * 2) / 2
        for i, focused in enumerate((False, True)):
            x, y, w, h = gap + i * (half + s["gaps_in"] * 2), top, half, H - top - gap
            if h <= 0 or w <= 0:
                return
            cr.set_source_rgb(0.09, 0.10, 0.12)
            rounded(x, y, w, h, s["rounding"])
            cr.fill()
            if not s["border_size"]:
                continue
            if focused:
                grad = cairo.LinearGradient(x, y, x + w, y + h)
                colours = core.effect_colours(s)
                for n, c in enumerate(colours):
                    grad.add_color_stop_rgb(n / max(1, len(colours) - 1), *rgb(c))
                cr.set_source(grad)
            else:
                cr.set_source_rgb(*rgb(s["inactive"]))
            cr.set_line_width(s["border_size"])
            rounded(x, y, w, h, s["rounding"])
            cr.stroke()

    # ----- Wallpaper -----
    def page_wallpaper(self, page):
        self.note(page, "Used for the desktop and the lock screen. Themes ship a plain colour; pick any image of your own.")
        g = self.grid(page)
        solid = Gtk.RadioButton.new_with_label(None, "Solid colour")
        image = Gtk.RadioButton.new_with_label_from_widget(solid, "Image")
        rotate = Gtk.RadioButton.new_with_label_from_widget(solid, "Rotate images from a folder")
        for mode, radio in (("color", solid), ("image", image), ("rotate", rotate)):
            radio.set_active(self.s["wallpaper_mode"] == mode)
            radio.connect("toggled", lambda w, mode=mode: w.get_active() and self.s.__setitem__("wallpaper_mode", mode))

        self.wall_colour = Gtk.ColorButton(use_alpha=False, rgba=to_rgba(self.s["wallpaper_color"]))
        self.wall_colour.connect("notify::rgba", self.on_wall_colour)
        self.row(g, 0, "", solid)
        g.attach(self.wall_colour, 2, 0, 1, 1)

        chooser = Gtk.FileChooserButton(title="Choose a wallpaper", hexpand=True)
        images = Gtk.FileFilter()
        images.set_name("Images")
        images.add_pixbuf_formats()
        chooser.add_filter(images)
        pictures = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES)
        if os.path.isfile(self.s["wallpaper_image"]):
            chooser.set_filename(self.s["wallpaper_image"])
        elif pictures:
            chooser.set_current_folder(pictures)
        self.row(g, 1, "", image)
        g.attach(chooser, 2, 1, 1, 1)

        folder = Gtk.FileChooserButton(title="Choose a folder of wallpapers", action=Gtk.FileChooserAction.SELECT_FOLDER)
        if os.path.isdir(self.s["wallpaper_dir"]):
            folder.set_filename(self.s["wallpaper_dir"])
        elif pictures:
            folder.set_current_folder(pictures)

        def folder_picked(w):
            self.s["wallpaper_dir"] = w.get_filename() or ""
            rotate.set_active(True)

        folder.connect("file-set", folder_picked)
        self.row(g, 2, "", rotate)
        g.attach(folder, 2, 2, 1, 1)
        minutes = Gtk.SpinButton.new_with_range(0, 1440, 1)
        minutes.set_value(self.s["wallpaper_minutes"])
        minutes.connect("value-changed", lambda w: self.s.__setitem__("wallpaper_minutes", w.get_value_as_int()))
        every = Gtk.Box(spacing=8)
        every.pack_start(minutes, False, False, 0)
        every.pack_start(Gtk.Label(label="minutes between images (0 = only when I press the key)"), False, False, 0)
        self.row(g, 3, "    Change every", every)
        self.note(page, "Rotation uses the .png and .jpg files in the folder, in name order. "
                        "Super+Shift+W shows the next one at any time.")

        self.thumb = Gtk.Image()
        page.pack_start(self.thumb, True, True, 0)

        def picked(w):
            self.s["wallpaper_image"] = w.get_filename() or ""
            image.set_active(True)
            self.show_thumb()

        chooser.connect("file-set", picked)
        self.show_thumb()

    def on_wall_colour(self, button, _param):
        self.s["wallpaper_color"] = to_hex(button.get_rgba())
        self.preview.queue_draw()

    def show_thumb(self):
        try:
            self.thumb.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(self.s["wallpaper_image"], 520, 300))
        except GLib.Error:
            self.thumb.clear()

    # ----- App icon -----
    def page_icon(self, page):
        self.note(page, "The icon lazy-kali-ricer has in the app menu (Super+Space) and on its window. "
                        "The sock mascot is the default; pick an SVG or PNG of your own to use instead. "
                        "Press Apply to install it.")
        g = self.grid(page)
        chooser = Gtk.FileChooserButton(title="Choose an icon", hexpand=True)
        images = Gtk.FileFilter()
        images.set_name("SVG or PNG")
        for pattern in ("*.svg", "*.SVG", "*.png", "*.PNG"):
            images.add_pattern(pattern)
        chooser.add_filter(images)
        if self.s["menu_icon"] and os.path.isfile(self.s["menu_icon"]):
            chooser.set_filename(self.s["menu_icon"])
        else:
            pictures = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES)
            if pictures:
                chooser.set_current_folder(pictures)
        default = Gtk.Button(label="Use default")
        self.row(g, 0, "Icon file", chooser)
        g.attach(default, 2, 0, 1, 1)
        self.icon_name = Gtk.Label(xalign=0, wrap=True, selectable=True)
        self.icon_name.get_style_context().add_class("dim-label")
        page.pack_start(self.icon_name, False, False, 0)
        self.icon_preview = Gtk.Image()
        page.pack_start(self.icon_preview, False, False, 12)

        def picked(w):
            self.s["menu_icon"] = w.get_filename() or ""
            self.show_icon()

        def reset(_b):
            self.s["menu_icon"] = ""
            chooser.unselect_all()
            self.show_icon()

        chooser.connect("file-set", picked)
        default.connect("clicked", reset)
        self.show_icon()

    def show_icon(self):
        path = core.icon_file(self.s)
        is_default = path == core.DEFAULT_ICON
        self.icon_name.set_text("Default: the sock mascot" if is_default else path.replace(core.HOME, "~"))
        if self.s["menu_icon"] and is_default:
            self.icon_name.set_text("Not an .svg or .png file, or it is gone: the default will be used.")
        try:
            self.icon_preview.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(path, 160, 160))
        except GLib.Error:
            self.icon_preview.set_from_icon_name("image-missing", Gtk.IconSize.DIALOG)

    # ----- Bar -----
    def page_bar(self, page):
        self.note(page, "Choose which items appear on the right side of the top bar. "
                        "Workspaces, the window title and the clock are always shown.")
        enabled = self.s.setdefault("bar_items", {})
        for name, text in core.BAR_ITEMS:
            box = Gtk.CheckButton(label=text, active=enabled.get(name, True))
            box.connect("toggled", lambda w, n=name: enabled.__setitem__(n, w.get_active()))
            page.pack_start(box, False, False, 0)

    # ----- Terminal -----
    def page_terminal(self, outer):
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        scroll.add(page)
        outer.pack_start(scroll, True, True, 0)
        self.default_row(page, "terminal")
        self.head(page, "Banner")
        self.note(page, "A banner each time a terminal opens: art on the left, facts about this system on the right. "
                        "Works in bash and zsh, in any terminal with 24-bit colour. Apply adds three lines to the end "
                        "of ~/.zshrc and ~/.bashrc; turning everything here off and applying removes them. "
                        "Try it any time with:  lazy-kali-ricer banner")
        self.check(page, "Show the banner when a terminal opens", "term_banner")

        g = self.grid(page)
        self.term_art = Gtk.ComboBoxText(hexpand=True)
        self.term_art.connect("changed", self.on_term_art)
        add = Gtk.Button(label="Add from a file…")
        add.connect("clicked", self.on_art_file)
        paste = Gtk.Button(label="Paste art…")
        paste.connect("clicked", self.on_art_paste)
        self.art_delete = Gtk.Button(label="Delete")
        self.art_delete.connect("clicked", self.on_art_delete)
        box = Gtk.Box(spacing=8)
        for widget in (self.term_art, add, paste, self.art_delete):
            box.pack_start(widget, widget is self.term_art, True, 0)
        self.row(g, 0, "Art", box)

        chooser = Gtk.FileChooserButton(title="Choose a picture for the banner", hexpand=True)
        images = Gtk.FileFilter()
        images.set_name("Images")
        images.add_pixbuf_formats()
        chooser.add_filter(images)
        pictures = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES)
        if os.path.isfile(self.s["term_picture"]):
            chooser.set_filename(self.s["term_picture"])
        elif pictures:
            chooser.set_current_folder(pictures)

        def picked(w):
            self.s["term_picture"] = w.get_filename() or ""
            self.term_art.set_active_id(term.PICTURE)
            self.show_banner()

        chooser.connect("file-set", picked)
        wide = Gtk.SpinButton.new_with_range(8, 80, 2)
        wide.set_value(self.s["term_picture_width"])
        wide.connect("value-changed", lambda w: (self.s.__setitem__("term_picture_width", w.get_value_as_int()), self.show_banner()))
        box = Gtk.Box(spacing=8)
        box.pack_start(chooser, True, True, 0)
        box.pack_start(wide, False, False, 0)
        box.pack_start(Gtk.Label(label="characters wide"), False, False, 0)
        self.row(g, 1, "Picture", box)

        own = Gtk.CheckButton(label="Same as the theme", active=bool(self.s["term_theme_colours"]))
        buttons = []
        box = Gtk.Box(spacing=8)
        box.pack_start(own, False, False, 0)
        for key in ("term_primary", "term_accent"):
            button = Gtk.ColorButton(use_alpha=False, rgba=to_rgba(self.s[key]), sensitive=not self.s["term_theme_colours"])
            button.connect("color-set", lambda w, key=key: (self.s.__setitem__(key, to_hex(w.get_rgba())), self.show_banner()))
            buttons.append(button)
            box.pack_start(button, False, False, 0)

        def same(w):
            self.s["term_theme_colours"] = w.get_active()
            for button in buttons:
                button.set_sensitive(not w.get_active())
            self.show_banner()

        own.connect("toggled", same)
        self.row(g, 2, "Colours", box)

        self.head(page, "Facts to show")
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=4, column_spacing=10)
        for key, (_label, name) in fetch.FACTS.items():
            tick = Gtk.CheckButton(label=name, active=key in self.s["term_facts"])

            def ticked(w, key=key):
                chosen = set(self.s["term_facts"]) - {key} | ({key} if w.get_active() else set())
                self.s["term_facts"] = [k for k in fetch.FACTS if k in chosen]
                self.show_banner()

            tick.connect("toggled", ticked)
            flow.add(tick)
        page.pack_start(flow, False, False, 0)

        self.head(page, "Terminal colours")
        self.note(page, "Background and opacity go to your default terminal (Apps tab), whichever it is.")
        box = Gtk.Box(spacing=8)
        paper = Gtk.ColorButton(use_alpha=False, rgba=to_rgba(self.s["term_background"]))
        paper.connect("color-set", lambda w: (self.s.__setitem__("term_background", to_hex(w.get_rgba())), self.show_banner()))
        recolour = Gtk.CheckButton(label="Text in the primary colour, cursor in the accent colour",
                                   active=bool(self.s["term_colours"]))
        recolour.connect("toggled", lambda w: (self.s.__setitem__("term_colours", w.get_active()), self.show_banner()))
        box.pack_start(Gtk.Label(label="Background"), False, False, 0)
        box.pack_start(paper, False, False, 0)
        box.pack_start(Gtk.Label(label="Opacity"), False, False, 0)
        see = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 30, 100, 5)
        see.set_value(round(float(self.s["term_opacity"]) * 100))
        see.set_size_request(160, -1)
        see.set_value_pos(Gtk.PositionType.RIGHT)
        see.set_tooltip_text("100 is solid. Lower lets the wallpaper show through: in QTerminal only the "
                             "background, in other terminals the whole window.")
        see.connect("value-changed", lambda w: self.s.__setitem__("term_opacity", round(w.get_value()) / 100))
        box.pack_start(see, False, False, 0)
        box.pack_start(recolour, False, False, 0)
        page.pack_start(box, False, False, 0)

        box = Gtk.Box(spacing=8)
        own = "Terminal's own font"
        face = Gtk.ComboBoxText()
        face.append(own, own)
        fonts = term.mono_fonts()
        if self.s["term_font"] and self.s["term_font"] not in fonts:
            fonts.insert(0, self.s["term_font"])
        for name in fonts:
            face.append(name, name)
        face.set_active_id(self.s["term_font"] or own)
        face.connect("changed", lambda w: self.s.__setitem__("term_font", "" if w.get_active_id() == own else w.get_active_id()))
        size = Gtk.SpinButton.new_with_range(6, 32, 1)
        size.set_value(int(self.s["term_font_size"]))
        size.connect("value-changed", lambda w: self.s.__setitem__("term_font_size", int(w.get_value())))
        box.pack_start(Gtk.Label(label="Font"), False, False, 0)
        box.pack_start(face, False, False, 0)
        box.pack_start(Gtk.Label(label="Size"), False, False, 0)
        box.pack_start(size, False, False, 0)
        hint = Gtk.Label(label="QTerminal, Xfce Terminal and Kitty. Other terminals keep the font set in their own settings.",
                         xalign=0, wrap=True)
        hint.get_style_context().add_class("dim-label")
        box.pack_start(hint, False, False, 0)
        page.pack_start(box, False, False, 0)

        self.head(page, "Preview")
        self.banner_css = Gtk.CssProvider()
        self.banner_view = Gtk.Label(xalign=0, yalign=0, selectable=False, margin=12)
        frame = Gtk.EventBox()
        for widget in (frame, self.banner_view):
            widget.get_style_context().add_provider(self.banner_css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        frame.add(self.banner_view)
        sideways = Gtk.ScrolledWindow(vscrollbar_policy=Gtk.PolicyType.NEVER)
        sideways.add(frame)
        page.pack_start(sideways, False, False, 0)
        self.banner_note = Gtk.Label(xalign=0, wrap=True)
        page.pack_start(self.banner_note, False, False, 0)
        self.list_art()

    def list_art(self):
        """Refill the art list: built-in, yours, a picture, none. Selects the current one."""
        self.loading = True
        self.term_art.remove_all()
        for art_id, name in term.arts() + [(term.PICTURE, "A picture"), (term.NO_ART, "No art, facts only")]:
            self.term_art.append(art_id, name)
        self.loading = False
        if not self.term_art.set_active_id(self.s["term_art"]):
            self.term_art.set_active(0)  # the art was deleted: fall back to the first

    def on_term_art(self, combo):
        if self.loading or combo.get_active_id() is None:
            return
        self.s["term_art"] = combo.get_active_id()
        self.art_delete.set_sensitive(self.s["term_art"].startswith(term.OWN_PREFIX))
        self.show_banner()

    def show_banner(self):
        if not hasattr(self, "banner_view"):  # the Theme tab is built first and calls this too
            return
        markup, problem = term.preview(self.s)
        ink, paper = (term.colours(self.s)[0] if self.s["term_colours"] else "#d0d0d0"), self.s["term_background"]
        self.banner_css.load_from_data(("* { background-color: %s; color: %s; font-family: monospace; }" % (paper, ink)).encode())
        self.banner_view.set_markup(markup)
        self.banner_note.set_text(problem)

    def art_added(self, result):
        art_id, problem = result
        if art_id:
            self.s["term_art"] = art_id
            self.list_art()
        self.status.set_text(problem or "Art added. It is kept in %s" % term.OWN_ART.replace(core.HOME, "~"))
        return bool(art_id)

    def on_art_file(self, _button):
        ask = Gtk.FileChooserNative.new("Choose a text file with ASCII art", self, Gtk.FileChooserAction.OPEN, "Add", "Cancel")
        if ask.run() == Gtk.ResponseType.ACCEPT:
            self.art_added(term.add_art_file(ask.get_filename()))
        ask.destroy()

    def on_art_paste(self, _button):
        ask = Gtk.Dialog(title="Paste art", transient_for=self, modal=True)
        ask.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Add", Gtk.ResponseType.OK)
        ask.set_default_size(620, 460)
        box = ask.get_content_area()
        box.set_spacing(8)
        box.set_border_width(14)
        name = Gtk.Entry(placeholder_text="Name for this art")
        text = Gtk.TextView(monospace=True)
        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.add(text)
        hint = Gtk.Label(xalign=0, wrap=True, label="Plain text is drawn in the primary colour. Put ${c1} in front of "
                         "what should be primary and ${c2} in front of what should be accent, as neofetch art does.")
        hint.get_style_context().add_class("dim-label")
        for widget in (name, scroll, hint):
            box.pack_start(widget, widget is scroll, True, 0)
        ask.show_all()
        while ask.run() == Gtk.ResponseType.OK:
            buf = text.get_buffer()
            if self.art_added(term.add_art(name.get_text(), buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False))):
                break
            hint.set_text(self.status.get_text())
        ask.destroy()

    def on_art_delete(self, _button):
        art_id = self.s["term_art"]
        if art_id.startswith(term.OWN_PREFIX) and self.confirm("Delete the art \"%s\"?" % art_id[len(term.OWN_PREFIX):]):
            term.delete_art(art_id)
            self.s["term_art"] = "pentagram"
            self.list_art()

    # ----- Clipboard -----
    def page_clipboard(self, page):
        self.note(page, "Clipboard history (Super+V) is kept on this computer only, in ~/.cache/cliphist. "
                        "Nothing is sent anywhere. Everything you copy is kept, passwords too, unless you tick the options below.")
        self.check(page, "Keep a clipboard history", "clip_enabled")
        self.check(page, "Never store copies from password managers (entries marked sensitive)", "clip_skip_sensitive")
        self.check(page, "Wipe the history every time I log in", "clip_wipe_login")
        self.check(page, "Also keep images and screenshots", "clip_images")
        g = self.grid(page)
        most = Gtk.SpinButton.new_with_range(10, 2000, 10)
        most.set_value(self.s["clip_max"])
        most.connect("value-changed", lambda w: self.s.__setitem__("clip_max", w.get_value_as_int()))
        self.row(g, 0, "Entries to keep", most)
        wipe = Gtk.Button(label="Wipe history now", halign=Gtk.Align.START)
        wipe.connect("clicked", lambda *_: (core.wipe_clipboard(), self.status.set_text("Clipboard history wiped.")))
        page.pack_start(wipe, False, False, 0)

    # ----- Debug -----
    def page_debug(self, page):
        self.head(page, "Update")
        self.note(page, "Every version is listed here, newest first. Update gets the newest one from GitHub; pick an "
                        "older line to roll back to it, or a newer one to come forward again. Either way your configs "
                        "are written again with your saved settings and this window reopens. Same as:\n"
                        "    lazy-kali-ricer versions | update | revert | revert v12")
        self.version_label = Gtk.Label(xalign=0, wrap=True, selectable=True)
        page.pack_start(self.version_label, False, False, 0)
        # state shown, "v12", date, what changed, commit id, weight of the line
        self.version_rows = Gtk.ListStore(str, str, str, str, str, int)
        self.version_list = Gtk.TreeView(model=self.version_rows, headers_visible=True, enable_search=False)
        for i, title in enumerate(("", "Version", "Date", "What changed")):
            cell = Gtk.CellRendererText(ellipsize=3 if i == 3 else 0)  # 3: cut long lines at the end
            column = Gtk.TreeViewColumn(title, cell, text=i, weight=5)
            column.set_expand(i == 3)
            self.version_list.append_column(column)
        self.version_list.get_selection().connect("changed", lambda *_: self.fill_version_buttons())
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, shadow_type=Gtk.ShadowType.IN, min_content_height=110)
        scroll.add(self.version_list)
        page.pack_start(scroll, True, True, 0)
        row = Gtk.Box(spacing=8)
        self.update_buttons = {}
        for key, label in (("check", "Check for updates"), ("update", "Update to the newest"),
                           ("revert", "Go back to the previous version"), ("switch", "Switch to the picked version")):
            button = Gtk.Button(label=label)
            button.connect("clicked", self.on_update, key)
            self.update_buttons[key] = button
            row.pack_start(button, False, False, 0)
        self.update_buttons["update"].get_style_context().add_class("suggested-action")
        page.pack_start(row, False, False, 0)
        self.fill_version()
        self.head(page, "Debug")
        self.note(page, "Something broken? Turn logging on, reproduce the problem, then save a report and "
                        "share that file. Home path, user name and host name are replaced in it. Same as:\n"
                        "    lazy-kali-ricer debug on | off | report")
        box = Gtk.Box(spacing=10)
        box.pack_start(Gtk.Label(label="Debug logging", xalign=0), False, False, 0)
        switch = Gtk.Switch(active=bool(self.s["debug"]))
        switch.connect("notify::active", lambda w, _p: self.s.update(debug=core.set_debug(w.get_active())["debug"]))
        box.pack_start(switch, False, False, 0)
        page.pack_start(box, False, False, 0)
        report = Gtk.Button(label="Save debug report", halign=Gtk.Align.START)
        report.connect("clicked", lambda *_: self.status.set_text("Report saved: " + core.debug_report()))
        page.pack_start(report, False, False, 0)

    def fill_version(self):
        """List the versions and say which one is installed. Does not ask GitHub: "Check for updates" does."""
        now, found = core.version(), core.versions()
        newer = sum(v["state"] == "newer" for v in found)
        earlier = next((v for v in found if v["previous"]), None)
        self.version_label.set_markup("<b>Installed:</b>  %s%s%s" % (
            GLib.markup_escape_text(now or "unknown (not installed with git clone)"),
            "\n<b>Newer on GitHub:</b>  %d version%s — press Update" % (newer, "s" * (newer > 1)) if newer else "",
            "\n<b>Before the last update:</b>  v%d  %s" % (earlier["number"], GLib.markup_escape_text(earlier["what"])) if earlier else ""))
        marks = {"current": "●  installed", "newer": "↑  newer", "own": "not on GitHub yet", "older": ""}
        self.version_rows.clear()
        for v in found:
            mark = marks[v["state"]] or ("↩  before last update" if v["previous"] else "")
            self.version_rows.append([mark, "v%d" % v["number"], v["date"], v["what"], v["id"], 700 if v["state"] == "current" else 400])
        self.versions = {v["id"]: v for v in found}
        self.fill_version_buttons()

    def picked_version(self):
        rows, at = self.version_list.get_selection().get_selected()
        return self.versions.get(rows[at][4]) if at else None

    def fill_version_buttons(self):
        now, picked = bool(core.version()), self.picked_version()
        for key in ("check", "update"):
            self.update_buttons[key].set_sensitive(now)
        self.update_buttons["revert"].set_sensitive(bool(core.previous_versions()))
        usable = bool(picked) and picked["state"] in ("newer", "older")
        self.update_buttons["switch"].set_sensitive(usable)
        self.update_buttons["switch"].set_label(
            "Switch to the picked version" if not usable else
            ("Roll back to v%d" if picked["state"] == "older" else "Move forward to v%d") % picked["number"])

    def on_update(self, button, key):
        if key == "check":
            def checked(result):
                count, news = result
                self.status.set_text(news if count < 0 else "You have the newest version." if count == 0 else
                                     "%d newer version%s:\n%s" % (count, "s" * (count > 1), news))
                self.fill_version()
                return self.status.get_text(), count < 0

            def check(say):
                say("Asking GitHub …")
                return core.update_check()

            self.job(button, "Checking for updates", check, checked)
            return
        picked = self.picked_version()
        if key == "switch":
            if not picked:
                return
            if picked["state"] == "older" and not self.confirm(
                    "Roll back to v%d?\n\n%s  %s\n\nYour configs are written again by that version, with the settings "
                    "you have now. Update, or picking a newer line here, brings you forward again."
                    % (picked["number"], picked["date"], picked["what"])):
                return
        action = {"update": core.update, "revert": core.revert,
                  "switch": lambda say: core.switch_to(picked["id"], say)}[key]
        title = {"update": "Updating", "revert": "Going back to the previous version",
                 "switch": "Switching to v%d" % picked["number"] if picked else ""}[key]

        def work(say):
            changed, message = action(say)
            if changed:
                say("Writing your configs again with that version …", 0.7)
                message += "\n" + core.reapply()
            return changed, message

        def done(result):
            changed, message = result
            self.status.set_text(message)
            self.fill_version()
            if changed:  # the files on disk are another version now: start again with them
                GLib.timeout_add(2500, lambda: os.execv(sys.executable, [sys.executable, os.path.join(core.REPO, "lazy-kali-ricer")]))
                return message + "\n\nThis window reopens in a moment with that version.", False
            return message, not message.startswith("Already")

        self.job(button, title, work, done)

    # ----- Uninstall -----
    def page_uninstall(self, page):
        self.note(page, "Everything lazy-kali-ricer changed on this system. Untick a line to keep it. "
                        "Nothing is removed until you press the button. Packages and clipboard history "
                        "start unticked because other programs, or you, may still want them.")
        self.undo_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.add(self.undo_list)
        page.pack_start(scroll, True, True, 0)
        button = Gtk.Button(label="Uninstall ticked items", halign=Gtk.Align.START)
        button.get_style_context().add_class("destructive-action")
        button.connect("clicked", self.on_uninstall)
        page.pack_start(button, False, False, 0)
        self.list_uninstall()

    def list_uninstall(self):
        for child in self.undo_list.get_children():
            self.undo_list.remove(child)
        self.undo = []  # (checkbox, item)
        for item in core.uninstall_items():
            box = Gtk.CheckButton(label=item["label"], active=item["on"])
            self.undo.append((box, item))
            self.undo_list.pack_start(box, False, False, 0)
        if not self.undo:
            self.undo_list.pack_start(Gtk.Label(label="Nothing installed yet.", xalign=0), False, False, 0)
        self.undo_list.show_all()

    def on_uninstall(self, _button):
        chosen = [item for box, item in self.undo if box.get_active()]
        if not chosen:
            return
        ask = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.WARNING,
                                buttons=Gtk.ButtonsType.OK_CANCEL, text="Carry out these %d steps?" % len(chosen))
        ask.format_secondary_text("\n".join(item["label"] for item in chosen))
        go = ask.run() == Gtk.ResponseType.OK
        ask.destroy()
        if go:
            try:
                self.status.set_text("\n".join(core.uninstall(chosen)[-4:]))
            except OSError as e:
                self.status.set_text("Failed: %s" % e)
            self.list_uninstall()

    # ----- Apply -----
    def on_apply(self, _button):
        try:
            self.status.set_text("\n".join(core.apply(self.s)))
        except OSError as e:
            self.status.set_text("Failed: %s" % e)


def main():
    core.DIALOGS = True
    win = Ricer()
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()
