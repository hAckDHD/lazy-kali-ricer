# lazy-kali-ricer

*This is vibe-coded with fable 5.2. The goal was to see how well the tool worked and im happy*

Rice Hyprland on Kali from a GUI. Pick your apps, a theme, a wallpaper and clipboard
options, press **Apply**. No config files to edit.

- **Finds your programs.** Terminal, browser, file manager, music player: pick from what is installed.
- **Themes.** Six ready ones, or build your own: outline colour, thickness and animated effects. Save yours under a name.
- **Screen layout by drag and drop.** Arrange your monitors, with an Identify button.
- **Your own shortcuts.** Press a key combination, give it a command.
- **Get more apps.** Tick to install: terminals, browsers (Brave, Tor Browser), code editors (VS Code, VSCodium), notes, screenshot and recording tools, chat (Discord, Signal, Matrix, WhatsApp), music (Spotify, Amazon Music, YouTube Music) and more, each with its icon.
- **Your setup back in minutes.** Your tool list, your own scripts, browser extensions and bookmarks live in a kit folder. One Build button fills it from the system you are on; two buttons keep it in a private GitHub repository.
- **Two machines, one setup.** Sync shortcuts, zsh files, tools and browser extensions between your devices over Tailscale: pick a master, or merge both. Get files from chosen folders too, and decide for each one that differs.
- **Your wallpaper.** One image, a plain colour, or a folder that rotates on a timer or a key.
- **Adapts to the machine.** Laptop or desktop, AMD or Intel CPU, AMD, NVIDIA or Intel graphics.
- **Safe to try.** Existing configs are backed up before anything is written.
- **Shortcut list.** Super+K any time; a short reminder at login until you turn it off.

It sets up Hyprland (Lua config), Waybar, wofi, mako, hyprlock and, on laptops, hypridle.

![A desktop riced with hAckDHD's theme: transparent bar with green and purple pills](docs/screenshots/desktop.png)

*hAckDHD's own desktop: hAckDHD's theme with a personal wallpaper. Themes ship colours and style; the wallpaper is yours to pick.*

![Theme tab: pick a theme or build your own, with a live preview](docs/screenshots/theme.png)

<details>
<summary>More screenshots</summary>

**Apps:** pick from the programs found on your system.

![Apps tab](docs/screenshots/apps.png)

**Displays:** drag the screens to match your desk.

![Displays tab](docs/screenshots/displays.png)

**Shortcuts:** press a key combination, give it a command.

![Shortcuts tab](docs/screenshots/shortcuts.png)

**Get apps:** install common programs with a tick.

![Get apps tab](docs/screenshots/get-apps.png)

**Browsers & tools:** your kit: tool list, scripts, extensions, bookmarks, and GitHub.

![Browsers & tools tab](docs/screenshots/browsers-tools.png)

**Wallpaper:** a colour, an image, or a rotating folder.

![Wallpaper tab](docs/screenshots/wallpaper.png)

**Uninstall:** every change listed; untick what you want to keep.

![Uninstall tab](docs/screenshots/uninstall.png)

</details>

## Install

```bash
git clone https://github.com/hAckDHD/lazy-kali-ricer lazy-kali-ricer
cd lazy-kali-ricer
./install.sh
```

`install.sh` installs the packages with apt (git included), adds the `lazy-kali-ricer` command to
`~/.local/bin` and an app menu entry (Super+Space, type "ricer"), and opens the GUI. Nothing in `~/.config` changes until you press Apply.
Any config file that was already there is moved to `<name>.bak-<timestamp>` first.

At the login screen, pick **Hyprland (lazy-kali-ricer)** from the session menu (once; it is
remembered). `install.sh` adds that entry. It starts Hyprland only after the login screen has handed
the session over: LightDM starts the stock **Hyprland** entry a moment too early, and Hyprland
then runs with no keyboard or mouse.

The packages are listed in [`packages.txt`](packages.txt). Besides the desktop they cover screen
sharing (the Hyprland portal and PipeWire, for Discord, browsers and OBS) and fonts for every
script and emoji (Noto), so chat apps show text instead of empty boxes. Installed with an older
version? **Get apps → Install missing desktop packages** adds what your setup lacks.

**Names in Discord (or text on web pages) showing as boxes or missing?** **Get apps → Install
essential fonts** (or `lazy-kali-ricer fonts`) adds fonts for maths letters, symbols, rare and old
scripts, and Unifont as a last resort. Quit Discord fully, also from the tray, and open it again.

**Screen-share previews:** when an app asks to share the screen, the picker shows a live picture of
each screen and window (and a Region button) instead of Hyprland's list of names. It is
`~/.config/hypr/scripts/share-picker.py`, set in `~/.config/hypr/xdph.conf`; an older setup gets it
with the next Apply or update.

Needs a Hyprland build with Lua config support (Kali's `hyprland` package has it).

Whenever the GUI needs your password (installing apps, setting browser extensions) it asks in a
dialog, also when you started it from a terminal.

## The GUI

**Defaults.** The File manager, Browsers & tools and Terminal tabs each start with a **Default …**
picker. **Make default** sets the app for the ricer's keys and for the rest of the system: folders
and links other apps open (`xdg-mime`, `xdg-settings`), `xdg-terminals.list`, and the Debian
`x-www-browser` / `x-terminal-emulator` alternatives (those ask for your password).

| Tab | What you choose |
|-----|-----------------|
| **Apps** | Terminal, browser, file manager, music, calculator, task manager. The lists show what is installed on your system (Flatpaks included); "Rediscover installed programs" rescans after you install something. You can type a custom command or pick None. Also the screenshot tool (Flameshot or grim + slurp), keyboard layout, and whether a login reminder points to the shortcut list. |
| **Displays** | Drag your screens into place; they snap together. Pick a resolution per screen. Identify shows each screen's number on the screen itself. **Fix multi-monitor setup** finds every connected screen, gives each its sharpest mode at the highest refresh rate it can really show, lines them up in their current order and applies it; it works from Xfce too, before your first Hyprland login (or run `lazy-kali-ricer fix-monitors`). **Audio over HDMI / DisplayPort** gives every monitor with speakers its own audio output (normally the graphics card plays to only one of them), without restarting audio; it checks again at every login, and **Refresh now** picks up a monitor you just plugged in (or run `lazy-kali-ricer hdmi-audio`). |
| **Shortcuts** | Your own keyboard shortcuts: press the keys, type the command. They join the Super+K list. |
| **Get apps** | Common programs with their icons, grouped by job: terminals, browsers, file managers, code editors, notes, screenshots and recording, chat, everyday apps, reverse engineering, wordlists. Tick, install, and they appear in the Apps tab. Has a **Fix Ghidra issues** button for Ghidra's blank-window first run. See [What Get apps installs](#what-get-apps-installs). |
| **Browsers & tools** | Your kit: tool list, your own scripts, and extensions and bookmarks for Brave, Chromium, Chrome and Firefox. Build it from this system, keep it on GitHub, put it back after a reinstall. See [Your kit](#your-kit). Also sets up Burp Suite and FoxyProxy on a proxy port you pick: see [Burp Suite and FoxyProxy](#burp-suite-and-foxyproxy). |
| **Sync devices** | Bring two of your own devices in line over Tailscale: shortcuts, zsh files, tools, browser extensions. One is the master, or merge both. See [Sync devices](#sync-devices). |
| **Theme** | A ready theme, or Custom: primary, accent and unfocused outline colours, outline thickness, outline effect and speed, corner rounding, gaps, glow. A preview shows the result. Type a name and "Save as theme" to keep your look in the list. |
| **Wallpaper** | A solid colour, one image, or a folder of images that rotates. Also sets the lock screen. |
| **Bar** | Pick which items show on the right of the top bar: Bluetooth, network, volume, mic, CPU, RAM, CPU and GPU temperature, GPU VRAM, battery, tray and the minimized-window count. The GPU items hide themselves on machines with no queryable GPU. |
| **Terminal** | The banner a terminal shows when it opens: art (built-in, your own ASCII art, or a picture), which facts about the system, colours. Can also colour the terminal itself. See [Terminal banner](#terminal-banner). |
| **File manager** | **Default file manager**: pick one and **Make default**, so Super+F and every folder other apps open use it. Colours for Thunar (and Nemo): background, sidebar, text and selected files, or the theme's colours; other apps keep the GTK theme. The file manager reads them when it starts: **Restart file manager** (it waits while it copies or moves files). Also a text file manager (Ranger, Midnight Commander, nnn, lf, vifm, broot): **Install and use** makes Super+F open it in your default terminal; the Apps tab switches back. |
| **Clipboard** | Clipboard history on/off, how many entries, images or text only, and the privacy options below. |
| **Update & debug** | Every version in a list: which one is installed, which are newer, where you were before. Update, or pick a line to roll back to it. Logging switch and a button that saves a report. |
| **Uninstall** | Every change it made, one line each. Untick what you want to keep. |

### What Get apps installs

Everything comes from Kali's package sources, or from the app's own maker when Kali does not carry it.
In that case the maker's apt repository is added (Brave, VS Code, VSCodium, Sublime Text, Signal,
Element) or the maker's `.deb` is downloaded over HTTPS (Discord, Vesktop, WebCord).

| Group | Apps |
|-------|------|
| Browser | Firefox ESR, Chromium, Brave, Tor Browser |
| Music / media | VLC, mpv, Rhythmbox, Audacious, Strawberry, Spotify, Amazon Music, YouTube Music |
| Code editor | VS Code, VSCodium (the build without Microsoft's telemetry and branding) |
| Notes and text editors | Obsidian, Sublime Text, Joplin, CherryTree. Notion has no Linux app, so it is not listed; use it in the browser. |
| Screenshots and recording | Flameshot, grim, slurp, Swappy, Ksnip, OBS Studio, wf-recorder |
| Chat | Discord, Vesktop, WebCord, Signal, Element and Nheko (Matrix), WasIstLos (WhatsApp), Telegram |
| Everyday | LibreOffice, GIMP, Thunderbird, KeePassXC, qBittorrent, Remmina, btop, fastfetch, Timeshift, GParted |
| Reverse engineering | Ghidra, Cutter, Rizin, radare2, GEF, edb-debugger, JADX, apktool, binwalk, wxHexEditor, YARA, UPX, ltrace, strace |
| Wordlists | SecLists (in `/usr/share/seclists`) |

**Ghidra on Hyprland.** On first run Ghidra's licence dialog can come up as a blank white window you
can't click, so it hangs before its main window ever shows. The **Fix Ghidra issues** button (bottom
of the tab) records the agreement and silences the other start-up pop-ups so Ghidra opens straight to
its UI. It only edits Ghidra's own per-user preferences and is safe to run any time.

**Discord.** Three ways in, all of which load the real discord.com; none is a look-alike site or a relay:

- **Discord (official)**, from discord.com.
- **Vesktop**, by the Vencord developers: an open-source app with Vencord built in. Works better on Wayland, screen sharing included.
- **WebCord**: an open-source app that blocks Discord's tracking requests.

**Vencord on Discord** (bottom of the tab) adds Vencord to the official app with Vencord's own
installer. Discord downloads itself the first time it opens, so the order is: install Discord, press
**Open Discord**, let it update, close it, press **Add Vencord**. A Discord update can remove it; add
it again. Vencord, Vesktop and WebCord are not made by Discord, and Discord's terms do not allow
modified clients.

**Amazon Music and YouTube Music** have no Linux app. Ticking one adds a launcher that opens the real
site (music.amazon.com, music.youtube.com) in a window of its own, using Brave, Chromium or Chrome.
Nothing third-party is installed. Spotify is Spotify's own package from its apt repository.

**WhatsApp** has no Linux app of its own. WasIstLos is an open-source window around web.whatsapp.com,
packaged by Debian.

### Your kit

The kit is one folder, `~/lazy-kali-kit` unless you choose another, with three files and a folder you own:

| File | What it holds |
|------|---------------|
| `tools.txt` | What to install: `apt` packages, `pipx` tools, `git` repositories (cloned into `~/tools`) |
| `bookmarks.json` | Your browser bookmarks |
| `extensions.txt` | Extra browser extensions, by Chrome Web Store id |
| `tools/` | Your own scripts and folder layout: a copy of `~/tools` |

**Add sample files** in the Browsers & tools tab copies a template of each from
[`kit-sample/`](kit-sample) into the folder. Edit them; the comments in each explain the format.

**Build** fills the kit from the system you are on. Tick what you want, press Build:

- **Tools:** the packages you asked apt for by name (read from apt's log, about a year back),
  your pipx tools, and the git repositories in `~/tools`, added to `tools.txt`.
- **Scripts:** your own files and folders in `~/tools`, copied to the kit's `tools/` with the same
  layout (empty folders too). Left out: git checkouts (they are `git` lines in `tools.txt`),
  virtual environments and caches, and files over 5 MB.
- **Extensions:** the extensions you added to the ticked browsers, added to `extensions.txt`.
- **Bookmarks:** the bookmarks of the first ticked browser, written to `bookmarks.json`.

Tools and extensions are only added to, never removed; trim the files afterwards. Then
**Upload to GitHub**.

Putting it back, after a reinstall or on another machine:

- **Tools and scripts.** "Install tools and scripts from the kit" installs every `tools.txt` entry and
  puts the kit's `tools/` back in `~/tools`. What is already there is skipped; a file you already
  have in `~/tools` is never overwritten.
  **Search** looks a tool up by name in the package sources; tick results to add them to the file.
- **Extensions.** Bitwarden, Dark Reader, Wappalyzer, Sputnik, Read Aloud and whatever your
  `extensions.txt` lists; the ones in your kit come ticked. "Set extensions" hands the list to the
  browser, which installs them itself at its next start. You still sign in to each one. The
  browser shows "Managed by your organisation" while the list is in place. Firefox gets the
  Firefox version of each built-in one, FoxyProxy included, from addons.mozilla.org. Extensions of
  your own from `extensions.txt` are Chrome Web Store ids, which Firefox cannot use: those stay
  out of Firefox, and the status line names them.
- **Bookmarks.** "Import" replaces the bookmarks of the ticked browsers with a file: the kit's, the
  short sample form, or a `Bookmarks` file copied from any Chromium-family browser. Close the
  browser first. The previous bookmarks stay beside the new ones as `Bookmarks.bak-<time>`.
  Firefox works differently: it keeps its own bookmarks and gets the file's added beside them at
  its next start, open or not (asks for your password). Its bookmarks policy knows one level of
  folders, so a folder inside a folder arrives as one folder named `Outer / Inner`. A later import
  swaps out the ones from the import before; Uninstall takes them away again.

Brave, Chromium and Google Chrome are covered, first profile only, and Firefox. Tor Browser is not.

Firefox has a single policy file, `/etc/firefox/policies/policies.json`. It starts as a copy of
the policy file Kali ships, so Kali's home page and defaults stay as they are, and entries in it
that are not from lazy-kali-ricer are left alone. Build can read Firefox's bookmarks into the kit;
it does not read Firefox's own add-ons.

#### Burp Suite and FoxyProxy

Pick a **proxy port** (1024 to 65535; Burp's own default is 8080) and press **Set up Burp and
FoxyProxy**. It does four things:

- **Burp.** Writes `~/.config/lazy-kali-ricer/burp/burp-project.json` with one proxy listener on
  `127.0.0.1:<port>`, and a menu entry that starts Burp with it. Start Burp from the menu and it
  listens on your port; restart it if it was open. From a terminal, the plain `burpsuite` command
  still uses Burp's default: run `burpsuite --config-file=~/.config/lazy-kali-ricer/burp/burp-project.json`.
- **FoxyProxy in your browsers.** Adds FoxyProxy to the ticked browsers, Firefox included. The
  browser installs it at its next start. It joins the extension list above (what is already
  listed stays). Asks for your password.
- **Burp's certificate.** Burp reads HTTPS traffic by signing sites with its own certificate
  authority, so a browser has to trust it or every HTTPS site shows a warning. With **Trust Burp's
  certificate** ticked, the same browsers are told to trust it: Brave, Chromium and Chrome through
  a policy file of its own (`lazy-kali-ricer-burp.json`), Firefox through its policy file. The
  certificate is read from Burp's saved settings, or from Burp itself when it is running; only the
  certificate is taken, never its private key. Burp makes it the first time it starts, so on a
  fresh install start Burp once before Set up. A copy lands in
  `~/.config/lazy-kali-ricer/burp/burp-ca.pem` for anything else that should trust Burp
  (`curl --cacert`, for one). Whoever holds Burp's private key, which sits in your home folder,
  could pose as any site to these browsers: keep this to a testing machine, or untick the box.
- **The FoxyProxy settings file.** Writes `~/.config/lazy-kali-ricer/burp/foxyproxy-burp.json`: one
  proxy named Burp, `127.0.0.1:<port>`, switched off.

One step is yours, once per browser: **FoxyProxy > Options > Import**, choose that file (its path
is on your clipboard after Set up), then **Save**. Import replaces the proxies FoxyProxy already
holds. After that FoxyProxy's menu sends the browser through Burp and back off again.

Why an import and not a fully pre-set FoxyProxy: settings handed to FoxyProxy by policy are locked,
and that includes the on/off choice in its menu. A proxy you cannot switch off is no use for testing.

Changed the port? Press Set up again, restart Burp, and import the file again.

The certificate is trusted through policy, so it does not show up in the list of certificates
you imported yourself: look under `chrome://policy` or `about:policies`. Uninstall takes it out again.

#### Keep the kit in a private repository

Two buttons in the Browsers & tools tab do it:

- **Upload to GitHub** saves the kit folder to your GitHub account. The first time it asks:
  - **New repository:** give it a name; it is created for you, private.
  - **Existing repository:** type `owner/name` or paste its address. The folder's files go on
    top of what the repository already holds.

  After that, one press uploads whatever changed. If the repository is public you are warned
  first: your bookmarks are personal, and passwords or keys never belong in the kit.
- **Get from GitHub** brings the folder up to date. On a fresh install, where the folder does
  not exist yet, it asks which repository and downloads it.

Signing in happens in your browser: GitHub's sign-in page opens, and a small window shows a
one-time code to paste there (it is already on your clipboard). Nothing to set up by hand, and
nothing to type in a terminal; `git` comes with `install.sh`, and the GitHub command-line tool
`gh` is installed when first needed.

So after a reinstall: `./install.sh`, **Get from GitHub**, then Install tools and scripts, Set
extensions and Import.

### Sync devices

For when you have more than one machine. The Sync devices tab lines two of them up over
[Tailscale](https://tailscale.com): your own shortcuts, your zsh files (`.zshrc`, `.zshenv`,
`.zprofile`, `.zlogin`, `.zlogout`, `.zsh_aliases`, `.p10k.zsh`; never the history), your tools and
scripts, and your browser extensions. Screens, apps and the theme stay per device.

Both devices need lazy-kali-ricer and the same Tailscale account. On the device you want to reach,
press **Let my other devices reach this one** once. That switches on Tailscale SSH there: your own
devices on your tailnet can then open a shell on it, as your Tailscale access rules allow. The same
button switches it off again. A device that already accepts your SSH key works without it.

Pick the other device, tick what to sync, then:

- **Compare** only looks: what each device has and the other lacks.
- **Copy from it** makes the other device the master. Its shortcuts and zsh files replace the ones
  here. The old ones are kept: zsh files as `<name>.bak-<time>`, shortcuts in
  `~/.config/lazy-kali-ricer/shortcuts-before-sync.json`.
- **Copy to it** is the same the other way round: this device is the master.
- **Merge both** gives each device what only the other has. Nothing is replaced. Where both have the
  same shortcut keys with another command, each keeps its own. Where both have the same zsh file with
  other content, each keeps its own and gets the other one next to it as `<name>.from-<device>`.

Tools, scripts and extensions are only ever added, never removed. The device you sit at installs
them right away. The other one cannot ask for a password, so it lists them in its kit: install them
there from the Browsers & tools tab.

Devices with different architectures (say a laptop and an ARM board) sync fine. Each device installs
its own packages, so one that does not exist for it is named and skipped. Compiled programs in
`~/tools` are not copied to a device with another architecture; scripts are.

#### Files and folders

The same tab also gets your files from the other device. Press **Choose folders …**: it reads the
folders in your home folder over there and shows them as a tree to tick (add hidden ones such as
`.config/obsidian` by typing them). Tick file types if you only want some (Documents, Images, Video,
Audio, Code, Archives, or your own endings in *Other*); tick none for every file. Then **Get files
from it**:

- Files only on the other device are copied here, with their dates.
- Files both devices have with the same content are left alone.
- For each file both have with other content, a window lists the two copies (size, date, which is
  newer) and you pick **Keep yours**, **Take theirs** or **Keep both**, one by one or for all of them
  at once (also **Newer wins**). Take theirs keeps yours in
  `~/.local/share/lazy-kali-ricer/file-backups/<time>/`. Keep both puts theirs next to yours as
  `<name> (from <device>).<ext>`.

Files are written straight into place as they arrive, and each one is checked with SHA-256: the
other device works out the checksum while it reads the file, this one while it writes it, and a file
that does not match is not kept. The progress window shows the file count, how much is done, the
speed and the time left, and has a **Stop** button. Run it again after stopping and it carries on:
what already arrived is recognised. It checks there is enough free space first.

Nothing is deleted on either device, and the other device is only read. `.git`, `node_modules`,
`__pycache__`, `.cache` and virtualenv folders are skipped. Your folders and types are remembered.
Both devices need this version of lazy-kali-ricer.

### Themes

`hAckDHD's theme` (neon green + purple, chasing light), `Kali Dragon`, `Synthwave`,
`Blood Moon`, `RGB Rig`, `Ghost`. Themes are colours and style only; they ship no images.
Your saved themes live in `~/.config/lazy-kali-ricer/themes.json`.

### Outline effects

| Effect | What the focused window's outline does |
|--------|-----------------------------------------|
| Static | One colour |
| Gradient | Primary fades into accent |
| Spinning gradient | The same gradient, rotating |
| Chasing light | One band of light runs around the edge |
| Dual chase | A primary and an accent band chase each other |
| RGB rainbow | The full spectrum, rotating |

### Wallpaper rotation

Pick "Rotate images from a folder" and a folder of `.png` / `.jpg` files. They show in
name order and wrap around.

- **Timer:** set the minutes between images. 0 turns the timer off.
- **Key:** Super+Shift+W shows the next image at any time.

The lock screen then shows a blurred copy of whatever is on screen.

### Terminal banner

A neofetch-style banner each time a terminal opens: art on the left, facts about the system on the
right. It is the tool's own small script, so nothing extra is installed, and it reads `/proc` instead of
starting other programs (about 20 ms). Works in bash and zsh, in any terminal with 24-bit colour.

- **Built-in art**: Pentagram, Eye, Kali, Radiation, Skull, Target. They take the theme's primary and
  accent colours, or two colours of your own.
- **Your own ASCII art**: "Add from a file…" or "Paste art…". Plain text is drawn in the primary colour.
  Art written for neofetch works as it is: `${c1}` switches to the primary colour, `${c2}` to the accent.
  Art that carries its own ANSI colours keeps them. Every other escape sequence is removed, so art
  copied from the internet can only draw. Yours is kept in `~/.config/lazy-kali-ricer/art/`.
- **A picture**: any image, drawn with coloured half-block characters at the width you pick.
  Transparent parts stay empty. Small, simple pictures (logos, icons) work best.
- **Facts**: user@host, system, kernel, uptime, packages, shell, window manager (Hyprland), terminal, processor, memory, disk,
  local IP, VPN IP (tun/wg), colour blocks. Tick the ones you want.
- **Terminal background and opacity**: for your default terminal (Apps tab), whichever it is. Black
  and solid unless you change them. QTerminal (Kali's terminal) gets a `lazy-kali-ricer` colour
  scheme with your background, and its own transparency setting, so only the background turns
  see-through. Other terminals get the background when they open and the opacity as a Hyprland
  window rule, which fades the whole window.
- **Terminal colours** (optional): text in the primary colour and cursor in the accent colour, set
  when the terminal opens (QTerminal: in its scheme).
- **Terminal font**: any installed monospace font and a size, for QTerminal, Xfce Terminal and Kitty.
  "Terminal's own font" leaves it alone (and gives back the one it had).

Apply adds three lines to the end of `~/.zshrc` and `~/.bashrc`; nothing else in them changes.
Turn the banner and the terminal colours off and Apply to remove the lines. The preview in the tab
shows the result; `lazy-kali-ricer banner` prints it in the terminal you are in.

### Clipboard privacy

History stays on your computer, in `~/.cache/cliphist`. Nothing is sent anywhere.
By default everything you copy is kept, passwords included, up to 200 entries.

Optional, in the Clipboard tab:

- never store copies that a password manager marks as sensitive;
- wipe the history at every login;
- "Wipe history now" clears it at once.

## Hardware

Detected when Hyprland starts, so one install works if you move the disk or change the GPU.
The GUI shows what it found at the bottom of the window.

| Hardware | What happens |
|----------|--------------|
| **Laptop** (battery present) | Battery in the bar, brightness keys, touchpad tap, natural scroll, two-finger click for right-click, 3-finger swipe for workspaces, 4-finger swipe to cycle windows, hypridle: dim, lock, screen off, suspend. |
| **Desktop** | No idle manager, no battery item. Lock with Super+L. |
| **AMD CPU** | Bar temperature from `k10temp` / `zenpower`. |
| **Intel CPU** | Bar temperature from `coretemp`. Other CPUs fall back to the kernel thermal zones. |
| **AMD graphics** | Video acceleration through `radeonsi`. Nothing else needed. |
| **Intel graphics** | Works as is. |
| **NVIDIA, proprietary driver** | Sets the NVIDIA Wayland environment, software cursor and explicit sync. Install the driver yourself first. |
| **NVIDIA, nouveau driver** | Treated like AMD/Intel; no NVIDIA settings forced. |
| **NVIDIA + Intel/AMD** (hybrid laptop) | Desktop runs on the integrated GPU; nothing forced. |

## Command line

```
lazy-kali-ricer                 open the GUI
lazy-kali-ricer apply           write the configs from the saved settings
lazy-kali-ricer banner          show the terminal banner now
lazy-kali-ricer hdmi-audio      refresh the audio outputs for monitors with speakers (after plugging one in)
lazy-kali-ricer hdmi-audio on   give every monitor with speakers its own audio output; `off` goes back to one
lazy-kali-ricer burp            set up Burp Suite, FoxyProxy and Burp's certificate on the saved proxy port
lazy-kali-ricer burp 8081       the same, on that port; the port is remembered
lazy-kali-ricer update          get the newest version from GitHub and apply it
lazy-kali-ricer revert          go back to the version in use before the last update
lazy-kali-ricer revert v12      roll back (or forward) to that version
lazy-kali-ricer version         show the installed version
lazy-kali-ricer versions        list the versions: installed, newer, where to go back to
lazy-kali-ricer debug on        mirror the Hyprland log to ~/.cache/lazy-kali-ricer/hyprland.log
lazy-kali-ricer debug off       stop mirroring
lazy-kali-ricer debug report    save ~/.cache/lazy-kali-ricer/debug-report.txt
lazy-kali-ricer uninstall       list every change and ask about each one

lazy-kali-ricer sync devices           list your other devices on Tailscale
lazy-kali-ricer sync compare <device>  show what each device has and the other lacks
lazy-kali-ricer sync from <device>     that device is the master: make this one like it
lazy-kali-ricer sync to <device>       this device is the master: make that one like it
lazy-kali-ricer sync merge <device>    each device gains what only the other has
lazy-kali-ricer sync folders <device>  list the folders there you can get files from
lazy-kali-ricer sync files <device> [folder ...] [--types pdf,jpg]
                                       get files from there; asks about each file that differs
```

`<device>` is its Tailscale name, or `user@name` when your user name differs there.

## Updating

In the **Update & debug** tab, or from a terminal:

- **Update** (`lazy-kali-ricer update`) gets the newest version from GitHub, writes your configs
  again with your saved settings, and reopens the window.
- **Go back to the previous version** (`lazy-kali-ricer revert`) returns to the version you had
  before the last update. Press it again to go one update further back.
- **The version list** (`lazy-kali-ricer versions`) shows every version, newest first, numbered
  v1, v2, …: the installed one, newer ones on GitHub, and the one you had before the last update.
  Pick an older line and press **Roll back to v12** (`lazy-kali-ricer revert v12`); pick a newer
  one, or press Update, to come forward again.

Updates, installs and syncs open a small window with a progress bar and every step so far. It
stays open with the outcome until you close it.

All of them refuse to run if you changed the tool's own files by hand, so nothing of yours is overwritten.
If an update leaves the window unable to open, `lazy-kali-ricer revert` in a terminal still works.

## Uninstall

Open the **Uninstall** tab, or run `lazy-kali-ricer uninstall` in a terminal. You get a
list of everything it would undo, and you decide line by line:

- each config file it wrote: your original is restored from its backup, or the file is
  deleted if there was none;
- the `lazy-kali-ricer` command, saved settings, debug logs;
- clipboard history (unticked by default);
- each package `install.sh`, the Get apps tab or your `tools.txt` added (unticked by default; asks for your password);
- the extension list given to each browser (asks for your password);
- the Burp Suite menu entry that sets its proxy port; in Firefox's policy file the extensions,
  bookmarks and Burp's certificate (the file is deleted when nothing else is in it), and the
  certificate policy of the other browsers (asks for your password);
- the Amazon Music and YouTube Music launchers.

Not undone: imported bookmarks (rename `Bookmarks.bak-<time>` back yourself), scripts and
repositories put in `~/tools`, pipx tools, the kit folder and its GitHub repository, and the apt
repository entries added for Brave, VS Code, VSCodium, Sublime Text, Signal, Element, Spotify and the
GitHub tool. Vencord is removed
with its own button in Get apps.

Nothing is removed until you confirm. Packages that were already on your system before
`install.sh` ran are never offered.

## Something broke?

1. `lazy-kali-ricer debug on`
2. Reproduce the problem (log out and back in if Hyprland itself fails).
3. `lazy-kali-ricer debug report`
4. Attach the report to an issue, or paste it to an AI assistant.

The report holds versions, your settings, Hyprland config errors and the last 300 log
lines. Your home path, user name and host name are replaced. Read it before you share it.

Every Hyprland login also saves its log, input devices and session details to
`~/.cache/lazy-kali-ricer/last-login.txt` 20 seconds in, so they survive a power-off; the report
includes it. If no keyboard or mouse reached Hyprland by then, it logs you out to the login screen
instead of leaving you stuck.

## Keys

**Super+K** lists every keybinding. A notification at login reminds you; untick the box in the
Apps tab to stop it. The main ones:

| Keys | Action |
|------|--------|
| Super+Space | App launcher |
| Super+Enter | Terminal |
| Super+E / Super+F / Super+S | Browser / file manager / music |
| Super+V | Clipboard history, images shown as thumbnails |
| Print, Super+Shift+S | Screenshot a region to the clipboard |
| Alt+Tab | Window picker with app icons |
| Super+M | Minimize; the bar counts minimized windows, click the count to restore one |
| Super+O | Float / un-float the window |
| Super+T | Tighten / loosen gaps |
| Super+Shift+W | Next wallpaper (when rotation is on) |
| Super+W | Close window; quits the app if it would stay running in the background (tray) |
| Super+L | Lock |

## Where things live

| Path | What |
|------|------|
| `lkr/core.py` | Themes, app detection, config rendering, debug report |
| `lkr/gui.py` | The GTK window |
| `lkr/kit.py` | Browser extensions, bookmarks, tool list |
| `lkr/firefox.py` | Firefox's side of those: its policy file, add-on ids, reading its bookmarks |
| `lkr/hdmiaudio.py` | Audio over HDMI / DisplayPort: an audio output for every monitor with speakers |
| `~/.config/pipewire/pipewire.conf.d/50-lazy-kali-ricer-hdmi-audio.conf` | Those outputs, for PipeWire's next start |
| `lkr/burp.py` | Burp Suite proxy port, FoxyProxy and Burp's certificate in your browsers |
| `~/.config/lazy-kali-ricer/burp/` | `burp-project.json` for Burp, `foxyproxy-burp.json` to import in FoxyProxy, `burp-ca.pem` |
| `lkr/sync.py` | Sync between your devices over Tailscale |
| `lkr/files.py` | Files and folders from another device: compare, copy, keep yours / take theirs / keep both |
| `lkr/term.py`, `lkr/fetch.py` | Terminal banner: art and picture rendering; the script a new terminal runs |
| `art/` | Built-in banner art |
| `~/.config/lazy-kali-ricer/art/` | Your own banner art |
| `~/.config/lazy-kali-ricer/terminal/` | What a new terminal reads: `init.sh`, `fetch`, `banner.json` |
| `kit-sample/` | Templates for your kit folder |
| `~/lazy-kali-kit/` | Your kit: `tools.txt`, `bookmarks.json`, `extensions.txt`, `tools/` |
| `~/tools/` | Your scripts, and the repositories `tools.txt` clones |
| `config/` | Config files, copied to `~/.config` on Apply with the theme colours filled in |
| `~/.config/lazy-kali-ricer/settings.json` | Your choices |
| `~/.config/hypr/settings.lua` | The same choices, as read by `hyprland.lua` |
| `~/.config/hypr/local.lua` | Optional, yours. Loaded last; Apply and Uninstall never touch it. |

Monitors are placed automatically until you arrange them in the Displays tab, or press Fix multi-monitor setup there. For extra
keybinds, window rules or anything else the GUI does not cover, create
`~/.config/hypr/local.lua`; it is plain Hyprland Lua.

## Licence

MIT. See [LICENSE](LICENSE).
