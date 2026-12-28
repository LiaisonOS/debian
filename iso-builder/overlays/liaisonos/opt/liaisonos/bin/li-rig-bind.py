#!/usr/bin/env python3
# li-rig-bind.py — Phase A (multi-rig concurrency): resolve each BOUND rig's
# CAT serial device + audio card from its stored USB identity, so two rigs can
# expose /dev/cat-<rigid> + /dev/audio-<rigid> at once (today they collide
# on the single /dev/et-cat + /dev/et-audio).
#
#   li-rig-bind.py            -> REPORT only (read-only, SAFE with one rig)
#   li-rig-bind.py --apply    -> write per-rig udev rules (needs root; only
#                                after the report confirms correct resolution)
#
# Audio is the tricky part: a COMPOSITE rig (IC-7300) carries the codec under the
# same USB device as CAT; a DigiRig's codec is a SEPARATE chip (often no serial),
# a sibling on the rig's internal hub. We try both and SHOW what we found — you
# validate on the hardware before --apply touches udev. Field-safe: os/glob only.
import json, os, sys, glob, re

RADIOS_DIR = "/opt/liaisonos/conf/radios.d"
RULE = "/etc/udev/rules.d/85-li-rig-pool.rules"

def _read(p):
    try:
        with open(p) as f: return f.read().strip()
    except OSError:
        return ""

def pool_rigs():
    rigs = []
    for fn in sorted(glob.glob(os.path.join(RADIOS_DIR, "*.json"))):
        if os.path.basename(fn).startswith("active-radio"):
            continue
        try:
            r = json.load(open(fn))
        except Exception:
            continue
        if r.get("usb") and r.get("enabled", True) is not False:
            rigs.append(r)
    return rigs

def tty_for_usb(usb):
    byid = "/dev/serial/by-id"
    want_serial = (usb.get("serial") or "").strip()
    want_byid   = (usb.get("by_id") or "").strip()
    if os.path.isdir(byid):
        for n in sorted(os.listdir(byid)):
            node = os.path.realpath(os.path.join(byid, n))
            if want_byid and n == want_byid:
                return node
            if want_serial and want_serial in n:
                return node
    pp = (usb.get("port_path") or "").strip()
    if pp:
        cand = os.path.join("/dev/serial/by-path", pp)
        if os.path.exists(cand):
            return os.path.realpath(cand)
    return ""

def usb_device_of(tty):
    """Walk /sys up from the tty to the USB device node carrying idVendor."""
    try:
        cur = os.path.realpath("/sys/class/tty/%s/device" % os.path.basename(tty))
    except OSError:
        return ""
    for _ in range(7):
        if os.path.exists(os.path.join(cur, "idVendor")):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return ""

def _card_under(path):
    for snd in glob.glob(path + "/*/sound/card[0-9]*") + glob.glob(path + "/sound/card[0-9]*"):
        m = re.search(r"card(\d+)$", snd)
        if m:
            idx = int(m.group(1))
            return idx, _read("/sys/class/sound/card%d/id" % idx)
    return None, ""

def audio_card_of(usbdev):
    """(idx, id, how). Composite: codec under the CAT's USB device. DigiRig:
    codec is a sibling USB device under the same parent hub."""
    if not usbdev:
        return None, "", "no-usbdev"
    idx, cid = _card_under(usbdev)
    if idx is not None:
        return idx, cid, "composite(same-usb-device)"
    # sibling-on-hub: look at the parent hub's other children for a sound card
    hub = os.path.dirname(usbdev)
    for child in sorted(glob.glob(hub + "/*")):
        if child == usbdev or not os.path.exists(os.path.join(child, "idVendor")):
            continue
        idx, cid = _card_under(child)
        if idx is not None:
            return idx, cid, "sibling-on-hub(DigiRig-style)"
    return None, "", "NOT-FOUND"

def resolve():
    out = []
    for r in pool_rigs():
        usb = r.get("usb", {})
        tty = tty_for_usb(usb)
        usbdev = usb_device_of(tty) if tty else ""
        idx, cid, how = audio_card_of(usbdev)
        out.append({"rigid": r.get("id", "?"), "serial": usb.get("serial", ""),
                    "cat_tty": tty, "audio_card": idx, "audio_id": cid, "audio_how": how})
    return out

def report():
    rows = resolve()
    print("=== li-rig-bind: per-rig device resolution (READ-ONLY) ===")
    if not rows:
        print("  no bound rigs (no usb block in radios.d). Bind rigs in Radio Config first.")
        return
    for x in rows:
        print("  rig %s  (serial %s)" % (x["rigid"], x["serial"] or "(none)"))
        print("    CAT   : %s  ->  /dev/cat-%s"
              % (x["cat_tty"] or "NOT FOUND", x["rigid"]))
        acard = ("card%d (%s) via %s" % (x["audio_card"], x["audio_id"], x["audio_how"])
                 if x["audio_card"] is not None else "NOT FOUND (%s)" % x["audio_how"])
        print("    audio : %s  ->  /dev/audio-%s  (plughw:%s)"
              % (acard, x["rigid"], x["audio_card"]))
    ttys = [x["cat_tty"] for x in rows if x["cat_tty"]]
    if len(ttys) != len(set(ttys)):
        print("  WARNING: two rigs resolve to the SAME tty — bind is ambiguous.")
    print("\n  Validate these map to the right physical rigs, THEN run --apply.")

def apply():
    if os.geteuid() != 0:
        print("--apply needs root (sudo).")
        sys.exit(1)
    rows = resolve()
    out = ["# Generated by li-rig-bind — per-rig CAT + audio device symlinks.",
           "# Keyed on each rig's USB serial; one pair per bound rig.", ""]
    for x in rows:
        rid, ser = x["rigid"], x["serial"]
        if not ser:
            print("  skip %s: no serial to key the udev rule on" % rid)
            continue
        out.append('SUBSYSTEM=="tty", ATTRS{serial}=="%s", SYMLINK+="cat-%s", GROUP="dialout", MODE="0660"' % (ser, rid))
        if x["audio_card"] is not None and x["audio_how"].startswith("composite"):
            out.append('SUBSYSTEM=="sound", ATTRS{serial}=="%s", SYMLINK+="audio-%s"' % (ser, rid))
        else:
            out.append('# audio for %s is %s — serial-keyed rule not reliable; bind by card id "%s" in Phase B.'
                       % (rid, x["audio_how"], x["audio_id"]))
    with open(RULE, "w") as f:
        f.write("\n".join(out) + "\n")
    os.system("udevadm control --reload-rules && udevadm trigger")
    print("wrote %s and reloaded udev." % RULE)

if __name__ == "__main__":
    apply() if "--apply" in sys.argv else report()
