"""Audio over HDMI / DisplayPort: an audio output (PipeWire sink) for every monitor that has speakers.

A graphics card's HDMI audio is one ALSA card with a device per connector, but the card's PipeWire
profile plays to one connector at a time, so only one monitor shows up as an output. PipeWire's own
route list says which connectors have a monitor with audio ("available", with the monitor's name from
its EDID), and connector N of card C is the ALSA device hdmi:C,N. Every one the card's profile does not
already play to gets a sink of its own: in a PipeWire config file for its next start, and created live
now (object.linger keeps a node after pw-cli exits), so nothing restarts and no call or song drops.
Hyprland runs `lazy-kali-ricer hdmi-audio` at login, so monitors plugged in or swapped are picked up.
"""
import json
import os
import re
import shlex
import time

from . import core

CONF = os.path.join(core.CFG, "pipewire", "pipewire.conf.d", "50-lazy-kali-ricer-hdmi-audio.conf")
PREFIX = "lkr_hdmi_audio."  # node.name of every sink we make, so we find (and only touch) our own


def defaults():
    return dict(hdmi_audio=False)


def _dump():
    try:
        return json.loads(core._quiet("pw-dump") or "[]")
    except ValueError:
        return []


def _props(obj):
    return (obj.get("info") or {}).get("props") or {}


def _route_info(info):
    """A route's info is [count, key, value, key, value, ...]."""
    return dict(zip(info[1::2], info[2::2])) if isinstance(info, list) else {}


def scan(objs=None):
    """(monitors, ours). monitors: every monitor with audio, as dicts card, card_id, port, name, node,
    served (the card's profile already plays to it). ours: {node.name: id} of our sinks running now."""
    objs = _dump() if objs is None else objs
    playing, ours = set(), {}
    for o in objs:
        if o.get("type") != "PipeWire:Interface:Node":
            continue
        p = _props(o)
        name = p.get("node.name", "")
        if name.startswith(PREFIX):
            ours[name] = o["id"]
        elif p.get("media.class") == "Audio/Sink":
            m = re.match(r"hdmi:(\d+),(\d+)$", p.get("api.alsa.path", ""))
            if m:
                playing.add((m.group(1), int(m.group(2))))
    monitors = []
    for o in objs:
        p = _props(o)
        if o.get("type") != "PipeWire:Interface:Device" or p.get("device.api") != "alsa":
            continue
        card = str(p.get("api.alsa.card", p.get("alsa.card", "")))
        for route in ((o.get("info") or {}).get("params") or {}).get("EnumRoute") or []:
            m = re.match(r"hdmi-output-(\d+)$", route.get("name", ""))
            if not m or route.get("direction") != "Output" or route.get("available") != "yes":
                continue
            port = int(m.group(1))
            info = _route_info(route.get("info"))
            card_id = p.get("alsa.id") or card  # the card's name survives a reboot; its number may not
            monitors.append(dict(card=card, card_id=card_id, port=port,
                                 name=info.get("device.product.name") or route.get("description") or "HDMI %d" % port,
                                 node="%s%s.%d" % (PREFIX, re.sub(r"[^A-Za-z0-9_-]", "_", card_id), port),
                                 served=(card, port) in playing))
    return monitors, ours


def _args(mon, linger=False):
    """The adapter node's properties, as SPA-JSON (JSON strings are valid there)."""
    path = "hdmi:CARD=%s,DEV=%d" % (mon["card_id"], mon["port"]) if not mon["card_id"].isdigit() \
        else "hdmi:%s,%d" % (mon["card_id"], mon["port"])
    props = [("factory.name", "api.alsa.pcm.sink"), ("node.name", mon["node"]),
             ("node.description", "%s (HDMI audio)" % mon["name"]), ("media.class", "Audio/Sink"),
             ("api.alsa.path", path), ("audio.channels", 2), ("audio.position", "[ FL FR ]"),
             ("priority.session", 500), ("priority.driver", 500)]
    if linger:
        props.append(("object.linger", True))
    text = lambda v: v if isinstance(v, str) and v.startswith("[") else json.dumps(v)
    return "{ %s }" % " ".join("%s = %s" % (k, text(v)) for k, v in props)


def conf(wanted):
    objects = "\n".join("    { factory = adapter\n      args = %s }" % _args(m) for m in wanted)
    return ("# Written by lazy-kali-ricer (Displays tab: audio over HDMI / DisplayPort). Change it there,\n"
            "# or run `lazy-kali-ricer hdmi-audio` after plugging monitors in.\n"
            "context.objects = [\n%s\n]\n" % objects)


def _save_conf(text):
    managed = core._manifest()
    core._write(CONF, text, 0o644, managed, time.strftime("%Y%m%d-%H%M%S"))
    with open(core.MANIFEST, "w") as f:
        json.dump(managed, f, indent=2, sort_keys=True)


def _drop_conf():
    managed = core._manifest()
    backup = managed.pop(CONF, None)
    if os.path.lexists(CONF):
        os.remove(CONF)
    if backup and os.path.lexists(backup):
        os.rename(backup, CONF)
    with open(core.MANIFEST, "w") as f:
        json.dump(managed, f, indent=2, sort_keys=True)


def apply(s):
    """Bring the config file and the live sinks in line with the setting. Returns log lines."""
    objs = _dump()
    monitors, ours = scan(objs) if objs else ([], {})
    log = []
    if not s.get("hdmi_audio"):
        if core._manifest().get(CONF, False) is not False and os.path.lexists(CONF):
            _drop_conf()
            log.append("Audio over HDMI: extra monitor outputs turned off.")
        for node_id in ours.values():
            core._quiet("pw-cli", "destroy", str(node_id))
        return log
    if not objs:
        return ["Audio over HDMI: PipeWire is not running here; the monitor outputs are made at your next login."]
    wanted = [m for m in monitors if not m["served"]]
    _save_conf(conf(wanted))
    names = {m["node"] for m in wanted}
    for name, node_id in ours.items():  # monitors unplugged, or now played by the card's own profile
        if name not in names:
            core._quiet("pw-cli", "destroy", str(node_id))
    for m in wanted:
        if m["node"] not in ours:
            core._quiet("pw-cli", "create-node", "adapter", _args(m, linger=True))
    return [describe(monitors)]


def describe(monitors=None):
    if monitors is None:
        monitors = scan()[0]
    if not monitors:
        return "Audio over HDMI: no monitor with speakers found (or PipeWire is not running)."
    return "Audio over HDMI: " + ", ".join(
        "%s (%s)" % (m["name"], "the card's own output" if m["served"] else "own output") for m in monitors) + "."


def login_cmds(s):
    """Refresh at login, once PipeWire has listed the cards."""
    if not s.get("hdmi_audio"):
        return []
    return ["sleep 5; %s hdmi-audio" % shlex.quote(os.path.join(core.REPO, "lazy-kali-ricer"))]
