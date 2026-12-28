#!/usr/bin/env python3
#
# Author  : Sylvain Deguire (VA2OPS)
# Purpose : LiaisonOS Theme Selector. Enumerates the installed background
#           themes, shows a preview of each, and on Apply writes the chosen
#           theme to user.json ("theme": "<color>") and sets it as the XFCE
#           desktop wallpaper. QtDashboard watches user.json and re-tints its
#           UI from the matching .qss.
#
# Backgrounds live in ~/.config/liaisonos/backgrounds/ and are named
#   LiaisonOS-<Color>-<LANG>-FHD.png   (Color = Olive/Blue/Bronze/Red/Silver,
#                                       LANG = EN or FR).
# The theme list is DERIVED from the files present, so dropping in a new
# LiaisonOS-<Color>-{EN,FR}-FHD.png pair adds a theme — no code change.

import os
import sys
import json
import re
import subprocess
import threading
import time
import webbrowser
import logging
from pathlib import Path

from flask import Flask, render_template, request, jsonify, send_file, abort

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("li-theme-selector")

app = Flask(__name__)

BG_DIR        = Path.home() / ".config" / "liaisonos" / "backgrounds"
ICON_DIR      = Path.home() / ".config" / "liaisonos" / "icons"
USER_CONFIG   = Path.home() / ".config" / "liaisonos" / "user.json"
WALLPAPER_SH  = "/opt/liaisonos/bin/li-wallpaper-refresh"
NAME_RE       = re.compile(r"^LiaisonOS-([A-Za-z0-9-]+)-(EN|FR)-FHD\.(?:png|jpe?g)$", re.I)  # color may contain '-' (e.g. Navy-Cold)
PORT          = 5062   # NOT 5060/5061 — browsers/WebKit block SIP/SIPS ports
                       # (white page). 5062 is free + unrestricted.


# ── user.json helpers ───────────────────────────────────────────────────────
def _load_cfg() -> dict:
    try:
        return json.loads(USER_CONFIG.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def _lang() -> str:
    return (_load_cfg().get("language") or "en").lower()


def _active_theme() -> str:
    return (_load_cfg().get("theme") or "").lower()


# ── theme enumeration ───────────────────────────────────────────────────────
def _themes() -> list:
    """Distinct themes from the background files, each with the filename for
    the current language (falling back to the other language if the current
    one is missing)."""
    lang = _lang().upper()
    found = {}   # color_lower -> {"name": Color, "files": {LANG: filename}}
    if BG_DIR.is_dir():
        # List the dir and match case-insensitively — a case-sensitive glob
        # misses lowercase names or .PNG, which looked like "no themes".
        for p in sorted(BG_DIR.iterdir()):
            if not p.is_file():
                continue
            m = NAME_RE.match(p.name)
            if not m:
                continue
            color, l = m.group(1), m.group(2).upper()
            d = found.setdefault(color.lower(), {"name": color, "files": {}})
            d["files"][l] = p.name
    themes = []
    for key, d in sorted(found.items()):
        fname = d["files"].get(lang) or next(iter(d["files"].values()))
        themes.append({"id": key, "name": d["name"], "file": fname})
    return themes


# ── routes ──────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html",
                           themes=_themes(),
                           active=_active_theme(),
                           accent=_theme_accent(_active_theme() or "olive"),
                           lang=_lang(),
                           bg_dir=str(BG_DIR))


@app.route("/preview/<color>")
def preview(color):
    """Serve the background PNG for a theme (current language, else any)."""
    lang = _lang().upper()
    safe = re.sub(r"[^A-Za-z0-9]", "", color).lower()
    # Search the dir (case-insensitive) for this color, preferring the current
    # language, then any — robust to filename case and .png/.jpg.
    cands = []
    if BG_DIR.is_dir():
        for p in sorted(BG_DIR.iterdir()):
            if not p.is_file():
                continue
            m = NAME_RE.match(p.name)
            if m and re.sub(r"[^a-z0-9]", "", m.group(1).lower()) == safe:
                cands.append((m.group(2).upper(), p))
    for want in (lang, "EN", "FR"):
        for l, p in cands:
            if l == want:
                return send_file(str(p))
    if cands:
        return send_file(str(cands[0][1]))
    abort(404)


@app.route("/api/apply", methods=["POST"])
def api_apply():
    theme = (request.get_json(silent=True) or {}).get("theme", "").lower()
    themes = {t["id"]: t for t in _themes()}
    if theme not in themes:
        return jsonify({"ok": False, "error": "unknown theme '%s'" % theme}), 400

    # 1. Persist the choice to user.json (QtDashboard watches this key).
    cfg = _load_cfg()
    cfg["theme"] = theme
    try:
        USER_CONFIG.parent.mkdir(parents=True, exist_ok=True)
        USER_CONFIG.write_text(json.dumps(cfg, indent=2))
    except OSError as e:
        return jsonify({"ok": False, "error": "could not write user.json: %s" % e}), 500

    # 2. Set the desktop wallpaper to the theme's background.
    png = BG_DIR / themes[theme]["file"]
    wall_ok, wall_msg = _set_wallpaper(str(png))

    # 3. Swap the XFCE main-menu launcher button icon to the themed one.
    color = themes[theme]["name"]          # proper-cased: Olive / Blue / ...
    icon_ok, icon_msg = _set_menu_icon(color)

    # 4. Swap the panel launcher shortcuts (et-logger, et-crypto, et-repeater).
    launch_results, launch_msg = _set_launcher_icons(color)

    # 4b. Swap matching Desktop launchers (e.g. the Install LiaisonOS icon).
    _set_desktop_icons(color)

    # 5. Tint the XFCE panel(s) to the theme's dark background shade.
    panel_bg, panel_ids = _set_panel_bg(theme)

    # One panel reload applies the menu button, launcher icons and panel tint.
    subprocess.Popen(["xfce4-panel", "-r"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    return jsonify({"ok": True, "theme": theme,
                    "wallpaper": wall_ok, "wallpaper_msg": wall_msg,
                    "menu_icon": icon_ok, "menu_icon_msg": icon_msg,
                    "launchers": launch_results, "launchers_msg": launch_msg,
                    "panel_bg": panel_bg, "panel_ids": panel_ids})


# ── wallpaper ───────────────────────────────────────────────────────────────
def _xfconf(args):
    return subprocess.run(["xfconf-query", "-c", "xfce4-desktop"] + args,
                          capture_output=True, text=True)


def _set_wallpaper(png: str, refresh: bool = True):
    """Point every XFCE backdrop at the PNG (existing props + the common
    monitor/workspace paths, created if absent), set zoomed style, then let
    li-wallpaper-refresh restart xfdesktop. Field-safe: all failures are
    swallowed and reported, never raised."""
    if not os.path.isfile(png):
        return False, "background file not found: %s" % png
    try:
        # Existing last-image props → point at the new PNG.
        listing = _xfconf(["-l"]).stdout.splitlines()
        for pr in listing:
            if pr.endswith("/last-image"):
                _xfconf(["-p", pr, "-s", png])
                base = pr.rsplit("/", 1)[0]
                _xfconf(["-p", base + "/image-style", "-s", "5"])

        # Also create for the common monitor/workspace paths (fresh desktops
        # may have no backdrop props yet). Mirror et-wallpaper-refresh.
        mons = []
        try:
            out = subprocess.run(["xrandr", "--listmonitors"],
                                 capture_output=True, text=True).stdout.splitlines()
            n = int(out[0].split()[1]) if out else 1
            mons = ["monitor%d" % i for i in range(n)]
            mons += [ln.split()[-1] and ("monitor" + ln.split()[-1])
                     for ln in out[1:] if ln.split()]
        except Exception:
            mons = ["monitor0"]
        for mon in [m for m in mons if m]:
            for ws in range(0, 4):
                base = "/backdrop/screen0/%s/workspace%d" % (mon, ws)
                _xfconf(["-p", base + "/last-image", "-s", png, "--create", "-t", "string"])
                _xfconf(["-p", base + "/image-style", "-s", "5", "--create", "-t", "int"])

        # Re-render (restarts xfdesktop so it re-reads xfconf).
        if refresh and os.path.exists(WALLPAPER_SH):
            subprocess.Popen([WALLPAPER_SH],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True, "wallpaper set + refresh launched"
        return True, "wallpaper set (no refresh script)"
    except Exception as e:
        return False, "wallpaper error: %s" % e


# ── icon resolution ──────────────────────────────────────────────────────────
def _resolve_icon(color: str, app: str):
    """Find LiaisonOS-<app>-<Color>-128.png in ~/.config/liaisonos/icons/<Color>/,
    tolerant of case and of punctuation in the app/color tokens (so Et-logger,
    EtLogger, li-logger all resolve). Returns a Path or None."""
    base = ICON_DIR
    d = base / color
    if not d.is_dir() and base.is_dir():          # case-insensitive color dir
        for sub in base.iterdir():
            if sub.is_dir() and sub.name.lower() == color.lower():
                d = sub
                break
    if not d.is_dir():
        return None
    # Compare the NORMALISED whole filename — robust to case AND to hyphens in
    # the app or colour token (e.g. Et-logger, Navy-Cold), which a split regex
    # can't disambiguate.
    norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    want = norm("LiaisonOS-%s-%s-128.png" % (app, color))
    for p in sorted(d.iterdir()):
        if p.is_file() and norm(p.name) == want:
            return p
    return None


# ── panel menu icon ──────────────────────────────────────────────────────────
def _panel_q(args):
    return subprocess.run(["xfconf-query", "-c", "xfce4-panel"] + args,
                          capture_output=True, text=True)


def _find_menu_plugin():
    """'/plugins/plugin-N' prop path of the XFCE main-menu launcher. Prefer
    the Whisker Menu, else the Applications Menu. None if neither is present."""
    out = _panel_q(["-lv"]).stdout.splitlines()
    fallback = None
    for line in out:
        parts = line.split()
        if len(parts) < 2 or not re.match(r"^/plugins/plugin-\d+$", parts[0]):
            continue
        kind = parts[-1]
        if kind == "whiskermenu":
            return parts[0]
        if kind == "applicationsmenu" and fallback is None:
            fallback = parts[0]
    return fallback


def _set_menu_icon(color: str):
    """Point the XFCE main-menu launcher button at
    ~/.config/liaisonos/icons/<Color>/LiaisonOS-Menu-<Color>-128.png and reload
    the panel. Field-safe: never raises; returns (ok, message)."""
    icon = _resolve_icon(color, "Menu")
    if not icon:
        return False, "menu icon not found (LiaisonOS-Menu-%s-128.png)" % color
    plugin = _find_menu_plugin()
    if not plugin:
        return False, "no whiskermenu/applicationsmenu plugin in xfce4-panel"
    try:
        r = _panel_q(["-p", plugin + "/button-icon",
                      "-s", str(icon), "--create", "-t", "string"])
        if r.returncode != 0:
            return False, "xfconf set failed: %s" % (
                r.stderr.strip() or "rc=%d" % r.returncode)
        return True, "menu icon set on %s" % plugin
    except Exception as e:
        return False, "menu icon error: %s" % e


# app name in LiaisonOS-<app>-<Color>-128.png  →  substrings matched against the
# launcher .desktop (filename + Exec + Name), case-folded.
APP_MATCH = {
    "Et-logger":  ("li-logger", "etlogger", "logger"),
    "Encryption": ("li-crypto", "licrypto", "encrypt", "crypto"),
    "Repeater":   ("li-repeater", "etrepeater", "repeater"),
    "HF-Prediction": ("qtpredict", "hf propagation", "propagation"),
    "Radio-Configuration": ("li-radio-config", "radio-config", "radio configuration"),
    "Install":    ("calamares", "install-liaisonos", "install-debian", "oem-install"),
}


def _set_launcher_icons(color: str):
    """Rewrite the Icon= field of each XFCE panel launcher shortcut that matches
    a known app (li-logger / li-crypto / li-repeater / installer) to the themed
    icon. Only the Icon= line is touched; everything else is left byte-for-byte.
    Returns (results_list, summary). Field-safe: never raises."""
    panel = Path.home() / ".config" / "xfce4" / "panel"
    if not panel.is_dir():
        return [], "no ~/.config/xfce4/panel dir"
    results = []
    scanned = 0
    for desktop in sorted(panel.glob("launcher-*/*.desktop")):
        scanned += 1
        try:
            text = desktop.read_text()
        except OSError:
            continue
        hay = (desktop.name + "\n" + text).lower()
        for app, subs in APP_MATCH.items():
            if not any(s in hay for s in subs):
                continue
            icon = _resolve_icon(color, app)
            if not icon:
                results.append("%s: icon missing (LiaisonOS-%s-%s-128.png)" % (app, app, color))
                break
            repl = "Icon=" + str(icon)
            new_text, n = re.subn(r"(?m)^Icon=.*$", lambda m: repl, text)
            if n == 0:          # no Icon line yet — add one under [Desktop Entry]
                new_text, n = re.subn(r"(?m)^\[Desktop Entry\][ \t]*$",
                                      lambda m: "[Desktop Entry]\n" + repl,
                                      text, count=1)
            try:
                desktop.write_text(new_text)
                results.append("%s → %s" % (app, icon.name))
            except OSError as e:
                results.append("%s: write failed (%s)" % (app, e))
            break               # one app per launcher .desktop
    done = sum(1 for r in results if "→" in r)
    if scanned == 0:
        return results, "no launcher .desktop files under ~/.config/xfce4/panel"
    if done == 0 and not results:
        return results, ("scanned %d launcher(s), none matched "
                         "li-logger/li-crypto/li-repeater" % scanned)
    return results, "updated %d of %d launcher(s)" % (done, scanned)


# ── panel background tint ─────────────────────────────────────────────────────
def _theme_bg_hex(theme_id: str) -> str:
    """The theme's dark background shade — read from the matching dashboard
    .qss marker (bg=#......), with a built-in fallback, then a neutral dark."""
    qss = Path("/opt/liaisonos/conf/themes/dashboard-%s.qss" % theme_id)
    try:
        m = re.search(r"bg=(#[0-9a-fA-F]{6})", qss.read_text())
        if m:
            return m.group(1)
    except OSError:
        pass
    return {"olive": "#2a3310", "blue": "#14323f", "bronze": "#3a2912",
            "red": "#3a1414", "silver": "#2b2f33"}.get(theme_id, "#1a1a1a")


def _theme_accent(theme_id: str) -> str:
    """The theme's accent — read from the dashboard .qss marker (accent=#......),
    so the Theme Selector's OWN UI follows the active theme. Fallback: built-in
    accents, then orange."""
    qss = Path("/opt/liaisonos/conf/themes/dashboard-%s.qss" % theme_id)
    try:
        m = re.search(r"accent=(#[0-9a-fA-F]{6})", qss.read_text())
        if m:
            return m.group(1)
    except OSError:
        pass
    return {"olive": "#b9ce34", "blue": "#5db6e0", "bronze": "#d99a4a",
            "red": "#e05454", "silver": "#c8cfd6"}.get(theme_id, "#FFA500")


def _panel_ids() -> list:
    ids = set()
    for p in _panel_q(["-l"]).stdout.splitlines():
        m = re.match(r"^/panels/panel-(\d+)/", p)
        if m:
            ids.add(int(m.group(1)))
    return sorted(ids) or [1]


def _set_panel_bg(theme_id: str):
    """Give every XFCE panel a solid background in the theme's dark shade.
    Returns (hex, [panel ids]). Field-safe: never raises."""
    bg = _theme_bg_hex(theme_id)
    panels = _panel_ids()
    try:
        h = bg.lstrip("#")
        # Darken the theme bg toward near-black (the "Bat" depth) before tinting
        # the bar, so the LIGHT panel items — clock, brightness, the user-name
        # menu — stand out on EVERY theme, not just Bat. Keeps a hint of the hue.
        f = 0.40
        r, g, b = (int(h[i:i + 2], 16) / 255.0 * f for i in (0, 2, 4))
        for n in panels:
            base = "/panels/panel-%d" % n
            _panel_q(["-p", base + "/background-style",
                      "-s", "1", "--create", "-t", "int"])     # 1 = solid colour
            _panel_q(["-p", base + "/background-rgba",
                      "-t", "double", "-t", "double", "-t", "double", "-t", "double",
                      "-s", "%.6f" % r, "-s", "%.6f" % g, "-s", "%.6f" % b, "-s", "1.0",
                      "--create"])
        return bg, panels
    except Exception:
        return bg, []


# ── main / launch (mirrors the other li- Flask editors) ─────────────────────
def run_flask(port):
    cli = sys.modules.get("flask.cli")
    if cli:
        cli.show_server_banner = lambda *a, **k: None
    with open(os.devnull, "w") as devnull:
        o, e = sys.stdout, sys.stderr
        sys.stdout, sys.stderr = devnull, devnull
        try:
            app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)
        finally:
            sys.stdout, sys.stderr = o, e


def _open_browser(port):
    time.sleep(1)
    webbrowser.open("http://127.0.0.1:%d" % port)


def _set_desktop_icons(color: str):
    """Theme matching launchers on the Desktop (~/Desktop/*.desktop) — e.g. the
    Install LiaisonOS icon placed there by live-config — so they follow the theme
    like the panel launchers. Only the Icon= line is touched. Field-safe."""
    desk = Path.home() / "Desktop"
    if not desk.is_dir():
        return [], "no ~/Desktop"
    results = []
    for dfile in sorted(desk.glob("*.desktop")):
        try:
            text = dfile.read_text()
        except OSError:
            continue
        hay = (dfile.name + "\n" + text).lower()
        for app, subs in APP_MATCH.items():
            if not any(s in hay for s in subs):
                continue
            icon = _resolve_icon(color, app)
            if not icon:
                break
            repl = "Icon=" + str(icon)
            new_text, n = re.subn(r"(?m)^Icon=.*$", lambda m: repl, text)
            if n == 0:
                new_text, n = re.subn(r"(?m)^\[Desktop Entry\][ \t]*$",
                                      lambda m: "[Desktop Entry]\n" + repl, text, count=1)
            try:
                dfile.write_text(new_text)
                results.append("%s -> %s" % (app, icon.name))
            except OSError:
                pass
            break
    return results, ("themed %d desktop icon(s)" % len(results)) if results else "no matching desktop launchers"


if __name__ == "__main__":
    if "--apply" in sys.argv:
        # Headless apply: li-theme-selector --apply <theme>. Reused by firstboot
        # and anything that wants to set the whole theme (user.json + wallpaper +
        # panel tint + menu/launcher icons) without the window.
        i = sys.argv.index("--apply")
        want = (sys.argv[i + 1] if i + 1 < len(sys.argv) else "").lower()
        if not want or want.startswith("-"):
            want = _active_theme()        # no theme arg -> re-apply the saved theme
        boot = "--no-panel-restart" in sys.argv  # from li-wallpaper-refresh (it restarts once)
        _themes_by_id = {t["id"]: t for t in _themes()}
        if want not in _themes_by_id:
            print("unknown theme: %r (have: %s)" % (want, ", ".join(_themes_by_id)))
            sys.exit(2)
        cfg = _load_cfg(); cfg["theme"] = want
        USER_CONFIG.parent.mkdir(parents=True, exist_ok=True)
        USER_CONFIG.write_text(json.dumps(cfg, indent=2))
        _set_wallpaper(str(BG_DIR / _themes_by_id[want]["file"]), refresh=not boot)
        color = _themes_by_id[want]["name"]
        _set_menu_icon(color); _set_launcher_icons(color); _set_desktop_icons(color); _set_panel_bg(want)
        if not boot:
            # Restart the panel to pick up the themed icons; but if it isn't
            # running (e.g. it crashed earlier this boot) a plain -r throws a
            # "org.xfce.Panel not provided" D-Bus error -- so START a fresh panel
            # instead, which also recovers a lost taskbar.
            running = subprocess.run(["pgrep", "-x", "xfce4-panel"],
                                     stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL).returncode == 0
            subprocess.Popen(["xfce4-panel", "-r"] if running else ["xfce4-panel"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print("applied theme:", want)
        sys.exit(0)
    if "--no-browser" in sys.argv:
        app.run(host="127.0.0.1", port=PORT, debug=False)
    elif "--browser" in sys.argv:
        threading.Thread(target=_open_browser, args=(PORT,), daemon=True).start()
        app.run(host="127.0.0.1", port=PORT, debug=False)
    else:
        try:
            import webview
            import socket as _sock
            threading.Thread(target=run_flask, args=(PORT,), daemon=True).start()
            # Wait until Flask is actually listening before the window loads —
            # a fixed sleep can show a blank page on a slow station.
            for _ in range(50):
                try:
                    with _sock.create_connection(("127.0.0.1", PORT), timeout=0.3):
                        break
                except OSError:
                    time.sleep(0.2)
            webview.create_window("LiaisonOS Theme Selector",
                                  "http://127.0.0.1:%d" % PORT,
                                  width=900, height=680)
            webview.start()
        except ImportError:
            threading.Thread(target=_open_browser, args=(PORT,), daemon=True).start()
            app.run(host="127.0.0.1", port=PORT, debug=False)
