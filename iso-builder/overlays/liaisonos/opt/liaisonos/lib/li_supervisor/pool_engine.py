"""
pool_engine.py — multi-rig concurrency engine for li-supervisor.

Owns per-rig mode dispatch: each running mode lives on ONE rig with its own
rigctld (from the rig profile, on /dev/cat-<rigid>, own port), own audio card,
own processes. No kill-all; teardown is scoped to the rig; resources release
when the mode's app process exits. Additive — does not touch mode_engine.
"""
import glob, json, os, re, signal, socket, subprocess, threading, time

RD = "/opt/liaisonos/conf/radios.d"
# A radio with its own KISS TNC over USB (TH-D72 type). Its adapter is captured
# once by et-kiss-detect, which maps it to this name whenever it is plugged in.
KISS_DEV = "/dev/et-kiss"

# Audio levels now live IN the radio file ("audio": {"levels": {...}}), set in
# Radio Config. A radio file that still names one of the seven old factory
# scripts gets the very same values from this table - the script is not run.
AUDIO_SCRIPT_LEVELS = {
    "yaesu-ft857d.sh":    {"out": 42, "monitor": 52, "in": 25, "agc": "off"},
    "xiegu-x6100.sh":     {"out": 42, "monitor": 52, "in": 31, "agc": "off"},
    "lab599-tx500mp.sh":  {"out": 92, "monitor": 52, "in": 31, "agc": "off"},
    "bg2fx-fx4cr.sh":     {"out_control": "PCM", "out": 31, "monitor": 67, "in": 67, "agc": "off"},
    "icom-ic7200.sh":     {"out_control": "PCM", "out": 96},
    "icom-ic7300.sh":     {"out_control": "PCM", "out": 96},
    "digirig-lite-ht.sh": {"out": 100, "monitor": 0, "in": 27},
}
ASOUND_CARDS = "/proc/asound/cards"
RIGCTLD = "/usr/local/bin/rigctld"
log = __import__("logging").getLogger("li-supervisor.pool")


def _read(p):
    try:
        with open(p) as f: return f.read().strip()
    except OSError:
        return ""

def _jget(d, k, default=""):
    v = d.get(k, default)
    return default if v in (None, "null") else v

def _port_up(port, host="127.0.0.1"):
    try:
        with socket.create_connection((host, port), timeout=1): return True
    except OSError:
        return False


class PoolEngine:
    """One instance; tracks all rigs running a mode."""

    # VARA is a Wine singleton on TCP 8300 — only ONE of these at a time
    # (but any one runs fine concurrent with a Direwolf mode on another rig).
    VARA_MODES = ("varac", "varac-beta", "winlink-vara-hf", "winlink-vara-fm",
                  "vara-hf", "vara-fm", "mercury")

    def __init__(self, mode_engine=None):
        self._rigs = {}          # rigid -> {"mode","procs":[Popen],"rigctld_port","conf"}
        self._lock = threading.RLock()
        self._me = mode_engine   # reuse its proven pre_start action handlers

    # ---- rig resolution (CAT device + audio card from the bind) ----
    def _rig_mixer(self, info):
        """Set the mixer levels on THIS rig's own sound card before a mode
        starts. The old 'audio-config' action only ever touched the card tagged
        ET_AUDIO and read the single active radio, so with several interfaces
        plugged in, the rig being started could be left at whatever levels it
        had (or get another radio's). Same levels as before: the profile's
        audio script when it has one, else the standard DigiRig levels."""
        card = info.get("card")
        if card is None:
            return
        try:
            self._rig_mixer_levels(info, str(card))
        finally:
            if info.get("nocat"):
                # A VOX-keyed interface (DigiRig Lite) must never have the mic
                # MONITOR on: it plays the radio's receive audio straight back
                # out, the VOX circuit hears it and keys the radio, receive
                # goes quiet, it unkeys, and it starts again - the radio keys
                # on and off from the instant the levels are applied (12-24).
                subprocess.run(["amixer", "-q", "-c", str(card), "cset",
                                "name=Mic Playback Switch", "off"],
                               timeout=5, capture_output=True)
                log.info("pool: mixer for %s: mic monitor off (VOX interface)", info["rigid"])

    def _apply_audio_levels(self, card, lv):
        """Apply a radio's own levels to ITS sound card. Each value is optional:
        a level that is not set is left as it is on the card. Same mixer
        commands as the standard levels / the old factory scripts."""
        def run(*args):
            subprocess.run(["amixer", "-q", "-c", card, "sset"] + list(args),
                           timeout=5, capture_output=True)
        def pct(v):
            try: return max(0, min(100, int(v)))
            except (TypeError, ValueError): return None
        done = []
        out = pct(lv.get("out"))
        if out is not None:
            if str(lv.get("out_control") or "Speaker") == "PCM":
                run("PCM", "%d%%" % out); run("PCM", "unmute")
                done.append("PCM %d%%" % out)
            else:
                run("Speaker", "Playback", "Switch", "%d%%" % out, "unmute")
                done.append("Speaker %d%%" % out)
        mon = pct(lv.get("monitor"))
        if mon is not None:
            if mon > 0:
                run("Mic", "Playback", "Switch", "%d%%" % mon, "unmute")
                done.append("monitor %d%%" % mon)
            else:
                subprocess.run(["amixer", "-q", "-c", card, "cset",
                                "name=Mic Playback Switch", "off"],
                               timeout=5, capture_output=True)
                done.append("monitor off")
        inp = pct(lv.get("in"))
        if inp is not None:
            run("Mic", "Capture", "Switch", "%d%%" % inp, "unmute")
            done.append("input %d%%" % inp)
        agc = str(lv.get("agc") or "").lower()
        if agc == "off":
            run("Auto Gain Control", "mute"); done.append("auto gain off")
        elif agc == "on":
            run("Auto Gain Control", "unmute"); done.append("auto gain on")
        return ", ".join(done) or "nothing set"

    def _rig_mixer_levels(self, info, card):
        rigid = info["rigid"]
        try:
            prof = json.load(open(os.path.join(RD, rigid + ".json")))
        except Exception:
            prof = {}
        script = ((prof.get("audio") or {}).get("script") or "").strip()
        lv = (prof.get("audio") or {}).get("levels")
        if not isinstance(lv, dict) or not lv:
            lv = AUDIO_SCRIPT_LEVELS.get(os.path.basename(script)) if script else None
        if lv:
            done = self._apply_audio_levels(card, lv)
            log.info("pool: mixer for %s: radio's own levels on card %s (%s)", rigid, card, done)
            return
        if script and os.path.isfile(script):
            env = dict(os.environ)
            env["PATH"] = "/opt/liaisonos/bin:" + env.get("PATH", "")
            r = subprocess.run(["bash", script, card, rigid], timeout=10,
                               capture_output=True, text=True, env=env)
            # The script's levels stand even if its last (logging) line fails:
            # never overwrite a radio's own levels with the standard ones.
            log.info("pool: mixer for %s: %s on card %s (rc=%d %s)", rigid, script,
                     card, r.returncode, (r.stderr or "").strip()[:100])
            return
        for args in (["Speaker", "Playback", "Switch", "42%", "unmute"],
                     ["Mic", "Playback", "Switch", "52%", "unmute"],
                     ["Mic", "Capture", "Switch", "31%", "unmute"],
                     ["Auto Gain Control", "mute"]):
            subprocess.run(["amixer", "-q", "-c", card, "sset"] + args,
                           timeout=5, capture_output=True)
        log.info("pool: mixer for %s: standard levels on card %s", rigid, card)

    def _usb_sound_cards(self):
        """{usb port path: card index} for the USB sound cards present now, read
        from /proc/asound/cards ("... at usb-0000:00:14.0-1.2, full speed")."""
        out, cur = {}, None
        try:
            lines = open(ASOUND_CARDS).read().splitlines()
        except OSError:
            return out
        for ln in lines:
            m = re.match(r"^\s*(\d+)\s+\[[^\]]*\]:\s*(\S+)\s+-\s+", ln)
            if m:
                cur = (int(m.group(1)), m.group(2)); continue
            if cur is not None:
                m = re.search(r"\sat\s+(usb-[^,\s]+)", ln)
                if m and cur[1] == "USB-Audio":
                    out[m.group(1)] = cur[0]
                cur = None
        return out

    def _card_hidraw(self, card):
        """/dev/hidrawN of the sound chip behind ALSA card <card> (the chip's
        own control interface, where a DigiRig Lite's PTT line lives), or None."""
        try:
            usbdev = os.path.dirname(os.path.realpath("/sys/class/sound/card%d/device" % int(card)))
            for h in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
                if os.path.realpath(os.path.join(h, "device")).startswith(usbdev + "/"):
                    return "/dev/" + os.path.basename(h)
        except Exception:
            pass
        return None

    def _audio_usb_card(self, audio_usb):
        """Card index of a radio bound by its sound interface (no CAT serial
        port), or None when that interface is not plugged into its USB port."""
        port = ((audio_usb or {}).get("port_path") or "").strip()
        return self._usb_sound_cards().get(port) if port else None

    def _audio_card(self, dev):
        tty = os.path.basename(os.path.realpath(dev))
        try: cur = os.path.realpath("/sys/class/tty/%s/device" % tty)
        except OSError: return None
        usbdev = ""
        for _ in range(7):
            if os.path.exists(os.path.join(cur, "idVendor")): usbdev = cur; break
            p = os.path.dirname(cur)
            if p == cur: break
            cur = p
        def under(path):
            for s in glob.glob(path+"/*/sound/card[0-9]*")+glob.glob(path+"/sound/card[0-9]*"):
                m = re.search(r"card(\d+)$", s)
                if m: return int(m.group(1))
            return None
        c = under(usbdev)
        if c is not None: return c
        for ch in glob.glob(os.path.dirname(usbdev)+"/*"):
            if ch != usbdev and os.path.exists(os.path.join(ch, "idVendor")):
                c = under(ch)
                if c is not None: return c
        return None

    def _paired_bt(self):
        """[(mac, name)] of Bluetooth devices paired at the OS level."""
        out = []
        try:
            r = subprocess.run(["bluetoothctl", "devices", "Paired"],
                               capture_output=True, text=True, timeout=10)
            for line in r.stdout.splitlines():
                parts = line.strip().split(None, 2)
                if len(parts) >= 3 and parts[0] == "Device":
                    out.append((parts[1], parts[2]))
        except Exception:
            pass
        return out

    def _match_paired_bt(self, bt):
        """Resolve a profile's bluetooth block to a (mac, name) of a device
        paired now — by saved MAC first, else by device name. (None, None)."""
        want_mac = (bt.get("mac") or "").upper()
        want_name = (bt.get("deviceName") or "").lower()
        for pmac, pname in self._paired_bt():
            if want_mac and pmac.upper() == want_mac:
                return pmac, pname
        # A Bluetooth radio is bound by its MAC address ONLY. A matching NAME
        # is not a binding: any radio of the same model (or a leftover pairing)
        # carries that name. No saved address = not bound.
        return None, None

    def resolve_rig(self, rigid):
        prof = os.path.join(RD, rigid + ".json")
        if not os.path.isfile(prof):
            alt = os.path.join(RD, rigid + ".bt.json")   # BT profiles are <id>.bt.json
            if os.path.isfile(alt):
                prof = alt
        if not os.path.isfile(prof): return None, "no profile %s" % prof
        r = json.load(open(prof))
        if not self._rig_enabled(r):
            return None, ("%s is disabled in Radio Config — enable it there to "
                          "use it." % (r.get("model") or rigid))
        # Bluetooth HT: a self-contained KISS TNC over rfcomm. No CAT /dev/cat,
        # no rigctld, no audio card, no Direwolf — the HT is radio + TNC.
        if r.get("bluetooth"):
            bt = r["bluetooth"]
            mac, name = self._match_paired_bt(bt)
            if not mac:
                if not (bt.get("mac") or "").strip():
                    return None, ("%s is not bound to a Bluetooth device — open it "
                                  "in Radio Config and pick its device (MAC address)."
                                  % (r.get("model") or rigid))
                return None, ("BT radio %s not paired — pair it in Bluetooth "
                              "settings first" % (bt.get("deviceName") or rigid))
            return {"rigid": rigid, "kind": "bt", "mac": mac,
                    "channel": str(bt.get("channel") or "1"),
                    "deviceName": name or bt.get("deviceName", ""),
                    "model": r.get("model", ""), "bands": r.get("bands", [])}, ""
        # Radio with its own KISS TNC over USB: no CAT, no rigctld, no sound
        # card, no Direwolf — the app talks KISS straight to the radio's serial.
        if r.get("kiss_usb") and r.get("usb"):
            # Its USB adapter was picked in Radio Config: bound like any rig, by
            # its own /dev/cat-<rigid> link (so several KISS radios can coexist).
            kdev = "/dev/cat-" + rigid
            if not os.path.exists(kdev):
                self._ensure_rig_links(wait_for=rigid)
            if not os.path.exists(kdev):
                return None, ("%s is not connected (no %s). Plug in its USB cable; "
                              "if it stays missing, open Radio Config and press "
                              "Save on this radio to re-bind it."
                              % (r.get("model") or rigid, kdev))
            try: baud = int((r.get("kiss_usb") or {}).get("baud") or 9600)
            except (TypeError, ValueError): baud = 9600
            return {"rigid": rigid, "kind": "kiss", "dev": kdev, "baud": baud,
                    "model": r.get("model", ""), "bands": r.get("bands", [])}, ""
        if r.get("kiss_usb"):
            return None, ("%s has no USB device picked. Open it in Radio Config, "
                          "pick its USB device and save." % (r.get("model") or rigid))
        # Radio with NO CAT serial port (DigiRig Lite, SignaLink, VOX set-up):
        # bound by its USB sound card. There is no serial device; apps still get
        # a rigctld to talk to (a dummy one), and PTT is the interface's own VOX.
        if not r.get("usb") and (r.get("audio_usb") or {}).get("port_path"):
            card = self._audio_usb_card(r["audio_usb"])
            if card is None:
                return None, ("%s: its sound interface is not connected (expected "
                              "on USB port %s). Plug it into that port, or pick it "
                              "again in Radio Config."
                              % (r.get("model") or rigid, r["audio_usb"]["port_path"]))
            return {"rigid": rigid, "kind": "usb", "dev": None, "card": card,
                    "model": "1", "baud": None, "ptt": "NONE", "nocat": True}, ""
        # USB CAT rig.
        dev = "/dev/cat-" + rigid
        if not os.path.exists(dev):
            # The per-rig link is made by a udev rule that does not survive a
            # reboot. Rebuild it now rather than let anything fall back to the
            # shared /dev/et-cat (which may be the OTHER rig).
            self._ensure_rig_links(wait_for=rigid)
        if not os.path.exists(dev):
            if r.get("usb") and not self._usb_present(r["usb"]):
                return None, ("%s is not plugged in (its bound USB adapter is "
                              "not on the bus)" % rigid)
            return None, ("no device %s and it could not be rebuilt — open Radio "
                          "Config and press Save on this rig to re-bind it" % dev)
        rc = r.get("rigctrl", {})
        card = self._audio_card(dev)
        if card is None: return None, "no audio card resolved for %s" % rigid
        return {"rigid": rigid, "kind": "usb", "dev": dev, "card": card,
                "model": _jget(rc, "id"), "baud": _jget(rc, "baud"),
                "ptt": _jget(rc, "ptt", "RIG"),
                "conf": str(_jget(rc, "conf")).strip()}, ""

    def _rfcomm_idx(self):
        """Bluetooth serial port number for the next BT radio: the lowest one no
        running pool radio holds. Each BT radio gets its OWN port, so two HTs
        can run at once and starting the second never cuts the first's link.
        rfcomm1 is left alone - QtGpsSync uses it for the phone GPS."""
        with self._lock:
            held = {s.get("rfcomm") for s in self._rigs.values()
                    if s.get("rfcomm") is not None}
        for i in (0, 2, 3, 4, 5, 6):
            if i not in held:
                return i
        return 7

    def _bind_bt_rfcomm(self, info, idx=0):
        """Bind /dev/rfcomm<idx> to the BT HT's KISS TNC via the proven
        `sudo rfcomm bind` (NOPASSWD for %bluetooth). Returns (rfdev, err)."""
        rfdev = "/dev/rfcomm%d" % idx
        if os.path.exists(rfdev):   # drop any stale binding before rebinding
            subprocess.run(["sudo", "rfcomm", "release", str(idx)],
                           capture_output=True, text=True, timeout=10)
            time.sleep(1)
        try:
            r = subprocess.run(["sudo", "rfcomm", "bind", str(idx),
                                info["mac"], info["channel"]],
                               capture_output=True, text=True, timeout=15)
        except (OSError, subprocess.SubprocessError) as e:
            return None, "rfcomm bind error: %s" % e
        if r.returncode != 0:
            return None, "rfcomm bind failed: %s" % (r.stderr.strip() or
                                                    "rc=%d" % r.returncode)
        for _ in range(10):
            if os.path.exists(rfdev):
                return rfdev, ""
            time.sleep(0.5)
        return None, "/dev/rfcomm%d not created after bind (radio off / out of range?)" % idx

    def _bt_kiss_bridge(self, info, kiss_port, idx=0):
        """BT HT -> TCP KISS. Bind the HT's rfcomm, then socat-bridge its serial
        KISS to a TCP KISS port so the existing KISS-over-TCP clients (YAAC,
        QtAprsBeacon, Paracon, QtTermTCP) run unchanged — just swap Direwolf for
        this. (Mesh25 reads the serial directly, so it skips the bridge.)
        Returns (procs, rfdev, err)."""
        idx = self._rfcomm_idx()
        info["rfcomm_idx"] = idx
        rfdev, err = self._bind_bt_rfcomm(info, idx)
        if not rfdev:
            return [], None, err
        # Raw byte passthrough — KISS frames cross unchanged. fork so the
        # readiness check and the real client each get the serial in turn.
        bridge = subprocess.Popen(
            ["socat", "TCP-LISTEN:%d,reuseaddr,fork" % kiss_port,
             "FILE:%s,raw,echo=0" % rfdev], stderr=subprocess.DEVNULL)
        time.sleep(1)
        if bridge.poll() is not None:
            subprocess.run(["sudo", "rfcomm", "release", str(idx)], stderr=subprocess.DEVNULL)
            return [], None, ("KISS bridge (socat) exited at once on :%d — "
                              "socat missing or port busy?" % kiss_port)
        return [bridge], rfdev, ""

    def _port_free(self, port):
        """True if nothing on this computer is listening on that TCP port."""
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind(("0.0.0.0", int(port)))
            return True
        except OSError:
            return False
        finally:
            s.close()

    # Direwolf KISS/AGW port pairs for the packet modes whose application can be
    # told which port to use (Mesh25, Paracon, LinBPQ packet, Winlink Packet,
    # Direwolf TNC). One pair per radio: the first mode takes 8001/8000 as
    # always, a mode started on another radio takes the next free pair.
    PACKET_PAIRS = ((8001, 8000), (8201, 8200), (8211, 8210), (8221, 8220),
                    (8231, 8230), (8241, 8240))

    def _port_listened(self, port):
        """True when a program is listening on this TCP port. Asked from the
        system's socket list, NOT by connecting: a connection made to a
        Bluetooth KISS bridge makes the bridge open the HT's serial port again."""
        try:
            r = subprocess.run(["ss", "-H", "-ltn", "sport = :%d" % int(port)],
                               capture_output=True, text=True, timeout=4)
            if r.returncode == 0:
                return bool(r.stdout.strip())
        except Exception:
            pass
        return _port_up(port)          # no answer from ss: ask the port itself

    def _packet_pair(self, rigid, first=None):
        """(kiss, agw, "") = a Direwolf port pair nothing answers on: the mode's
        usual pair (`first`) when it is free, else the next free shared pair.
        (None, None, reason) only when every pair is taken."""
        # A mode with its own usual pair never falls back on 8001/8000: that
        # one stays for the modes whose usual pair it is.
        for k, a in ((first,) + self.PACKET_PAIRS[1:]) if first else self.PACKET_PAIRS:
            if not self._port_listened(k) and not self._port_listened(a):
                return k, a, ""
        return None, None, ("No free packet modem port pair for %s - too many "
                            "packet modes are running. Stop one first." % rigid)

    def _paracon_set_port(self, agw):
        """Point Paracon at THIS radio's Direwolf: [Setup] port = <AGW port> in
        its config (Paracon talks AGW; its own default is 8000)."""
        path = os.path.expanduser("~/.local/share/liaisonos/bbs-client/paracon.cfg")
        try:
            lines = open(path).read().splitlines()
        except OSError as e:
            return "cannot read %s: %s" % (path, e)
        out = []; sec = None; done = False
        for ln in lines:
            t = ln.strip()
            if t.startswith("[") and t.endswith("]"):
                if sec == "Setup" and not done:
                    out.append("port = %d" % agw); done = True
                sec = t[1:-1]
            elif sec == "Setup" and t.split("=", 1)[0].strip() == "port" and "=" in t:
                if done: continue
                ln = "port = %d" % agw; done = True
            out.append(ln)
        if not done:
            if sec != "Setup": out.append("[Setup]")
            out.append("port = %d" % agw)
        try:
            open(path, "w").write("\n".join(out) + "\n")
        except OSError as e:
            return "cannot write %s: %s" % (path, e)
        return ""

    def _bpq_set_kiss_port(self, path, kiss):
        """LinBPQ node config: set TCPPORT in the PORT block that is the KISS
        port (PROTOCOL=KISS), leaving the Telnet block's TCPPORT alone.
        "" when done, else the reason."""
        try:
            lines = open(path).read().split("\n")
        except OSError as e:
            return "cannot read %s: %s" % (path, e)
        start = None; done = False
        for i, ln in enumerate(lines):
            t = ln.split(";", 1)[0].strip().upper()
            if t == "PORT":
                start = i
            elif t == "ENDPORT" and start is not None:
                block = [l.split(";", 1)[0].replace(" ", "").upper() for l in lines[start:i]]
                if "PROTOCOL=KISS" in block and not done:
                    for j in range(start, i):
                        m = re.match(r"^(\s*TCPPORT\s*=\s*)\d+(.*)$", lines[j], re.I)
                        if m:
                            lines[j] = "%s%d%s" % (m.group(1), kiss, m.group(2)); done = True
                            break
                start = None
        if not done:
            return "no KISS port (PROTOCOL=KISS with a TCPPORT line) found in %s" % path
        try:
            open(path, "w").write("\n".join(lines))
        except OSError as e:
            return "cannot write %s: %s" % (path, e)
        return ""

    def _pat_set_agw(self, agw):
        """Point Pat's packet engine at THIS radio's Direwolf. Pat reads the AGW
        address from the TOP-LEVEL "agwpe" block of its config; one nested in
        "ax25" (as our template has it) is ignored and Pat then uses its own
        default, localhost:8000 - another radio's modem when two run. Both
        places are written. "" when done, else the reason."""
        path = os.path.expanduser("~/.config/pat/config.json")
        try:
            c = json.load(open(path))
        except (OSError, ValueError) as e:
            return "cannot read %s: %s" % (path, e)
        blk = {"addr": "localhost:%d" % agw, "radio_port": 0}
        c["agwpe"] = dict(blk)
        if isinstance(c.get("ax25"), dict):
            c["ax25"]["engine"] = "agwpe"
            c["ax25"]["agwpe"] = dict(blk)
        try:
            json.dump(c, open(path, "w"), indent=2)
        except OSError as e:
            return "cannot write %s: %s" % (path, e)
        return ""

    def _file_sub(self, path, pattern, repl):
        """Replace the one place `pattern` matches in a config file. "" when
        done, else the reason (file unreadable, or the line is not there)."""
        try:
            c = open(path).read()
        except OSError as e:
            return "cannot read %s: %s" % (path, e)
        new, n = re.subn(pattern, repl, c, count=1, flags=re.M)
        if n != 1:
            return "the modem port line was not found in %s" % path
        try:
            open(path, "w").write(new)
        except OSError as e:
            return "cannot write %s: %s" % (path, e)
        return ""

    def _rigctld_port(self, rigid, mode=None):
        """The rig daemon port of THIS radio. Every radio has its OWN, so CAT,
        QSY and PTT never cross radios.

        A radio that is running keeps the port it has. A radio being started
        gets a port that no other radio holds AND that is really free on this
        computer - checked, not calculated.

        (It used to be 4533 + the radio's position in the sorted list of radio
        files. Adding a radio while another one was running moved everyone
        down by one: the new radio was given the very port the running radio's
        daemon was listening on, and its mode then tuned and keyed THAT radio.
        2026-12-28: Winlink on the FT-857D re-tuned the FT-897D.)"""
        with self._lock:
            st = self._rigs.get(rigid)
            if st and st.get("rigctld_port"):
                return st["rigctld_port"]                 # running: the port it HAS
            claims = self.__dict__.setdefault("_port_claims", {})
            if rigid in claims:
                return claims[rigid]                      # this start already chose it
            taken = {v.get("rigctld_port") for k, v in self._rigs.items() if k != rigid}
            taken |= {v for k, v in claims.items() if k != rigid}
            port = 4533
            while port in taken or not self._port_free(port):
                port += 1
                if port > 4533 + 400:
                    self._rig_daemon_fail(rigid, 0, "no free rig daemon port was found between 4533 and 4933")
            claims[rigid] = port
            log.info("pool: rig daemon port for %s = %d (free, and held by no other radio)", rigid, port)
            return port

    def _rig_daemon_fail(self, rigid, port, why):
        """A radio's rig daemon could not be started as ITS OWN: say so on
        screen and stop the start. Never carry on pointing a mode at a port
        that may belong to another radio."""
        name = rigid
        try: name = self._rig_model(rigid) or rigid
        except Exception: pass
        msg = ("The mode was NOT started on %s: its rig daemon could not be started%s - %s. "
               "No other radio was touched." % (name, (" on port %d" % port) if port else "", why))
        log.error("pool: %s", msg)
        # Said on screen ONCE per radio and reason: automation retries a failed
        # start every few seconds, and must not bury the desktop in notices.
        seen = self.__dict__.setdefault("_daemon_notices", {})
        now = time.monotonic()
        if now - seen.get((rigid, why), -1e9) > 120.0:
            seen[(rigid, why)] = now
            def _tell(text=msg):
                try:
                    subprocess.run(["notify-send", "-u", "critical", "-i", "dialog-error",
                                    "LiaisonOS - radio control", text], timeout=5)
                except Exception:
                    pass
            threading.Thread(target=_tell, daemon=True).start()
        raise RuntimeError(msg)

    def _point_cat(self, port, rigid):
        """Point this rig's VARA-family CAT consumers at ITS rigctld port, so a
        2nd rig on a different port never steals control / QSY. Each app has its
        own config file, so pointing one never disturbs another rig's app."""
        if not port or port <= 0:
            return   # no per-rig rigctld (VARA FM uses COM PTT, Data2G) — never
                     # rewrite a CAT target to :0; leave the config untouched
        def _sub(path, old, new, enc=None):
            # `old` names the host with the default port (":4532"). The file may
            # hold ANY earlier rig daemon port from a previous start (ports are
            # no longer fixed per radio), so every host:45xx-49xx is re-pointed.
            try:
                if not os.path.isfile(path): return
                s = open(path, encoding=enc).read() if enc else open(path).read()
                host = re.escape(old.rsplit(":", 1)[0])
                s2 = re.sub(r"\b%s:(?:4532|45[3-9]\d|4[6-9]\d\d)\b" % host, new, s)
                if s2 != s:
                    (open(path, "w", encoding=enc) if enc else open(path, "w")).write(s2)
            except Exception as e:
                log.warning("pool: _point_cat %s: %s", path, e)
        # Pat (Winlink): hamlib_rigs address
        _sub(os.path.expanduser("~/.config/pat/config.json"),
             "localhost:4532", "localhost:%d" % port)
        # Mercury: radio_device line
        _sub(os.path.expanduser("~/.config/mercury/mercury.ini"),
             "localhost:4532", "localhost:%d" % port)
        # LinBPQ BBS: the HAMLIB line in the live bpq32.cfg (PTT via rigctld).
        # Call this AFTER bbs-config writes the file, or it gets overwritten.
        _sub(os.path.expanduser("~/.local/share/liaisonos/bbs-server/bpq32.cfg"),
             "127.0.0.1:4532", "127.0.0.1:%d" % port)
        # VarAC: HamlibRigctldPort key (latin-1 ini)
        vap = os.path.expanduser("~/.wine32/drive_c/VarAC/VarAC.ini")
        try:
            if os.path.isfile(vap):
                import re as _re
                s = open(vap, encoding="latin-1").read()
                s2 = _re.sub(r"(?m)^HamlibRigctldPort=.*$",
                             "HamlibRigctldPort=%d" % port, s)
                if s2 != s: open(vap, "w", encoding="latin-1").write(s2)
        except Exception as e:
            log.warning("pool: _point_cat VarAC.ini: %s", e)

    # ---- VARA audio device, per rig (Wine has no reliable USB mapping) -------
    # We do NOT guess which Wine device name belongs to which rig. Instead the
    # operator sets it once in VARA itself (authoritative, any codec); we read
    # VARA's own ini back and REPLAY it next time, re-prompting only if the USB
    # audio line-up changes. Retire this when native-Linux VARA (2027) takes an
    # ALSA device directly.
    def _vara_audio_store(self):
        return os.path.expanduser("~/.config/liaisonos/vara-audio.json")

    def _vara_audio_sig(self):
        """Signature of the sound-card line-up. Changes on add/remove/reorder
        of any card -> VARA's device names may have shifted -> re-capture."""
        ids = []
        for p in sorted(glob.glob("/proc/asound/card[0-9]*/id")):
            try: ids.append(open(p).read().strip())
            except Exception: pass
        return ",".join(sorted(i for i in ids if i))

    def _vara_ini(self, which):
        return os.path.expanduser(
            "~/.wine32/drive_c/VARA FM/VARAFM.ini" if which == "fm"
            else "~/.wine32/drive_c/VARA/VARA.ini")

    # ---- fixed per-rig sound names for Wine (VARA / VARA FM / VarAC) ----
    # Wine names a sound card "In: <card name>" and numbers identical cards by
    # enumeration order, so two DigiRigs swap names across reboots. Instead we
    # declare OUR OWN ALSA device per rig (~/.asoundrc) and list it in the Wine
    # registry (winealsa.drv ALSAInputDevices/ALSAOutputDevices); Wine then
    # shows it as "In: <name>" / "Out: <name>" and VARA's ini string is one we
    # generate. Proven on the 2-rig station 2026-12-23 (VARA FM).
    _SND_B1 = "# >>> liaisonos per-rig sound names (generated) >>>"
    _SND_B2 = "# <<< liaisonos per-rig sound names (generated) <<<"
    _SND_KEY = "HKCU\\Software\\Wine\\Drivers\\winealsa.drv"

    def _rig_sound_name(self, rigid):
        """Short, stable ALSA/Wine device name for a rig. VARA keeps 31 chars
        of "Out: <name>", so the name is capped at 26."""
        n = "li_" + re.sub(r"[^a-z0-9]+", "_", rigid.lower()).strip("_")
        if len(n) > 26:
            import hashlib
            n = n[:19] + "_" + hashlib.md5(rigid.encode()).hexdigest()[:6]
        return n

    def _asoundrc_set(self, name, card, desc=""):
        """Add/refresh `pcm.<name>` -> this rig's card in our marked block of
        ~/.asoundrc, keeping the operator's own content and other rigs' entries."""
        path = os.path.expanduser("~/.asoundrc")
        keep, ours, inside = [], {}, False
        try:
            for ln in open(path).read().splitlines():
                if ln.strip() == self._SND_B1: inside = True; continue
                if ln.strip() == self._SND_B2: inside = False; continue
                if inside:
                    m = re.match(r"pcm\.(\S+)\s", ln)
                    if m: ours[m.group(1)] = ln
                else:
                    keep.append(ln)
        except OSError:
            pass
        # `hint { show on }` makes the name appear in ALSA's device list, which
        # is what Qt apps (JS8Call, WSJT-X) show; Wine/VARA ignore the hint.
        desc = re.sub(r'["\\\n]', "", desc or name)
        ours[name] = ('pcm.%s { type plug; slave.pcm "hw:%d,0"; '
                      'hint { show on; description "%s" } }' % (name, card, desc))
        while keep and not keep[-1].strip(): keep.pop()
        out = keep + [self._SND_B1] + [ours[k] for k in sorted(ours)] + [self._SND_B2]
        tmp = path + ".li-tmp"
        with open(tmp, "w") as f:
            f.write("\n".join(out) + "\n")
        os.replace(tmp, path)

    def _wine_reg(self, *args):
        env = dict(os.environ, WINEPREFIX=os.path.expanduser("~/.wine32"),
                   WINEARCH="win32", WINEDEBUG="-all")
        return subprocess.run(["wine", "reg"] + list(args), env=env,
                              capture_output=True, text=True, timeout=45)

    def _wine_sound_devices(self, value):
        """Current REG_MULTI_SZ list of a winealsa value ([] if unset)."""
        p = self._wine_reg("query", self._SND_KEY, "/v", value)
        for ln in (p.stdout or "").splitlines():
            if "REG_MULTI_SZ" in ln:
                data = ln.split("REG_MULTI_SZ", 1)[1].strip()
                return [d for d in data.split("\\0") if d]
        return []

    def _wine_declare_sound(self, name):
        """Make sure `name` is in Wine's extra ALSA device lists. True if both
        lists hold it afterwards (read back, not assumed)."""
        ok = True
        for value in ("ALSAInputDevices", "ALSAOutputDevices"):
            cur = self._wine_sound_devices(value)
            if name not in cur:
                self._wine_reg("add", self._SND_KEY, "/v", value, "/t",
                               "REG_MULTI_SZ", "/d", "\\0".join(cur + [name]), "/f")
                cur = self._wine_sound_devices(value)
            ok = ok and (name in cur)
        return ok

    def _vara_audio_named(self, info, which):
        """Point VARA's ini at this rig's fixed sound name. True only when the
        ALSA name, the Wine declaration and both ini lines are verified."""
        ini = self._vara_ini(which)
        if info.get("card") is None or not os.path.isfile(ini):
            return False
        name = self._rig_sound_name(info["rigid"])
        try:
            self._asoundrc_set(name, int(info["card"]),
                               self._rig_model(info["rigid"]))
            if not self._wine_declare_sound(name):
                log.error("pool: Wine did not accept sound name %s", name)
                return False
        except Exception as e:
            log.error("pool: per-rig sound name %s failed: %s", name, e)
            return False
        want_in, want_out = "In: " + name, "Out: " + name
        self._update_ini(ini, {"Input Device Name": want_in,
                               "Output Device Name": want_out}, enc="latin-1")
        got_in, got_out = self._read_vara_soundcard(which)
        if got_in != want_in or got_out != want_out:
            log.error("pool: %s soundcard lines not set (got %r / %r)",
                      os.path.basename(ini), got_in, got_out)
            return False
        log.info("pool: VARA %s audio for %s -> %s (card %s)",
                 which, info["rigid"], name, info["card"])
        return True

    def _vara_audio_pre(self, info, which):
        """Replay this rig's stored VARA audio into the ini before launch.
        Returns True if replayed, False if capture is needed after launch."""
        if which in ("hf", "fm"):
            try:
                self._vara_hf_raboard(info, which)
            except Exception as e:
                log.warning("pool: VARA %s RA-Board PTT setup failed: %s", which.upper(), e)
        if self._vara_audio_named(info, which):
            return True
        try:
            rec = json.load(open(self._vara_audio_store())).get(info["rigid"])
        except Exception:
            rec = None
        if not rec or rec.get("sig") != self._vara_audio_sig():
            return False
        ini = self._vara_ini(which)
        if os.path.isfile(ini) and rec.get("in") and rec.get("out"):
            self._update_ini(ini, {"Input Device Name": rec["in"],
                                   "Output Device Name": rec["out"]}, enc="latin-1")
            log.info("pool: VARA %s audio replayed for %s", which, info["rigid"])
            return True
        return False

    # ---- VARA HF "RA-Board PTT" (sound-chip PTT of a no-CAT interface) -------
    # A DigiRig Lite keys the radio through its sound chip (CM108 GPIO), which
    # VARA HF calls "RA-Board PTT": [Setup] RA-Board PTT=1, plus in [Soundcard]
    # the chip's "RA-Board Device Path" and Channel=1 (left). These are set at
    # every VARA HF start for a no-CAT radio and taken out again for any other
    # radio, so nothing is left behind when the operator switches rigs.
    def _raboard_store(self):
        return os.path.expanduser("~/.config/liaisonos/vara-raboard.json")

    def _ini_get(self, path, section, key, enc="latin-1"):
        sec = None
        try:
            for ln in open(path, encoding=enc, errors="replace"):
                t = ln.strip()
                if t.startswith("[") and t.endswith("]"):
                    sec = t[1:-1]
                elif sec == section and t.startswith(key + "="):
                    return t.split("=", 1)[1]
        except OSError:
            pass
        return None

    def _ini_set(self, path, section, key, value, enc="latin-1"):
        """Set key in [section], adding the key (or the section) when missing.
        Line endings are kept as the file has them."""
        try:
            lines = open(path, encoding=enc, errors="replace", newline="").read().splitlines(True)
        except OSError as e:
            log.warning("pool: cannot read %s: %s", path, e); return False
        eol = "\r\n" if any(l.endswith("\r\n") for l in lines) else "\n"
        new = "%s=%s%s" % (key, value, eol)
        sec = None; sec_end = None; done = False
        for i, ln in enumerate(lines):
            t = ln.strip()
            if t.startswith("[") and t.endswith("]"):
                sec = t[1:-1]
            elif sec == section and t.startswith(key + "="):
                lines[i] = new; done = True; break
            if sec == section and t:
                sec_end = i
        if not done:
            if sec_end is None:
                if lines and not lines[-1].endswith(("\n", "\r")):
                    lines[-1] += eol
                lines += ["[%s]%s" % (section, eol), new]
            else:
                if not lines[sec_end].endswith(("\n", "\r")):
                    lines[sec_end] += eol
                lines.insert(sec_end + 1, new)
        try:
            open(path, "w", encoding=enc, newline="").write("".join(lines))
        except OSError as e:
            log.warning("pool: cannot write %s: %s", path, e); return False
        return True

    def _vara_hf_raboard(self, info, which="hf"):
        # VARA FM uses the same [Soundcard] keys (seen in its file); its state is
        # kept apart from VARA HF's under fm_* names.
        ini = self._vara_ini(which)
        kp, ka, kv = (("paths", "applied", "prev") if which == "hf"
                      else ("fm_paths", "fm_applied", "fm_prev"))
        tag = "VARA " + which.upper()
        if not os.path.isfile(ini):
            return
        rigid = info["rigid"]; nocat = bool(info.get("nocat"))
        store = self._raboard_store()
        try:
            st = json.load(open(store))
        except Exception:
            st = {}
        paths = st.setdefault(kp, {})
        cur_ptt  = self._ini_get(ini, "Setup", "RA-Board PTT")
        cur_path = self._ini_get(ini, "Soundcard", "RA-Board Device Path") or ""
        cur_chan = self._ini_get(ini, "Soundcard", "Channel")
        # The operator picked another RA-Board device by hand in VARA during the
        # last run on a no-CAT radio: remember it for that radio.
        last = st.get(ka)
        if last and cur_ptt == "1" and cur_path and cur_path != paths.get(last):
            paths[last] = cur_path
        if nocat:
            path = paths.get(rigid)
            if not path and cur_path and cur_path not in paths.values():
                path = paths[rigid] = cur_path      # set by hand once: adopt it
            if not path:
                # Same chip, same Wine: the device known for this radio in the
                # other VARA modem is the same one.
                other = (st.get("fm_paths" if which == "hf" else "paths") or {}).get(rigid)
                if other:
                    path = paths[rigid] = other
            if kv not in st and cur_ptt != "1":
                st[kv] = {"ptt": cur_ptt, "chan": cur_chan}
            self._ini_set(ini, "Setup", "RA-Board PTT", "1")
            self._ini_set(ini, "Soundcard", "Channel", "1")
            if path:
                self._ini_set(ini, "Soundcard", "RA-Board Device Path", path)
                log.info("pool: %s RA-Board PTT on for %s (%s)", tag, rigid, path)
            else:
                # Never leave another radio's device in place: it would key that one.
                self._ini_set(ini, "Soundcard", "RA-Board Device Path", "")
                log.warning("pool: %s RA-Board PTT on for %s but no device known yet", tag, rigid)
                msg = (tag + " PTT for %s\n\nThis radio is keyed through its sound "
                       "interface (RA-Board PTT).\n\nOne time only: in VARA, Settings > "
                       "SoundCard, pick this interface in the RA-Board PTT list. "
                       "It is remembered for this radio from then on."
                       % (info.get("model_name") or rigid))
                try:
                    subprocess.Popen(["zenity", "--info", "--width=430",
                                      "--title=LiaisonOS", "--text=" + msg])
                except Exception:
                    pass
            st[ka] = rigid
        else:
            prev = st.pop(kv, None)
            if cur_ptt == "1":
                self._ini_set(ini, "Setup", "RA-Board PTT",
                              (prev or {}).get("ptt") or "0")
                if prev and prev.get("chan") is not None:
                    self._ini_set(ini, "Soundcard", "Channel", prev["chan"])
                log.info("pool: %s RA-Board PTT off for %s", tag, rigid)
            st[ka] = None
        try:
            os.makedirs(os.path.dirname(store), exist_ok=True)
            json.dump(st, open(store, "w"), indent=1)
        except OSError as e:
            log.warning("pool: cannot write %s: %s", store, e)

    def _read_vara_soundcard(self, which):
        inn = outn = None
        try:
            for ln in open(self._vara_ini(which), encoding="latin-1", errors="replace"):
                s = ln.rstrip("\r\n")
                if s.startswith("Input Device Name="):   inn = s.split("=", 1)[1]
                elif s.startswith("Output Device Name="): outn = s.split("=", 1)[1]
        except Exception: pass
        return inn, outn

    def _vara_audio_post(self, info, which, capture_needed):
        """Capture case: ask the operator to set VARA's Soundcard to THIS rig's
        USB device, then read VARA's ini back and store it for silent replay."""
        if not capture_needed:
            return
        model = info.get("model") or info["rigid"]
        msg = ("VARA %s audio for %s\n\n"
               "In VARA: Settings > Soundcard — pick this rig's USB Input and "
               "Output, then Save.\n\n"
               "Click Saved when done (remembered next time)."
               % (which.upper(), model))
        try:
            subprocess.run(["zenity", "--info", "--width=430", "--ok-label=Saved",
                            "--title=LiaisonOS VARA audio",
                            "--text", msg], timeout=900)
        except Exception as e:
            log.warning("pool: vara-audio dialog failed (%s) - VARA keeps its "
                        "own setting", e)
            return
        inn, outn = self._read_vara_soundcard(which)
        if inn and outn:
            try:
                data = json.load(open(self._vara_audio_store()))
            except Exception:
                data = {}
            data[info["rigid"]] = {"in": inn, "out": outn,
                                   "sig": self._vara_audio_sig()}
            try:
                os.makedirs(os.path.dirname(self._vara_audio_store()), exist_ok=True)
                json.dump(data, open(self._vara_audio_store(), "w"), indent=2)
                log.info("pool: VARA %s audio captured for %s: %s / %s",
                         which, info["rigid"], inn, outn)
            except Exception as e:
                log.warning("pool: vara-audio store write: %s", e)

    def _spawn_rigctld(self, info, port):
        """Start THIS radio's rig daemon and PROVE it is this radio's: the port
        was free before, the process we started is alive, and it is the one
        answering on that port. Anything else stops the start, with the reason
        on screen - a mode must never talk to another radio's daemon."""
        rigid = info.get("rigid", "?")
        if not self._port_free(port):
            self._rig_daemon_fail(rigid, port, "that port is already in use by another program "
                                               "(another radio's rig daemon?)")
        proc = self._spawn_rigctld_raw(info, port)
        # rigctld talks to the radio BEFORE it listens. A radio that is switched
        # off makes it wait out every timeout first (it then carries on, "because
        # it may be powered off"), so it is given the time for that; a daemon
        # that has DIED is noticed at once, whatever the limit.
        limit = 45.0
        deadline = time.monotonic() + limit
        while True:
            code = proc.poll()
            if code is not None:
                self._rig_daemon_fail(rigid, port, "it stopped at once (exit code %s): the radio's device "
                                                   "may be in use, or its Hamlib settings are wrong" % code)
            try:
                socket.create_connection(("127.0.0.1", int(port)), timeout=0.3).close()
                break                                      # something answers on the port
            except OSError:
                pass
            if time.monotonic() > deadline:
                try: proc.kill()
                except Exception: pass
                self._rig_daemon_fail(rigid, port, "it did not open its port within %d seconds" % int(limit))
            time.sleep(0.05)                               # looking again at the real condition
        # "Something answers" is not enough: rigctld lets several daemons share a
        # port. The ONLY listener on it must be the process started here.
        others = [p for p in self._listeners_on(port) if p != proc.pid]
        if others:
            try: proc.kill()
            except Exception: pass
            self._rig_daemon_fail(rigid, port, "another program (process %s) is also listening on that port"
                                               % ", ".join(str(p) for p in others))
        return proc

    def _listeners_on(self, port):
        """Process numbers listening on this TCP port (ours are all visible to
        us). Empty when it cannot be read - then the earlier checks stand."""
        try:
            out = subprocess.run(["ss", "-H", "-ltnp", "sport = :%d" % int(port)],
                                 capture_output=True, text=True, timeout=4).stdout
        except Exception:
            return []
        return sorted({int(x) for x in re.findall(r"pid=(\d+)", out)})

    def _spawn_rigctld_raw(self, info, port):
        if not info.get("dev"):
            # No CAT serial port: a dummy rigctld (Hamlib model 1), so every app
            # that expects rig control gets an answer. It keys nothing; PTT is
            # the interface's VOX. Same idea as the 2.x "VOX device" rigctld.
            cmd = [RIGCTLD, "-m", "1", "-t", str(port)]
            # A DigiRig Lite keys the radio through its sound chip (GPIO3). Hamlib
            # drives that line itself, so every app that keys through rigctld
            # (WSJT-X, JS8Call, Direwolf, Pat...) keys the radio like on a CAT rig.
            # Only for the apps proven with it (WSJT-X, JS8Call). Direwolf modes
            # (Mesh25, YAAC, packet) keep the 2.5.2 behaviour on a Lite - a plain
            # dummy rigctld, keyed by the interface's VOX - which is what worked
            # there; chip PTT under Direwolf made an HT key on and off (12-24).
            if not info.get("chip_ptt"):
                log.info("pool: rigctld (dummy, no CAT, VOX) %s: %s", info["rigid"], " ".join(cmd))
                return subprocess.Popen(cmd)
            hid = self._card_hidraw(info["card"]) if info.get("card") is not None else None
            if hid and os.access(hid, os.R_OK | os.W_OK):
                cmd += ["-p", hid, "-P", "CM108", "-C", "ptt_bitnum=2"]
            else:
                why = ("its PTT control (%s) is not accessible to this user" % hid) if hid \
                      else "no PTT control found on its sound interface"
                log.warning("pool: %s: %s - no PTT through rigctld", info["rigid"], why)
                try:
                    subprocess.Popen(["zenity", "--warning", "--width=430", "--title=LiaisonOS",
                                      "--text=%s: %s.\n\nThe mode starts, but it cannot key "
                                      "the radio (VOX only)." % (info["rigid"], why)])
                except Exception:
                    pass
            log.info("pool: rigctld (dummy, no CAT) %s: %s", info["rigid"], " ".join(cmd))
            return subprocess.Popen(cmd)
        cmd = [RIGCTLD, "-m", str(info["model"]), "-r", info["dev"],
               "-t", str(port), "-P", info["ptt"]]
        if info["baud"]: cmd += ["-s", str(info["baud"])]
        # The radio profile's own Hamlib options (rigctrl.conf, for example
        # rts_state=OFF so that opening the port does not key the radio). Radio
        # Config's Test CAT applies them; a mode must run with the same ones.
        if info.get("conf"): cmd += ["--set-conf=" + info["conf"]]
        log.info("pool: rigctld %s: %s", info["rigid"], " ".join(cmd))
        return subprocess.Popen(cmd)

    def _stop_baseline_rigctld(self):
        """NO-OP. The pool NEVER stops the shared rigctld.service any more.
        Stopping it (even as the first mode) killed whatever CAT/QSY rides the
        baseline -- that was the 'lose rigctld when VarAC runs' bug. Each mode
        runs its OWN per-rig rigctld on its OWN /dev/cat-<id> (distinct devices),
        so the baseline never needs yanking. Kept as a method so the start paths
        don't need editing."""
        return

    def _rigctld_set_width(self, port, width):
        """Set the filter width on THIS rig, through its own rigctld. (The old
        'set-radio-width' action talks to the shared rigctld on 4532, which on
        a multi-rig station may be a different radio.) Best-effort."""
        from .rig_client import RigClient
        rc = RigClient(port=int(port))
        try:
            rc.refresh()
            if not rc.mode_raw:
                log.warning("pool: width: could not read mode on rigctld :%d", port)
                return False
            ok = rc.set_mode(rc.mode_raw, int(width))
            log.info("pool: width %s (mode %s) on rigctld :%d -> %s",
                     width, rc.mode_raw, port, ok)
            return bool(ok)
        finally:
            try: rc.close()
            except Exception: pass

    def _rig_band(self, port):
        """The band THIS radio is on right now ("40m", "2m", ...), read from its
        own rig daemon. '' when it cannot be read (no CAT, daemon not ready)."""
        if not port:
            return ""
        try:
            from .rig_client import _freq_to_band
        except Exception:
            return ""
        for _ in range(6):                       # the daemon may still be opening the radio
            try:
                with socket.create_connection(("127.0.0.1", int(port)), timeout=2) as c:
                    c.sendall(b"f\n")
                    c.settimeout(3)
                    first = c.recv(64).decode("ascii", "replace").split()
                hz = int(first[0]) if first and first[0].lstrip("-").isdigit() else 0
                if hz > 0:
                    return _freq_to_band(hz) or ""
            except (OSError, ValueError):
                pass
            time.sleep(0.5)
        return ""

    def _qtpat_cmd(self, port, modem):
        """QtPatWinlink for this radio: its station list opens FILTERED to the
        band the radio is on (as in 2.x), so the operator is not offered - and
        does not tune the radio to - stations on another band by mistake."""
        cmd = ["/usr/local/bin/QtPatWinlink", "--modem", modem]
        band = self._rig_band(port)
        if band:
            cmd += ["--band", band]
            log.info("pool: QtPatWinlink band filter = %s (rig daemon :%s)", band, port)
        else:
            log.warning("pool: could not read the radio's band on :%s - QtPatWinlink "
                        "opens with no band filter", port)
        return cmd

    def _rigctld_qsy(self, port, freq_hz):
        """Set the rig's dial frequency via its own rigctld (F <hz>). Used for
        scheduled missions, which must land on the mission freq BEFORE Pat
        auto-connects. Best-effort."""
        try:
            s = socket.create_connection(("127.0.0.1", port), timeout=5)
            s.sendall(("F %d\n" % int(freq_hz)).encode())
            s.recv(64); s.close()
            log.info("pool: QSY %.1f kHz on rigctld :%d", freq_hz / 1000.0, port)
            return True
        except Exception as e:
            log.warning("pool: QSY %s Hz on :%d failed: %s", freq_hz, port, e)
            return False

    def _callsign(self):
        try:
            return json.load(open(os.path.expanduser(
                "~/.config/liaisonos/user.json"))).get("callsign", "N0CALL")
        except Exception:
            return "N0CALL"

    def _touch(self):
        # "on"/"off" for an app's --touch option, from the operator profile
        # (same source and same words as mode_engine's {touch-mode}).
        try:
            return "on" if json.load(open(os.path.expanduser(
                "~/.config/liaisonos/user.json"))).get("touch_mode", False) else "off"
        except Exception:
            return "off"

    # ---- resolve a mode to an AVAILABLE rig (busy = rigs this engine runs) ----
    def _mode_bands(self, mode):
        p = "/opt/liaisonos/conf/modes.d/%s.json" % mode
        try: return json.load(open(p)).get("requires_bands", [])
        except Exception: return []

    def _mode_prefers(self, mode):
        """Bands a mode is USUALLY run on (mode json "prefers_bands"). Only an
        ordering hint for the rig picker — never excludes a rig."""
        p = "/opt/liaisonos/conf/modes.d/%s.json" % mode
        try: return json.load(open(p)).get("prefers_bands", []) or []
        except Exception: return []

    # ---- per-rig CAT links (/dev/cat-<rigid>) self-heal ----
    _heal_ts = 0.0
    _heal_lock = threading.Lock()

    @staticmethod
    def _rig_enabled(r):
        """Radio Config's per-radio switch. A disabled radio keeps its settings
        but is not part of the pool (missing field = enabled)."""
        return (r or {}).get("enabled", True) is not False

    def _usb_present(self, usb):
        """True if the rig's bound USB serial adapter is physically plugged in
        (matched by serial / by-id name in /dev/serial/by-id)."""
        ser = (usb.get("serial") or "").strip()
        want = os.path.basename((usb.get("by_id") or "").strip())
        try:
            names = os.listdir("/dev/serial/by-id")
        except OSError:
            return False
        return any((ser and ser in n) or (want and want == n) for n in names)

    def _missing_links(self):
        """Bound USB rigs that are plugged in but have no /dev/cat-<rigid>."""
        out = []
        for f in sorted(glob.glob(RD + "/*.json")):
            b = os.path.basename(f)
            if b.startswith("active-radio"): continue
            try: r = json.load(open(f))
            except Exception: continue
            rid = r.get("id", b[:-5])
            if not self._rig_enabled(r): continue
            if (r.get("usb") and not os.path.exists("/dev/cat-" + rid)
                    and self._usb_present(r["usb"])):
                out.append(rid)
        return out

    def _unplugged_rigs(self):
        """Rigs bound to a USB adapter that is NOT on the bus right now. The
        dashboard uses this to refuse/ask instead of silently starting a mode
        on another rig or on the legacy /dev/et-cat."""
        out = []
        for f in sorted(glob.glob(RD + "/*.json")):
            b = os.path.basename(f)
            if b.startswith("active-radio"): continue
            try: r = json.load(open(f))
            except Exception: continue
            if not self._rig_enabled(r): continue
            if r.get("usb") and not self._usb_present(r["usb"]):
                out.append({"id": r.get("id", b[:-5]), "model": r.get("model", ""),
                            "bands": r.get("bands", []),
                            "kind": "kiss" if r.get("kiss_usb") else "usb"})
            elif (not r.get("usb") and (r.get("audio_usb") or {}).get("port_path")
                  and self._audio_usb_card(r["audio_usb"]) is None):
                out.append({"id": r.get("id", b[:-5]), "model": r.get("model", ""),
                            "bands": r.get("bands", []), "kind": "usb"})
        return out

    def _unplugged_for(self, mode, req):
        """Unplugged radios that COULD have run this mode - the only ones worth
        mentioning to the operator. An unplugged VHF handheld has nothing to do
        with an HF mode, and a KISS-TNC radio nothing with a sound-card mode."""
        out = []
        for r in self._unplugged_rigs():
            if r.get("kind") == "kiss" and not self._kiss_capable(mode):
                continue
            if not self._bands_ok(req, r.get("bands")):
                continue
            out.append({"id": r["id"], "model": r["model"]})
        return out

    def _apply_rig_bind(self):
        with self._heal_lock:
            try:
                p = subprocess.run(["sudo", "-n", "/opt/liaisonos/bin/li-rig-bind.py",
                                    "--apply"], capture_output=True, text=True,
                                   timeout=20)
                if p.returncode != 0:
                    log.error("pool: li-rig-bind --apply FAILED rc=%s: %s",
                              p.returncode, (p.stderr or p.stdout).strip())
                else:
                    log.info("pool: rebuilt per-rig CAT links (li-rig-bind --apply)")
            except Exception as e:
                log.error("pool: li-rig-bind --apply error: %s", e)

    def _ensure_rig_links(self, wait_for=None):
        """Rebuild missing /dev/cat-<rigid> links. With wait_for=<rigid> it runs
        inline and waits for that rig's link; otherwise it kicks the rebuild in
        the background so a dashboard resolve never blocks."""
        miss = self._missing_links()
        if not miss or (wait_for and wait_for not in miss):
            return
        if wait_for:
            self._apply_rig_bind()
            for _ in range(30):                 # poll the real condition, ~6 s
                if os.path.exists("/dev/cat-" + wait_for): return
                time.sleep(0.2)
            return
        now = time.time()
        if now - PoolEngine._heal_ts < 20:      # one background attempt per 20 s
            return
        PoolEngine._heal_ts = now
        threading.Thread(target=self._apply_rig_bind, daemon=True).start()

    def _bound_rigs(self):
        rigs = []
        self._ensure_rig_links()
        paired = self._paired_bt()
        paired_names = {n.lower() for _, n in paired}
        paired_macs = {m.upper() for m, _ in paired}
        for f in sorted(glob.glob(RD + "/*.json")):
            b = os.path.basename(f)
            if b.startswith("active-radio"): continue
            try: r = json.load(open(f))
            except Exception: continue
            rid = r.get("id", b[:-5])
            if not self._rig_enabled(r): continue      # switched off in Radio Config
            # USB CAT rig: bound = usb block + live /dev/cat-<id>.
            if r.get("usb") and (os.path.exists("/dev/cat-" + rid)
                                 or self._usb_present(r["usb"])):
                rigs.append({"id": rid, "model": r.get("model", ""),
                             "bands": r.get("bands", []),
                             "kind": "kiss" if r.get("kiss_usb") else "usb"})
            # No-CAT radio: bound by its sound interface, present when that card
            # is on its USB port.
            elif (r.get("audio_usb") or {}).get("port_path") and not r.get("usb"):
                if self._audio_usb_card(r["audio_usb"]) is not None:
                    rigs.append({"id": rid, "model": r.get("model", ""),
                                 "bands": r.get("bands", []), "kind": "usb"})
            # USB KISS TNC radio: in the pool when its captured adapter is plugged.
            elif r.get("kiss_usb"):
                pass      # no USB device picked for it: not bound, not offered
            # BT HT: bound = bluetooth block whose MAC/name is paired now.
            elif r.get("bluetooth"):
                bt = r["bluetooth"]
                name = (bt.get("deviceName") or "").lower()
                mac = (bt.get("mac") or "").upper()
                if mac and mac in paired_macs:      # bound by MAC only, never by name
                    rigs.append({"id": rid, "model": r.get("model", ""),
                                 "bands": r.get("bands", []), "kind": "bt"})
        return rigs

    def _poolable(self, mode):
        """True if this engine has a per-rig dispatch for the mode."""
        return (mode.startswith("chat-mesh25") or mode in self.VARA_MODES
                or mode in ("js8call", "ft8", "fldigi", "yaac", "aprs-digipeater", "aprs-beacon", "bbs-client-qttermtcp", "bbs-client-paracon", "bbs-server", "direwolf-tnc", "packet-digipeater", "qtscanner",
                            "winlink-packet", "winlink-ardop",
                            "winlink-data2g", "winlink-mercury"))

    def _modem_bands(self, modem):
        """A BBS/QtTermTCP modem choice dictates the band: VARA-HF / 300bd =
        HF; VARA-FM / 1200 / 9600 = VHF/UHF. Empty = fall back to the mode's
        own requires_bands."""
        if modem in ("vara-hf", "300", "data2g", "mercury"): return ["HF"]
        if modem in ("vara-fm", "1200", "9600"): return ["VHF", "UHF"]
        return []

    def _bt_capable(self, mode):
        """Modes a Bluetooth HT can run: the ones wired to the HT's own KISS
        TNC. Everything else needs a USB rig (sound card / CAT)."""
        return mode.startswith("chat-mesh25") or mode in ("yaac", "aprs-beacon")

    def _kiss_capable(self, mode):
        """Modes that can run on a radio's own KISS TNC over USB."""
        return mode.startswith("chat-mesh25") or mode == "yaac"

    @staticmethod
    def _bands_ok(req, bands):
        """True if a radio whose ticked bands are `bands` may run a mode that
        needs one of `req`. No requirement -> any radio. A requirement and no
        ticked band in common (or none ticked at all) -> no."""
        if not req:
            return True
        return bool(set(req) & set(bands or []))

    def _rig_bands(self, rigid):
        for suffix in (".json", ".bt.json"):
            try:
                return json.load(open(os.path.join(RD, rigid + suffix))).get("bands") or []
            except Exception:
                continue
        return []

    def resolve(self, mode, modem=None):
        req = self._modem_bands(modem) or self._mode_bands(mode)
        rigs = self._bound_rigs()
        if not self._kiss_capable(mode):
            rigs = [r for r in rigs if r.get("kind") != "kiss"]
        # A Bluetooth HT is never offered for a mode it cannot run (VarAC,
        # Winlink, JS8Call, ...): it would only be refused at start.
        if not self._bt_capable(mode):
            rigs = [r for r in rigs if r.get("kind") != "bt"]
        # The bands ticked for a radio in Radio Config are a GATE (2026-12-27):
        # a mode that needs a band is only offered - and only started - on a
        # radio enabled for that band. A radio with the band unticked (wrong
        # antenna, no antenna, not that kind of radio) must never be keyed
        # there: it can damage the rig. A mode that needs no particular band
        # (WSJT-X, Fldigi, the scanner...) is offered on every bound radio.
        cap = [r for r in rigs if self._bands_ok(req, r.get("bands"))]
        # Ordering hint: rigs whose bands fit what the mode is usually run on
        # come first in the picker (e.g. the HF rig for JS8Call / WSJT-X).
        pref = set(self._mode_prefers(mode))
        if pref:
            cap = sorted(cap, key=lambda r: 0 if pref & set(r.get("bands") or []) else 1)
        with self._lock:
            busy = dict(self._rigs)
        free = [r for r in cap if r["id"] not in busy]
        return {
            "mode": mode, "poolable": self._poolable(mode),
            "requires_bands": req, "pool": rigs, "capable": cap,
            "free": free, "unplugged": self._unplugged_for(mode, req),
            "busy": [{"id": r["id"], "model": r["model"],
                      "running_mode": busy[r["id"]]["mode"]}
                     for r in cap if r["id"] in busy],
            "auto": free[0]["id"] if len(free) == 1 else None,
            "needs_pick": len(free) > 1, "none_free": len(free) == 0,
        }

    # ---- public API ----
    def _rig_model(self, rid):
        for suffix in (".json", ".bt.json"):   # BT profiles are <id>.bt.json
            try:
                return json.load(open(os.path.join(RD, rid + suffix))).get("model", "")
            except Exception:
                continue
        return ""

    def _app_name(self, mode):
        """The real application name, not the verbose mode-JSON label."""
        if mode.startswith("chat-mesh25"): return "Mesh25"
        if mode in ("varac", "varac-beta"): return "VarAC"
        if mode == "winlink-vara-hf": return "Pat VARA HF"
        if mode == "winlink-vara-fm": return "Pat VARA FM"
        if mode == "winlink-packet": return "Pat Packet"
        if mode == "winlink-ardop": return "Pat ARDOP"
        if mode == "winlink-data2g": return "Pat Data2G"
        if mode == "winlink-mercury": return "Pat Mercury"
        if mode == "vara-hf": return "VARA HF"
        if mode == "vara-fm": return "VARA FM"
        if mode == "mercury": return "Mercury"
        if mode == "js8call": return "JS8Call"
        if mode == "ft8": return "FT8"
        if mode == "fldigi": return "fldigi"
        if mode == "yaac": return "YAAC"
        if mode == "aprs-digipeater": return "APRS Digi"
        if mode == "aprs-beacon": return "APRS Beacon"
        if mode == "bbs-client-qttermtcp": return "QtTermTCP"
        if mode == "bbs-client-paracon": return "Paracon"
        if mode == "bbs-server": return "LinBPQ"
        if mode == "direwolf-tnc": return "Direwolf TNC"
        if mode == "packet-digipeater": return "Packet Digi"
        if mode == "qtscanner": return "QtScanner"
        return mode

    def status(self):
        with self._lock:
            return {rid: {"mode": s["mode"], "rigctld_port": s["rigctld_port"],
                          "model": self._rig_model(rid),
                          "app": self._app_name(s["mode"])}
                    for rid, s in self._rigs.items()}

    def start(self, mode, rigid, modem=None, mission=None):
        with self._lock:
            if rigid in self._rigs:
                return False, "rig %s already running %s" % (rigid, self._rigs[rigid]["mode"])
            starting = self.__dict__.setdefault("_starting", set())
            if rigid in starting:
                return False, "rig %s is already being started" % rigid
            starting.add(rigid)
            self.__dict__.setdefault("_port_claims", {}).pop(rigid, None)   # a fresh choice for this start
        try:
            return self._start_locked_out(mode, rigid, modem, mission)
        finally:
            with self._lock:
                failed = rigid not in self._rigs
                claimed = self._port_claims.get(rigid)
                others_starting = bool(self._starting - {rigid})
            if failed:
                # The start ended with no mode running on this radio. Whatever
                # was already started FOR it must not stay behind: a leftover
                # rig daemon or Direwolf keeps the radio's serial port and
                # sound card, and the next start on this radio fails on them.
                try:
                    self._sweep_failed_start(rigid, claimed, others_starting)
                except Exception as e:
                    log.warning("pool: clean-up after the failed start on %s: %s", rigid, e)
            with self._lock:
                self._starting.discard(rigid)
                if rigid not in self._rigs:               # the start failed: give the port back
                    self._port_claims.pop(rigid, None)

    # Every Direwolf config file name a start can write for a radio.
    _DW_TAGS = ("", "digi-", "bbs-", "paracon-", "bbssrv-", "pktdigi-", "winlink-",
                "tnc-", "beacon-", "aprs-")

    def _sweep_failed_start(self, rigid, claimed_port, others_starting):
        """Stop the helper programs a FAILED start left running for this radio:
        its rig daemon, its Direwolf, its Bluetooth KISS bridge. A program is
        only stopped when it is tied to THIS radio (its serial device, its own
        Direwolf config file, its rig daemon port) and belongs to no running
        mode, so another radio is never touched."""
        with self._lock:
            owned = set()
            for st in self._rigs.values():
                for p in st.get("procs", []):
                    try: owned.add(int(p.pid))
                    except Exception: pass
        me = os.getpid()
        confs = {os.path.expanduser("~/.config/liaisonos/pool-%s-%sdirewolf.conf" % (rigid, t))
                 for t in self._DW_TAGS}
        try:
            out = subprocess.run(["pgrep", "-a", "rigctld|direwolf|socat"],
                                 capture_output=True, text=True, timeout=5).stdout
        except Exception as e:
            log.warning("pool: cannot list helper programs: %s", e); return
        def mine(pid):
            for _ in range(8):                             # up the parent chain
                try: pid = int(_read("/proc/%d/stat" % pid).rsplit(")", 1)[1].split()[1])
                except Exception: return False
                if pid == me: return True
                if pid <= 1: return False
            return False
        victims = []
        for ln in out.splitlines():
            a = ln.split()
            if len(a) < 2 or not a[0].isdigit(): continue
            pid = int(a[0]); name = os.path.basename(a[1]); args = a[2:]
            if pid in owned or pid == me: continue
            # Only what the supervisor itself started (directly, or inside a
            # terminal window it opened). A rig daemon started by anything else
            # - Radio Config's Test CAT / Test PTT - is never touched.
            if not mine(pid): continue
            def after(flag):
                return args[args.index(flag) + 1] if flag in args[:-1] else None
            if name == "rigctld":
                if after("-r") == "/dev/cat-" + rigid:
                    victims.append((pid, "rig daemon", None))
                elif after("-r") is None and claimed_port and after("-t") == str(claimed_port):
                    victims.append((pid, "rig daemon (no CAT)", None))
            elif name == "direwolf":
                if after("-c") in confs:
                    victims.append((pid, "Direwolf", None))
            elif name == "socat" and not others_starting:
                # a KISS bridge belongs to no radio by name: it is this start's
                # when the supervisor started it and no running mode holds it
                m = re.search(r"FILE:/dev/rfcomm(\d+)", ln)
                if m:
                    victims.append((pid, "Bluetooth KISS bridge", int(m.group(1))))
        for pid, what, rf in victims:
            log.warning("pool: failed start on %s left its %s running (process %d) - stopping it",
                        rigid, what, pid)
            for sig, limit in ((signal.SIGTERM, 4.0), (signal.SIGKILL, 3.0)):
                try: os.kill(pid, sig)
                except OSError: break
                deadline = time.monotonic() + limit
                gone = False
                while time.monotonic() < deadline:
                    try:
                        if os.waitpid(pid, os.WNOHANG)[0] == pid: gone = True
                    except ChildProcessError:
                        gone = not os.path.exists("/proc/%d" % pid)
                    except OSError:
                        gone = True
                    if not gone:
                        st = _read("/proc/%d/stat" % pid)
                        gone = (not st) or st.rsplit(")", 1)[-1].split()[:1] == ["Z"]
                    if gone: break
                    time.sleep(0.05)                       # looking again at the real condition
                if gone: break
            if rf is not None:
                subprocess.run(["sudo", "rfcomm", "release", str(rf)], stderr=subprocess.DEVNULL)
        if victims:
            log.warning("pool: %d leftover helper program(s) of %s stopped - the radio is free",
                        len(victims), rigid)

    def _start_locked_out(self, mode, rigid, modem=None, mission=None):
        info, err = self.resolve_rig(rigid)
        if info is None: return False, err
        req = self._modem_bands(modem) or self._mode_bands(mode)
        have = self._rig_bands(rigid)
        if not self._bands_ok(req, have):
            name = self._rig_model(rigid) or rigid
            msg = ("%s was NOT started on %s: this mode needs %s, and that radio %s. "
                   "If the radio and its antenna are ready for %s, tick the band in "
                   "Radio Config; otherwise use another radio."
                   % (self._app_name(mode) or mode, name, "/".join(req),
                      ("is enabled for %s only" % "/".join(have)) if have
                      else "has no band ticked", "/".join(req)))
            log.warning("pool: %s", msg)
            try:
                subprocess.Popen(["notify-send", "-u", "critical", "-i", "dialog-error",
                                  "LiaisonOS - wrong band for this radio", msg])
            except Exception:
                pass
            return False, msg
        # Bluetooth HTs run the modes wired for the HT's own KISS TNC. The
        # Direwolf-digipeat modes still need a USB rig and would fault on BT info.
        if info.get("kind") == "kiss" and not self._kiss_capable(mode):
            return False, ("A USB KISS TNC radio runs Mesh25 / YAAC — '%s' needs "
                           "a rig with a sound card interface." % mode)
        if info.get("kind") == "bt":
            if not self._bt_capable(mode):
                return False, ("Bluetooth HT runs Mesh25 / APRS (YAAC) / APRS "
                               "Beacon — '%s' needs a USB rig (its digipeat/TNC "
                               "is Direwolf, which can't run on the HT)." % mode)
        # Set the ALSA mixer levels for a USB rig's sound card before launching
        # the app. The legacy single-mode path did this via the mode's
        # 'audio-config' pre_start action; the pool start path must do it too, or
        # speaker/mic are left wherever they were (regression fix 2026-12-22).
        if info.get("kind") == "usb":
            try: self._rig_mixer(info)
            except Exception as e: log.warning("pool: mixer setup failed: %s", e)
        try:
            if mode.startswith("chat-mesh25"):
                return self._start_mesh25(mode, info)
            if mode == "js8call":
                return self._start_js8call(mode, info)
            if mode == "ft8":
                return self._start_ft8(mode, info)
            if mode == "fldigi":
                return self._start_fldigi(mode, info)
            if mode == "yaac":
                return self._start_aprs(mode, info)
            if mode == "aprs-digipeater":
                return self._start_aprs_digipeater(mode, info)
            if mode == "aprs-beacon":
                return self._start_aprs_beacon(mode, info)
            if mode == "bbs-client-qttermtcp":
                return self._start_bbs(mode, info, modem)
            if mode == "bbs-client-paracon":
                return self._start_paracon(mode, info, modem)
            if mode == "bbs-server":
                return self._start_linbpq(mode, info, modem)
            if mode == "direwolf-tnc":
                return self._start_direwolf_tnc(mode, info)
            if mode == "packet-digipeater":
                return self._start_packet_digipeater(mode, info)
            if mode == "qtscanner":
                return self._start_qtscanner(mode, info)
            if mode == "varac-beta":
                return self._start_varac_beta(mode, info)
            if mode == "varac":
                return self._start_varac(mode, info)
            if mode in ("winlink-vara-hf", "winlink-vara-fm"):
                return self._start_winlink_vara(mode, info, mission)
            if mode == "winlink-packet":
                return self._start_winlink_packet(mode, info)
            if mode == "winlink-ardop":
                return self._start_winlink_ardop(mode, info)
            if mode == "winlink-data2g":
                return self._start_winlink_data2g(mode, info)
            if mode == "winlink-mercury":
                return self._start_winlink_mercury(mode, info)
            if mode in ("vara-hf", "vara-fm"):
                return self._start_vara_modem(mode, info)
            if mode == "mercury":
                return self._start_mercury_modem(mode, info)
            if not self._poolable(mode):
                return False, "mode '%s' not pool-capable yet" % mode
            return False, "mode '%s' has no dispatch" % mode
        except Exception as e:
            self.stop(rigid)
            return False, "pool start failed: %s" % e

    def _register(self, rigid, mode, port, procs, conf=None, app_idx=-1,
                  vara=False, rfcomm=None):
        with self._lock:
            self._rigs[rigid] = {"mode": mode, "procs": procs,
                                 "app": procs[app_idx],      # the program the operator sees
                                 "rigctld_port": port, "conf": conf,
                                 "vara": vara, "rfcomm": rfcomm}
        # watch the app process; release when it exits (operator closed it)
        threading.Thread(target=self._watch, args=(rigid, procs[app_idx]),
                         daemon=True).start()

    def _watch(self, rigid, app):
        try: app.wait()
        except Exception: pass
        log.info("pool: app for %s exited -> releasing", rigid)
        self.stop(rigid)

    def _vara_exes(self, mode):
        """The Wine exe(s) a mode owns, for a PER-RIG kill on stop (never the
        other rig's). VARA-HF family is a singleton (one VARA.exe), FM is its
        own VARAFM.exe, so killing by exe is rig-safe."""
        if mode == "varac-beta": return []   # native app + its own modem watchdog: stopped as processes
        if mode == "varac": return ["VarAC.exe", "VARA.exe"]
        if mode.endswith("fm"): return ["VARAFM.exe"]
        if mode.endswith("hf"): return ["VARA.exe"]
        if mode in ("mercury", "winlink-mercury"): return ["mercury"]
        if mode == "winlink-data2g": return ["data2g-host", "data2g-gui"]
        return []

    def stop(self, rigid):
        with self._lock:
            s = self._rigs.pop(rigid, None)
            # its port is free again - unless this radio is in the middle of a
            # start: then the port stays its own until that start ends
            if rigid not in self.__dict__.setdefault("_starting", set()):
                self.__dict__.setdefault("_port_claims", {}).pop(rigid, None)
        if not s: return False, "rig %s not running" % rigid
        is_vara = s["mode"] in self.VARA_MODES or s.get("vara")
        if s["mode"] == "varac-beta":
            # Tell the app and the modem watchdog to stop BEFORE any Wine
            # process is killed: a watchdog that sees its modem die first
            # would pop "modem STOPPED" on a normal stop.
            for p in s["procs"]:
                try: p.terminate()
                except Exception: pass
            for p in s["procs"]:
                try: p.wait(timeout=5)
                except Exception: pass
        if is_vara:
            # Per-rig only: kill THIS mode's own Wine exe(s). The old blanket
            # name list + global `wineserver -k` killed the OTHER rig's
            # VarAC/VARA. Only nuke wineserver when NO other Wine/VARA rig runs.
            for e in self._vara_exes(s["mode"]):
                subprocess.run(["pkill", "-f", e], stderr=subprocess.DEVNULL)
            with self._lock:
                others_wine = any(st["mode"] in self.VARA_MODES or st.get("vara")
                                  for st in self._rigs.values())
            if not others_wine:
                subprocess.run(["wineserver", "-k"], stderr=subprocess.DEVNULL)
        # Closing order. The APP goes first, and we wait for ITS PROCESS to be
        # really gone - no fixed delay: the instant it has exited (at once if
        # the operator closed it himself) the rest is cleaned up. Only then the
        # helpers, the modem and - last started, first stopped - down to the rig
        # daemon, so the app never has its link to the radio cut under it and
        # the rig daemon is never stopped in the middle of talking to the radio
        # for it. The time limits below are only a ceiling for a program that
        # does not answer; such a program is killed.
        def _gone(proc, limit):
            try:
                if proc.poll() is None: proc.terminate()
            except Exception: pass
            try:
                proc.wait(timeout=limit)
            except Exception:
                try:
                    proc.kill(); proc.wait(timeout=3)
                except Exception: pass
        app = s.get("app")
        if app is not None:
            _gone(app, 8)
        for p in reversed([x for x in s["procs"] if x is not app]):
            _gone(p, 5)
        if s["mode"] == "varac-beta":
            # The modem watchdog was told to stop first (so it stays silent);
            # make sure the Wine modem itself is gone.
            subprocess.run(["pkill", "-f", "VARA.exe"], stderr=subprocess.DEVNULL)
        if is_vara:
            # The pool no longer stops the shared rigctld, so it must NOT restart
            # it either — a restart would grab a serial and disrupt a running
            # per-rig mode's CAT. Baseline is left entirely to the legacy path.
            pass
        rf = s.get("rfcomm")
        if rf is not None:
            # Bluetooth HT: drop the rfcomm binding so the next bind starts clean.
            subprocess.run(["sudo", "rfcomm", "release", str(rf)],
                           stderr=subprocess.DEVNULL)
        log.info("pool: released rig %s (%s)", rigid, s["mode"])
        return True, "rig %s freed" % rigid

    def stop_all(self):
        """Release every pooled rig — the dashboard STOP button's pool side."""
        with self._lock:
            rigids = list(self._rigs.keys())
        for rid in rigids:
            try: self.stop(rid)
            except Exception as e:
                log.warning("pool: stop_all %s: %s", rid, e)
        return len(rigids)

    # ---- per-mode dispatch (ports/audio per rig; no kill-all) ----
    def _mesh25_env(self, rigid):
        """Environment that makes Mesh25 run as THIS radio's own copy (its own
        net: own history, counters, map), or None when the installed Mesh25 is
        an older build that does not keep a copy's files apart - that one is
        started exactly as before, one net at a time."""
        import shutil
        exe = shutil.which("Mesh25") or "/usr/local/bin/Mesh25"
        try:
            st = os.stat(exe)
            key = (exe, st.st_mtime, st.st_size)
            if getattr(self, "_m25_key", None) != key:
                self._m25_key = key
                self._m25_named = b"MESH25_INSTANCE_LABEL" in open(exe, "rb").read()
        except OSError:
            self._m25_named = False
        if not self._m25_named:
            return None
        label = re.sub(r"\s*\([^)]*\)", "", self._rig_model(rigid) or "").strip() or rigid
        return dict(os.environ, MESH25_INSTANCE=rigid, MESH25_INSTANCE_LABEL=label)

    def _rig_freq_khz(self, port):
        """Frequency the radio is on, in kHz, asked through its own rigctld -
        or None when it does not answer. Mesh25 keeps its messages, map and
        settings per NET, and a net is its frequency."""
        try:
            r = subprocess.run(["rigctl", "-m", "2", "-r", "localhost:%d" % port, "f"],
                               capture_output=True, text=True, timeout=6)
            for line in r.stdout.splitlines():
                line = line.strip()
                if line.isdigit() and int(line) > 1000000:
                    return int(round(int(line) / 1000.0))
        except Exception:
            pass
        return None

    def _start_mesh25(self, mode, info):
        rigid = info["rigid"]
        m25env = self._mesh25_env(rigid)      # None = older Mesh25, unnamed as before
        # Radio's own KISS TNC over USB: Mesh25 reads the serial KISS directly
        # (no rigctld, no Direwolf, no sound card). Same as the 2.x USB mode.
        if info.get("kind") == "kiss":
            err = self._kiss_tnc_ready(info)
            if err:
                return False, err
            procs = [subprocess.Popen(["Mesh25", "--kiss", info["dev"],
                                       "--baud", str(info["baud"])], env=m25env)]
            self._register(rigid, mode, 0, procs, conf=None, app_idx=-1)
            return True, ("Mesh25 running on %s (USB KISS TNC %s @ %d)"
                          % (rigid, info["dev"], info["baud"]))
        # Bluetooth HT: the radio's built-in KISS TNC over rfcomm — no rigctld,
        # no Direwolf, no audio card. Mesh25 reads the serial KISS directly.
        if info.get("kind") == "bt":
            idx = self._rfcomm_idx()
            rfdev, err = self._bind_bt_rfcomm(info, idx)
            if not rfdev:
                return False, err
            procs = [subprocess.Popen(["Mesh25", "--kiss", rfdev], env=m25env)]
            self._register(rigid, mode, 0, procs, conf=None, app_idx=-1, rfcomm=idx)
            return True, "Mesh25 running on %s (Bluetooth KISS %s)" % (rigid, rfdev)
        port = self._rigctld_port(rigid, mode)
        kiss, agw = 8001, 8000
        if m25env is not None:
            # One Direwolf per radio: the first Mesh25 keeps the usual 8001/8000,
            # a second one (another radio, another net) takes the next free pair.
            for k, a in ((8001, 8000), (8201, 8200), (8211, 8210), (8221, 8220)):
                if not _port_up(k) and not _port_up(a):
                    kiss, agw = k, a; break
            else:
                return False, ("No free Direwolf port pair for a Mesh25 on %s - "
                               "too many packet modes are running." % rigid)
        elif _port_up(kiss):
            return False, ("Direwolf port %d is already in use by a mode on another radio. "
                           "This Mesh25 runs one net at a time - stop the other mode first." % kiss)
        procs = [self._spawn_rigctld(info, port)]; time.sleep(2)
        conf = os.path.expanduser("~/.config/liaisonos/pool-%s-direwolf.conf" % rigid)
        with open(conf, "w") as f:
            f.write("ADEVICE plughw:%d,0\nCHANNEL 0\nMYCALL %s\nMODEM 1200\n"
                    "TXDELAY 40\nTXTAIL 20\nDWAIT 30\n"
                    "PTT RIG 2 localhost:%d\nAGWPORT %d\nKISSPORT %d\n"
                    % (info["card"], self._callsign(), port, agw, kiss))
        procs.append(subprocess.Popen(["direwolf", "-c", conf, "-t", "0", "-p"]))
        for _ in range(30):
            if _port_up(kiss): break
            time.sleep(1)
        if not _port_up(kiss):
            for p in procs:
                try: p.kill()
                except Exception: pass
            return False, "direwolf KISS %d never came up" % kiss
        if m25env is not None:
            # This radio has CAT: it tells which net (frequency) it is on.
            # (A radio without CAT cannot: Mesh25 asks the operator, once.)
            net = self._rig_freq_khz(port)
            if net:
                m25env = dict(m25env, MESH25_NET=str(net), MESH25_NET_SOURCE="radio")
        procs.append(subprocess.Popen(["Mesh25", "--kiss", "kiss://localhost:%d" % kiss], env=m25env))
        self._register(rigid, mode, port, procs, conf, app_idx=-1)
        return True, "Mesh25 running on %s (rigctld %d, audio card%d, KISS %d)" % (
            rigid, port, info["card"], kiss)

    def _card_id(self, idx):
        """ALSA card id for a card index (e.g. 'Device', 'Device_1' for a
        2nd identical USB card — ALSA auto-suffixes duplicates, so this is a
        stable per-rig name)."""
        try:
            return open("/proc/asound/card%d/id" % idx).read().strip()
        except Exception:
            return None

    def _update_ini(self, path, updates, enc="utf-8"):
        """Replace `key=` lines in an INI, preserving everything else (Qt
        @Variant blobs, other sections). Keys not present are left alone."""
        try:
            lines = open(path, encoding=enc, errors="replace").read().splitlines(True)
        except OSError as e:
            log.warning("pool: cannot read %s: %s", path, e); return
        for i, ln in enumerate(lines):
            s = ln.lstrip()
            for k, v in updates.items():
                if s.startswith(k + "="):
                    pad = ln[:len(ln) - len(s)]
                    lines[i] = "%s%s=%s\n" % (pad, k, v); break
        try:
            open(path, "w", encoding=enc).write("".join(lines))
        except OSError as e:
            log.warning("pool: cannot write %s: %s", path, e)

    def _start_wsjtx_family(self, mode, info, ini_rel, app):
        # WSJT-X family (JS8Call, WSJT-X/FT8) — native, ALSA + rigctld NET.
        # Per-rig: own rigctld on /dev/cat-<rigid>, audio = the chosen rig's
        # card. Multi-band -> resolver offers every free rig, picker chooses.
        rigid = info["rigid"]; port = self._rigctld_port(rigid, mode)
        info["chip_ptt"] = True      # no-CAT radio: key through the sound chip
        procs = [self._spawn_rigctld(info, port)]; time.sleep(2)
        cid = self._card_id(info["card"])
        snd = ('"sysdefault:CARD=%s"' % cid) if cid else ('"plughw:%d,0"' % info["card"])
        # Same fixed per-rig sound name VARA uses, so every app shows the rig's
        # own name instead of the card id (ET_AUDIO / Device). Falls back to the
        # card id above if the name cannot be written.
        try:
            name = self._rig_sound_name(rigid)
            self._asoundrc_set(name, int(info["card"]), self._rig_model(rigid))
            snd = '"%s"' % name; cid = name
        except Exception as e:
            log.error("pool: per-rig sound name for %s failed (%s) — using %s",
                      rigid, e, snd)
        # One copy PER RADIO: the program is started under the radio's name
        # (its own "--rig-name"), which gives it its own settings file, its own
        # log folder and its own "already running" check - so the same mode can
        # run on two radios at once. The radio's settings file is made, the
        # first time, from the operator's current one: nothing starts blank,
        # and the current file is left as it is.
        import shutil
        base_ini = os.path.expanduser(ini_rel)
        appname = os.path.basename(base_ini)[:-4]              # WSJT-X / JS8Call
        inst = "%s - %s" % (appname, rigid)
        ini = os.path.join(os.path.dirname(base_ini), inst + ".ini")
        if not os.path.isfile(ini):
            try:
                if os.path.isfile(base_ini):
                    shutil.copy2(base_ini, ini)
                    log.info("pool: %s: settings for %s made from %s", appname, rigid, base_ini)
                else:
                    log.warning("pool: %s: no settings file to start from (%s) - %s "
                                "starts with the program's own defaults", appname, base_ini, rigid)
                bdata = os.path.expanduser("~/.local/share/" + appname)
                idata = os.path.expanduser("~/.local/share/" + inst)
                if os.path.isdir(bdata) and not os.path.isdir(idata):
                    os.makedirs(idata, exist_ok=True)
                    for f in os.listdir(bdata):      # the log so far, not the bulk files
                        if f.lower().endswith((".adi", ".db3")) or f.lower() in ("wsjtx.log", "js8call.log"):
                            shutil.copy2(os.path.join(bdata, f), os.path.join(idata, f))
            except OSError as e:
                log.error("pool: %s: could not prepare the settings of %s: %s", appname, rigid, e)
        updates = {
            "MyCall":         self._callsign(),
            "SoundInName":    snd,
            "SoundOutName":   snd,
            "CATNetworkPort": "localhost:%d" % port,
            "PTTport":        "localhost:%d" % port,
        }
        api = None
        if mode == "js8call":
            # JS8Call LISTENS for helper apps (JS8Spotter): one port per copy.
            # The first copy keeps the usual 2442; the next one takes 2443...
            api = next((p for p in range(2442, 2452) if not _port_up(p)), None)
            if api: updates["TCPServerPort"] = str(api)
        if os.path.isfile(ini):
            self._update_ini(ini, updates)
        procs.append(subprocess.Popen([app, "--rig-name=" + rigid]))
        self._register(rigid, mode, port, procs, None, app_idx=-1)
        if mode == "js8call" and api:
            # JS8Spotter, the JS8Call helper: one per radio, started once this
            # radio's JS8Call is listening, stopped with the mode.
            self._js8spotter_for(rigid, api, procs[-1])
        return True, ("%s running on %s (rigctld %d, audio %s%s)"
                      % (self._app_name(mode), rigid, port,
                         cid or ("card%d" % info["card"]),
                         (", helper port %d" % api) if api else ""))

    def _js8spotter_dir(self, rigid, api):
        """Prepare THIS radio's own JS8Spotter folder and point it at this
        radio's JS8Call (port `api`). Returns the folder, or None with a log
        line when JS8Spotter is not installed. The first time, the radio's
        database is made from the operator's existing one (history kept),
        else from the program's blank one."""
        import shutil, sqlite3
        inst = "/opt/js8spotter"
        if not os.path.isfile(os.path.join(inst, "js8spotter.py")):
            log.warning("pool: JS8Spotter is not installed (%s) - not started", inst)
            return None
        base = os.path.expanduser("~/.local/share/liaisonos/js8spotter")
        home = os.path.expanduser("~/.local/share/liaisonos/js8spotter-" + rigid)
        os.makedirs(home, exist_ok=True)
        db = os.path.join(home, "js8spotter.db")
        fresh = False
        if not os.path.isfile(db):
            src = next((x for x in (os.path.join(base, "js8spotter.db"),
                                    os.path.join(inst, "js8spotter.db")) if os.path.isfile(x)), None)
            if not src:
                log.warning("pool: JS8Spotter has no database to start from - not started")
                return None
            shutil.copy2(src, db)
            fresh = src.startswith(inst)
        for name in os.listdir(inst):                 # the program's own files
            if name in ("js8spotter.db", "js8spotter.db.blank"):
                continue
            link = os.path.join(home, name)
            if not os.path.lexists(link):
                os.symlink(os.path.join(inst, name), link)
        vals = {"tcp_ip": "127.0.0.1", "tcp_port": str(api)}
        call = self._callsign()
        if call and call != "N0CALL": vals["callsign"] = call
        try:
            grid = (json.load(open(os.path.expanduser("~/.config/liaisonos/user.json"))).get("grid") or "")
            if grid: vals["grid"] = grid
        except Exception:
            pass
        if fresh: vals["disable_sounds"] = "1"
        try:
            con = sqlite3.connect(db, timeout=5)
            for k, v in vals.items():
                con.execute("UPDATE setting SET value = ? WHERE name = ?", (v, k))
            con.commit(); con.close()
        except Exception as e:
            log.error("pool: JS8Spotter settings for %s could not be written: %s", rigid, e)
        return home

    def _js8spotter_for(self, rigid, api, app):
        """Start this radio's JS8Spotter once its JS8Call answers on `api`.
        Runs beside the mode: it never delays the start, it is stopped with
        the mode, and the operator may close it without stopping JS8Call."""
        def run():
            for _ in range(120):                      # up to a minute for JS8Call to open
                if app.poll() is not None: return     # JS8Call already closed
                if _port_up(api): break
                time.sleep(0.5)
            else:
                log.warning("pool: JS8Call on %s never opened its helper port %d - "
                            "JS8Spotter not started", rigid, api)
                return
            try:
                home = self._js8spotter_dir(rigid, api)
            except Exception as e:
                log.error("pool: JS8Spotter setup for %s failed: %s", rigid, e); return
            if not home: return
            with self._lock:
                st = self._rigs.get(rigid)
                if not st or app not in st["procs"]: return      # mode stopped meanwhile
            try:
                p = subprocess.Popen(["python3", "js8spotter.py"], cwd=home,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError as e:
                log.error("pool: JS8Spotter for %s did not start: %s", rigid, e); return
            with self._lock:
                st = self._rigs.get(rigid)
                if st and app in st["procs"]:
                    st["procs"].insert(0, p)          # the app stays last in the list
                    log.info("pool: JS8Spotter started for %s (JS8Call port %d)", rigid, api)
                    return
            try: p.terminate()
            except Exception: pass
        threading.Thread(target=run, daemon=True).start()

    def _start_js8call(self, mode, info):
        return self._start_wsjtx_family(mode, info, "~/.config/JS8Call.ini",
                                        "/usr/bin/js8call")

    def _start_ft8(self, mode, info):
        return self._start_wsjtx_family(mode, info, "~/.config/WSJT-X.ini",
                                        "/usr/bin/wsjtx")

    def _portaudio_for_card(self, card):
        """(PortAudio device index, name) for ALSA card <card> — same match
        rule as et-portaudio, but for ANY card, via libportaudio through
        ctypes (no pyaudio, no new dependency). (None, None) if not found."""
        import ctypes
        class PaDeviceInfo(ctypes.Structure):
            _fields_ = [("structVersion", ctypes.c_int),
                        ("name", ctypes.c_char_p),
                        ("hostApi", ctypes.c_int),
                        ("maxInputChannels", ctypes.c_int),
                        ("maxOutputChannels", ctypes.c_int),
                        ("defaultLowInputLatency", ctypes.c_double),
                        ("defaultLowOutputLatency", ctypes.c_double),
                        ("defaultHighInputLatency", ctypes.c_double),
                        ("defaultHighOutputLatency", ctypes.c_double),
                        ("defaultSampleRate", ctypes.c_double)]
        try:
            pa = ctypes.CDLL("libportaudio.so.2")
        except OSError as e:
            log.warning("pool: libportaudio load failed: %s", e)
            return None, None
        pa.Pa_GetDeviceInfo.restype = ctypes.POINTER(PaDeviceInfo)
        pa.Pa_GetDeviceInfo.argtypes = [ctypes.c_int]
        pa.Pa_GetDeviceCount.restype = ctypes.c_int
        if pa.Pa_Initialize() != 0:
            return None, None
        needle = ("(hw:%d,0)" % card).encode()
        found = (None, None)
        try:
            n = pa.Pa_GetDeviceCount()
            for i in range(n if n and n > 0 else 0):
                info = pa.Pa_GetDeviceInfo(i)
                if not info:
                    continue
                name = info.contents.name or b""
                if needle in name:
                    found = (i, name.decode(errors="replace")); break
        finally:
            pa.Pa_Terminate()
        return found

    def _update_xml_tags(self, path, tags):
        """Replace <TAG>..</TAG> values in an XML config (fldigi_def.xml),
        preserving every other line/tag. Values are XML-escaped."""
        def esc(v):
            return (str(v).replace("&", "&amp;").replace("<", "&lt;")
                    .replace(">", "&gt;"))
        try:
            c = open(path, encoding="utf-8", errors="replace").read()
        except OSError as e:
            log.warning("pool: cannot read %s: %s", path, e); return
        for tag, val in tags.items():
            pat = r"<%s>.*?</%s>" % (re.escape(tag), re.escape(tag))
            c2, nsub = re.subn(pat, "<%s>%s</%s>" % (tag, esc(val), tag),
                               c, count=1, flags=re.DOTALL)
            if nsub:
                c = c2
            else:
                log.warning("pool: fldigi tag <%s> not found", tag)
        try:
            open(path, "w", encoding="utf-8").write(c)
        except OSError as e:
            log.warning("pool: cannot write %s: %s", path, e)

    def _start_fldigi(self, mode, info):
        # fldigi is native too — same as the WSJT-X family, but it stores its
        # sound card as a PortAudio INDEX (not an ALSA name), so resolve that
        # for the chosen rig's card via libportaudio. CAT via rigctld NET.
        rigid = info["rigid"]; port = self._rigctld_port(rigid, mode)
        procs = [self._spawn_rigctld(info, port)]; time.sleep(2)
        idx, name = self._portaudio_for_card(info["card"])
        tags = {"AUDIOIO": "1", "CHKUSEHAMLIBIS": "1", "HAMRIGMODEL": "2",
                "HAMLIBCMDPTT": "1", "HAMRIGDEVICE": "localhost:%d" % port,
                "MYCALL": self._callsign()}
        if idx is not None:
            tags.update({"PORTINDEVICE": name,  "PORTININDEX": str(idx),
                         "PORTOUTDEVICE": name, "PORTOUTINDEX": str(idx)})
        else:
            log.warning("pool: no PortAudio device for card %d (fldigi audio "
                        "left as-is)", info["card"])
        self._update_xml_tags(os.path.expanduser("~/.fldigi/fldigi_def.xml"), tags)
        procs.append(subprocess.Popen(["/usr/bin/fldigi"]))
        self._register(rigid, mode, port, procs, None, app_idx=-1)
        return True, ("fldigi running on %s (rigctld %d, PortAudio #%s)"
                      % (rigid, port, idx if idx is not None else "?"))

    def _launch_qttermtcp(self, rig_port=0):
        """Refresh QtTermTCP's callsign (its per-interface TermCalls, from
        user.json via qttermtcp-config) THEN launch it in ~/.config so it reads
        the right ini. Every BBS/QtTermTCP path goes through here so switching
        the active callsign is picked up on the next start."""
        if self._me:
            try: self._me._run_action({"action": "qttermtcp-config"})
            except Exception as e: log.warning("pool: qttermtcp-config: %s", e)
        # QtTermTCP's own QSY (BBS Directory) talks to a rig daemon on
        # HamLibPort. Its default is the old shared 4532 - i.e. "whatever radio
        # the single-radio system points at". Give it THIS radio's daemon; 0
        # when the radio has none (no CAT), so it reaches nothing rather than
        # another radio.
        try:
            self._ini_set(os.path.expanduser("~/.config/QtTermTCP.ini"), "General",
                          "HamLibPort", str(int(rig_port or 0)))
            log.info("pool: QtTermTCP HamLibPort -> %s", int(rig_port or 0))
        except Exception as e:
            log.warning("pool: QtTermTCP HamLibPort: %s", e)
        return subprocess.Popen(["/usr/local/bin/QtTermTCP"],
                                cwd=os.path.expanduser("~/.config"))

    def _in_terminal(self, title, cmd):
        """Run a HEADLESS command in OUR QtTerminal app (QtTerminal --title X
        -e "<cmd>") so there IS a window showing the live log; closing it stops
        the mode and frees the rig — the same close-to-free model as the GUI
        modes. The pool watches the QtTerminal process."""
        import shlex
        return ["/usr/local/bin/QtTerminal", "--title", title,
                "-e", " ".join(shlex.quote(c) for c in cmd)]

    def _position(self):
        try:
            u = json.load(open(os.path.expanduser("~/.config/liaisonos/user.json")))
            return u.get("lat", ""), u.get("lon", "")
        except Exception:
            return "", ""

    def _start_aprs_digipeater(self, mode, info):
        # Direwolf-only RF digipeater — it self-beacons (PBEACON) and digipeats;
        # no GUI app. Own ports (8021/8020). Headless: stop via the dashboard /
        # pool (no window to close).
        rigid = info["rigid"]; port = self._rigctld_port(rigid, mode)
        kiss, agw = 8021, 8020
        kiss, agw, busy = self._packet_pair(rigid, (kiss, agw))
        if busy: return False, busy
        procs = [self._spawn_rigctld(info, port)]; time.sleep(2)
        tpl = "/opt/liaisonos/conf/template.d/packet/direwolf.aprs-digipeater.conf"
        lat, lon = self._position()
        try:
            c = open(tpl).read()
        except OSError as e:
            for p in procs:
                try: p.kill()
                except Exception: pass
            return False, "digipeater template missing: %s" % e
        for k, v in {
            "{{ET_AUDIO_DEVICE}}": "plughw:%d,0" % info["card"],
            "{{ET_CALLSIGN}}": self._callsign(),
            "{{ET_LAT_DECIMAL}}": str(lat), "{{ET_LON_DECIMAL}}": str(lon),
            "{{ET_DIGI_POWER}}": "20", "{{ET_DIGI_HEIGHT}}": "16",
            "{{ET_DIGI_GAIN}}": "6",
            "{{ET_DIGI_COMMENT}}": "https://liaisonos.com",
            "localhost:4532": "localhost:%d" % port,
            "AGWPORT 8000": "AGWPORT %d" % agw,
            "KISSPORT 8001": "KISSPORT %d" % kiss,
        }.items():
            c = c.replace(k, v)
        conf = os.path.expanduser(
            "~/.config/liaisonos/pool-%s-digi-direwolf.conf" % rigid)
        open(conf, "w").write(c)
        # Headless mode → run Direwolf in QtTerminal so there's a window with
        # the live log; closing it stops the digipeater and frees the rig.
        procs.append(subprocess.Popen(self._in_terminal(
            "APRS Digipeater %s — close to stop" % rigid,
            ["direwolf", "-c", conf, "-t", "0", "-p"])))
        self._register(rigid, mode, port, procs, None, app_idx=-1)
        return True, ("APRS Digipeater on %s (rigctld %d, KISS %d) in QtTerminal"
                      % (rigid, port, kiss))

    def _start_bbs(self, mode, info, modem=None):
        # QtTermTCP. The modem drives the backend:
        #   1200/9600/300 (or none) → Direwolf packet + QtTermTCP over AGW
        #   vara-hf / vara-fm       → VARA + QtTermTCP over VARA (TCP 8300)
        if modem in ("vara-hf", "vara-fm"):
            return self._start_bbs_vara(info, modem)
        if modem == "data2g":
            return self._start_data2g(info)
        if modem == "mercury":
            return self._start_mercury(info)
        rigid = info["rigid"]; port = self._rigctld_port(rigid, mode)
        kiss, agw = 8041, 8040
        speed = modem if modem in ("1200", "9600", "300") else "1200"
        kiss, agw, busy = self._packet_pair(rigid, (kiss, agw))
        if busy: return False, busy
        procs = [self._spawn_rigctld(info, port)]; time.sleep(2)
        conf = os.path.expanduser(
            "~/.config/liaisonos/pool-%s-bbs-direwolf.conf" % rigid)
        with open(conf, "w") as f:
            f.write("ADEVICE plughw:%d,0\nCHANNEL 0\nMYCALL %s\nMODEM %s\n"
                    "TXDELAY 40\nTXTAIL 20\nDWAIT 30\n"
                    "PTT RIG 2 localhost:%d\nAGWPORT %d\nKISSPORT %d\n"
                    % (info["card"], self._callsign(), speed, port, agw, kiss))
        procs.append(subprocess.Popen(["direwolf", "-c", conf, "-t", "0", "-p"]))
        if not self._wait_port(agw, 30) or procs[-1].poll() is not None:
            for p in procs:
                try: p.kill()
                except Exception: pass
            return False, "direwolf AGW %d never came up" % agw
        if self._me:
            try: self._me._run_action({"action": "qttermtcp-config"})
            except Exception as e: log.warning("pool: qttermtcp-config: %s", e)
        # QtTermTCP over AGW to THIS rig's direwolf; VARA/Mercury off.
        self._update_ini(os.path.expanduser("~/.config/QtTermTCP.ini"),
                         {"AGWHost": "127.0.0.1", "AGWPort": str(agw),
                          "AGWEnable": "1", "VARAEnable": "0",
                          "MERCURYEnable": "0"}, enc="latin-1")
        procs.append(self._launch_qttermtcp(locals().get("port") or 0))
        self._register(rigid, mode, port, procs, None, app_idx=-1)
        return True, ("QtTermTCP (%sbd packet) on %s (rigctld %d, AGW %d)"
                      % (speed, rigid, port, agw))

    def _data2g_indices(self, rig_card):
        """Dynamically map the rig's ALSA card to data2g's input/output device
        indices — no profile hardcode. The identical DigiRigs are ordered by
        ALSA card, so: rank the rig's card among the USB-audio cards, then take
        the rank-th USB device from data2g-host's own list."""
        usb = []
        for d in glob.glob("/proc/asound/card[0-9]*"):
            m = re.search(r"card(\d+)$", d)
            if m and os.path.exists(os.path.join(d, "usbid")):
                usb.append(int(m.group(1)))
        usb.sort()
        rank = usb.index(rig_card) if rig_card in usb else 0
        try:
            out = subprocess.run(
                ["/usr/local/bin/data2g-host", "--list-audio-devices"],
                capture_output=True, text=True, timeout=10).stdout
        except Exception as e:
            log.warning("pool: data2g-host list failed: %s", e)
            return None, None
        section = None; ins = []; outs = []
        for ln in out.splitlines():
            s = ln.strip()
            if s == "input:":  section = ins;  continue
            if s == "output:": section = outs; continue
            m = re.match(r"(\d+)\s+\d+\s*ch\s+(.*)", s)
            if m and section is not None:
                section.append((int(m.group(1)), m.group(2)))
        def pick(lst):
            u = [i for (i, nm) in lst
                 if "usb" in nm.lower() and "monitor" not in nm.lower()]
            return u[rank] if rank < len(u) else None
        return pick(ins), pick(outs)

    def _start_data2g(self, info):
        # Data2G: native soundcard modem, VARA-compatible on 8300 (shares the
        # singleton). HF. QtTermTCP reaches it through its VARA-HF persona.
        # Launched like 2.5.2 — NO rig/PTT flags. PTT stays data2g's own
        # default (adding --ptt-method cat keyed the FT-897 on startup). The
        # ONLY addition is per-rig audio: force the ALSA backend (so the GUI
        # lists the patched short card names "ET_AUDIO (hw:1,0)" / "Device
        # (hw:2,0)") and hand data2g THIS rig's card as "hw:N,0". Audio only;
        # nothing here touches CAT or PTT.
        if self._vara_running():
            return False, ("VARA/8300 is already in use — one at a time. "
                           "Close the other VARA-interface app first.")
        rigid = info["rigid"]
        # EXACTLY the keys 2.5.2's data2g mode set — nothing more. (Setting
        # VARAEnable/AGWEnable here was my addition and is not what 2.5.2 did.)
        self._update_ini(os.path.expanduser("~/.config/QtTermTCP.ini"),
                         {"VARAFM": "0", "VARAHF": "1", "MERCURYEnable": "0"},
                         enc="latin-1")
        snd = "hw:%d,0" % info["card"]
        cmd = ["/usr/local/bin/data2g-gui", "--mycall", self._callsign(),
               "--input-device", snd, "--output-device", snd,
               "--output-volume", "-20"]
        d2g_env = {**os.environ, "DATA2G_AUDIO_BACKEND": "alsa"}
        procs = [subprocess.Popen(cmd, env=d2g_env)]
        if not self._wait_port(8300, 45):
            for p in procs:
                try: p.kill()
                except Exception: pass
            for n in ("data2g-gui", "data2g-host"):
                subprocess.run(["pkill", "-f", n], stderr=subprocess.DEVNULL)
            return False, "Data2G never opened TCP 8300"
        procs.append(self._launch_qttermtcp(locals().get("port") or 0))
        self._register(rigid, "bbs-client-qttermtcp", 0, procs, None,
                       app_idx=-1, vara=True)
        return True, ("QtTermTCP over Data2G on %s (8300)" % rigid)

    def _start_paracon(self, mode, info, modem=None):
        # Paracon packet BBS client in QtTerminal, over KISS to THIS rig's own
        # Direwolf. Paracon's cfg has no port key — it defaults to KISS 8001 —
        # so this path uses 8001 (same as 2.5.2). It can't share 8001 with a
        # Mesh25 on another rig at the same time; if 8001 is already bound the
        # Direwolf start fails loudly below. Closing the QtTerminal stops it.
        rigid = info["rigid"]; port = self._rigctld_port(rigid, mode)
        speed = modem if modem in ("1200", "9600", "300") else "1200"
        kiss, agw, busy = self._packet_pair(rigid)
        if busy: return False, busy
        procs = [self._spawn_rigctld(info, port)]; time.sleep(2)
        conf = os.path.expanduser(
            "~/.config/liaisonos/pool-%s-paracon-direwolf.conf" % rigid)
        with open(conf, "w") as f:
            f.write("ADEVICE plughw:%d,0\nCHANNEL 0\nMYCALL %s\nMODEM %s\n"
                    "TXDELAY 40\nTXTAIL 20\nDWAIT 30\n"
                    "PTT RIG 2 localhost:%d\nAGWPORT %d\nKISSPORT %d\n"
                    % (info["card"], self._callsign(), speed, port, agw, kiss))
        procs.append(subprocess.Popen(["direwolf", "-c", conf, "-t", "0", "-p"]))
        if not self._wait_port(kiss, 30) or procs[-1].poll() is not None:
            for p in procs:
                try: p.kill()
                except Exception: pass
            return False, ("Direwolf never opened KISS port %d on %s (sound card "
                           "%s busy or missing?)" % (kiss, rigid, info["card"]))
        # host=localhost + callsign into paracon.cfg (the proven 2.5.2 action).
        if self._me:
            try: self._me._run_action({"action": "paracon-config"})
            except Exception as e: log.warning("pool: paracon-config: %s", e)
        # Paracon talks AGW: point it at THIS radio's Direwolf, and start it
        # in the folder that holds its config (as the 2.5.2 mode did), so it
        # reads the file written just above.
        err = self._paracon_set_port(agw)
        if err:
            for p in procs:
                try: p.kill()
                except Exception: pass
            return False, "Paracon was not started on %s: %s" % (rigid, err)
        procs.append(subprocess.Popen(
            ["/usr/local/bin/QtTerminal", "--title",
             "Paracon BBS %s — close to stop" % rigid, "--working-directory",
             os.path.expanduser("~/.local/share/liaisonos/bbs-client"),
             "-e", "paracon"]))
        self._register(rigid, mode, port, procs, None, app_idx=-1)
        return True, ("Paracon (%sbd packet) on %s (rigctld %d, AGW %d) in "
                      "QtTerminal" % (speed, rigid, port, agw))

    def _start_linbpq(self, mode, info, modem=None):
        # LinBPQ BBS *server* (node). Packet (300/1200/9600) over per-rig
        # Direwolf KISS 8001 (matches bpq32.simple.cfg TCPPORT=8001), or VARA
        # HF/FM like the client path. bpq32.cfg (rendered from the matching
        # template) carries the port — not QtTermTCP.ini. VARA-family (VARA
        # HF/FM, Mercury, Data2G) all share the 8300 singleton. Closing the
        # QtTerminal window stops the node.
        rigid = info["rigid"]
        bbs_dir = os.path.expanduser("~/.local/share/liaisonos/bbs-server")
        linbpq_cmd = ["/usr/local/bin/QtTerminal", "--title",
                      "LinBPQ BBS Server %s — close to stop" % rigid,
                      "--working-directory", bbs_dir, "-e", "linbpq"]
        if modem not in ("vara-hf", "vara-fm", "mercury", "data2g"):
            # Packet node: per-rig Direwolf KISS 8001 at the chosen speed, then
            # render bpq32.simple.cfg (its KISS port is 8001) and run LinBPQ.
            port = self._rigctld_port(rigid, mode)
            speed = modem if modem in ("1200", "9600", "300") else "1200"
            kiss, agw, busy = self._packet_pair(rigid)
            if busy: return False, busy
            procs = [self._spawn_rigctld(info, port)]; time.sleep(2)
            conf = os.path.expanduser(
                "~/.config/liaisonos/pool-%s-bbssrv-direwolf.conf" % rigid)
            with open(conf, "w") as f:
                f.write("ADEVICE plughw:%d,0\nCHANNEL 0\nMYCALL %s\nMODEM %s\n"
                        "TXDELAY 40\nTXTAIL 20\nDWAIT 30\n"
                        "PTT RIG 2 localhost:%d\nAGWPORT %d\nKISSPORT %d\n"
                        % (info["card"], self._callsign(), speed, port, agw, kiss))
            procs.append(subprocess.Popen(["direwolf", "-c", conf, "-t", "0", "-p"]))
            if not self._wait_port(kiss, 30) or procs[-1].poll() is not None:
                for p in procs:
                    try: p.kill()
                    except Exception: pass
                return False, ("Direwolf never opened KISS port %d on %s (sound "
                               "card %s busy or missing?)" % (kiss, rigid, info["card"]))
            if self._me:
                try: self._me._run_action({"action": "bbs-config",
                                           "template": "bpq32.simple.cfg"})
                except Exception as e: log.warning("pool: bbs-config: %s", e)
            # The node's KISS port line -> THIS radio's Direwolf.
            err = self._bpq_set_kiss_port(os.path.join(bbs_dir, "bpq32.cfg"), kiss)
            if err:
                for p in procs:
                    try: p.kill()
                    except Exception: pass
                return False, "LinBPQ was not started on %s: %s" % (rigid, err)
            procs.append(subprocess.Popen(linbpq_cmd))
            self._register(rigid, mode, port, procs, None, app_idx=-1)
            return True, ("LinBPQ (%sbd packet) on %s (rigctld %d, KISS %d) in "
                          "QtTerminal" % (speed, rigid, port, kiss))
        # ---- VARA-family node: HF/Mercury/Data2G on 8300, FM on 8400 ----
        if self._vara_running(8400 if modem == "vara-fm" else 8300):
            return False, ("VARA is already in use on that port — one per port. "
                           "Close the other VARA app first.")

        def _finish(procs, port, label):
            # Mercury/Data2G/VARA-HF are VARA-compatible on 8300 → bpq32.vara.cfg.
            if self._me:
                try: self._me._run_action({"action": "bbs-config",
                                           "template": "bpq32.vara.cfg"})
                except Exception as e: log.warning("pool: bbs-config: %s", e)
            self._point_cat(port, rigid)   # bpq32.cfg HAMLIB -> this rig (after bbs-config wrote it)
            procs.append(subprocess.Popen(linbpq_cmd))
            self._register(rigid, mode, port, procs, None, app_idx=-1, vara=True)
            return True, "LinBPQ over %s on %s (VARA 8300)" % (label, rigid)

        if modem == "mercury":
            port = self._rigctld_port(info["rigid"])                          # mercury.ini → localhost:4532
            self._stop_baseline_rigctld()
            procs = [self._spawn_rigctld(info, port)]; time.sleep(2)
            if self._me:
                try: self._me._run_action({"action": "mercury-config"})
                except Exception as e: log.warning("pool: mercury-config: %s", e)
                self._mercury_point_audio(info)   # this rig's card, not the ET_AUDIO-tagged one
                self._point_cat(port, info["rigid"])
            procs.append(subprocess.Popen(
                ["/usr/local/bin/mercury", "-C",
                 os.path.expanduser("~/.config/mercury/mercury.ini"),
                 "-p", "8300", "-b", "8100", "-L", "/tmp/mercury.log"]))
            if not self._wait_port(8300, 45):
                for p in procs:
                    try: p.kill()
                    except Exception: pass
                subprocess.run(["pkill", "-f", "mercury"], stderr=subprocess.DEVNULL)
                return False, "Mercury never opened TCP 8300"
            if self._me:
                for act in ("mercury-tnc-init", "mercury-txlevel-restore",
                            "qtmercury-start"):
                    try: self._me._run_action({"action": act})
                    except Exception as e: log.warning("pool: %s: %s", act, e)
            return _finish(procs, port, "Mercury")

        if modem == "data2g":
            snd = "hw:%d,0" % info["card"]       # audio only, no PTT flags
            d2g_env = {**os.environ, "DATA2G_AUDIO_BACKEND": "alsa"}
            procs = [subprocess.Popen(
                ["/usr/local/bin/data2g-gui", "--mycall", self._callsign(),
                 "--input-device", snd, "--output-device", snd,
                 "--output-volume", "-20"], env=d2g_env)]
            if not self._wait_port(8300, 45):
                for p in procs:
                    try: p.kill()
                    except Exception: pass
                for n in ("data2g-gui", "data2g-host"):
                    subprocess.run(["pkill", "-f", n], stderr=subprocess.DEVNULL)
                return False, "Data2G never opened TCP 8300"
            return _finish(procs, 0, "Data2G")

        # VARA HF / FM
        fm = modem.endswith("fm")
        procs = []; port = 0
        env = dict(os.environ, WINEPREFIX=os.path.expanduser("~/.wine32"),
                   WINEARCH="win32")
        if fm:                                   # VARA FM: COM PTT, no rigctld
            self._varafm_ptt_from_profile(rigid, info["dev"])
            vcmd = ["wine", "C:\\VARA FM\\VARAFM.exe"]
            vcwd = os.path.expanduser("~/.wine32/drive_c/VARA FM")
        else:                                    # VARA HF: per-rig rigctld 4532
            port = self._rigctld_port(info["rigid"])
            self._stop_baseline_rigctld()
            procs.append(self._spawn_rigctld(info, port)); time.sleep(2)
            if self._me:
                try: self._rigctld_set_width(port, 2750)
                except Exception as e: log.warning("pool: set-radio-width: %s", e)
            vcmd = ["wine", "C:\\VARA\\VARA.exe"]
            vcwd = os.path.expanduser("~/.wine32/drive_c/VARA")
        vcap = not self._vara_audio_pre(info, "fm" if fm else "hf")
        procs.append(subprocess.Popen(vcmd, env=env, cwd=vcwd))
        self._vara_audio_post(info, "fm" if fm else "hf", vcap)
        vport = 8400 if fm else 8300
        if not self._wait_port(vport, 60):
            for p in procs:
                try: p.kill()
                except Exception: pass
            if not any(st["mode"] in self.VARA_MODES or st.get("vara")
                       for st in self._rigs.values()):
                subprocess.run(["wineserver", "-k"], stderr=subprocess.DEVNULL)
            return False, "VARA %s never opened TCP %d" % ("FM" if fm else "HF", vport)
        if fm:                                   # VARA FM has its own bpq cfg
            if self._me:
                try: self._me._run_action({"action": "bbs-config",
                                           "template": "bpq32.vara-fm.cfg"})
                except Exception as e: log.warning("pool: bbs-config: %s", e)
            procs.append(subprocess.Popen(linbpq_cmd))
            self._register(rigid, mode, port, procs, None, app_idx=-1, vara=True)
            return True, "LinBPQ over VARA FM on %s (VARA 8400)" % rigid
        return _finish(procs, port, "VARA HF")

    def _start_mercury_modem(self, mode, info):
        # Standalone Mercury HF modem on the 8300 singleton — the modem plus
        # QtMercury control GUI, no QtTermTCP/BBS. CAT/PTT via rigctld 4532.
        # QtMercury is launched in the tracked procs so closing it stops the
        # mode and frees the rig.
        if self._vara_running():
            return False, ("VARA/8300 is already in use — one at a time. "
                           "Close the other VARA app first.")
        rigid = info["rigid"]; port = self._rigctld_port(info["rigid"])
        self._stop_baseline_rigctld()
        procs = [self._spawn_rigctld(info, port)]; time.sleep(2)
        if self._me:
            try: self._me._run_action({"action": "mercury-config"})
            except Exception as e: log.warning("pool: mercury-config: %s", e)
            self._mercury_point_audio(info)   # this rig's card, not the ET_AUDIO-tagged one
            self._point_cat(port, info["rigid"])
        procs.append(subprocess.Popen(
            ["/usr/local/bin/mercury", "-C",
             os.path.expanduser("~/.config/mercury/mercury.ini"),
             "-p", "8300", "-b", "8100", "-L", "/tmp/mercury.log"]))
        if not self._wait_port(8300, 45):
            for p in procs:
                try: p.kill()
                except Exception: pass
            subprocess.run(["pkill", "-f", "mercury"], stderr=subprocess.DEVNULL)
            return False, "Mercury never opened TCP 8300"
        if self._me:
            for act in ("mercury-tnc-init", "mercury-txlevel-restore"):
                try: self._me._run_action({"action": act})
                except Exception as e: log.warning("pool: %s: %s", act, e)
        # QtMercury is the window to close → launch it here so it is watched.
        procs.append(subprocess.Popen(["/usr/local/bin/QtMercury"],
                                      stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL))
        self._register(rigid, mode, port, procs, None, app_idx=-1, vara=True)
        return True, ("Mercury modem on %s (8300, rigctld %d) — close "
                      "QtMercury to stop" % (rigid, port))

    def _start_vara_modem(self, mode, info):
        # Standalone VARA modem (HF or FM) on the 8300 singleton — just the
        # modem for external apps (e.g. Pat), no QtTermTCP/BBS. HF = per-rig
        # rigctld 4532 + 2750 Hz width; FM = COM PTT from the rig profile.
        # Close the VARA window to stop and free the rig.
        if self._vara_running(8400 if mode.endswith("fm") else 8300):
            return False, ("VARA is already in use on that port — one per port. "
                           "Close the other VARA app first.")
        rigid = info["rigid"]; fm = mode.endswith("fm")
        procs = []; port = 0
        env = dict(os.environ, WINEPREFIX=os.path.expanduser("~/.wine32"),
                   WINEARCH="win32")
        if fm:
            self._varafm_ptt_from_profile(rigid, info["dev"])
            vcmd = ["wine", "C:\\VARA FM\\VARAFM.exe"]
            vcwd = os.path.expanduser("~/.wine32/drive_c/VARA FM")
        else:
            port = self._rigctld_port(info["rigid"])
            self._stop_baseline_rigctld()
            procs.append(self._spawn_rigctld(info, port)); time.sleep(2)
            if self._me:
                try: self._rigctld_set_width(port, 2750)
                except Exception as e: log.warning("pool: set-radio-width: %s", e)
            vcmd = ["wine", "C:\\VARA\\VARA.exe"]
            vcwd = os.path.expanduser("~/.wine32/drive_c/VARA")
        vcap = not self._vara_audio_pre(info, "fm" if fm else "hf")
        procs.append(subprocess.Popen(vcmd, env=env, cwd=vcwd))
        self._vara_audio_post(info, "fm" if fm else "hf", vcap)
        vport = 8400 if fm else 8300
        if not self._wait_port(vport, 60):
            for p in procs:
                try: p.kill()
                except Exception: pass
            if not any(st["mode"] in self.VARA_MODES or st.get("vara")
                       for st in self._rigs.values()):
                subprocess.run(["wineserver", "-k"], stderr=subprocess.DEVNULL)
            return False, "VARA %s never opened TCP %d" % ("FM" if fm else "HF", vport)
        self._register(rigid, mode, port, procs, None, app_idx=-1, vara=True)
        return True, ("VARA %s modem on %s (8300)"
                      % ("FM" if fm else "HF", rigid))

    def _start_qtscanner(self, mode, info):
        # QtScanner — CAT-only auto-QSY scanner GUI, no audio. Per-rig rigctld;
        # QtScanner reads QTSCANNER_RIGCTLD_PORT (patched) to reach THIS rig's
        # rigctld instead of the hardcoded 4532. Close the window to stop.
        rigid = info["rigid"]; port = self._rigctld_port(rigid, mode)
        procs = [self._spawn_rigctld(info, port)]; time.sleep(2)
        env = dict(os.environ, QTSCANNER_RIGCTLD_PORT=str(port))
        procs.append(subprocess.Popen(["/usr/local/bin/QtScanner"], env=env))
        self._register(rigid, mode, port, procs, None, app_idx=-1)
        return True, ("QtScanner on %s (rigctld %d)" % (rigid, port))

    def _start_packet_digipeater(self, mode, info):
        # Direwolf-only AX.25 packet digipeater (CDIGIPEAT) — self-contained,
        # no external app. Own ports (8061/8060) to coexist. Headless → runs in
        # QtTerminal (live log); close the window to stop and free the rig.
        rigid = info["rigid"]; port = self._rigctld_port(rigid, mode)
        kiss, agw = 8061, 8060
        kiss, agw, busy = self._packet_pair(rigid, (kiss, agw))
        if busy: return False, busy
        procs = [self._spawn_rigctld(info, port)]; time.sleep(2)
        tpl = ("/opt/liaisonos/conf/template.d/packet/"
               "direwolf.packet-digipeater.conf")
        try:
            c = open(tpl).read()
        except OSError as e:
            for p in procs:
                try: p.kill()
                except Exception: pass
            return False, "packet-digipeater template missing: %s" % e
        for k, v in {
            "{{ET_AUDIO_DEVICE}}": "plughw:%d,0" % info["card"],
            "{{ET_CALLSIGN}}": self._callsign(),
            "{{ET_DIGI_COMMENT}}": "https://liaisonos.com",
            "localhost:4532": "localhost:%d" % port,
            "AGWPORT 8000": "AGWPORT %d" % agw,
            "KISSPORT 8001": "KISSPORT %d" % kiss,
        }.items():
            c = c.replace(k, v)
        conf = os.path.expanduser(
            "~/.config/liaisonos/pool-%s-pktdigi-direwolf.conf" % rigid)
        open(conf, "w").write(c)
        procs.append(subprocess.Popen(self._in_terminal(
            "Packet Digipeater %s — close to stop" % rigid,
            ["direwolf", "-c", conf, "-t", "0", "-p"])))
        self._register(rigid, mode, port, procs, None, app_idx=-1)
        return True, ("Packet Digipeater on %s (rigctld %d, KISS %d) in "
                      "QtTerminal" % (rigid, port, kiss))

    def _start_winlink_packet(self, mode, info):
        # Winlink over VHF/UHF packet: per-rig rigctld + per-rig Direwolf (AGW
        # 8000 / KISS 8001, 1200 bd) + Pat (AGWPE engine) + QtPatWinlink. Same
        # pieces as the 2.x mode, but on THIS bound rig's serial and sound card
        # instead of /dev/et-cat, /dev/et-audio and the shared rigctld 4532.
        # Closing QtPatWinlink stops the mode and frees the rig.
        rigid = info["rigid"]; port = self._rigctld_port(rigid, mode)
        kiss, agw, busy = self._packet_pair(rigid)
        if busy: return False, busy
        if _port_up(8080):
            return False, ("Pat is already running (port 8080) for another "
                           "Winlink mode — stop it first.")
        procs = [self._spawn_rigctld(info, port)]; time.sleep(2)
        conf = os.path.expanduser(
            "~/.config/liaisonos/pool-%s-winlink-direwolf.conf" % rigid)
        with open(conf, "w") as f:
            f.write("ADEVICE plughw:%d,0\nCHANNEL 0\nMYCALL %s\nMODEM 1200\n"
                    "TXDELAY 40\nTXTAIL 20\nDWAIT 30\n"
                    "PTT RIG 2 localhost:%d\nAGWPORT %d\nKISSPORT %d\n"
                    % (info["card"], self._callsign(), port, agw, kiss))
        procs.append(subprocess.Popen(["direwolf", "-c", conf, "-t", "0", "-p"]))
        if not self._wait_port(agw, 30) or procs[-1].poll() is not None:
            for p in procs:
                try: p.kill()
                except Exception: pass
            return False, ("Direwolf never opened AGW port %d on %s (sound card "
                           "%s busy or missing?)" % (agw, rigid, info["card"]))
        self._pat_config("config.ax25-agw.json")
        # Pat's AGW address -> THIS radio's Direwolf.
        err = self._pat_set_agw(agw)
        if err:
            for p in procs:
                try: p.kill()
                except Exception: pass
            return False, "Winlink Packet was not started on %s: %s" % (rigid, err)
        self._point_cat(port, rigid)   # Pat hamlib rig -> this rig's rigctld
        procs.append(subprocess.Popen(["pat", "http"]))
        if not self._wait_port(8080, 30):
            for p in procs:
                try: p.kill()
                except Exception: pass
            return False, "Pat never opened its web port 8080"
        procs.append(subprocess.Popen(
            self._qtpat_cmd(port, "packet")))
        self._register(rigid, mode, port, procs, None, app_idx=-1)
        return True, ("Winlink Packet running on %s (rigctld %d, Direwolf AGW "
                      "%d, Pat 8080)" % (rigid, port, agw))

    def _start_winlink_ardop(self, mode, info):
        # Winlink over HF ARDOP: per-rig rigctld + ardopcf (TCP 8515) on THIS
        # bound rig's sound card + Pat + QtPatWinlink. Same pieces as the 2.x
        # mode, but on the bound rig instead of /dev/et-cat, /dev/et-audio and
        # the shared rigctld 4532. Closing QtPatWinlink stops the mode.
        rigid = info["rigid"]; port = self._rigctld_port(rigid, mode)
        if _port_up(8515):
            return False, ("ARDOP port 8515 is already in use by another "
                           "ARDOP mode — stop it first.")
        if _port_up(8080):
            return False, ("Pat is already running (port 8080) for another "
                           "Winlink mode — stop it first.")
        procs = [self._spawn_rigctld(info, port)]; time.sleep(2)
        snd = "plughw:%d,0" % info["card"]
        log_dir = os.path.expanduser("~/.local/share/liaisonos")
        os.makedirs(log_dir, exist_ok=True)
        procs.append(subprocess.Popen(
            ["ardopcf", "8515", snd, snd, "--logdir", log_dir]))
        if not self._wait_port(8515, 60):
            for p in procs:
                try: p.kill()
                except Exception: pass
            return False, ("ardopcf never opened TCP 8515 on %s (sound card %s "
                           "busy or missing?)" % (rigid, info["card"]))
        self._pat_config("config.ardop.json")
        self._point_cat(port, rigid)   # Pat hamlib rig -> this rig's rigctld
        procs.append(subprocess.Popen(["pat", "http"]))
        if not self._wait_port(8080, 30):
            for p in procs:
                try: p.kill()
                except Exception: pass
            return False, "Pat never opened its web port 8080"
        procs.append(subprocess.Popen(
            self._qtpat_cmd(port, "ardop")))
        self._register(rigid, mode, port, procs, None, app_idx=-1)
        return True, ("Winlink ARDOP running on %s (rigctld %d, ardopcf 8515, "
                      "Pat 8080)" % (rigid, port))

    def _start_winlink_data2g(self, mode, info):
        # Winlink over the Data2G HF modem (VARA-compatible on 8300): Data2G on
        # THIS bound rig's sound card + per-rig rigctld + Pat + QtPatWinlink.
        # Data2G gets NO rig/PTT flags (a CAT PTT flag once keyed the FT-897 on
        # startup); PTT and QSY are Pat's, through this rig's own rigctld — the
        # 2.x arrangement, minus the shared 4532 and /dev/et-cat.
        if self._vara_running():
            return False, ("VARA/8300 is already in use — one at a time. "
                           "Close the other VARA-interface app first.")
        if _port_up(8080):
            return False, ("Pat is already running (port 8080) for another "
                           "Winlink mode — stop it first.")
        rigid = info["rigid"]; port = self._rigctld_port(rigid, mode)
        procs = [self._spawn_rigctld(info, port)]; time.sleep(2)
        snd = "hw:%d,0" % info["card"]
        cmd = ["/usr/local/bin/data2g-gui", "--mycall", self._callsign(),
               "--input-device", snd, "--output-device", snd,
               "--output-volume", "-20"]
        d2g_env = {**os.environ, "DATA2G_AUDIO_BACKEND": "alsa"}
        procs.append(subprocess.Popen(cmd, env=d2g_env,
                                      cwd=os.path.expanduser("~")))
        def _fail(msg):
            for p in procs:
                try: p.kill()
                except Exception: pass
            for n in ("data2g-gui", "data2g-host"):
                subprocess.run(["pkill", "-f", n], stderr=subprocess.DEVNULL)
            return False, msg
        if not self._wait_port(8300, 45):
            return _fail("Data2G never opened TCP 8300 on %s (sound card %s)"
                         % (rigid, info["card"]))
        self._pat_config("config.data2g.json")
        self._point_cat(port, rigid)   # Pat hamlib rig -> this rig's rigctld
        procs.append(subprocess.Popen(["pat", "http"]))
        if not self._wait_port(8080, 30):
            return _fail("Pat never opened its web port 8080")
        procs.append(subprocess.Popen(
            self._qtpat_cmd(port, "varahf")))
        self._register(rigid, mode, port, procs, None, app_idx=-1, vara=True)
        return True, ("Winlink Data2G running on %s (rigctld %d, Data2G 8300, "
                      "Pat 8080)" % (rigid, port))

    def _mercury_point_audio(self, info):
        """mercury-config picks the card tagged ET_AUDIO, which on a 2-DigiRig
        station is whichever enumerated first. Re-aim Mercury's input and its
        softvol output at THIS bound rig's card."""
        card = int(info["card"]); dev = "plughw:%d,0" % card
        cid = self._card_id(card) or str(card)
        ini = os.path.expanduser("~/.config/mercury/mercury.ini")
        try:
            txt = open(ini).read()
            txt2 = re.sub(r"(?m)^input_device = .*$", "input_device = " + dev, txt)
            if txt2 != txt: open(ini, "w").write(txt2)
        except OSError as e:
            log.warning("pool: mercury.ini audio re-aim: %s", e)
        arc = os.path.expanduser("~/.asoundrc")
        try:
            txt = open(arc).read()
            def _blk(m):
                b = m.group(0)
                b = re.sub(r'slave\.pcm "[^"]*"', 'slave.pcm "%s"' % dev, b)
                b = re.sub(r'(?m)^(\s*)card "[^"]*"', r'\1card "%s"' % cid, b)
                return b
            txt2 = re.sub(r"# mercury-softvol-begin.*?# mercury-softvol-end",
                          _blk, txt, flags=re.DOTALL)
            if txt2 != txt: open(arc, "w").write(txt2)
        except OSError as e:
            log.warning("pool: mercury softvol re-aim: %s", e)
        log.info("pool: Mercury audio for %s -> %s (card id %s)",
                 info["rigid"], dev, cid)

    def _start_winlink_mercury(self, mode, info):
        # Winlink over the Mercury HF modem (VARA-compatible on 8300): Mercury +
        # per-rig rigctld + Pat + QtPatWinlink, plus the QtMercury control GUI.
        # Same sequence as the 2.x mode, on THIS bound rig. Closing QtPatWinlink
        # stops the mode (QtMercury is tracked and closes with it).
        if self._vara_running():
            return False, ("VARA/8300 is already in use — one at a time. "
                           "Close the other VARA-interface app first.")
        if _port_up(8080):
            return False, ("Pat is already running (port 8080) for another "
                           "Winlink mode — stop it first.")
        rigid = info["rigid"]; port = self._rigctld_port(rigid, mode)
        procs = [self._spawn_rigctld(info, port)]; time.sleep(2)
        if self._me:
            try: self._me._run_action({"action": "mercury-config"})
            except Exception as e: log.warning("pool: mercury-config: %s", e)
        self._mercury_point_audio(info)
        self._pat_config("config.mercury.json")
        self._point_cat(port, rigid)   # mercury.ini + Pat -> this rig's rigctld
        procs.append(subprocess.Popen(
            ["/usr/local/bin/mercury", "-C",
             os.path.expanduser("~/.config/mercury/mercury.ini"),
             "-p", "8300", "-b", "8100", "-L", "/tmp/mercury.log"],
            cwd=os.path.expanduser("~")))
        def _fail(msg):
            for p in procs:
                try: p.kill()
                except Exception: pass
            subprocess.run(["pkill", "-f", "/usr/local/bin/mercury"],
                           stderr=subprocess.DEVNULL)
            return False, msg
        if not self._wait_port(8300, 45):
            return _fail("Mercury never opened TCP 8300 on %s" % rigid)
        procs.append(subprocess.Popen(["pat", "http"]))
        if not self._wait_port(8080, 30):
            return _fail("Pat never opened its web port 8080")
        if self._me:
            for act in ("mercury-tnc-init", "mercury-txlevel-restore"):
                try: self._me._run_action({"action": act})
                except Exception as e: log.warning("pool: %s: %s", act, e)
        # QtPatWinlink first, QtMercury after it (so the small control window
        # is not hidden behind it); the watched app is QtPatWinlink.
        procs.append(subprocess.Popen(
            self._qtpat_cmd(port, "varahf")))
        procs.append(subprocess.Popen(["/usr/local/bin/QtMercury"],
                                      stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL))
        self._register(rigid, mode, port, procs, None, app_idx=-2, vara=True)
        return True, ("Winlink Mercury running on %s (rigctld %d, Mercury 8300, "
                      "Pat 8080)" % (rigid, port))

    def _start_direwolf_tnc(self, mode, info):
        # Direwolf as a plain KISS/AGW TNC for external apps — STANDARD ports
        # KISS 8001 / AGW 8000 (what apps connect to), 1200 AFSK. Headless, so
        # Direwolf runs IN QtTerminal (live log); closing it stops the TNC and
        # frees the rig. If 8001 is already bound, Direwolf's error shows right
        # in that terminal.
        rigid = info["rigid"]; port = self._rigctld_port(rigid, mode)
        kiss, agw, busy = self._packet_pair(rigid)
        if busy: return False, busy
        procs = [self._spawn_rigctld(info, port)]; time.sleep(2)
        conf = os.path.expanduser(
            "~/.config/liaisonos/pool-%s-tnc-direwolf.conf" % rigid)
        with open(conf, "w") as f:
            f.write("ADEVICE plughw:%d,0\nCHANNEL 0\nMYCALL %s\nMODEM 1200\n"
                    "TXDELAY 40\nTXTAIL 20\nDWAIT 30\n"
                    "PTT RIG 2 localhost:%d\nAGWPORT %d\nKISSPORT %d\n"
                    % (info["card"], self._callsign(), port, agw, kiss))
        procs.append(subprocess.Popen(self._in_terminal(
            "Direwolf TNC %s — KISS %d / AGW %d — close to stop" % (rigid, kiss, agw),
            ["direwolf", "-c", conf, "-t", "0", "-p"])))
        self._register(rigid, mode, port, procs, None, app_idx=-1)
        return True, ("Direwolf KISS TNC on %s (rigctld %d, KISS %d / AGW %d) "
                      "in QtTerminal" % (rigid, port, kiss, agw))

    def _start_mercury(self, info):
        # Mercury HF modem on the VARA 8300 singleton. QtTermTCP rides it as
        # VARA-HF (same persona as Data2G — Mercury is VARA-compatible on 8300).
        # CAT/PTT go through rigctld NET on localhost:4532 (model 2), the proven
        # 2.5.2 path — rigctld never asserts PTT on open, so no startup keying.
        if self._vara_running():
            return False, ("VARA/8300 is already in use — one at a time. "
                           "Close the other VARA-interface app first.")
        rigid = info["rigid"]
        port = self._rigctld_port(info["rigid"])                      # mercury.ini radio_device = localhost:4532
        self._stop_baseline_rigctld()
        procs = [self._spawn_rigctld(info, port)]; time.sleep(2)
        # Pre: write ~/.config/mercury/mercury.ini + ~/.asoundrc softvol (the
        # proven action; audio device auto-detected, same as 2.5.2).
        if self._me:
            try: self._me._run_action({"action": "mercury-config"})
            except Exception as e: log.warning("pool: mercury-config: %s", e)
            self._mercury_point_audio(info)   # this rig's card, not the ET_AUDIO-tagged one
            self._point_cat(port, info["rigid"])
        # Launch the Mercury modem on 8300.
        procs.append(subprocess.Popen(
            ["/usr/local/bin/mercury", "-C",
             os.path.expanduser("~/.config/mercury/mercury.ini"),
             "-p", "8300", "-b", "8100", "-L", "/tmp/mercury.log"]))
        if not self._wait_port(8300, 45):
            for p in procs:
                try: p.kill()
                except Exception: pass
            subprocess.run(["pkill", "-f", "mercury"], stderr=subprocess.DEVNULL)
            return False, "Mercury never opened TCP 8300"
        # Post (2.5.2 order): TNC init, TX-level restore, QtMercury.
        if self._me:
            for act in ("mercury-tnc-init", "mercury-txlevel-restore",
                        "qtmercury-start"):
                try: self._me._run_action({"action": act})
                except Exception as e: log.warning("pool: %s: %s", act, e)
        # QtTermTCP rides Mercury as VARA-HF — full clean enable set, and launch
        # in ~/.config so it reads the real callsign ini.
        self._update_ini(os.path.expanduser("~/.config/QtTermTCP.ini"),
                         {"VARAEnable": "1", "VARAFM": "0", "VARAHF": "1",
                          "AGWEnable": "0", "MERCURYEnable": "0",
                          "DATA2GEnable": "0"}, enc="latin-1")
        procs.append(self._launch_qttermtcp(locals().get("port") or 0))
        self._register(rigid, "bbs-client-qttermtcp", port, procs, None,
                       app_idx=-1, vara=True)
        return True, ("QtTermTCP over Mercury on %s (8300, rigctld %d)"
                      % (rigid, port))

    def _start_bbs_vara(self, info, modem):
        # QtTermTCP over VARA — HF on 8300, FM on its own 8400 (coexist).
        if self._vara_running(8400 if modem.endswith("fm") else 8300):
            return False, ("VARA is already in use on that port — one per port. "
                           "Close the other VARA app first.")
        rigid = info["rigid"]; fm = modem.endswith("fm")
        procs = []; port = 0
        env = dict(os.environ, WINEPREFIX=os.path.expanduser("~/.wine32"),
                   WINEARCH="win32")
        if fm:                                   # VARA FM: COM PTT, no rigctld
            self._varafm_ptt_from_profile(rigid, info["dev"])
            vcmd = ["wine", "C:\\VARA FM\\VARAFM.exe"]
            vcwd = os.path.expanduser("~/.wine32/drive_c/VARA FM")
        else:                                    # VARA HF: per-rig rigctld 4532
            port = self._rigctld_port(info["rigid"])
            self._stop_baseline_rigctld()
            procs.append(self._spawn_rigctld(info, port)); time.sleep(2)
            if self._me:
                try: self._rigctld_set_width(port, 2750)
                except Exception as e: log.warning("pool: set-radio-width: %s", e)
            vcmd = ["wine", "C:\\VARA\\VARA.exe"]
            vcwd = os.path.expanduser("~/.wine32/drive_c/VARA")
        # Point QtTermTCP at VARA (not AGW). VARAPort is the live port QtTermTCP
        # dials — FM on 8400, HF on 8300 — so the two never collide.
        vport = 8400 if fm else 8300
        qt_updates = {"VARAEnable": "1", "VARAFM": "1" if fm else "0",
                      "VARAHF": "0" if fm else "1", "AGWEnable": "0",
                      "MERCURYEnable": "0", "VARAPort": str(vport)}
        qt_updates["VARAPortFM" if fm else "VARAPortHF"] = str(vport)
        self._update_ini(os.path.expanduser("~/.config/QtTermTCP.ini"),
                         qt_updates, enc="latin-1")
        vcap = not self._vara_audio_pre(info, "fm" if fm else "hf")
        procs.append(subprocess.Popen(vcmd, env=env, cwd=vcwd))
        self._vara_audio_post(info, "fm" if fm else "hf", vcap)
        if not self._wait_port(vport, 60):
            for p in procs:
                try: p.kill()
                except Exception: pass
            if not any(st["mode"] in self.VARA_MODES or st.get("vara")
                       for st in self._rigs.values()):
                subprocess.run(["wineserver", "-k"], stderr=subprocess.DEVNULL)
            return False, "VARA %s never opened TCP %d" % ("FM" if fm else "HF", vport)
        procs.append(self._launch_qttermtcp(locals().get("port") or 0))
        self._register(rigid, "bbs-client-qttermtcp", port, procs, None,
                       app_idx=-1, vara=True)
        return True, ("QtTermTCP over VARA %s on %s (port %d)"
                      % ("FM" if fm else "HF", rigid, vport))

    def _start_aprs_beacon(self, mode, info):
        # APRS Beacon: Direwolf + QtAprsBeacon (GUI). Own ports (8031/8030);
        # QtAprsBeacon --kiss points at this direwolf so it coexists with
        # Mesh25 / APRS-client / digipeater.
        rigid = info["rigid"]
        kiss, agw = 8031, 8030
        if info.get("kind") == "bt":
            # BT HT: bridge serial KISS to TCP :8031; QtAprsBeacon --kiss points there.
            kiss, agw, busy = self._packet_pair(rigid, (kiss, agw))
            if busy: return False, busy
            procs, rfdev, err = self._bt_kiss_bridge(info, kiss)
            if err:
                return False, err
            procs.append(subprocess.Popen(
                ["/usr/local/bin/QtAprsBeacon", "--kiss", "kiss://localhost:%d" % kiss,
                 "--touch", self._touch()]))
            self._register(rigid, mode, 0, procs, None, app_idx=-1,
                           rfcomm=info.get("rfcomm_idx", 0))
            return True, "APRS Beacon on %s (Bluetooth KISS %s -> :%d)" % (rigid, rfdev, kiss)
        port = self._rigctld_port(rigid, mode)
        kiss, agw, busy = self._packet_pair(rigid, (kiss, agw))
        if busy: return False, busy
        procs = [self._spawn_rigctld(info, port)]; time.sleep(2)
        conf = os.path.expanduser(
            "~/.config/liaisonos/pool-%s-beacon-direwolf.conf" % rigid)
        with open(conf, "w") as f:
            f.write("ADEVICE plughw:%d,0\nCHANNEL 0\nMYCALL %s\nMODEM 1200\n"
                    "TXDELAY 40\nTXTAIL 20\nDWAIT 30\n"
                    "PTT RIG 2 localhost:%d\nAGWPORT %d\nKISSPORT %d\n"
                    % (info["card"], self._callsign(), port, agw, kiss))
        procs.append(subprocess.Popen(["direwolf", "-c", conf, "-t", "0", "-p"]))
        if not self._wait_port(kiss, 30) or procs[-1].poll() is not None:
            for p in procs:
                try: p.kill()
                except Exception: pass
            return False, "direwolf KISS %d never came up" % kiss
        procs.append(subprocess.Popen(
            ["/usr/local/bin/QtAprsBeacon", "--kiss", "kiss://localhost:%d" % kiss,
                 "--touch", self._touch()]))
        self._register(rigid, mode, port, procs, None, app_idx=-1)
        return True, ("APRS Beacon on %s (rigctld %d, KISS %d, audio card%d)"
                      % (rigid, port, kiss, info["card"]))

    def _kiss_tnc_ready(self, info):
        """Put the radio's TNC in KISS (the proven kiss-tnc-init step: probes
        first, never restarts a TNC that is already in KISS, keeps DTR up) and
        confirm the device is there. Returns an error string or ''."""
        if not self._me:
            return "supervisor engine not available for the KISS TNC setup"
        try:
            self._me._run_action({"action": "kiss-tnc-init",
                                  "device": info["dev"], "baud": info["baud"]})
        except Exception as e:
            log.warning("pool: kiss-tnc-init: %s", e)
        if not os.path.exists(info["dev"]):
            return ("%s disappeared while its TNC was being set up — check the "
                    "USB cable and start again." % info["dev"])
        return ""

    def _start_aprs(self, mode, info):
        # APRS Client (YAAC): Direwolf (like Mesh25) + the Java YAAC app.
        # Own KISS/AGW ports (8011/8010) so it can coexist with Mesh25 (8001/
        # 8000) on a second VHF rig. YAAC's TNC is pointed at this direwolf.
        rigid = info["rigid"]
        kiss, agw = 8011, 8010
        if info.get("kind") == "kiss":
            # Radio's own KISS TNC over USB: YAAC opens the serial port itself
            # (no Direwolf, no rigctld). Same steps as the 2.x "YAAC USB" mode.
            err = self._kiss_tnc_ready(info)
            if err:
                return False, err
            try:
                self._me._run_action({"action": "yaac-config",
                                      "serial_device": info["dev"],
                                      "serial_baud": info["baud"]})
            except Exception as e: log.warning("pool: yaac-config: %s", e)
            try:
                from . import config_templater
                config_templater.station_position(
                    {"type": "station-position",
                     "target": "~/.java/.userPrefs/org/ka2ddo/yaac/prefs.xml"})
            except Exception as e: log.warning("pool: YAAC station-position: %s", e)
            procs = [subprocess.Popen(
                ["java", "-Xms2g", "-Xmx6g", "-XX:+UseG1GC", "-jar", "/opt/yaac/YAAC.jar"])]
            self._register(rigid, mode, 0, procs, None, app_idx=-1)
            return True, ("YAAC on %s (USB KISS TNC %s @ %d)"
                          % (rigid, info["dev"], info["baud"]))
        if info.get("kind") == "bt":
            # BT HT: bridge its serial KISS to TCP :8011; YAAC's KISS-over-TCP
            # port points there (no Direwolf, no rigctld).
            kiss, agw, busy = self._packet_pair(rigid, (kiss, agw))
            if busy: return False, busy
            procs, rfdev, err = self._bt_kiss_bridge(info, kiss)
            if err:
                return False, err
            if self._me:
                try: self._me._run_action({"action": "yaac-config"})
                except Exception as e: log.warning("pool: yaac-config: %s", e)
            prefs = os.path.expanduser("~/.java/.userPrefs/org/ka2ddo/yaac/Ports/prefs.xml")
            try:
                c = re.sub(r"KISS-over-TCP,localhost,\d+,",
                           "KISS-over-TCP,localhost,%d," % kiss, open(prefs).read())
                # This YAAC reaches the HT through the bridge only: no direct
                # serial port (it would open /dev/rfcomm0 a second time).
                c = "\n".join(l for l in c.splitlines() if "Serial_TNC" not in l)
                open(prefs, "w").write(c)
            except OSError as e: log.warning("pool: YAAC prefs KISS patch: %s", e)
            try:
                from . import config_templater
                config_templater.station_position(
                    {"type": "station-position",
                     "target": "~/.java/.userPrefs/org/ka2ddo/yaac/prefs.xml"})
            except Exception as e: log.warning("pool: YAAC station-position: %s", e)
            procs.append(subprocess.Popen(
                ["java", "-Xms2g", "-Xmx6g", "-XX:+UseG1GC", "-jar", "/opt/yaac/YAAC.jar"]))
            self._register(rigid, mode, 0, procs, None, app_idx=-1,
                           rfcomm=info.get("rfcomm_idx", 0))
            return True, "APRS/YAAC on %s (Bluetooth KISS %s -> :%d)" % (rigid, rfdev, kiss)
        port = self._rigctld_port(rigid, mode)
        kiss, agw, busy = self._packet_pair(rigid, (kiss, agw))
        if busy: return False, busy
        procs = [self._spawn_rigctld(info, port)]; time.sleep(2)
        conf = os.path.expanduser("~/.config/liaisonos/pool-%s-aprs-direwolf.conf" % rigid)
        with open(conf, "w") as f:
            f.write("ADEVICE plughw:%d,0\nCHANNEL 0\nMYCALL %s\nMODEM 1200\n"
                    "TXDELAY 40\nTXTAIL 20\nDWAIT 30\n"
                    "PTT RIG 2 localhost:%d\nAGWPORT %d\nKISSPORT %d\n"
                    % (info["card"], self._callsign(), port, agw, kiss))
        procs.append(subprocess.Popen(["direwolf", "-c", conf, "-t", "0", "-p"]))
        if not self._wait_port(kiss, 30) or procs[-1].poll() is not None:
            for p in procs:
                try: p.kill()
                except Exception: pass
            return False, "direwolf KISS %d never came up" % kiss
        # YAAC prefs: callsign (via the proven yaac-config) + point its
        # KISS-over-TCP at THIS rig's direwolf port.
        if self._me:
            try: self._me._run_action({"action": "yaac-config"})
            except Exception as e: log.warning("pool: yaac-config: %s", e)
        prefs = os.path.expanduser(
            "~/.java/.userPrefs/org/ka2ddo/yaac/Ports/prefs.xml")
        try:
            c = re.sub(r"KISS-over-TCP,localhost,\d+,",
                       "KISS-over-TCP,localhost,%d," % kiss, open(prefs).read())
            # This YAAC belongs to a sound-card radio: its only TNC is this
            # radio's Direwolf. The template's serial TNC (/dev/rfcomm0) stays
            # in when that device exists - which it does while a Bluetooth HT
            # runs another mode - and YAAC then opens the HT's port.
            c = "\n".join(l for l in c.splitlines() if "Serial_TNC" not in l)
            open(prefs, "w").write(c)
        except OSError as e:
            log.warning("pool: YAAC prefs KISS patch: %s", e)
        # Station position so YAAC can beacon (the config the normal mode runs).
        try:
            from . import config_templater
            config_templater.station_position(
                {"type": "station-position",
                 "target": "~/.java/.userPrefs/org/ka2ddo/yaac/prefs.xml"})
        except Exception as e:
            log.warning("pool: YAAC station-position: %s", e)
        procs.append(subprocess.Popen(
            ["java", "-Xms2g", "-Xmx6g", "-XX:+UseG1GC", "-jar", "/opt/yaac/YAAC.jar"]))
        self._register(rigid, mode, port, procs, None, app_idx=-1)
        return True, ("APRS/YAAC running on %s (rigctld %d, KISS %d, audio card%d)"
                      % (rigid, port, kiss, info["card"]))

    def _start_varac(self, mode, info):
        rigid = info["rigid"]; port = self._rigctld_port(info["rigid"])   # VarAC hardwired
        self._stop_baseline_rigctld()
        time.sleep(1)
        procs = [self._spawn_rigctld(info, port)]; time.sleep(2)
        env = dict(os.environ, WINEPREFIX=os.path.expanduser("~/.wine32"), WINEARCH="win32")
        cwd = os.path.expanduser("~/.wine32/drive_c/VarAC")
        if self._me:   # refresh VARAC.ini Mycall from user.json before launch
            try: self._me._run_action({"action": "varac-config"})
            except Exception as e: log.warning("pool: varac-config: %s", e)
            # varac-config took the rig name from active-radio.json, which no
            # longer exists: give VarAC the model of the radio it runs on.
            try:
                _vi = os.path.expanduser("~/.wine32/drive_c/VarAC/VarAC.ini")
                _m = re.sub(r"\s*\([^)]*\)", "", self._rig_model(info["rigid"]) or "").replace(" ", "_")
                if _m and os.path.isfile(_vi):
                    _ls = open(_vi, encoding="latin-1").readlines()
                    _ls = self._me._ini_update_rig(_ls, _m)
                    open(_vi, "w", encoding="latin-1").writelines(_ls)
            except Exception as e:
                log.warning("pool: VarAC rig name: %s", e)
        self._point_cat(port, rigid)   # VarAC.ini HamlibRigctldPort -> this rig
        vcap = not self._vara_audio_pre(info, "hf")   # VarAC uses VARA HF audio
        procs.append(subprocess.Popen(["wine", "C:\\VarAC\\VarAC.exe"], env=env, cwd=cwd))
        self._vara_audio_post(info, "hf", vcap)
        self._register(rigid, mode, port, procs, None, app_idx=-1)
        return True, "VarAC running on %s (rigctld %d, audio card%d)" % (
            rigid, port, info["card"])

    def _start_varac_beta(self, mode, info):
        """VarAC BETA = the NATIVE Linux VarAC, not the Windows one. Same radio
        handling as VarAC (this rig's own rigctld and VARA HF audio), but the
        modem is started by li-vara-auto and the app by li-varac-beta, both
        told which rigctld port and which radio they are on."""
        rigid = info["rigid"]; port = self._rigctld_port(rigid)
        for need in ("/usr/local/bin/li-vara-auto", "/usr/local/bin/li-varac-beta"):
            if not os.path.isfile(need):
                return False, "VarAC BETA is not installed on this station (%s is missing)." % need
        if self._vara_running(8300):
            return False, ("VARA is already in use on port 8300 — one per port. "
                           "Close the other VARA app first.")
        self._stop_baseline_rigctld()
        time.sleep(1)
        procs = [self._spawn_rigctld(info, port)]
        self._wait_port(port, 5)
        model = re.sub(r"\s*\([^)]*\)", "", self._rig_model(rigid) or "").replace(" ", "_")
        env = dict(os.environ, WINEPREFIX=os.path.expanduser("~/.wine32"), WINEARCH="win32",
                   LI_RIGCTLD_PORT=str(port), LI_VARA_BAND="hf", LI_RIG_MODEL=model)
        vcap = not self._vara_audio_pre(info, "hf")   # VarAC uses VARA HF audio
        modem = subprocess.Popen(["/usr/local/bin/li-vara-auto"], env=env)
        procs.append(modem)
        up = False
        for _ in range(60):          # the modem's command port, while its launcher lives
            if _port_up(8300): up = True; break
            if modem.poll() is not None: break
            time.sleep(1)
        if not up:
            why = ("its launcher stopped (licence not accepted, or VARA HF not installed)"
                   if modem.poll() is not None else "port 8300 did not open within 60 seconds")
            for p in procs:
                try: p.terminate()
                except Exception: pass
            subprocess.run(["pkill", "-f", "VARA.exe"], stderr=subprocess.DEVNULL)
            return False, "VarAC BETA not started: the VARA HF modem did not come up — %s." % why
        self._vara_audio_post(info, "hf", vcap)
        procs.append(subprocess.Popen(["/usr/local/bin/li-varac-beta"], env=env))
        self._register(rigid, mode, port, procs, None, app_idx=-1)
        return True, "VarAC BETA (native Linux) running on %s (rigctld %d, audio card%d)" % (
            rigid, port, info["card"])

    def _wait_port(self, port, secs):
        for _ in range(secs):
            if _port_up(port): return True
            time.sleep(1)
        return _port_up(port)

    def _vara_running(self, port=8300):
        """True if a VARA command port is already occupied, so a new VARA
        instance can't bind it. Per-PORT: VARA HF (8300) and VARA FM (8400) are
        independent, so running one never blocks the other."""
        return _port_up(port)

    def _pat_config(self, template):
        """Replicate mode_engine's pat-config: template + user.json substitute."""
        tpl = "/opt/liaisonos/conf/template.d/winlink/" + template
        tgt = os.path.expanduser("~/.config/pat/config.json")
        if not os.path.isfile(tpl):
            log.warning("pool: pat template missing %s", tpl); return
        u = {}
        try:
            u = json.load(open(os.path.expanduser("~/.config/liaisonos/user.json")))
        except Exception:
            pass
        os.makedirs(os.path.dirname(tgt), exist_ok=True)
        c = open(tpl).read()
        c = c.replace("{{ET_CALLSIGN}}", u.get("callsign", "N0CALL"))
        c = c.replace("{{ET_WINLINK_PASSWD}}", u.get("winlinkPasswd", ""))
        c = c.replace("{{ET_GRID}}", u.get("grid", ""))
        open(tgt, "w").write(c)

    def _varafm_ptt_from_profile(self, rigid, cat_dev):
        """Write VARAFM.ini PTT straight from THIS rig's profile and point the
        Wine COM port(s) at the rig's own /dev/cat-<rigid>. Per-rig and
        self-contained — touches NO active-radio.json and NO /dev/et-cat."""
        self._varafm_com_ok = True
        try:
            vf = json.load(open(os.path.join(RD, rigid + ".json"))).get("varafm", {})
        except Exception:
            vf = {}
        ini = os.path.expanduser("~/.wine32/drive_c/VARA FM/VARAFM.ini")
        if not os.path.isfile(ini):
            log.warning("pool: VARAFM.ini not found — skipping PTT config")
            return
        if not cat_dev:
            # No CAT/PTT serial port (VOX interface): there is nothing to map in
            # Wine, and VARA FM's own PTT setting stays as the operator set it.
            self._update_ini(ini, {"TCP Command Port": "8400"}, enc="latin-1")
            log.info("pool: VARAFM.ini for %s: no serial port (VOX) — PTT left as set", rigid)
            return
        ptt  = str(vf.get("pttPort") or "COM10")
        cat  = str(vf.get("catPort") or ptt)
        via  = str(vf.get("pttVia")  or "2")
        baud = str(vf.get("baud")    or "38400")
        rts  = str(vf.get("rts")     or "1")
        dtr  = str(vf.get("dtr")     or "0")
        rig  = str(vf.get("rig")     or "")
        pin = ("1" if (rts == "1" and dtr != "1") else
               "2" if (dtr == "1" and rts != "1") else
               "3" if (rts == "1" and dtr == "1") else "1")
        # Wine COM(s) -> THIS rig's serial directly (no /dev/et-cat).
        # Wine rebuilds dosdevices/comN from HKLM\Software\Wine\Ports every
        # time its server starts, so the REGISTRY must name this rig too —
        # otherwise COM10 snaps back to whatever rig was written there last
        # (seen 2026-12-23: FM started on the 897D while the registry still
        # said the unplugged 857D -> VARA FM "COM10" error). Registry first,
        # symlink last so the symlink is the final word for this launch.
        com_ok = True
        for com in sorted({ptt.upper(), cat.upper()}):
            try:
                self._wine_reg("add", "HKLM\\Software\\Wine\\Ports", "/v", com,
                               "/t", "REG_SZ", "/d", cat_dev, "/f")
                q = self._wine_reg("query", "HKLM\\Software\\Wine\\Ports", "/v", com)
                if cat_dev not in (q.stdout or ""):
                    com_ok = False
                    log.error("pool: Wine registry %s is not %s after write", com, cat_dev)
            except Exception as e:
                com_ok = False
                log.error("pool: Wine registry %s -> %s failed: %s", com, cat_dev, e)
        dosdev = os.path.expanduser("~/.wine32/dosdevices")
        for com in {ptt.lower(), cat.lower()}:
            link = os.path.join(dosdev, com)
            try:
                if os.path.lexists(link): os.remove(link)
                os.symlink(cat_dev, link)
            except OSError as e:
                com_ok = False
                log.warning("pool: Wine COM %s -> %s failed: %s", com, cat_dev, e)
            if os.path.realpath(link) != os.path.realpath(cat_dev):
                com_ok = False
        self._varafm_com_ok = com_ok
        updates = {"PTTPort": ptt, "CATPort": cat, "Baud": baud, "Via": via,
                   "RTS": rts, "DTR": dtr, "Pin": pin,
                   # VARA FM on its own port (8400) so it never collides with HF.
                   "TCP Command Port": "8400"}
        if rig: updates["Rig"] = rig
        try:
            with open(ini, encoding="latin-1") as f:
                lines = f.readlines()
            for i, ln in enumerate(lines):
                s = ln.rstrip("\r\n")
                for k, v in updates.items():
                    if s.startswith(k + "="):
                        lines[i] = "%s=%s\n" % (k, v); break
            with open(ini, "w", encoding="latin-1") as f:
                f.writelines(lines)
            log.info("pool: VARAFM.ini PTT from %s profile: %s (Wine COM -> %s)",
                     rigid, ptt, cat_dev)
        except OSError as e:
            log.warning("pool: VARAFM.ini write failed: %s", e)

    def _start_winlink_vara(self, mode, info, mission=None):
        rigid = info["rigid"]
        if self._vara_running(8400 if mode.endswith("fm") else 8300):
            return False, ("VARA is already in use on that port — one per port. "
                           "Close the other VARA app first.")
        if _port_up(8080):
            return False, ("Pat is already running (port 8080) for another "
                           "Winlink mode — stop it first.")
        modem = "fm" if mode.endswith("fm") else "hf"
        procs = []
        port = 0
        if modem == "fm":
            # FM PTT is COM-based: write it from THIS rig's profile and point
            # the Wine COM at this rig's own serial. No global state touched.
            self._varafm_ptt_from_profile(rigid, info["dev"])
            if not getattr(self, "_varafm_com_ok", True):
                return False, ("Could not map VARA FM's COM port to %s in Wine "
                               "— nothing started (see supervisor log)." % rigid)
            # Pat's QSY must land on THIS bound rig, not on the legacy shared
            # rigctld (4532 -> /dev/et-cat = whichever DigiRig won the udev
            # race). Give the FM rig its own rigctld; _point_cat below aims
            # Pat's hamlib rig at it.
            port = self._rigctld_port(rigid)
            procs.append(self._spawn_rigctld(info, port)); time.sleep(2)
        else:
            # HF: Pat + VARA HF drive PTT/CAT via a per-rig rigctld on 4532.
            port = self._rigctld_port(info["rigid"])
            self._stop_baseline_rigctld()
            time.sleep(1)
            procs.append(self._spawn_rigctld(info, port)); time.sleep(2)
            if self._me:
                try:
                    self._rigctld_set_width(port, 2750)
                except Exception as e:
                    log.warning("pool: set-radio-width failed: %s", e)
            # Scheduled mission: QSY to the mission freq NOW, on this rig's own
            # rigctld, before Pat auto-connects. (HF only; FM PTT is COM-based
            # and has no rigctld here — FM missions keep the rig's set freq.)
            if mission and mission.get("freq_hz"):
                self._rigctld_qsy(port, mission["freq_hz"])
        self._pat_config("config.vara-%s.json" % modem)
        self._point_cat(port, rigid)   # Pat config.json hamlib -> this rig's rigctld

        env = dict(os.environ, WINEPREFIX=os.path.expanduser("~/.wine32"),
                   WINEARCH="win32")
        if modem == "hf":
            vcmd = ["wine", "C:\\VARA\\VARA.exe"]
            vcwd = os.path.expanduser("~/.wine32/drive_c/VARA")
        else:
            vcmd = ["wine", "C:\\VARA FM\\VARAFM.exe"]
            vcwd = os.path.expanduser("~/.wine32/drive_c/VARA FM")
        vcap = not self._vara_audio_pre(info, modem)   # replay stored audio if any
        procs.append(subprocess.Popen(vcmd, env=env, cwd=vcwd))
        self._vara_audio_post(info, modem, vcap)       # else prompt once + capture
        vport = 8400 if modem == "fm" else 8300
        if not self._wait_port(vport, 60):
            for p in procs:
                try: p.kill()
                except Exception: pass
            if not any(st["mode"] in self.VARA_MODES or st.get("vara")
                       for st in self._rigs.values()):
                subprocess.run(["wineserver", "-k"], stderr=subprocess.DEVNULL)
            return False, "VARA %s never opened TCP %d" % (modem.upper(), vport)
        procs.append(subprocess.Popen(["pat", "http"]))
        if not self._wait_port(8080, 30) or procs[-1].poll() is not None:
            for p in procs:
                try: p.kill()
                except Exception: pass
            if not any(st["mode"] in self.VARA_MODES or st.get("vara")
                       for st in self._rigs.values()):
                subprocess.run(["wineserver", "-k"], stderr=subprocess.DEVNULL)
            return False, "Pat never opened its web port 8080"
        if mission:
            # Scheduled mission: launch Pat's headless auto-mission (connects
            # the RMS, transfers, reports on UDP 7456, exits) instead of the
            # interactive window — same command the mode JSON's
            # command_when_mission uses.
            qcmd = ["/usr/local/bin/QtPatWinlink", "--auto-mission",
                    "--modem", "vara" + modem,
                    "--connect-url", str(mission.get("connect_url", "")),
                    "--rms", str(mission.get("rms", "")),
                    "--timeout-min", str(mission.get("timeout_min", 10)),
                    "--mission-id", str(mission.get("mission_id", ""))]
        else:
            qcmd = self._qtpat_cmd(port, "vara" + modem)
        procs.append(subprocess.Popen(qcmd))
        self._register(rigid, mode, port, procs, None, app_idx=-1)
        return True, ("Winlink VARA %s running on %s (COM/audio from its "
                      "profile, VARA 8300, Pat 8080)" % (modem.upper(), rigid))
