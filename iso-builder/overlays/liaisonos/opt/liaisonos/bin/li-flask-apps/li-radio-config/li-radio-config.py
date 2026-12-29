#!/usr/bin/env python3
"""
li-radio-config - Radio Configuration Editor
Author: Sylvain Deguire (VA2OPS)
Date: March 2026

Flask-based web UI for viewing, editing, and creating radio configuration profiles.
"""

import warnings
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", message=".*pkg_resources.*")

import os
import sys
import json
import re
import socket
import subprocess
import webbrowser
import threading
import time
import logging
from pathlib import Path
from flask import Flask, render_template, request, jsonify, redirect, url_for

# Suppress Flask development server warning
log = logging.getLogger('werkzeug')
log.setLevel(logging.ERROR)

app = Flask(__name__)
app.jinja_env.globals['audio_view'] = lambda radio: audio_view(radio)

@app.context_processor
def _inject_asset_v():
    """Cache-buster for the stylesheet link: max mtime of static/css/*.css.
    WebKitGTK/pywebview caches CSS across launches, so an updated sheet keeps
    serving the old file without this."""
    import glob as _g
    try:
        _b = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "css")
        _v = str(int(max(os.path.getmtime(f) for f in _g.glob(os.path.join(_b, "*.css")))))
    except Exception:
        _v = "1"
    return {"asset_v": _v}

app.secret_key = 'liaisonos-radio-config-2026'

# Configuration paths
RADIOS_DIR = Path("/opt/liaisonos/conf/radios.d")
# Custom radios live under the CURRENT (liaisonos) config path — this is the
# only radios.d that et-persistence save/restore captures. Writing anywhere
# else (e.g. the legacy ~/.config/liaisonos/radios.d) means the radio is
# lost on reboot of a live/persistence node. See migrate_legacy_radios().
USER_RADIOS_DIR = Path.home() / ".config" / "liaisonos" / "radios.d"
LEGACY_USER_RADIOS_DIR = Path.home() / ".config" / "liaisonos" / "radios.d"
ACTIVE_RADIO_LINK = RADIOS_DIR / "active-radio.json"
ET_CONFIG_FILE = Path.home() / ".config" / "liaisonos" / "user.json"


def migrate_legacy_radios():
    """One-time import of custom radios from the legacy liaisonos path.

    Older builds wrote custom radios to ~/.config/liaisonos/radios.d, which
    li-persistence never saved (it reads ~/.config/liaisonos/radios.d). Copy any
    legacy custom radio not already present into the current path and repoint
    its /opt symlink, so existing definitions survive the switch and get picked
    up by the next persistence save. Never deletes the legacy files.
    """
    if not LEGACY_USER_RADIOS_DIR.is_dir():
        return
    try:
        USER_RADIOS_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        return
    for legacy in sorted(LEGACY_USER_RADIOS_DIR.glob("*.json")):
        dest = USER_RADIOS_DIR / legacy.name
        if dest.exists():
            continue
        try:
            dest.write_text(legacy.read_text())
        except OSError as e:
            print(f"Warning: could not migrate {legacy.name}: {e}")
            continue
        # Repoint the /opt symlink (if any) at the new location.
        system_file = RADIOS_DIR / legacy.name
        try:
            if system_file.is_symlink() or system_file.exists():
                system_file.unlink()
            system_file.symlink_to(dest)
        except OSError as e:
            print(f"Warning: could not relink {legacy.name} in {RADIOS_DIR}: {e}")


def get_language():
    """Get language preference from user config."""
    if ET_CONFIG_FILE.exists():
        try:
            with open(ET_CONFIG_FILE, 'r') as f:
                config = json.load(f)
                return config.get('language', 'en')
        except Exception:
            pass
    return 'en'


def slugify(text):
    """Convert text to a slug suitable for filenames."""
    text = text.lower().strip()
    text = re.sub(r'[()]+', '', text)
    text = re.sub(r'[^a-z0-9]+', '-', text)
    text = text.strip('-')
    text = re.sub(r'-+', '-', text)
    return text


def _is_saved_radio(filename):
    """True if this file name is a radio the operator saved (a factory template
    is a plain file in the system dir; a saved radio lives in the user dir and
    is symlinked from the system dir)."""
    return (USER_RADIOS_DIR / filename).exists() or (RADIOS_DIR / filename).is_symlink()


def _numbered_model(model, n):
    """'FT-897D (DigiRig)', 2 -> 'FT-897D 2 (DigiRig)';  'QMX', 2 -> 'QMX 2'."""
    m = re.match(r'^(.*?)\s*(\([^()]*\))\s*$', model)
    if m and m.group(1).strip():
        return '%s %d %s' % (m.group(1).strip(), n, m.group(2))
    return '%s %d' % (model.strip(), n)


def unique_model(vendor, model, original_filename=None):
    """Guarantee a unique rig id. The id and file name are built from vendor +
    model, so a second radio saved under the same vendor + model would silently
    overwrite the first (binding included). If the name is already used by
    ANOTHER saved radio, number this one: '... 2', '... 3', ...
    `original_filename` is the radio being edited (it may keep its own name)."""
    def taken(mod):
        rid = slugify(vendor + '-' + mod)
        for fn in (rid + '.json', rid + '.bt.json'):
            if fn != (original_filename or '') and _is_saved_radio(fn):
                return True
        return False

    model = model.strip()
    if not taken(model):
        return model
    # If the operator typed an already-numbered name ('FT-897D 2 (DigiRig)'),
    # number from its root so we never produce 'FT-897D 2 2 (DigiRig)'.
    root = model
    m = re.match(r'^(.*\S)\s+(\d{1,2})(\s*\([^()]*\))?\s*$', model)
    if m:
        cand = (m.group(1) + (' ' + m.group(3).strip() if m.group(3) else '')).strip()
        if taken(cand) or slugify(vendor + '-' + cand) + '.json' == (original_filename or '') \
                or slugify(vendor + '-' + cand) + '.bt.json' == (original_filename or ''):
            root = cand
    for n in range(2, 100):
        cand = _numbered_model(root, n)
        if not taken(cand):
            return cand
    return model


def get_active_radio_filename():
    """Get the filename of the currently active radio."""
    # Retired with the single-radio model: no radio is "the active one" any
    # more - each is bound, switched on/off and picked per mode by the pool.
    return None
    if ACTIVE_RADIO_LINK.exists() or ACTIVE_RADIO_LINK.is_symlink():
        try:
            target = os.readlink(str(ACTIVE_RADIO_LINK))
            return os.path.basename(target)
        except Exception:
            pass
    return None


def get_connection_type(data):
    """Determine radio connection type from config data."""
    if 'bluetooth' in data:
        return 'bt'
    if 'rigctrl' in data:
        if data['rigctrl'].get('id') == '1':
            return 'audio_only'
        return 'usb'
    return 'audio_only'


def load_all_radios():
    """Load all radio configs, merging stock and custom. Custom wins on conflict."""
    radios = {}

    # Load from system radios dir (includes stock files and symlinks to user dir)
    if RADIOS_DIR.exists():
        for f in sorted(RADIOS_DIR.glob("*.json")):
            if f.name == "active-radio.json":
                continue
            try:
                is_custom = f.is_symlink()
                # A factory file may sit here under the very name of a radio the
                # operator saved (a reinstall that kept the home folder, an
                # update that put the factory file back). The operator's copy
                # is the radio: it is read further down, never this file.
                if not is_custom and (USER_RADIOS_DIR / f.name).exists():
                    continue
                with open(f, 'r') as fh:
                    data = json.load(fh)
                radios[f.name] = {
                    'filename': f.name,
                    'data': data,
                    'custom': is_custom,
                    'conn_type': get_connection_type(data),
                }
            except Exception as e:
                print(f"Error loading {f}: {e}")

    # Load user radios not yet symlinked into system dir
    if USER_RADIOS_DIR.exists():
        for f in sorted(USER_RADIOS_DIR.glob("*.json")):
            if f.name not in radios:
                try:
                    with open(f, 'r') as fh:
                        data = json.load(fh)
                    radios[f.name] = {
                        'filename': f.name,
                        'data': data,
                        'custom': True,
                        'conn_type': get_connection_type(data),
                    }
                except Exception:
                    pass

    # Hide a stock profile when the operator has a saved copy of the same radio
    # (same vendor + model). A save writes the copy under a generated file name,
    # so after a reinstall + restore the stock file and the copy both exist and
    # the radio would be listed twice. Nothing is deleted; remove the copy and
    # the stock entry shows again.
    def _same_radio_key(r):
        return (str(r['data'].get('vendor', '')).strip().lower(),
                str(r['data'].get('model', '')).strip().lower())
    # A factory model is NEVER taken out of "Add a radio" because the operator
    # already has a radio of that model: a second one can be added, and the
    # model must stay in the list. (Saved radios show under "My radios", models
    # under "Add a radio" - nothing is listed twice.)
    visible = list(radios.values())

    # Sort by vendor then model
    return sorted(visible,
                  key=lambda r: (r['data'].get('vendor', '').lower(),
                                 r['data'].get('model', '').lower()))


def save_radio(data, filename):
    """Save radio JSON to user dir and create symlink in system dir."""
    USER_RADIOS_DIR.mkdir(parents=True, exist_ok=True)

    user_file = USER_RADIOS_DIR / filename
    system_file = RADIOS_DIR / filename

    # Write to user dir
    with open(user_file, 'w') as f:
        json.dump(data, f, indent=2)
        f.write('\n')

    # Create symlink in system dir
    try:
        if system_file.exists() or system_file.is_symlink():
            system_file.unlink()
        system_file.symlink_to(user_file)
    except OSError as e:
        print(f"Warning: Could not create symlink in {RADIOS_DIR}: {e}")

    return True


def _plain_radio_name(filename):
    """A radio is named by a bare file name ending in .json - never a path."""
    f = str(filename or '')
    return bool(f) and f == os.path.basename(f) and f.endswith('.json') and not f.startswith('.')


def delete_radio(filename):
    """Delete a radio config from both user and system dirs."""
    if not _plain_radio_name(filename):
        return False
    system_file = RADIOS_DIR / filename
    user_file = USER_RADIOS_DIR / filename

    # A FACTORY profile (a plain file shipped with the system) is never deleted:
    # once gone, that model disappears from "Add a radio" for good. Only the
    # operator's own saved radio (a link to a file in the user folder) goes.
    if system_file.exists() and not system_file.is_symlink() and not user_file.exists():
        return False
    try:
        if system_file.is_symlink() or system_file.exists():
            system_file.unlink()
    except OSError:
        pass

    try:
        if user_file.exists():
            user_file.unlink()
    except OSError:
        pass

    return True


# ============================================================================
# Bound-rig detection + theme — the main list shows only rigs actually bound:
# USB rigs the operator mapped to a device (a "usb" block) and BT HTs paired at
# the OS level. This mirrors the pool engine's _bound_rigs() (usb block +
# /dev/cat-<id>). Everything else is the catalog, offered in a brand/model
# picker instead of one long scroll.
# ============================================================================

def _dev_cat_present(rid):
    """True if the rig's stable CAT node /dev/cat-<id> exists (plugged in)."""
    return os.path.exists("/dev/cat-" + rid)


def _usb_present(usb):
    """True if this rig's bound USB device is physically present right now,
    checked straight from the stored usb block (by_id / serial / node),
    independent of any /dev/cat-<rigid> symlink. 'Connected' = the bound USB is
    plugged in; de-bound or unplugged = not connected."""
    if not usb:
        return False
    byid = "/dev/serial/by-id"
    bid = (usb.get("by_id") or "").strip()
    if bid and os.path.exists(os.path.join(byid, bid)):
        return True
    node = (usb.get("node") or "").strip()
    serial = (usb.get("serial") or "").strip()
    # The node (/dev/ttyUSBn) is NOT an identity: unplug this adapter and the
    # same name goes to the next one plugged in, so an unplugged radio showed
    # "Connected" because another radio's adapter had taken its old name. It
    # only counts for an adapter that has no serial number and no by-id name.
    if node and not serial and not bid and os.path.exists(node):
        return True
    if serial and os.path.isdir(byid):
        for n in os.listdir(byid):
            if serial in n:
                return True
    return False


def _bt_paired_set():
    """Lowercased {mac, name} of BT devices paired at the OS level, via
    bluetoothctl. Empty if bluetoothctl is missing. Field-safe: never raises."""
    out = set()
    for args in (["bluetoothctl", "paired-devices"],
                 ["bluetoothctl", "devices", "Paired"]):
        try:
            res = subprocess.run(args, capture_output=True, text=True, timeout=4)
        except (OSError, subprocess.SubprocessError):
            continue
        for line in res.stdout.splitlines():
            m = re.match(r"\s*Device\s+(\S+)\s+(.*\S)", line)
            if m:
                out.add(m.group(1).lower())
                out.add(m.group(2).lower())
        if out:
            break
    return out


def _radio_bound_state(radio, bt_paired):
    """(bound, present, kind) for a loaded radio. USB: bound if it has a usb
    block, present if /dev/cat-<id> exists. BT: bound+present if paired."""
    data = radio['data']
    rid = data.get('id') or radio['filename'].split('.')[0]
    if 'bluetooth' in data:
        bt = data['bluetooth']
        mac = (bt.get('mac') or '').strip().lower()
        # Bound = a MAC address has been picked for this radio. The device NAME
        # is not a binding (same model, leftover pairing...). Paired is then
        # read for THAT address only.
        if not mac:
            return False, False, 'bt'
        return True, (mac in bt_paired), 'bt'
    if data.get('usb'):
        return True, _usb_present(data['usb']), 'usb'
    if (data.get('audio_usb') or {}).get('port_path'):
        return True, sound_card_present(data['audio_usb']), 'usb'
    return False, False, radio.get('conn_type', 'audio_only')


def _theme_colors():
    """Accent/bg/mid for the active user.json theme, read from the dashboard
    .qss marker (single source of truth). Falls back to olive."""
    theme = 'olive'
    try:
        theme = (json.load(open(ET_CONFIG_FILE)).get('theme') or 'olive').lower()
    except Exception:
        pass
    acc, bg, mid = '#b9ce34', '#2a3310', '#56691a'
    try:
        s = Path('/opt/liaisonos/conf/themes/dashboard-%s.qss' % theme).read_text()
        m = re.search(r'accent=(#[0-9a-fA-F]{6})\s+bg=(#[0-9a-fA-F]{6})'
                      r'\s+mid=(#[0-9a-fA-F]{6})', s)
        if m:
            acc, bg, mid = m.group(1), m.group(2), m.group(3)
    except Exception:
        pass
    return {'accent': acc, 'bg': bg, 'mid': mid, 'theme': theme}


# ============================================================================
# Translations
# ============================================================================

TRANSLATIONS = {
    'en': {
        'title': 'Radio Configuration',
        'subtitle': 'View, edit, and create radio profiles',
        'new_radio': 'New Radio',
        'new_radio_template': "New radio template",
        'edit': 'Edit',
        'duplicate': 'Duplicate',
        'delete': 'Delete',
        'save': 'Save',
        'cancel': 'Cancel',
        'back': 'Back',
        'active': 'Active',
        'custom': 'Custom',
        'stock': 'Stock',
        'confirm_delete': 'Delete this radio configuration?',
        'confirm_delete_msg': 'This action cannot be undone.',
        'cannot_delete_active': 'Cannot delete the active radio. Select a different radio first.',
        'no_radios': 'No radio configurations found.',
        'vendor': 'Vendor',
        'model': 'Model',
        'bands': 'Bands',
        'usb_device': 'USB Device (this rig)',
        'sound_device': "Sound interface (radio with no CAT cable)",
        'sound_device_hint': "Pick only when there is no USB device above: DigiRig Lite, SignaLink, VOX. Tied to the USB port it is plugged into.",
        'test_no_cat': "No CAT cable on this radio: nothing to test here.",
        'kiss_usb': "This radio has its own KISS TNC on its USB port (e.g. TH-D72)",
        'kiss_usb_hint': "Pick its USB port above. No CAT and no sound card: Mesh25 and YAAC talk KISS straight to the radio.",
        'kiss_baud': "KISS speed",
        'core_section': 'Core Settings',
        'rigctrl_section': 'CAT Control (rigctrl)',
        'varafm_section': 'VARA FM',
        'bluetooth_section': 'Bluetooth TNC',
        'audio_section': 'Audio',
        'notes_section': 'Configuration Notes',
        'fieldnotes_section': 'Field Notes',
        'hamlib_id': 'Hamlib Rig ID',
        'baud_rate': 'Baud Rate',
        'ptt_method': 'PTT Method',
        'conf': 'Hamlib --set-conf',
        'ptt_only': 'PTT Only Mode',
        'prime_rig': 'Prime Rig on Connect',
        'ptt_port': 'PTT Port (Wine COM)',
        'varafm_rig': 'Rig # (VARA FM model)',
        'varafm_rig_hint': 'The number VARA FM uses for this radio model in its PTT rig list (e.g. FT-857 = 51, FT-897 = 52). Open VARA FM, pick the model once, and read it back — it is written to VARAFM.ini as Rig=.',
        'ptt_via': 'PTT Via',
        'dtr': 'DTR',
        'rts': 'RTS',
        'bt_device': 'Device Name',
        'bt_channel': 'RFCOMM Channel',
        'bt_mac': 'MAC Address',
        'audio_script': 'ALSA Setup Script',
        'audio_out_ctl': "Output control",
        'audio_out_ctl_hint': "Speaker for a DigiRig or most USB interfaces. PCM for a radio with its own built-in sound card (IC-7300, FX-4CR).",
        'audio_out': "Output level to the radio, % (TX audio)",
        'audio_in': "Input level from the radio, % (RX audio)",
        'audio_monitor': "Mic monitor, % (0 = off)",
        'audio_monitor_hint': "Plays the radio's receive audio back out. Always off on an interface with no CAT cable (DigiRig Lite, VOX), whatever is set here.",
        'audio_agc': "Auto gain control",
        'audio_asis': "Leave as it is",
        'audio_off': "Off",
        'audio_on': "On",
        'audio_hint': "These are the levels applied to this radio's own sound card each time a mode starts on it. What you see here is what is set. An empty field is not touched.",
        'audio_own_script': "This radio still uses its own script for the levels:",
        'audio_own_script_hint': "Enter levels above and save to replace it.",
        'notes_hint': 'One note per line',
        'fieldnotes_hint': 'One note per line (internal/developer notes)',
        'vendor_required': 'Vendor is required',
        'model_required': 'Model is required',
        'rigctrl_id_required': 'Hamlib Rig ID is required when CAT Control is enabled',
        'saved': 'Radio configuration saved.',
        'deleted': 'Radio configuration deleted.',
        'create_title': 'New Radio',
        'edit_title': 'Edit Radio',
        'duplicate_title': 'Duplicate Radio',
        'connection': 'Connection',
        'usb': 'USB/CAT',
        'bt': 'Bluetooth',
        'audio_only': 'Audio Only',
        'enable_section': 'Enable',
        'find_model': 'Find…',
        'find_model_search': 'Search vendor or model…',
        'test_cat': 'Test CAT',
        'rebind_notice': "This radio's USB device was not detected on this computer. Pick the USB device that is connected in the highlighted list, then Save.",
        'auto_off_notice': 'Switched off, because its own device was not detected on this computer: {names}. Switch it back on to pick the device that is connected.',
        'diag_cat': 'Diagnostic report',
        'diag_hint': "The same test with the full Hamlib conversation, saved to a file in Documents that you can send for help. Stop any mode running on this radio first.",
        'test_hint': "Opens this radio's own interface (the USB device picked above), reads the frequency once and closes it. Green = this radio is answering. Best done with no mode running on this radio.",
        'ptt_test': 'PTT',
        'ptt_hint': "Keys this radio on its own interface to test PTT — no mode needed, and not possible while a mode is using this radio. Green = transmitting (click again to stop). Auto-releases after 10 s. This puts the rig ON AIR; use a dummy load or a clear frequency.",
        'detect_com': 'Detect COM',
        'detect_hint': "Finds which Wine COM port reaches this radio. COM10 is the LiaisonOS standard and is pointed at this radio each time VARA FM starts on it — leave it unless Detect says otherwise.",
        'my_radios': 'My Radios',
        'bound_none': 'No bound radios yet — add one from the catalog below.',
        'add_radio': 'Add a radio',
        'brand': 'Brand',
        'model_sel': 'Model',
        'select_brand': 'Select brand…',
        'select_model': 'Select model…',
        'open_radio': 'Open',
        'connected': 'Connected',
        'offline': 'Configured — not connected',
        'not_bound': 'Not bound — pick its USB adapter',
        'not_bound_bt': "Not bound — pick its Bluetooth device (MAC address)",
        'radio_enabled': 'Radio enabled',
        'radio_enabled_hint': "Disabled: the radio keeps its settings but the dashboard no longer offers it.",
        'disabled': 'Disabled',
        'enable': 'Enable',
        'disable': 'Disable',
        'paired': 'Paired',
        'plugged_in': "plugged in",
        'not_plugged_in': "not plugged in",
        'not_paired': 'Not paired',
        'save_as': 'Save As',
        'select_bt': 'Select paired device…',
        'bt_mac_hint': 'Pick a paired Bluetooth device — pair the HT in Bluetooth settings first, then rescan.',
    },
    'fr': {
        'title': 'Configuration Radio',
        'subtitle': 'Voir, modifier et creer des profils radio',
        'new_radio': 'Nouvelle Radio',
        'new_radio_template': "Nouveau gabarit de radio",
        'edit': 'Modifier',
        'duplicate': 'Dupliquer',
        'delete': 'Supprimer',
        'save': 'Sauvegarder',
        'cancel': 'Annuler',
        'back': 'Retour',
        'active': 'Active',
        'custom': 'Personnalise',
        'stock': 'Stock',
        'confirm_delete': 'Supprimer cette configuration radio?',
        'confirm_delete_msg': 'Cette action est irreversible.',
        'cannot_delete_active': 'Impossible de supprimer la radio active. Selectionnez une autre radio d\'abord.',
        'no_radios': 'Aucune configuration radio trouvee.',
        'vendor': 'Fabricant',
        'model': 'Modele',
        'bands': 'Bandes',
        'usb_device': 'Peripherique USB (cette radio)',
        'sound_device': "Interface audio (radio sans câble CAT)",
        'sound_device_hint': "À choisir seulement si aucun périphérique USB ci-dessus : DigiRig Lite, SignaLink, VOX. Liée au port USB utilisé.",
        'test_no_cat': "Pas de câble CAT sur cette radio : rien à tester ici.",
        'kiss_usb': "Cette radio a son propre TNC KISS sur son port USB (ex. TH-D72)",
        'kiss_usb_hint': "Choisir son port USB ci-dessus. Pas de CAT ni de carte de son : Mesh25 et YAAC parlent KISS directement à la radio.",
        'kiss_baud': "Vitesse KISS",
        'core_section': 'Parametres de base',
        'rigctrl_section': 'Controle CAT (rigctrl)',
        'varafm_section': 'VARA FM',
        'bluetooth_section': 'Bluetooth TNC',
        'audio_section': 'Audio',
        'notes_section': 'Notes de configuration',
        'fieldnotes_section': 'Notes de terrain',
        'hamlib_id': 'ID Rig Hamlib',
        'baud_rate': 'Debit en bauds',
        'ptt_method': 'Methode PTT',
        'conf': 'Hamlib --set-conf',
        'ptt_only': 'Mode PTT uniquement',
        'prime_rig': 'Initialiser a la connexion',
        'ptt_port': 'Port PTT (Wine COM)',
        'varafm_rig': 'No Rig (modele VARA FM)',
        'varafm_rig_hint': 'Le numero que VARA FM utilise pour ce modele dans sa liste PTT (ex. FT-857 = 51, FT-897 = 52). Ouvrez VARA FM, choisissez le modele une fois, puis relisez-le — il est ecrit dans VARAFM.ini sous Rig=.',
        'ptt_via': 'PTT via',
        'dtr': 'DTR',
        'rts': 'RTS',
        'bt_device': 'Nom de l\'appareil',
        'bt_channel': 'Canal RFCOMM',
        'bt_mac': 'Adresse MAC',
        'audio_script': 'Script audio ALSA',
        'audio_out_ctl': "Contrôle de sortie",
        'audio_out_ctl_hint': "Speaker pour un DigiRig ou la plupart des interfaces USB. PCM pour une radio avec sa propre carte de son intégrée (IC-7300, FX-4CR).",
        'audio_out': "Niveau de sortie vers la radio, % (audio TX)",
        'audio_in': "Niveau d'entrée de la radio, % (audio RX)",
        'audio_monitor': "Moniteur du micro, % (0 = fermé)",
        'audio_monitor_hint': "Rejoue l'audio de réception de la radio vers la sortie. Toujours fermé sur une interface sans câble CAT (DigiRig Lite, VOX), peu importe la valeur ici.",
        'audio_agc': "Contrôle automatique de gain",
        'audio_asis': "Laisser tel quel",
        'audio_off': "Fermé",
        'audio_on': "Ouvert",
        'audio_hint': "Ce sont les niveaux appliqués à la carte de son de cette radio chaque fois qu'un mode démarre sur celle-ci. Ce que vous voyez ici est ce qui est réglé. Un champ vide n'est pas touché.",
        'audio_own_script': "Cette radio utilise encore son propre script pour les niveaux :",
        'audio_own_script_hint': "Entrez les niveaux ci-dessus et sauvegardez pour le remplacer.",
        'notes_hint': 'Une note par ligne',
        'fieldnotes_hint': 'Une note par ligne (notes internes/developpeur)',
        'vendor_required': 'Le fabricant est requis',
        'model_required': 'Le modele est requis',
        'rigctrl_id_required': 'L\'ID Rig Hamlib est requis lorsque le controle CAT est active',
        'saved': 'Configuration radio sauvegardee.',
        'deleted': 'Configuration radio supprimee.',
        'create_title': 'Nouvelle Radio',
        'edit_title': 'Modifier la Radio',
        'duplicate_title': 'Dupliquer la Radio',
        'connection': 'Connexion',
        'usb': 'USB/CAT',
        'bt': 'Bluetooth',
        'audio_only': 'Audio seul',
        'enable_section': 'Activer',
        'find_model': 'Trouver…',
        'find_model_search': 'Rechercher fabricant ou modele…',
        'test_cat': 'Tester CAT',
        'rebind_notice': "Le périphérique USB de cette radio n'a pas été détecté sur cet ordinateur. Choisissez le périphérique USB branché dans la liste en surbrillance, puis Sauvegardez.",
        'auto_off_notice': 'Désactivée, car son propre périphérique n\'a pas été détecté sur cet ordinateur : {names}. Réactivez-la pour choisir le périphérique qui est branché.',
        'diag_cat': 'Rapport de diagnostic',
        'diag_hint': "Le même test avec toute la conversation Hamlib, enregistré dans un fichier du dossier Documents que vous pouvez envoyer pour obtenir de l'aide. Arrêtez d'abord tout mode en cours sur cette radio.",
        'test_hint': "Ouvre l'interface de cette radio (le périphérique USB choisi plus haut), lit la fréquence une fois et la referme. Vert = cette radio répond. À faire de préférence sans mode en cours sur cette radio.",
        'ptt_test': 'PTT',
        'ptt_hint': "Met cette radio en émission par sa propre interface pour tester le PTT — aucun mode requis, et impossible pendant qu'un mode utilise cette radio. Vert = en émission (recliquer pour arrêter). Relâche automatiquement après 10 s. Ceci met la radio EN ONDE; utilisez une charge fictive ou une fréquence libre.",
        'detect_com': 'Detecter COM',
        'detect_hint': "Trouve quel port COM Wine atteint cette radio. COM10 est le standard LiaisonOS et il est pointé vers cette radio à chaque démarrage de VARA FM sur celle-ci — laissez-le sauf si Détecter indique autre chose.",
        'my_radios': 'Mes radios',
        'bound_none': 'Aucune radio liée — ajoutez-en une depuis le catalogue ci-dessous.',
        'add_radio': 'Ajouter une radio',
        'brand': 'Marque',
        'model_sel': 'Modèle',
        'select_brand': 'Choisir la marque…',
        'select_model': 'Choisir le modèle…',
        'open_radio': 'Ouvrir',
        'connected': 'Connectée',
        'offline': 'Configurée — non connectée',
        'not_bound': 'Non liée — choisir son adaptateur USB',
        'not_bound_bt': "Non liée — choisir son appareil Bluetooth (adresse MAC)",
        'radio_enabled': 'Radio activée',
        'radio_enabled_hint': "Désactivée : la radio garde ses réglages mais n'est plus proposée par le tableau de bord.",
        'disabled': 'Désactivée',
        'enable': 'Activer',
        'disable': 'Désactiver',
        'paired': 'Jumelée',
        'plugged_in': "branchée",
        'not_plugged_in': "non branchée",
        'not_paired': 'Non jumelée',
        'save_as': 'Enregistrer sous',
        'select_bt': 'Choisir un appareil jumelé…',
        'bt_mac_hint': 'Choisissez un appareil Bluetooth jumelé — jumelez d\'abord le HT dans les paramètres Bluetooth, puis réanalysez.',
    }
}


def get_translations():
    """Get translations for current language."""
    lang = get_language()
    return TRANSLATIONS.get(lang, TRANSLATIONS['en']), lang


# ============================================================================
# Routes
# ============================================================================

@app.route('/')
def index():
    """Radio list page — bound rigs up top, the rest in a brand/model picker."""
    t, lang = get_translations()
    disable_absent_radios()
    auto_off = ', '.join(_AUTO_OFF)
    del _AUTO_OFF[:]
    radios = load_all_radios()
    active_filename = get_active_radio_filename()
    bt_paired = _bt_paired_set()
    bound, catalog = [], {}
    for r in radios:
        is_bound, present, kind = _radio_bound_state(r, bt_paired)
        r['present'] = present
        r['kind'] = kind
        r['unbound'] = False
        r['disabled'] = not radio_enabled(r['data'])
        if is_bound:
            bound.append(r)
        elif r.get('custom'):
            # A radio the operator saved but has not bound to a device yet (for
            # example a fresh Duplicate). Keep it in "My radios", clearly marked,
            # instead of burying it in the brand/model picker.
            r['unbound'] = True
            bound.append(r)
        else:
            v = (r['data'].get('vendor') or '?').strip() or '?'
            catalog.setdefault(v, []).append({
                'model': r['data'].get('model') or r['filename'],
                'filename': r['filename']})
    # "My radios" in two groups: the ENABLED radios first, then the disabled
    # ones, each group in alphabetical order.
    bound.sort(key=lambda r: (bool(r['disabled']),
                              ('%s %s' % (r['data'].get('vendor') or '',
                                          r['data'].get('model') or r['filename'])).lower()))
    catalog = {v: sorted(catalog[v], key=lambda m: m['model'].lower())
               for v in sorted(catalog, key=str.lower)}
    return render_template('index.html', t=t, lang=lang,
                           bound=bound, catalog=catalog,
                           active_filename=active_filename,
                           auto_off=auto_off,
                           list_state=_list_state(),
                           colors=_theme_colors())


def _list_state():
    """One line per radio shown in "My radios": plugged in / disabled / bound.
    The list page polls this and redraws itself when it changes, so plugging
    or unplugging a radio shows up without reopening the app."""
    bt_paired = _bt_paired_set()
    out = []
    disable_absent_radios()
    for r in load_all_radios():
        is_bound, present, _kind = _radio_bound_state(r, bt_paired)
        if is_bound or r.get('custom'):
            out.append('%s:%d%d%d' % (r['filename'], int(bool(present)),
                                      int(radio_enabled(r['data'])), int(bool(is_bound))))
    return '|'.join(sorted(out))


@app.route('/api/list-state')
def api_list_state():
    return jsonify({'state': _list_state()})


@app.route('/edit/<filename>')
def edit(filename):
    """Edit an existing radio config."""
    t, lang = get_translations()
    radios = load_all_radios()
    radio = None
    for r in radios:
        if r['filename'] == filename:
            radio = r
            break

    if not radio:
        return redirect(url_for('index'))

    return render_template('editor.html', t=t, lang=lang, radio=radio['data'],
                           filename=filename, mode='edit',
                           page_title=t['edit_title'], colors=_theme_colors())


@app.route('/new')
def new():
    """Create a new radio config."""
    t, lang = get_translations()
    empty_radio = {
        'id': '',
        'vendor': '',
        'model': '',
        'bands': [],
    }
    return render_template('editor.html', t=t, lang=lang, radio=empty_radio,
                           filename='', mode='create',
                           page_title=t['create_title'], colors=_theme_colors())


@app.route('/duplicate/<filename>')
def duplicate(filename):
    """Duplicate an existing radio config."""
    t, lang = get_translations()
    radios = load_all_radios()
    radio = None
    for r in radios:
        if r['filename'] == filename:
            radio = r
            break

    if not radio:
        return redirect(url_for('index'))

    # Modify for duplicate
    data = json.loads(json.dumps(radio['data']))  # deep copy
    data['model'] = unique_model(data.get('vendor', ''), data.get('model', ''))
    data['enabled'] = False        # same interface as the source -> starts disabled
    new_id = slugify(data.get('vendor', '') + '-' + data.get('model', ''))
    data['id'] = new_id

    return render_template('editor.html', t=t, lang=lang, radio=data,
                           filename='', mode='create',
                           page_title=t['duplicate_title'], colors=_theme_colors())


# ---------------------------------------------------------------------------
# USB device binding (rig pool) — the operator matches a USB device to a rig.
# NO auto-detection: these are just the devices PRESENT, for the picker. We
# store every identifier so the rig can be reconnected by any of them.
# Field-safe: /dev/serial/by-id + /dev/serial/by-path + /sys only, no deps.
# ---------------------------------------------------------------------------
def _read_sysfile(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return ''


def _usb_attrs_for_tty(tty):
    """Walk up /sys from the tty to the USB device node carrying idVendor."""
    try:
        cur = os.path.realpath('/sys/class/tty/%s/device' % tty)
    except OSError:
        return {}
    for _ in range(7):
        if os.path.exists(os.path.join(cur, 'idVendor')):
            return {
                'serial': _read_sysfile(os.path.join(cur, 'serial')),
                'vid': _read_sysfile(os.path.join(cur, 'idVendor')),
                'pid': _read_sysfile(os.path.join(cur, 'idProduct')),
                'product': _read_sysfile(os.path.join(cur, 'product')),
                'manufacturer': _read_sysfile(os.path.join(cur, 'manufacturer')),
            }
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return {}


# Audio levels live in the radio file ("audio": {"levels": {...}}). A file that
# still names one of the seven old factory scripts shows (and, once saved,
# stores) the very same values; any other script is the operator's own and is
# shown as such until levels are entered here.
AUDIO_SCRIPT_LEVELS = {
    "yaesu-ft857d.sh":    {"out": 42, "monitor": 52, "in": 25, "agc": "off"},
    "xiegu-x6100.sh":     {"out": 42, "monitor": 52, "in": 31, "agc": "off"},
    "lab599-tx500mp.sh":  {"out": 92, "monitor": 52, "in": 31, "agc": "off"},
    "bg2fx-fx4cr.sh":     {"out_control": "PCM", "out": 31, "monitor": 67, "in": 67, "agc": "off"},
    "icom-ic7200.sh":     {"out_control": "PCM", "out": 96},
    "icom-ic7300.sh":     {"out_control": "PCM", "out": 96},
    "digirig-lite-ht.sh": {"out": 100, "monitor": 0, "in": 27},
}
# The levels a radio gets when its file stores none (same as the engine's).
AUDIO_STANDARD_LEVELS = {"out": 42, "monitor": 52, "in": 31, "agc": "off"}


def clean_audio_levels(lv):
    """Keep only valid level values: whole percents 0-100, a known output
    control, auto gain on/off. An empty field means 'leave it as it is'."""
    out = {}
    if not isinstance(lv, dict):
        return out
    for k in ('out', 'monitor', 'in'):
        v = lv.get(k)
        if v is None or str(v).strip() == '':
            continue
        try:
            out[k] = max(0, min(100, int(float(str(v).strip()))))
        except ValueError:
            pass
    if 'out' in out and str(lv.get('out_control') or '') == 'PCM':
        out['out_control'] = 'PCM'
    if str(lv.get('agc') or '').lower() in ('on', 'off'):
        out['agc'] = str(lv['agc']).lower()
    return out


def audio_view(radio):
    """What the editor shows for a radio: its levels (its own, or those of the
    old factory script it names) and, if any, a script of the operator's own."""
    audio = (radio or {}).get('audio') or {}
    lv = clean_audio_levels(audio.get('levels'))
    script = (audio.get('script') or '').strip()
    own = ''
    if not lv and script:
        known = AUDIO_SCRIPT_LEVELS.get(os.path.basename(script))
        if known:
            lv = dict(known)
        else:
            own = script
    if not lv and not own:
        # Nothing stored yet: show the levels that ARE applied (the standard
        # ones) instead of empty boxes - no hidden values. Saving stores them.
        lv = dict(AUDIO_STANDARD_LEVELS)
        if (radio or {}).get('audio_usb') and not (radio or {}).get('usb'):
            lv['monitor'] = 0      # no-CAT interface: the monitor is always off
    return {'levels': lv, 'own_script': own}


ASOUND_CARDS = '/proc/asound/cards'


def list_usb_sound_cards():
    """USB sound cards present now, from /proc/asound/cards:
    [{'card', 'card_id', 'name', 'port_path'}]. port_path is the USB port the
    card is plugged into (e.g. 'usb-0000:00:14.0-1.2'). A plain USB sound chip
    has no serial number, so the PORT is what tells two identical ones apart —
    which also means: move it to another port and it must be picked again."""
    out = []
    try:
        lines = open(ASOUND_CARDS).read().splitlines()
    except OSError:
        return out
    cur = None
    for ln in lines:
        m = re.match(r'^\s*(\d+)\s+\[([^\]]*)\]:\s*(\S+)\s+-\s+(.*)$', ln)
        if m:
            cur = {'card': int(m.group(1)), 'card_id': m.group(2).strip(),
                   'driver': m.group(3), 'name': m.group(4).strip(), 'port_path': ''}
            continue
        if cur is not None:
            m = re.search(r'\bat\s+(usb-[^,\s]+)', ln)
            if m and cur['driver'] == 'USB-Audio':
                cur['port_path'] = m.group(1)
                out.append({k: cur[k] for k in ('card', 'card_id', 'name', 'port_path')})
            cur = None
    return out


def _sound_card_of_tty(node):
    """ALSA card index of the sound chip that sits with this serial adapter in
    one interface (a DigiRig is a small USB hub: serial chip + sound chip).
    Same walk the supervisor uses. None when it cannot be worked out."""
    try:
        tty = os.path.basename(os.path.realpath(node))
        cur = os.path.realpath('/sys/class/tty/%s/device' % tty)
        usbdev = ''
        for _ in range(7):
            if os.path.exists(os.path.join(cur, 'idVendor')):
                usbdev = cur
                break
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
        if not usbdev:
            return None

        def under(path):
            import glob as _glob
            for snd in (_glob.glob(path + '/*/sound/card[0-9]*')
                        + _glob.glob(path + '/sound/card[0-9]*')):
                m = re.search(r'card(\d+)$', snd)
                if m:
                    return int(m.group(1))
            return None

        c = under(usbdev)
        if c is not None:
            return c
        import glob as _glob
        for child in _glob.glob(os.path.dirname(usbdev) + '/*'):
            if child != usbdev and os.path.exists(os.path.join(child, 'idVendor')):
                c = under(child)
                if c is not None:
                    return c
    except Exception:
        pass
    return None


def cat_interface_sound_cards(except_file=""):
    """{card index: [radio names]} for sound cards that are part of a saved
    radio's CAT interface, so the sound picker can say so."""
    out = {}
    try:
        names = sorted(os.listdir(RADIOS_DIR))
    except OSError:
        return out
    for fn in names:
        if not fn.endswith('.json') or fn.startswith('active-radio') or fn == except_file:
            continue
        try:
            d = json.load(open(os.path.join(RADIOS_DIR, fn))) or {}
        except Exception:
            continue
        usb = d.get('usb') or {}
        node = ''
        ser = (usb.get('serial') or '').strip()
        try:
            for n in os.listdir('/dev/serial/by-id'):
                if (ser and ser in n) or n == os.path.basename((usb.get('by_id') or '')):
                    node = os.path.realpath(os.path.join('/dev/serial/by-id', n))
                    break
        except OSError:
            pass
        if not node:
            continue
        card = _sound_card_of_tty(node)
        if card is not None:
            out.setdefault(card, []).append(
                ('%s %s' % (d.get('vendor', ''), d.get('model', ''))).strip() or fn)
    return out


def sound_card_present(audio_usb):
    port = ((audio_usb or {}).get('port_path') or '').strip()
    return bool(port) and any(c['port_path'] == port for c in list_usb_sound_cards())


def radio_enabled(data):
    """A radio is enabled unless it was explicitly switched off. (Profiles
    saved before the switch existed have no field and count as enabled.)"""
    return (data or {}).get('enabled', True) is not False


def _usb_key_set(usb):
    """Identity of a USB interface for comparisons: serial / by_id identify the
    adapter; the node (/dev/ttyUSBn) only counts when nothing better is stored."""
    usb = usb or {}
    strong = {(k, (usb.get(k) or '').strip()) for k in ('serial', 'by_id')
              if (usb.get(k) or '').strip()}
    if strong:
        return strong
    node = (usb.get('node') or '').strip()
    return {('node', node)} if node else set()


def iface_keys(data):
    """Identity of a radio's interface: its USB serial adapter (CAT/PTT) and/or,
    for a radio with no CAT cable, the USB port of its sound card."""
    data = data or {}
    keys = set(_usb_key_set(data.get('usb')))
    port = ((data.get('audio_usb') or {}).get('port_path') or '').strip()
    if port:
        keys.add(('audio', port))
    return keys


def usb_users(usb, except_file="", audio_usb=None):
    """Saved radios bound to this interface (other than except_file):
    [{'filename', 'model', 'enabled'}]. Several radios may share one interface;
    only ONE of them may be enabled at a time."""
    mine = iface_keys({'usb': usb, 'audio_usb': audio_usb})
    out = []
    if not mine:
        return out
    try:
        names = sorted(os.listdir(RADIOS_DIR))
    except OSError:
        return out
    for fn in names:
        if not fn.endswith('.json') or fn.startswith('active-radio') or fn == except_file:
            continue
        try:
            d = json.load(open(os.path.join(RADIOS_DIR, fn))) or {}
        except Exception:
            continue
        if mine & iface_keys(d):
            out.append({'filename': fn,
                        'model': ('%s %s' % (d.get('vendor', ''), d.get('model', ''))).strip() or fn,
                        'enabled': radio_enabled(d)})
    return out


def radio_connected(data):
    """(connected, why_not) - is this radio's own device there right now?
    A radio can only be ENABLED when it is: enabling takes the interface away
    from the other radios that use it, and that must never happen for a device
    that is not even plugged in."""
    data = data or {}
    if 'bluetooth' in data:
        bt = data['bluetooth'] or {}
        paired = _bt_paired_set()
        mac = (bt.get('mac') or '').strip().lower()
        if not mac:
            return False, 'no Bluetooth device (MAC address) has been picked for it yet'
        if mac in paired:
            return True, ''
        return False, 'it is not paired in Bluetooth'
    if data.get('usb'):
        if _usb_present(data['usb']):
            return True, ''
        return False, 'its USB device was not detected'
    if (data.get('audio_usb') or {}).get('port_path'):
        if sound_card_present(data['audio_usb']):
            return True, ''
        return False, 'its sound interface is not plugged in'
    return False, 'no interface has been picked for it yet'


_AUTO_OFF = []          # radios just switched off here, to say so on the list page
_REBINDING = threading.Lock()   # held while li-rig-bind runs: USB names may blink then


def disable_absent_radios():
    """A radio whose OWN device is not on this computer must not stay enabled
    (a profile restored on another PC, the laptop moved to another station, an
    adapter unplugged). Switch it off in its file - its binding is kept - so
    the list shows the truth, and switching it back on leads to its form to
    pick the device that is here. A saved radio with NO device picked is
    switched off too: enabled always means "has its device, and it is here".
    Acts at once - except while a re-bind is running (USB names may blink
    then): that look is skipped, the next one decides."""
    if _REBINDING.locked():
        return []
    off = []
    for r in load_all_radios():
        fn, d = r['filename'], r['data']
        has_dev = bool(d.get('usb') or (d.get('bluetooth') or {}).get('mac')
                       or (d.get('audio_usb') or {}).get('port_path'))
        if not (radio_enabled(d) and _is_saved_radio(fn)):
            continue
        if has_dev and radio_connected(d)[0]:
            continue
        if set_radio_enabled(fn, False):
            off.append(('%s %s' % (d.get('vendor', ''), d.get('model', ''))).strip() or fn)
    if off:
        _AUTO_OFF.extend(off)
        _apply_rig_bind()
    return off


def _radio_file(filename):
    """Where a radio's data really is: the operator's own copy when there is
    one, else the file in the system folder."""
    own = USER_RADIOS_DIR / filename
    return own if own.exists() else RADIOS_DIR / filename


def set_radio_enabled(filename, enabled):
    """Flip one saved radio's enabled switch on disk. Returns True if written.
    Reads the operator's own copy: a factory file of the same name must never
    be written over it."""
    path = _radio_file(filename)
    try:
        d = json.load(open(path))
    except Exception:
        return False
    d['enabled'] = bool(enabled)
    save_radio(d, filename)
    return True


def _bound_usb_ids(except_file=""):
    """USB identifiers (serial/by_id/node) already bound to OTHER rigs, so the
    picker can exclude them — a USB must never be bound to two rigs at once. The
    rig currently being edited (except_file) is skipped so it keeps its own."""
    ids = set()
    try:
        names = os.listdir(RADIOS_DIR)
    except OSError:
        return ids
    for fn in names:
        if not fn.endswith('.json') or fn.startswith('active-radio'):
            continue
        if except_file and fn == except_file:
            continue
        try:
            u = (json.load(open(os.path.join(RADIOS_DIR, fn))) or {}).get('usb') or {}
        except Exception:
            continue
        for k in ('serial', 'by_id', 'node'):
            v = (u.get(k) or '').strip()
            if v:
                ids.add((k, v))
    return ids


def list_usb_serial_devices(exclude_ids=None):
    """Present USB serial devices (rig CAT / TNC / DigiRig control ports).
    exclude_ids (from _bound_usb_ids) drops devices already bound to other rigs."""
    byid = '/dev/serial/by-id'
    bypath = '/dev/serial/by-path'
    path_by_node = {}
    if os.path.isdir(bypath):
        for n in os.listdir(bypath):
            try:
                path_by_node[os.path.realpath(os.path.join(bypath, n))] = n
            except OSError:
                pass
    devices, seen = [], set()
    names = sorted(os.listdir(byid)) if os.path.isdir(byid) else []
    for n in names:
        try:
            node = os.path.realpath(os.path.join(byid, n))
        except OSError:
            continue
        if node in seen:
            continue
        seen.add(node)
        a = _usb_attrs_for_tty(os.path.basename(node))
        dev = {
            'node': node,
            'serial': a.get('serial', ''),
            'name': a.get('product') or a.get('manufacturer') or n,
            'vid_pid': ('%s:%s' % (a.get('vid', ''), a.get('pid', ''))) if a.get('vid') else '',
            'port_path': path_by_node.get(node, ''),
            'by_id': n,
        }
        if exclude_ids and (('serial', dev['serial']) in exclude_ids
                            or ('by_id', dev['by_id']) in exclude_ids
                            or ('node', dev['node']) in exclude_ids):
            continue
        devices.append(dev)
    return devices


def list_usb_serial_devices_with_users(editing=""):
    """Every present USB serial interface, each with the OTHER saved radios
    already bound to it ('used_by'). An interface can serve several radios -
    one enabled at a time - so it is shown, not hidden."""
    devs = list_usb_serial_devices(None)
    for d in devs:
        d['used_by'] = usb_users(d, editing)
    return devs


@app.route('/api/usb-devices')
def api_usb_devices():
    """List USB serial devices present now, for the rig-binding picker. Devices
    already bound to another rig are excluded; ?editing=<filename> keeps the rig
    being edited's own device so editing still works."""
    editing = request.args.get('editing', '')
    return jsonify({'devices': list_usb_serial_devices_with_users(editing)})


@app.route('/api/sound-devices')
def api_sound_devices():
    """USB sound cards present now, for binding a radio that has NO CAT serial
    port (DigiRig Lite, SignaLink, VOX set-ups). Each one says which other saved
    radios already use it."""
    editing = request.args.get('editing', '')
    devs = list_usb_sound_cards()
    part_of = cat_interface_sound_cards(editing)
    for d in devs:
        d['used_by'] = usb_users(None, editing, audio_usb=d)
        d['part_of'] = part_of.get(d['card'], [])
    return jsonify({'devices': devs})


@app.route('/api/bt-devices')
def api_bt_devices():
    """Paired Bluetooth devices (mac + name) for the BT TNC MAC picker, so the
    operator binds an HT by picking it instead of typing a MAC. Read-only."""
    devs, seen = [], set()
    for args in (["bluetoothctl", "paired-devices"],
                 ["bluetoothctl", "devices", "Paired"]):
        try:
            res = subprocess.run(args, capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            continue
        for line in res.stdout.splitlines():
            m = re.match(r"\s*Device\s+(\S+)\s+(.*\S)", line)
            if m and m.group(1) not in seen:
                seen.add(m.group(1))
                devs.append({'mac': m.group(1), 'name': m.group(2)})
        if devs:
            break
    return jsonify({'devices': devs})


def _apply_rig_bind():
    """After a rig is saved or de-bound, (re)generate the per-rig CAT udev rules
    from the CURRENT USB bindings, so /dev/cat-<rigid> appears for a bound rig
    and disappears for a de-bound one — the app does the bind, not a side script.
    Field-safe: never raises into the request; logs on failure."""
    try:
        with _REBINDING:
            r = subprocess.run(
                ["sudo", "-n", "/opt/liaisonos/bin/li-rig-bind.py", "--apply"],
                capture_output=True, text=True, timeout=20)
        if r.returncode != 0:
            print("[rig-bind] apply rc=%s: %s" % (r.returncode, (r.stderr or r.stdout).strip()))
    except Exception as e:
        print("[rig-bind] apply failed: %s" % e)


@app.route('/api/save', methods=['POST'])
def api_save():
    """Save a radio configuration."""
    t, _ = get_translations()
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'error': 'No data received'}), 400

    vendor = data.get('vendor', '').strip()
    model = data.get('model', '').strip()

    if not vendor:
        return jsonify({'success': False, 'error': t['vendor_required']}), 400
    if not model:
        return jsonify({'success': False, 'error': t['model_required']}), 400

    # Two saved radios can never share an id: a name already used by another
    # saved radio is numbered ('FT-897D 2 (DigiRig)') instead of overwriting it.
    model = unique_model(vendor, model, data.get('_original_filename'))

    # One interface may serve several radios, but only ONE enabled at a time.
    # (Checked here, before anything is written or deleted.) If this radio is
    # enabled and its interface is used by other ENABLED radios:
    #   - the operator just picked that interface  -> ask first, then disable them
    #   - the interface was already this radio's    -> enabling it disables them
    enabled = data.get('enabled', True) is not False
    _orig = data.get('_original_filename') or ""
    if _orig and not _plain_radio_name(_orig):
        return jsonify({'success': False, 'error': 'Not a radio file name.'}), 400
    # Read the Bluetooth block already on file NOW, before anything is replaced.
    _obt = {}
    if _orig:
        try:
            _obt = (json.load(open(RADIOS_DIR / _orig)).get('bluetooth') or {})
        except Exception:
            _obt = {}
    _usb_in = data.get('usb') or {}
    _audio_in = data.get('audio_usb') or {}
    if _usb_key_set(_usb_in):
        _audio_in = {}      # a CAT/PTT adapter is the identity; its sound card follows it
    # A radio with no device at all (no USB adapter, no sound interface, no
    # Bluetooth address) cannot be enabled - whatever it was before.
    _bt_in = data.get('bluetooth') or {}
    _bt_mac = (_bt_in.get('mac') or '').strip()
    if (data.get('bluetooth') and not _bt_mac and (_obt.get('mac') or '').strip()
            and (_obt.get('deviceName') or '').strip().lower()
            == (_bt_in.get('deviceName') or '').strip().lower()):
        _bt_mac = _obt['mac'].strip()       # same rule as the save itself, further down
    _has_device = bool(_usb_key_set(_usb_in) or (_audio_in.get('port_path') or '').strip() or _bt_mac)
    # Taking the device AWAY from a radio that had one is never done silently:
    # the operator confirms it, with the radio named, before anything is written.
    if _orig and _is_saved_radio(_orig) and not _has_device:
        try:
            _before = json.load(open(RADIOS_DIR / _orig))
        except Exception:
            _before = {}
        _had = bool(iface_keys(_before) or ((_before.get('bluetooth') or {}).get('mac') or '').strip())
        if _had and not data.get('_confirm_unbind'):
            _nm = ('%s %s' % (_before.get('vendor', ''), _before.get('model', ''))).strip()
            return jsonify({'success': False, 'need_confirm': True, 'confirm_key': '_confirm_unbind',
                            'error': ('You are about to REMOVE the device from %s.\n\n'
                                      'It will be un-bound and saved DISABLED. No other radio is changed.\n\n'
                                      'Is %s the radio you mean?' % (_nm, _nm))}), 409
    if not _has_device:
        enabled = False
    others_enabled = ([u for u in usb_users(_usb_in, _orig, audio_usb=_audio_in) if u['enabled']]
                      if enabled else [])
    if enabled:
        # A radio whose device is not there cannot be (or become) enabled: it
        # would take the interface from radios that ARE connected. Saving other
        # changes to a radio that is already enabled stays allowed.
        _was_enabled = False
        if _orig and _is_saved_radio(_orig):
            try:
                _was_enabled = radio_enabled(json.load(open(RADIOS_DIR / _orig)))
            except Exception:
                _was_enabled = False
        _chk = {'usb': _usb_in if _usb_key_set(_usb_in) else None, 'audio_usb': _audio_in}
        if data.get('bluetooth'):
            _chk = {'bluetooth': data.get('bluetooth')}
        _conn, _why = radio_connected(_chk)
        if not _conn and _has_device and (others_enabled or not _was_enabled):
            return jsonify({'success': False, 'error':
                            'This radio cannot be enabled: %s. Switch "Radio enabled" '
                            'off to save it disabled, or connect it first. Nothing '
                            'was changed.' % _why}), 409
    if others_enabled:
        _same_iface_as_before = False
        if _orig:
            try:
                _old = json.load(open(RADIOS_DIR / _orig))
                _same_iface_as_before = bool(
                    iface_keys(_old) & iface_keys({'usb': _usb_in, 'audio_usb': _audio_in}))
            except Exception:
                pass
        if not (_same_iface_as_before or data.get('_confirm_disable_others')):
            names = ', '.join(u['model'] for u in others_enabled)
            return jsonify({'success': False, 'need_confirm': True,
                            'others': [u['model'] for u in others_enabled],
                            'error': ('This interface is used by %s. Use it for this '
                                      'radio and disable %s?' % (names, names))}), 409

    # Generate ID and filename
    radio_id = slugify(vendor + '-' + model)
    has_bluetooth = bool(data.get('bluetooth'))

    if has_bluetooth:
        filename = radio_id + '.bt.json'
    else:
        filename = radio_id + '.json'

    # If editing, check if filename changed and clean up old file
    original_filename = data.get('_original_filename')
    if original_filename and original_filename != filename:
        delete_radio(original_filename)

    # Build clean radio data
    radio_data = {
        'id': radio_id,
        'vendor': vendor,
        'model': model,
        'bands': data.get('bands', []),
        'enabled': enabled,
    }

    # USB bind (rig pool) — store ALL identifiers so the rig reconnects by any.
    usb = data.get('usb') or {}
    if usb.get('node') or usb.get('serial') or usb.get('by_id'):
        radio_data['usb'] = {k: (usb.get(k) or '')
                             for k in ('serial', 'name', 'vid_pid',
                                       'port_path', 'by_id', 'node')}
    # Radio with its own KISS TNC on its USB port (TH-D72...): no CAT, no sound
    # card - the apps talk KISS straight to the USB device picked above.
    _kiss = data.get('kiss_usb') or {}
    if _kiss.get('enabled'):
        try:
            _kb = int(_kiss.get('baud') or 9600)
        except (TypeError, ValueError):
            _kb = 9600
        radio_data['kiss_usb'] = {'baud': _kb}
    if radio_data.get('usb'):
        pass
    elif (_audio_in.get('port_path') or '').strip():
        # No CAT serial port: the radio is bound by its USB sound card.
        radio_data['audio_usb'] = {'port_path': _audio_in['port_path'].strip(),
                                   'name': _audio_in.get('name', ''),
                                   'card_id': _audio_in.get('card_id', '')}

    # Optional sections — only include if present and non-empty
    if data.get('rigctrl'):
        rigctrl = data['rigctrl']
        if not rigctrl.get('id'):
            return jsonify({'success': False, 'error': t['rigctrl_id_required']}), 400
        rigctrl_clean = {
            'id': rigctrl['id'],
            'ptt': rigctrl.get('ptt', 'RIG'),
        }
        if rigctrl.get('baud'):
            rigctrl_clean['baud'] = rigctrl['baud']
        if rigctrl.get('conf'):
            rigctrl_clean['conf'] = rigctrl['conf']
        if rigctrl.get('pttOnly'):
            rigctrl_clean['pttOnly'] = rigctrl['pttOnly']
        if rigctrl.get('primeRig'):
            rigctrl_clean['primeRig'] = True
        radio_data['rigctrl'] = rigctrl_clean
    else:
        # No rigctrl block means "this radio has no CAT". QtDashboard reads a
        # top-level "cat" field: true → expect rigctld, red X if missing; false
        # → show "CAT: N/A" (gray) and don't block mode starts. Set it so a
        # no-CAT setup (HT + DigiRig Lite + VOX or serial-PTT) doesn't get
        # stuck at the CAT precondition check.
        radio_data['cat'] = False

    if data.get('varafm'):
        varafm = data['varafm']
        varafm_clean = {}
        for key in ('rig', 'pttPort', 'pttVia', 'baud', 'dtr', 'rts'):
            if varafm.get(key):
                varafm_clean[key] = varafm[key]
        if varafm_clean:
            radio_data['varafm'] = varafm_clean

    if data.get('bluetooth'):
        bt = data['bluetooth']
        bt_clean = {}
        for key in ('deviceName', 'channel', 'mac'):
            bt_clean[key] = bt.get(key, '')
        # Never lose a saved address by accident: an empty one coming from the
        # form for the SAME device keeps the address already on file.
        if (not (bt_clean.get('mac') or '').strip() and (_obt.get('mac') or '').strip()
                and (_obt.get('deviceName') or '').strip().lower()
                == (bt_clean.get('deviceName') or '').strip().lower()):
            bt_clean['mac'] = _obt['mac'].strip()
        radio_data['bluetooth'] = bt_clean

    if data.get('audio'):
        audio = data['audio']
        _lv = clean_audio_levels(audio.get('levels'))
        _scr = (audio.get('script') or '').strip()
        if _lv:
            radio_data['audio'] = {'levels': _lv}
        elif _scr and os.path.basename(_scr) not in AUDIO_SCRIPT_LEVELS:
            radio_data['audio'] = {'script': _scr}

    # Notes — split textarea lines into array
    notes = data.get('notes', [])
    if isinstance(notes, str):
        notes = [line.strip() for line in notes.split('\n') if line.strip()]
    radio_data['notes'] = notes

    field_notes = data.get('fieldNotes', [])
    if isinstance(field_notes, str):
        field_notes = [line.strip() for line in field_notes.split('\n') if line.strip()]
    if field_notes:
        radio_data['fieldNotes'] = field_notes

    save_radio(radio_data, filename)

    # This radio now owns its interface: switch off the others that share it.
    for u in others_enabled:
        if u['filename'] != filename:
            set_radio_enabled(u['filename'], False)

    # The app binds the rig: (re)generate per-rig /dev/cat-<rigid> from the
    # current USB bindings so a just-bound rig is live (and a de-bound one isn't).
    _apply_rig_bind()

    return jsonify({'success': True, 'message': t['saved'], 'filename': filename})


@app.route('/api/set-enabled', methods=['POST'])
def api_set_enabled():
    """Enable / disable a saved radio from the list. Enabling a radio disables
    every other radio bound to the same interface (one enabled per interface)."""
    try:
        return _set_enabled_request()
    except Exception as e:
        # Never an unexplained failure: say what went wrong, in the page.
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error':
                        'Radio Config hit a fault while switching this radio: %s: %s. '
                        'Nothing was changed.' % (type(e).__name__, e)}), 500


def _set_enabled_request():
    data = request.get_json() or {}
    filename = data.get('filename') or ''
    want = bool(data.get('enabled'))
    path = RADIOS_DIR / filename
    if not filename or not path.exists():
        return jsonify({'success': False, 'error': 'Radio not found'}), 404
    if not _is_saved_radio(filename):
        return jsonify({'success': False, 'error':
                        'Open this radio and save it first - a factory entry cannot be switched.'}), 400
    try:
        d = json.load(open(path))
    except Exception as e:
        return jsonify({'success': False, 'error': 'Cannot read radio: %s' % e}), 500
    disabled = []
    if want:
        ok, why = radio_connected(d)
        if not ok:
            name = ('%s %s' % (d.get('vendor', ''), d.get('model', ''))).strip()
            if d.get('usb') and not _usb_present(d['usb']):
                # The radio is bound to a USB adapter that is not on this
                # computer (another DigiRig, another PC, a restored profile).
                # Say exactly that, and - when some USB device IS connected -
                # take the operator straight to this radio's form with the USB
                # list highlighted, to pick the one that is there.
                n = len(list_usb_serial_devices(None))
                msg = ('%s cannot be enabled: its USB device was not detected. The adapter '
                       'this radio is bound to is not connected to this computer.' % name)
                if n:
                    return jsonify({'success': False, 'rebind': '/edit/%s?rebind=1' % filename,
                                    'error': msg + ' Pick the USB device that is connected, then Save.'}), 409
                return jsonify({'success': False, 'error':
                                msg + ' No USB radio interface is connected right now: '
                                'connect one, then try again. Nothing was changed.'}), 409
            return jsonify({'success': False, 'error':
                            '%s cannot be enabled: %s. Nothing was changed.' % (name, why)}), 409
        for u in usb_users(d.get('usb'), filename, audio_usb=d.get('audio_usb')):
            if u['enabled'] and set_radio_enabled(u['filename'], False):
                disabled.append(u['model'])
    if not set_radio_enabled(filename, want):
        return jsonify({'success': False, 'error': 'Could not write the radio file'}), 500
    _apply_rig_bind()
    return jsonify({'success': True, 'enabled': want, 'disabled_others': disabled})


@app.route('/api/delete', methods=['POST'])
def api_delete():
    """Delete a radio configuration."""
    t, _ = get_translations()
    data = request.get_json()
    filename = data.get('filename')

    if not filename:
        return jsonify({'success': False, 'error': 'No filename specified'}), 400

    # Can't delete active radio
    active = get_active_radio_filename()
    if filename == active:
        return jsonify({'success': False, 'error': t['cannot_delete_active']}), 400

    if not delete_radio(filename):
        return jsonify({'success': False, 'error':
                        'This is a factory radio model - it stays in the "Add a radio" '
                        'list. Only radios you saved can be deleted.'}), 400
    _apply_rig_bind()
    return jsonify({'success': True, 'message': t['deleted']})


# ============================================================================
# Diagnostics — READ-ONLY helpers. These NEVER write a radio file or touch the
# save path; they only look things up (rigctl -l) or probe CAT on a temporary
# rigctld. Worst case on failure is "the helper returns an error" — a radio
# JSON can never be affected by code that doesn't write JSON.
# ============================================================================

RIGCTLD_PORT = 4532           # LiaisonOS rigctld — always running while the rig's USB is connected
_RIG_STATUSES = {"Alpha", "Untested", "Beta", "Stable", "Unstable", "Bench"}


def _port_open(port):
    """True if something is listening on 127.0.0.1:<port>."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.3)
    try:
        return s.connect_ex(("127.0.0.1", port)) == 0
    except OSError:
        return False
    finally:
        s.close()


@app.route('/api/rig-models')
def api_rig_models():
    """List Hamlib rig models from `rigctl -l`, optionally filtered by ?q=.
    Pure lookup for the Hamlib Rig ID field — reads nothing but Hamlib's own
    model table, writes nothing."""
    q = request.args.get('q', '').strip().lower()
    try:
        res = subprocess.run(['rigctl', '-l'], capture_output=True,
                             text=True, timeout=10)
    except (FileNotFoundError, OSError, subprocess.SubprocessError):
        return jsonify({'available': False, 'models': []})

    models = []
    for line in res.stdout.splitlines():
        m = re.match(r'^\s*(\d+)\s+(.*\S)\s*$', line)
        if not m:
            continue
        rid = m.group(1)
        toks = m.group(2).split()
        # Trim the trailing columns (macro, status, version) to leave Mfg+Model.
        if toks and toks[-1].startswith('RIG_MODEL_'):
            toks.pop()
        status = toks.pop() if (toks and toks[-1] in _RIG_STATUSES) else ''
        if toks and re.match(r'^\d{6,}', toks[-1]):
            toks.pop()  # version date like 20250517.11
        mfg = toks[0] if toks else ''
        model = ' '.join(toks[1:]) if len(toks) > 1 else ''
        label = (mfg + ' ' + model).strip() or re.sub(r'\s{2,}', ' ', m.group(2))
        if q and q not in f"{rid} {label} {status}".lower():
            continue
        models.append({'id': rid, 'mfg': mfg, 'model': model,
                       'status': status, 'label': label})
    return jsonify({'available': True, 'models': models[:120]})


def _free_port():
    """An ephemeral free TCP port on loopback, for a transient test rigctld."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _test_device(data):
    """Resolve the SELECTED rig's real serial device from a test POST. The UI
    sends the node it chose in the USB picker, so the CAT/PTT test targets THAT
    rig — never a fixed port or 'the active radio'. Returns (dev, err_message)."""
    raw = (data.get('device') or '').strip()
    if not raw:
        return '', "Select this rig's USB device first, then test."
    dev = os.path.realpath(raw)
    if not os.path.exists(dev):
        return '', 'Selected USB device is not present now — plug the rig in.'
    return dev, ''


@app.route('/api/test-cat', methods=['POST'])
def api_test_cat():
    """Check the CAT link of the SELECTED rig by opening ITS OWN serial device
    with a one-shot rigctl query (open, read frequency, close). Targets the rig
    the operator picked in the USB list — not a shared port. Read-only: keys
    nothing, writes no config."""
    data = request.get_json(silent=True) or {}
    dev, err = _test_device(data)
    if err:
        return jsonify({'ok': False, 'message': err})
    model = str(data.get('id') or '').strip()
    if not model:
        return jsonify({'ok': False, 'message': 'Set the Hamlib Rig ID first.'})
    cmd = ['rigctl', '-m', model, '-r', dev]
    baud = str(data.get('baud') or '').strip()
    if baud:
        cmd += ['-s', baud]
    cmd += ['f']
    try:
        q = subprocess.run(cmd, capture_output=True, text=True, timeout=6)
        lines = [ln.strip() for ln in (q.stdout or '').splitlines() if ln.strip()]
        freq = next((ln for ln in lines if re.fullmatch(r'\d{3,}', ln)), None)
        if freq:
            return jsonify({'ok': True,
                            'message': 'CAT OK on %s — %.6f MHz.'
                                       % (dev, int(freq) / 1_000_000.0),
                            'freq_hz': int(freq)})
        return jsonify({'ok': False,
                        'message': 'Opened %s but got no frequency — check the '
                                   'Rig ID / baud / cable.' % dev,
                        'detail': ('\n'.join(lines) or (q.stderr or '').strip())[:200]})
    except subprocess.TimeoutExpired:
        return jsonify({'ok': False,
                        'message': 'CAT query timed out on %s.' % dev})
    except (OSError, subprocess.SubprocessError) as e:
        return jsonify({'ok': False, 'message': 'Test error: %s' % e})


def _rigctld_on(dev):
    """PID of a rigctld that has THIS serial device on its command line (a mode
    is using the radio), else None. Read from /proc only - opens nothing."""
    real = os.path.realpath(dev)
    for pid in os.listdir('/proc'):
        if not pid.isdigit():
            continue
        try:
            args = open('/proc/%s/cmdline' % pid, 'rb').read().split(b'\0')
        except OSError:
            continue
        if not args or b'rigctld' not in os.path.basename(args[0]):
            continue
        for a in args[1:]:
            a = a.decode('utf-8', 'ignore')
            if a.startswith('/dev/') and os.path.realpath(a) == real:
                return int(pid)
    return None


@app.route('/api/diag-cat', methods=['POST'])
def api_diag_cat():
    """CAT diagnostic of the SELECTED rig, inside the app (replaces the old
    terminal tool). One rigctl query on the rig's OWN serial device with the
    profile's id / baud / PTT / conf at full Hamlib debug, and the whole
    conversation saved to a report in ~/Documents. Keys nothing, writes no
    config, stops no process. Refuses while a mode holds the radio."""
    data = request.get_json(silent=True) or {}
    dev, err = _test_device(data)
    if err:
        return jsonify({'ok': False, 'message': err})
    model = str(data.get('id') or '').strip()
    if not model:
        return jsonify({'ok': False, 'message': 'Set the Hamlib Rig ID first.'})
    busy = _rigctld_on(dev)
    if busy:
        return jsonify({'ok': False, 'message':
                        'A mode is using this radio right now (rigctld, process %d). '
                        'Stop that mode, then run the diagnostic. Nothing was done.' % busy})
    baud = str(data.get('baud') or '').strip()
    ptt = str(data.get('ptt') or '').strip()
    conf = str(data.get('conf') or '').strip()
    vendor = str(data.get('vendor') or '').strip()
    rmodel = str(data.get('model') or '').strip()
    cmd = ['rigctl', '-m', model, '-r', dev]
    if baud:
        cmd += ['-s', baud]
    if ptt:
        cmd += ['-P', ptt]
    if conf:
        cmd += ['--set-conf=' + conf]
    cmd += ['-vvvvv', 'f']
    raw = (data.get('device') or '').strip()
    byid = []
    try:
        for n in sorted(os.listdir('/dev/serial/by-id')):
            if os.path.realpath(os.path.join('/dev/serial/by-id', n)) == dev:
                byid.append(n)
    except OSError:
        pass
    try:
        ver = (subprocess.run(['rigctl', '--version'], capture_output=True, text=True,
                              timeout=5).stdout or '').strip().splitlines()[0]
    except Exception:
        ver = 'unknown'
    out, verdict, freq = '', '', None
    try:
        q = subprocess.run(cmd, capture_output=True, text=True, timeout=12, errors='replace')
        out = (q.stdout or '') + (q.stderr or '')
        for ln in (q.stdout or '').splitlines():
            if re.fullmatch(r'\d{3,}', ln.strip()):
                freq = int(ln.strip())
        if freq:
            verdict = 'CAT OK - the radio answered: %.6f MHz' % (freq / 1_000_000.0)
        else:
            verdict = ('NO ANSWER - the device opened but no frequency came back '
                       '(exit code %d). Check Rig ID / baud / cable.' % q.returncode)
    except subprocess.TimeoutExpired as e:
        out = ((e.stdout or b'').decode('utf-8', 'replace') if isinstance(e.stdout, bytes) else (e.stdout or ''))
        out += ((e.stderr or b'').decode('utf-8', 'replace') if isinstance(e.stderr, bytes) else (e.stderr or ''))
        verdict = 'TIMEOUT - the radio did not answer within 12 seconds.'
    except (OSError, subprocess.SubprocessError) as e:
        verdict = 'COULD NOT RUN the test: %s' % e
    stamp = time.strftime('%Y%m%d-%H%M%S')
    slug = re.sub(r'[^a-z0-9]+', '-', (vendor + '-' + rmodel).lower()).strip('-') or 'radio'
    docs = Path.home() / 'Documents'
    path = docs / ('li-cat-diag-%s-%s.txt' % (slug, stamp))
    rep = ['=== LiaisonOS - CAT diagnostic report ===',
           'Date    : ' + time.strftime('%Y-%m-%d %H:%M:%S %Z'),
           'Radio   : %s %s' % (vendor, rmodel),
           'Hamlib  : id=%s baud=%s ptt=%s conf=%s' % (model, baud or '(default)', ptt or '(default)', conf or '(none)'),
           'Device  : %s%s' % (dev, (' (picked as %s)' % raw) if raw and raw != dev else ''),
           'USB name: %s' % (', '.join(byid) or '(no by-id name)'),
           'Hamlib version: ' + ver,
           'Command : ' + ' '.join(cmd),
           '',
           'RESULT  : ' + verdict,
           '',
           '--- full Hamlib conversation ---',
           out.rstrip() or '(no output)',
           '']
    try:
        docs.mkdir(parents=True, exist_ok=True)
        path.write_text('\n'.join(rep))
        saved = 'Report saved: %s' % str(path).replace(str(Path.home()), '~')
    except OSError as e:
        return jsonify({'ok': False, 'message': '%s  BUT the report could not be saved: %s' % (verdict, e)})
    return jsonify({'ok': bool(freq), 'message': '%s  %s' % (verdict, saved), 'report': str(path)})


_PTT = {'proc': None, 'port': None, 'dev': None, 'timer': None}


def _ptt_teardown():
    """Unkey and stop the transient test rigctld. Killing the process physically
    drops PTT even if the unkey command fails — the rig cannot stay keyed."""
    t = _PTT.get('timer')
    if t:
        try:
            t.cancel()
        except Exception:
            pass
    p = _PTT.get('proc')
    port = _PTT.get('port')
    if p and p.poll() is None:
        if port:
            try:
                subprocess.run(['rigctl', '-m', '2', '-r', '127.0.0.1:%d' % port,
                                'T', '0'], capture_output=True, text=True, timeout=3)
            except Exception:
                pass
        try:
            p.terminate()
            p.wait(timeout=3)
        except Exception:
            try:
                p.kill()
            except Exception:
                pass
    _PTT.update({'proc': None, 'port': None, 'dev': None, 'timer': None})


@app.route('/api/ptt', methods=['POST'])
def api_ptt():
    """Key / unkey PTT on the SELECTED rig to test transmit without starting a
    mode. Spawns a short-lived rigctld on THAT rig's own serial device (the node
    picked in the USB list), so it keys the rig the operator chose — not a shared
    'active radio'. Safety: the browser auto-releases after 10 s and on unload, a
    server-side timer force-releases after 12 s, and killing the test rigctld
    drops PTT physically. Writes no config.

    THIS TRANSMITS — bench-test it before trusting it in the field."""
    data = request.get_json(silent=True) or {}
    want_on = bool(data.get('on'))

    if not want_on:
        _ptt_teardown()
        return jsonify({'ok': True, 'ptt': False, 'message': 'PTT released.'})

    dev, err = _test_device(data)
    if err:
        return jsonify({'ok': False, 'ptt': False, 'message': err})
    model = str(data.get('id') or '').strip()
    if not model:
        return jsonify({'ok': False, 'ptt': False,
                        'message': 'Set the Hamlib Rig ID first.'})
    ptt = str(data.get('ptt') or 'RIG').strip()
    baud = str(data.get('baud') or '').strip()

    _ptt_teardown()
    port = _free_port()
    cmd = ['/usr/local/bin/rigctld', '-m', model, '-r', dev,
           '-t', str(port), '-P', ptt]
    if baud:
        cmd += ['-s', baud]
    try:
        proc = subprocess.Popen(cmd, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        return jsonify({'ok': False, 'ptt': False,
                        'message': 'Could not start rigctld on %s: %s' % (dev, e)})
    up = False
    for _ in range(20):
        if _port_open(port):
            up = True
            break
        time.sleep(0.1)
    if not up:
        try:
            proc.kill()
        except Exception:
            pass
        return jsonify({'ok': False, 'ptt': False,
                        'message': 'rigctld did not come up on %s — the device may '
                                   'be in use by a running mode.' % dev})
    _PTT.update({'proc': proc, 'port': port, 'dev': dev})
    try:
        subprocess.run(['rigctl', '-m', '2', '-r', '127.0.0.1:%d' % port, 'T', '1'],
                       capture_output=True, text=True, timeout=4)
        chk = subprocess.run(['rigctl', '-m', '2', '-r', '127.0.0.1:%d' % port, 't'],
                             capture_output=True, text=True, timeout=4)
        is_on = any(ln.strip() == '1' for ln in (chk.stdout or '').splitlines())
    except Exception as e:
        _ptt_teardown()
        return jsonify({'ok': False, 'ptt': False,
                        'message': 'PTT error on %s: %s' % (dev, e)})
    if not is_on:
        _ptt_teardown()
        return jsonify({'ok': False, 'ptt': False,
                        'message': 'rigctld accepted the command but PTT did not '
                                   'engage on %s — check the PTT Method.' % dev})
    tm = threading.Timer(12.0, _ptt_teardown)
    tm.daemon = True
    tm.start()
    _PTT['timer'] = tm
    return jsonify({'ok': True, 'ptt': True,
                    'message': 'PTT ON — %s is transmitting.' % dev})


@app.route('/api/detect-vara-com')
def api_detect_vara_com():
    """Report which Wine COM port reaches the rig, so the operator never has to
    guess. VARA FM talks to the radio through ~/.wine32/dosdevices/comN symlinks;
    the one pointing at /dev/et-cat (the stable symlink for the connected rig or
    DigiRig) is the correct port. Pure read: scans the symlinks only, writes
    nothing, opens no serial device."""
    dosdev = os.path.expanduser('~/.wine32/dosdevices')
    etcat = ''
    # /dev/et-cat ("the" radio) is gone: look for the COM port that reaches
    # THIS radio's own device link, /dev/cat-<id>.
    _ed = request.args.get('editing', '')
    try:
        _rid = (json.load(open(RADIOS_DIR / _ed)).get('id') or '') if _ed else ''
    except Exception:
        _rid = ''
    if _rid:
        etcat = '/dev/cat-' + _rid
    # A NEW radio (not saved yet) has no link of its own: use the USB device
    # the operator picked in the list. Same when a saved radio's link is not
    # there but its picked device is.
    _dev = (request.args.get('device') or '').strip()
    if (not etcat or not os.path.exists(etcat)) and _dev and os.path.exists(_dev):
        etcat = os.path.realpath(_dev)
    if not etcat:
        return jsonify({'available': True, 'recommended': 'COM10', 'etcat_exists': False,
                        'mappings': [],
                        'message': "Pick this radio's USB device above first. COM10 is the "
                                   "LiaisonOS standard - it is pointed at this radio each "
                                   "time VARA FM starts on it."})
    if not os.path.isdir(dosdev):
        return jsonify({'available': False,
                        'message': 'Wine prefix not found — install VARA FM first.'})

    mappings = []
    recommended = None
    etcat_real = os.path.realpath(etcat)
    for entry in sorted(os.listdir(dosdev)):
        if not re.fullmatch(r'com\d+', entry, re.IGNORECASE):
            continue
        link = os.path.join(dosdev, entry)
        if not os.path.islink(link):
            continue
        target = os.readlink(link)
        com = entry.upper()
        hits_rig = (target == etcat or os.path.realpath(link) == etcat_real)
        mappings.append({'com': com, 'target': target, 'rig': hits_rig})
        if hits_rig and recommended is None:
            recommended = com

    etcat_exists = os.path.exists(etcat)
    if recommended:
        if etcat_exists:
            msg = '%s reaches your radio (%s -> %s). Use %s.' % (
                recommended, recommended, etcat, recommended)
        else:
            msg = ('%s is mapped to the rig (%s), but no radio is connected '
                   'right now — plug it in to confirm.' % (recommended, etcat))
    else:
        recommended = 'COM10'
        msg = ('No COM is mapped to your rig yet. COM10 is the LiaisonOS '
               'standard — set it and LiaisonOS will link it to your radio '
               'on the next VARA FM start.')
    return jsonify({'available': True, 'recommended': recommended,
                    'etcat_exists': etcat_exists, 'mappings': mappings,
                    'message': msg})


@app.route('/shutdown', methods=['POST'])
def shutdown():
    """Shutdown the Flask server."""
    func = request.environ.get('werkzeug.server.shutdown')
    if func is None:
        os._exit(0)
    func()
    return 'Server shutting down...'


# ============================================================================
# Main
# ============================================================================

def run_flask(port):
    """Run Flask server in background thread (silently)."""
    cli = sys.modules.get('flask.cli')
    if cli:
        cli.show_server_banner = lambda *args, **kwargs: None
    with open(os.devnull, 'w') as devnull:
        old_stdout, old_stderr = sys.stdout, sys.stderr
        sys.stdout, sys.stderr = devnull, devnull
        try:
            app.run(host='127.0.0.1', port=port, debug=False, use_reloader=False)
        finally:
            sys.stdout, sys.stderr = old_stdout, old_stderr


def open_browser(port):
    """Open browser after short delay."""
    time.sleep(1)
    webbrowser.open(f'http://127.0.0.1:{port}')


if __name__ == '__main__':
    port = 5057

    # One-time migration of custom radios from the legacy liaisonos path to
    # the liaisonos path that persistence actually saves/restores.
    migrate_legacy_radios()

    if '--no-browser' in sys.argv:
        app.run(host='127.0.0.1', port=port, debug=False)
    elif '--browser' in sys.argv:
        threading.Thread(target=open_browser, args=(port,), daemon=True).start()
        app.run(host='127.0.0.1', port=port, debug=False)
    elif '--help' in sys.argv:
        print("Usage: li-radio-config [OPTIONS]")
        print("")
        print("Options:")
        print("  --no-browser    Start server only (no window)")
        print("  --browser       Open in default web browser")
        print("  --help          Show this help message")
        print("")
        print("Default: Opens in native PyWebView window")
        sys.exit(0)
    else:
        # Default: PyWebView native window
        try:
            import webview

            try:
                import gi
                gi.require_version('Gdk', '3.0')
                from gi.repository import Gdk

                screen = Gdk.Screen.get_default()
                screen_width = screen.get_width()
                screen_height = screen.get_height()

                panel_height = 60
                if screen_height <= 800:
                    win_width = min(560, screen_width - 40)
                    win_height = screen_height - panel_height - 40
                else:
                    win_width = 560
                    win_height = min(750, screen_height - panel_height - 60)

                x = (screen_width - win_width) // 2
                y = 30
            except Exception:
                win_width = 560
                win_height = 750
                x = None
                y = None

            flask_thread = threading.Thread(target=run_flask, args=(port,), daemon=True)
            flask_thread.start()
            time.sleep(1)

            window = webview.create_window(
                'LiaisonOS',
                f'http://127.0.0.1:{port}',
                width=win_width, height=win_height,
                resizable=True, min_size=(450, 500),
                x=x, y=y, frameless=False
            )
            webview.start()

        except ImportError:
            threading.Thread(target=open_browser, args=(port,), daemon=True).start()
            app.run(host='127.0.0.1', port=port, debug=False)
