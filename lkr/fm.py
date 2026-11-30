"""The File manager tab: colours for the graphical file manager, and text (terminal) file managers.

Colours: a stylesheet scoped to the file manager's own windows (Thunar's are `window.thunar`, Nemo's
`.nemo-window`), imported from ~/.config/gtk-3.0/gtk.css, so other GTK apps keep their look.
Text file managers run inside the default terminal: settings.lua gets "<terminal> -e ranger" for the
file manager key, since the program alone would have no window to show in.
"""
import json
import os
import re
import shutil
import subprocess
import time

from . import core

GTK_CSS = os.path.join(core.CFG, "gtk-3.0", "gtk.css")
OURS = os.path.join(core.CFG, "gtk-3.0", "lazy-kali-ricer-files.css")
BEGIN, END = "/* >>> lazy-kali-ricer file manager >>> */", "/* <<< lazy-kali-ricer file manager <<< */"
SCOPES = ("window.thunar", ".nemo-window")  # the file managers whose windows the colours reach
TEXT = [("Ranger", "ranger"), ("Midnight Commander", "mc"), ("nnn", "nnn"), ("lf", "lf"), ("vifm", "vifm"),
        ("broot", "broot")]
TEXT_CMDS = {cmd for _name, cmd in TEXT}
NO_E = {"kitty", "foot"}  # terminals that take the command without -e


def defaults():
    return dict(fm_colours=False, fm_background="#0d1110", fm_sidebar="#080b0a", fm_text="#e6ede8",
                fm_selection=core.THEMES[core.DEFAULT_THEME]["primary"])


def _ink_on(hex_colour):
    """Black or white, whichever reads better on that colour."""
    r, g, b = core._rgb(hex_colour)
    return "#000000" if 0.299 * r + 0.587 * g + 0.114 * b > 150 else "#ffffff"


def css(s):
    """The stylesheet: background and text everywhere in the window, a darker sidebar, the
    selection in the chosen colour (text on it black or white, whichever reads)."""
    def rule(parts, body):
        return ",\n".join("%s %s" % (scope, p) if p else scope for scope in SCOPES for p in parts) + " {\n%s\n}\n" % body
    base = "    background-color: %s;\n    color: %s;" % (s["fm_background"], s["fm_text"])
    side = "    background-color: %s;\n    color: %s;" % (s["fm_sidebar"], s["fm_text"])
    pick = "    background-color: %s;\n    color: %s;" % (s["fm_selection"], _ink_on(s["fm_selection"]))
    return "\n".join([
        "/* Written by lazy-kali-ricer (File manager tab). Change it there. */",
        rule(["", ".view", "treeview", "iconview", "viewport", "scrolledwindow", "statusbar", "toolbar",
              "menubar", "headerbar", "notebook", "notebook header", "notebook tab", "entry"], base),
        rule([".sidebar", ".sidebar .view", "placessidebar", "placessidebar .view", "placessidebar row"], side),
        rule([".view:selected", "treeview:selected", "iconview:selected", "row:selected", ".view text:selected",
              "*:selected"], pick),
    ])


def _hook(on):
    """Put our @import at the top of gtk.css (imports must come first), or take it out."""
    try:
        with open(GTK_CSS) as f:
            text = f.read()
    except OSError:
        text = ""
    text = re.sub(r"%s.*?%s\n?" % (re.escape(BEGIN), re.escape(END)), "", text, flags=re.S)
    if on:
        text = '%s\n@import url("%s");\n%s\n%s' % (BEGIN, os.path.basename(OURS), END, text)
    if text.strip():
        os.makedirs(os.path.dirname(GTK_CSS), exist_ok=True)
        with open(GTK_CSS, "w") as f:
            f.write(text)
    elif os.path.exists(GTK_CSS):
        os.remove(GTK_CSS)  # only our lines were in it


def hooked():
    try:
        with open(GTK_CSS) as f:
            return BEGIN in f.read()
    except OSError:
        return False


def apply(s):
    """Write or remove the colours. Returns log lines."""
    if not s["fm_colours"]:
        if not (hooked() or os.path.exists(OURS)):
            return []
        remove()
        return ["File manager: colours removed (the GTK theme's own are back)."]
    os.makedirs(os.path.dirname(OURS), exist_ok=True)
    with open(OURS, "w") as f:
        f.write(css(s))
    _hook(True)
    program = _program((s.get("apps") or {}).get("files", ""))
    if program and windows(program):
        return ["File manager: colours written. %s is open and shows them after a restart: press Restart "
                "file manager in the File manager tab." % program]
    return ["File manager: colours written. The file manager shows them the next time it opens."]


def remove():
    _hook(False)
    if os.path.exists(OURS):
        os.remove(OURS)


# How each graphical file manager quits all its windows at once (the rest are stopped by name), and
# words in the title of its copy/move progress window.
QUIT = {"thunar": ["thunar", "-q"], "nemo": ["nemo", "-q"], "nautilus": ["nautilus", "-q"]}
BUSY = ("File Operation", "Progress", "Copying", "Moving", "Transfer")


def _program(cmd):
    parts = cmd.split()
    return os.path.basename(parts[0]) if parts else ""


def windows(program):
    """Titles of the open windows of that program (by its processes), from Hyprland."""
    pids = set(subprocess.run(["pgrep", "-x", program], capture_output=True, text=True).stdout.split())
    if not pids:
        return []
    try:
        clients = json.loads(subprocess.run(["hyprctl", "clients", "-j"], capture_output=True, text=True,
                                            timeout=10).stdout or "[]")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []
    return [c.get("title", "") for c in clients if str(c.get("pid")) in pids]


def restart_file_manager(s):
    """Quit the default file manager (Apps tab) and open a fresh window, so it reads the new colours:
    GTK reads them only when an app starts. Refuses while it copies or moves files. Returns (done, message)."""
    cmd = (s.get("apps") or {}).get("files", "")
    program = _program(cmd)
    if not program:
        return False, "No default file manager is set (Apps tab)."
    if is_text(cmd):
        return False, "%s runs in the terminal and starts fresh every time: nothing to restart." % program
    if any(word in title for title in windows(program) for word in BUSY):
        return False, "%s is copying or moving files. Restart it once that has finished." % program
    if program in QUIT:
        subprocess.run(QUIT[program], capture_output=True, timeout=15)
    else:
        subprocess.run(["pkill", "-x", program], capture_output=True)
    for _ in range(30):  # let the old one go, or the new window joins it
        if subprocess.run(["pgrep", "-x", program], capture_output=True).returncode != 0:
            break
        time.sleep(0.1)
    subprocess.Popen(cmd.split(), start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True, "%s restarted." % program


def is_text(cmd):
    """True for a text file manager command ("ranger", "mc -b", "/usr/bin/nnn -d")."""
    parts = cmd.split()
    return bool(parts) and os.path.basename(parts[0]) in TEXT_CMDS


def in_terminal(s, cmd):
    """The command that opens a text file manager in the default terminal; other commands as they are."""
    terminal = (s.get("apps") or {}).get("terminal", "").strip()
    if not is_text(cmd) or not terminal:
        return cmd
    name = os.path.basename(terminal.split()[0])
    return "%s %s" % (terminal, cmd) if name in NO_E else "%s -e %s" % (terminal, cmd)


def text_state():
    """[(name, command, installed, installable)] for the text file managers in this system's sources."""
    state = core.package_state([cmd for _n, cmd in TEXT])
    return [(name, cmd, state[cmd] == "installed" or bool(shutil.which(cmd)), state[cmd] == "available")
            for name, cmd in TEXT if state[cmd] != "missing" or shutil.which(cmd)]
